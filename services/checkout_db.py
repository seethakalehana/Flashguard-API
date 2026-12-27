
from uuid import uuid4
from models import Order, IdempotencyRecord, Reservation
from database import SessionLocal
from models import Order, IdempotencyRecord
from sqlalchemy.exc import IntegrityError
import hashlib


def create_order(reservation_id):
    db = SessionLocal()

    try:
        order_id = str(uuid4())

        order = Order(
            order_id=order_id,
            reservation_id=reservation_id,
            status="PENDING_PAYMENT"
        )

        db.add(order)
        db.commit()

        return {
            "id": order.order_id,
            "order_id": order.order_id,
            "reservation_id": order.reservation_id,
            "status": order.status
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def get_order(order_id):
    db = SessionLocal()

    try:
        order = db.query(Order).filter(
            Order.order_id == order_id
        ).first()

        if order is None:
            return None

        return {
            "id": order.order_id,
            "order_id": order.order_id,
            "reservation_id": order.reservation_id,
            "status": order.status
        }

    finally:
        db.close()


def update_order_status(order_id, status):
    db = SessionLocal()

    try:
        order = db.query(Order).filter(
            Order.order_id == order_id
        ).with_for_update().first()

        if order is None:
            return None

        order.status = status
        db.commit()

        return {
            "id": order.order_id,
            "order_id": order.order_id,
            "reservation_id": order.reservation_id,
            "status": order.status
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def create_idempotent_order(reservation_id, idempotency_key):
    db = SessionLocal()

    request_hash = hashlib.sha256(
        reservation_id.encode()
    ).hexdigest()

    try:
        existing = db.query(IdempotencyRecord).filter(
            IdempotencyRecord.idempotency_key == idempotency_key
        ).first()

        if existing:
            if existing.request_hash != request_hash:
                return {"error": "Idempotency key reused with different request"}

            order = db.query(Order).filter(
                Order.order_id == existing.order_id
            ).first()

            if order is None:
                return {"error": "Order record not found"}

            return {
                "id": order.order_id,
                "order_id": order.order_id,
                "reservation_id": order.reservation_id,
                "status": order.status
            }

        reservation = db.query(Reservation).filter_by(
            reservation_id=reservation_id
        ).with_for_update().first()

        if reservation is None or reservation.status != "RESERVED":
            return {"error": "Reservation is not active"}

        order_id = str(uuid4())

        order = Order(
            order_id=order_id,
            reservation_id=reservation_id,
            status="PENDING_PAYMENT"
        )

        db.add(order)
        db.flush()

        record = IdempotencyRecord(
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            order_id=order_id
        )

        db.add(record)
        db.commit()

        return {
            "id": order_id,
            "order_id": order_id,
            "reservation_id": reservation_id,
            "status": "PENDING_PAYMENT"
        }

    except IntegrityError:
        db.rollback()
        existing = db.query(IdempotencyRecord).filter(
            IdempotencyRecord.idempotency_key == idempotency_key
        ).first()

        if existing and existing.request_hash == request_hash:
            order = db.query(Order).filter(
                Order.order_id == existing.order_id
            ).first()

            if order:
                return {
                    "id": order.order_id,
                    "order_id": order.order_id,
                    "reservation_id": order.reservation_id,
                    "status": order.status
                }

        return {"error": "Idempotency conflict"}

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
