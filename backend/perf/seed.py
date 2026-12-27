"""Create QT-01 v1 once, exclusively in an empty, migrated *_perf database."""

import os

from sqlalchemy import create_engine, text

SAMPLE = "qt01-v1"


def seed(db):
    if not db.scalar(text("SELECT current_database() LIKE '%\\_perf'")):
        raise ValueError("Use a dedicated database ending in _perf")
    for table in ("members", "boards", "tags", "posts"):
        if db.scalar(text(f"SELECT EXISTS(SELECT FROM {table})")):
            raise ValueError("Expected a fresh migrated performance database")
    db.execute(
        text("""
        INSERT INTO members(login,password_hash)
        SELECT 'sample-' || i, 'no-login' FROM generate_series(1,1000) AS i;
        INSERT INTO member_roles SELECT id, 'member' FROM members;
        INSERT INTO profiles(member_id,nickname) SELECT id, '工程师 ' || id FROM members;
        INSERT INTO boards(name)
        SELECT '技术板块 ' || i FROM generate_series(1,10) AS i;
        INSERT INTO tags(name) VALUES ('PostgreSQL'),('排障'),('Python');
        INSERT INTO posts(author_id,board_id,kind,title,body_markdown,
                          publication_state,created_at,published_at,updated_at)
        SELECT 1 + (i-1)%1000, 1 + (i-1)%10,
            CASE i%3 WHEN 0 THEN 'question' WHEN 1 THEN 'article' ELSE 'discussion' END,
            CASE WHEN i%4=0 THEN '索引与慢查询' ELSE '服务调试' END || ' · 案例 ' || i,
            '## 排查记录' || chr(10) || chr(10) || repeat('检查服务状态和查询计划。', 12)
            || chr(10) || chr(10) || '```sql' || chr(10) || 'SELECT ' || i || ';'
            || chr(10) || '```', 'public', stamp, stamp, stamp
        FROM (SELECT i, timestamptz '2026-01-01 00:00:00+00' + (i/5) * interval '1 second' stamp
              FROM generate_series(1,10000) AS i) AS samples ORDER BY i;
        INSERT INTO post_tags SELECT id, CASE WHEN id%5=0 THEN 3 ELSE 1 END FROM posts;
        INSERT INTO post_tags SELECT id,2 FROM posts WHERE id%2=0;
    """)
    )
    # The benchmark uses fixed IDs so a reused sequence must also fail.
    for table, count in [
        ("members", 1000),
        ("boards", 10),
        ("posts", 10000),
        ("tags", 3),
    ]:
        if db.execute(
            text(f"SELECT count(*), min(id), max(id) FROM {table}")
        ).one() != (count, 1, count):
            raise ValueError("Unexpected sample sequence state")
        db.execute(text(f"ANALYZE {table}"))
    db.execute(text("ANALYZE post_tags"))


if __name__ == "__main__":
    with create_engine(os.environ["DATABASE_URL"]).begin() as conn:
        seed(conn)
    print(SAMPLE, "10000 public posts / 1000 members / 10 boards")
