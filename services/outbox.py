import json
from uuid import uuid4
from datetime import datetime, timezone

from database import SessionLocal
from models import OutboxEvent


def save_event(db, event_type, aggregate_id, payload):
    event = OutboxEvent(
        event_id=str(uuid4()),
        event_type=event_type,
        aggregate_id=aggregate_id,
        payload=json.dumps(payload),
        status="PENDING",
        created_at=datetime.now(timezone.utc)
    )

    db.add(event)

    return event