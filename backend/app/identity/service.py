import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Request, Response
from sqlalchemy.engine import Connection, RowMapping

from ..community.shared import identifier, writer
from ..drafts.repository import lock_member
from ..errors import Rejected
from ..receipts import Receipt
from . import repository
from .guards import (
    COOKIE,
    GUEST,
    SESSION,
    cookie,
    csrf,
    expired,
    forbidden,
    guest_csrf,
    require_public_write,
    require_write_member,
)
from .models import Credentials, Profile, ProfileInput, Register, Session

_passwords = PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)
_dummy_hash = _passwords.hash(secrets.token_urlsafe(32))


def _session(request: Request, token: str, row: RowMapping) -> Session:
    return Session(
        csrfToken=csrf(request, SESSION, token),
        memberId=str(row["member_id"]),
        roles=row["roles"],
        grantedBoards=[str(i) for i in row["boards"]],
        expiresAt=row["expires_at"],
    )


def current(request: Request, response: Response) -> Session:
    token = cookie(request, SESSION)
    if token:
        with request.app.state.engine.connect() as conn:
            row = repository.summary(conn, token)
        if row:
            return _session(request, token, row)
    if SESSION in request.cookies:
        response.delete_cookie(SESSION, **COOKIE)
    return Session(csrfToken=guest_csrf(request, response))


def register(request: Request, credentials: Credentials) -> Register:
    require_public_write(request)
    state = request.app.state
    state.limiter.register(request.client.host)
    password_hash = _passwords.hash(credentials.password.get_secret_value())
    with state.engine.begin() as conn:
        member = repository.register(conn, credentials.login, password_hash)
        if member is None:
            raise Rejected(409, "LOGIN_TAKEN", "登录名已被使用。")
    return Register(memberId=str(member))


def login(request: Request, response: Response, credentials: Credentials) -> Session:
    require_public_write(request)
    state = request.app.state
    with state.limiter.login(request.client.host, credentials.login):
        with state.engine.connect() as conn:
            row = repository.account(conn, credentials.login)
        # Use the same password verification path even for an unknown name.
        try:
            valid = _passwords.verify(
                row["password_hash"] if row else _dummy_hash,
                credentials.password.get_secret_value(),
            )
        except (InvalidHashError, VerificationError):
            valid = False
        if not valid or row is None:
            raise Rejected(401, "INVALID_CREDENTIALS", "登录名或口令错误。")

    token = secrets.token_urlsafe(32)
    previous = cookie(request, SESSION)
    with state.engine.begin() as conn:
        if previous and not repository.revoke(conn, previous):
            raise expired()
        repository.issue(conn, row["id"], token, state.settings.session_hours)
        issued = repository.summary(conn, token)
        if issued is None:
            raise expired()
        result = _session(request, token, issued)
    response.set_cookie(SESSION, token, **COOKIE)
    response.delete_cookie(GUEST, **COOKIE)
    return result


def logout(request: Request, response: Response) -> None:
    with request.app.state.engine.begin() as conn:
        require_write_member(conn, request)
        if not repository.revoke(conn, request.cookies[SESSION]):
            raise expired()
    response.delete_cookie(SESSION, **COOKIE)


def _profile(conn: Connection, member: int) -> Profile:
    row = repository.profile(conn, member)
    if row is None:
        raise Rejected(404, "NOT_FOUND", "成员不存在。")
    fields = {
        "nickname": (row["nickname"] or "").strip() or f"成员 {member}",
        "avatarUrl": row["avatar_url"],
        "bio": row["bio"],
        "techStack": row["tech_stack"],
    }
    return Profile(
        memberId=str(member), publicCount=row["public_count"],
        profile=ProfileInput.model_construct(**fields),
    )


def public_profile(request: Request, member_id: str) -> Profile:
    with request.app.state.engine.connect() as conn:
        return _profile(conn, identifier(member_id))


def edit_profile(request: Request, form: ProfileInput, key: str) -> Profile:
    with request.app.state.engine.begin() as conn:
        member = writer(conn, request, key)
        lock_member(conn, member)
        if require_write_member(conn, request) != member:
            raise forbidden()
        receipt = Receipt(member, "editProfile", str(member), key)
        payload = form.model_dump(mode="json", exclude_none=True)
        previous = receipt.replay(conn, payload)
        if previous is not None:
            return Profile.model_validate(previous)
        repository.save_profile(conn, member, form)
        result = _profile(conn, member)
        receipt.record(conn, payload, result.model_dump(mode="json", exclude_none=True))
        return result
