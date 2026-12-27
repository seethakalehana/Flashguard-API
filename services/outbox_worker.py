
import json
import time

from database import SessionLocal
from models import OutboxEvent
from services.event_publisher import publish_event


def process_outbox():
    db = SessionLocal()

    try:
        events = (
            db.query(OutboxEvent)
            .filter(OutboxEvent.status == "PENDING")
            .order_by(OutboxEvent.created_at)
            .limit(50)
            .with_for_update(skip_locked=True)
            .all()
        )

        for event in events:
            message = {
                "event_id": event.event_id,
                "event_type": event.event_type,
                "aggregate_id": event.aggregate_id,
                "payload": json.loads(event.payload)
            }

            try:
                publish_event(message)
                event.status = "PUBLISHED"

            except Exception as error:
                print(
                    f"Event {event.event_id} failed: {error}"
                )

        db.commit()

        return len(events)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def run_worker():
    print("FlashGuard Outbox Worker started")

    while True:
        try:
            process_outbox()
        except Exception as error:
            print(f"Worker error: {error}")

        time.sleep(2)


if __name__ == "__main__":
    run_worker()
