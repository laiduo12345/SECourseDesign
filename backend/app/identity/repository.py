"""All queries use a caller-owned transaction. Tokens are hashed before binding."""

from hashlib import sha256

from sqlalchemy import Connection, text
from sqlalchemy.engine import RowMapping

from .models import ProfileInput


def digest(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


def register(conn: Connection, login: str, password_hash: str) -> int | None:
    member = conn.scalar(
        text("""
        INSERT INTO members (login, password_hash) VALUES (:login, :password_hash)
        ON CONFLICT (login) DO NOTHING RETURNING id
    """),
        {"login": login, "password_hash": password_hash},
    )
    if member is not None:
        conn.execute(
            text("""
            INSERT INTO member_roles (member_id, role_code) VALUES (:member, 'member')
        """),
            {"member": member},
        )
    return member


def account(conn: Connection, login: str) -> RowMapping | None:
    return (
        conn.execute(
            text("""
        SELECT id, password_hash FROM members WHERE login = :login
    """),
            {"login": login},
        )
        .mappings()
        .one_or_none()
    )


def issue(conn: Connection, member: int, token: str, hours: int) -> None:
    conn.execute(
        text("""
        INSERT INTO sessions (member_id, token_hash, created_at, expires_at)
        SELECT :member, :digest, started, started + make_interval(hours => :hours)
        FROM (SELECT clock_timestamp() AS started) AS stamp
    """),
        {"member": member, "digest": digest(token), "hours": hours},
    )


def active_member(conn: Connection, token: str) -> int | None:
    # now() is the transaction start time, which is stale after waiting on a lock.
    return conn.scalar(
        text("""
        SELECT member_id FROM sessions
        WHERE token_hash = :digest AND revoked_at IS NULL AND expires_at > clock_timestamp()
    """),
        {"digest": digest(token)},
    )


def summary(conn: Connection, token: str) -> RowMapping | None:
    return (
        conn.execute(
            text("""
        SELECT member_id, expires_at,
            ARRAY(SELECT role_code FROM member_roles WHERE member_id = s.member_id
                  ORDER BY role_code) AS roles,
            ARRAY(SELECT board_id FROM board_grants WHERE member_id = s.member_id
                  ORDER BY board_id) AS boards
        FROM sessions s
        WHERE token_hash = :digest AND revoked_at IS NULL AND expires_at > clock_timestamp()
    """),
            {"digest": digest(token)},
        )
        .mappings()
        .one_or_none()
    )


def profile(conn: Connection, member: int) -> RowMapping | None:
    return (
        conn.execute(
            text("""
                SELECT p.nickname, p.avatar_url, p.bio, p.tech_stack,
                    (SELECT count(*) FROM posts
                     WHERE author_id = m.id AND publication_state = 'public') AS public_count
                FROM members m LEFT JOIN profiles p ON p.member_id = m.id
                WHERE m.id = :member
            """),
            {"member": member},
        )
        .mappings()
        .one_or_none()
    )


def save_profile(conn: Connection, member: int, profile: ProfileInput) -> None:
    conn.execute(
        text("""
            INSERT INTO profiles (member_id, nickname, avatar_url, bio, tech_stack)
            VALUES (:member, :nickname, :avatarUrl, :bio, :techStack)
            ON CONFLICT (member_id) DO UPDATE SET nickname = EXCLUDED.nickname,
                avatar_url = EXCLUDED.avatar_url, bio = EXCLUDED.bio, tech_stack = EXCLUDED.tech_stack
        """),
        {"member": member, "nickname": profile.nickname, "avatarUrl": profile.avatarUrl or None,
         "bio": profile.bio or None, "techStack": profile.techStack or None},
    )


def revoke(conn: Connection, token: str) -> bool:
    return (
        conn.scalar(
            text("""
        UPDATE sessions SET revoked_at = clock_timestamp()
        WHERE token_hash = :digest AND revoked_at IS NULL AND expires_at > clock_timestamp()
        RETURNING id
    """),
            {"digest": digest(token)},
        )
        is not None
    )
