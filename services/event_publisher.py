
import json
import pika
import os


RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL",
    "amqp://guest:guest@localhost:5672/"
)


def publish_event(event):
    connection = pika.BlockingConnection(
        pika.URLParameters(RABBITMQ_URL)
    )

    try:
        channel = connection.channel()
        channel.confirm_delivery()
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

        channel.basic_publish(
            exchange="flashguard_events",
            routing_key=event["event_type"],
            body=json.dumps(event).encode("utf-8"),
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json"
            ),
            mandatory=True
        )

        return {"status": "PUBLISHED"}

    finally:
        connection.close()
