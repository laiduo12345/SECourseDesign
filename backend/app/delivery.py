from sqlalchemy import text

MODERATION_LABELS = {
    "dismiss": "举报不成立",
    "hide_post": "帖子已隐藏",
    "hide_comment": "回复已隐藏",
    "withdraw": "帖子已下架",
    "delete": "帖子已删除",
    "lock": "帖子已锁定",
    "unlock": "帖子已解锁",
    "pin": "帖子已置顶",
    "unpin": "帖子已取消置顶",
}


def deliver(db, kind, event, ref, recipients):
    key = f"{kind}/{event}"
    db.execute(
        text("""INSERT INTO notification_events(event_key,kind,object_key)
        VALUES (:key,:kind,:ref) ON CONFLICT DO NOTHING"""),
        {"key": key, "kind": kind, "ref": str(ref)},
    )
    for member in sorted(set(recipients)):
        db.execute(
            text("""INSERT INTO inbox_items(event_key,member_id)
            VALUES (:key,:member) ON CONFLICT DO NOTHING"""),
            {"key": key, "member": member},
        )
