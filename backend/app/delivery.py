from sqlalchemy import text


def deliver(db, kind, event, ref, recipients):
    key = f"{kind}/{event}"
    db.execute(
        text("""INSERT INTO notification_events(event_key,kind,object_key)
        VALUES (:key,:kind,:ref) ON CONFLICT DO NOTHING"""),
        dict(key=key, kind=kind, ref=str(ref)),
    )
    for member in sorted(set(recipients)):
        db.execute(
            text("""INSERT INTO inbox_items(event_key,member_id)
            VALUES (:key,:member) ON CONFLICT DO NOTHING"""),
            dict(key=key, member=member),
        )
