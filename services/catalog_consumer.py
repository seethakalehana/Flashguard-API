import json
import time
import pika

from datetime import datetime, timezone

from database import SessionLocal
from models import CatalogProduct, ProcessedEvent

RABBITMQ_URL = "amqp://guest:guest@localhost:5672/"


def process_event(event):
    db = SessionLocal()

    try:
        event_id = event["event_id"]
        payload = event["payload"]

        existing = db.query(ProcessedEvent).filter_by(
            event_id=event_id
        ).first()

        if existing:
            return

        product = db.query(CatalogProduct).filter_by(
            store_id=payload["store_id"],
            product_id=payload["product_id"]
        ).first()

        incoming_version = payload.get("inventory_version")
        if incoming_version is None or not isinstance(incoming_version, int):
            raise ValueError("Invalid inventory version")


        if product is not None:
            if incoming_version <= product.inventory_version:
                db.add(
                    ProcessedEvent(
                        event_id=event_id,
                        processed_at=datetime.now(timezone.utc)
                    )
                )
                db.commit()
                return

            product.product_name = payload["product_name"]
            product.total_stock = payload["total_stock"]
            product.available_stock = payload["available_stock"]
            product.reserved_stock = payload["reserved_stock"]
            product.sold_stock = payload["sold_stock"]
            product.inventory_version = incoming_version
            product.updated_at = datetime.now(timezone.utc)

        else:
            product = CatalogProduct(
                store_id=payload["store_id"],
                product_id=payload["product_id"],
                product_name=payload["product_name"],
                total_stock=payload["total_stock"],
                available_stock=payload["available_stock"],
                reserved_stock=payload["reserved_stock"],
                sold_stock=payload["sold_stock"],
                inventory_version=incoming_version,
                updated_at=datetime.now(timezone.utc)
            )
            db.add(product)

        db.add(
            ProcessedEvent(
                event_id=event_id,
                processed_at=datetime.now(timezone.utc)
            )
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

def callback(ch, method, properties, body):
    try:
        event = json.loads(body.decode("utf-8"))
        process_event(event)

        # Acknowledge only after successful database commit
        ch.basic_ack(delivery_tag=method.delivery_tag)

        print("Catalog updated:", event["event_id"])

    except Exception as error:
        print("Catalog consumer error:", error)

        # Requeue the event for another attempt
        ch.basic_nack(
            delivery_tag=method.delivery_tag,
            requeue=True
        )


def run_consumer():
    while True:
        try:
            connection = pika.BlockingConnection(
                pika.URLParameters(RABBITMQ_URL)
            )

            channel = connection.channel()

            channel.exchange_declare(
                exchange="flashguard_events",
                exchange_type="topic",
                durable=True
            )

            channel.queue_declare(
                queue="flashguard_inventory",
                durable=True
            )

            channel.queue_bind(
                exchange="flashguard_events",
                queue="flashguard_inventory",
                routing_key="inventory.#"
            )

            channel.basic_qos(prefetch_count=10)

            channel.basic_consume(
                queue="flashguard_inventory",
                on_message_callback=callback
            )

            print("FlashGuard Catalog Consumer started")

            channel.start_consuming()

        except Exception as error:
            print("RabbitMQ connection error:", error)
            time.sleep(5)


if __name__ == "__main__":
    run_consumer()