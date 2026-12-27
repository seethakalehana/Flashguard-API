from services.outbox import save_event
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from database import SessionLocal
from models import Inventory, Reservation


def get_stock(store_id, product_id):
    db = SessionLocal()

    try:
        product = db.query(Inventory).filter(
            Inventory.store_id == store_id,
            Inventory.product_id == product_id
        ).first()

        if product is None:
            return None

        return {
            "store_id": product.store_id,
            "product_id": product.product_id,
            "product_name": product.product_name,
            "total_stock": product.total_stock,
            "available_stock": product.available_stock,
            "reserved_stock": product.reserved_stock,
            "sold_stock": product.sold_stock
        }

    finally:
        db.close()



def reserve_stock(store_id, product_id, quantity):
    if quantity <= 0:
        return {"error": "Quantity must be greater than zero"}

    db = SessionLocal()

    try:
        updated = db.query(Inventory).filter(
            Inventory.store_id == store_id,
            Inventory.product_id == product_id,
            Inventory.available_stock >= quantity
        ).update(
            {
                Inventory.available_stock:
                    Inventory.available_stock - quantity,
                Inventory.reserved_stock:
                    Inventory.reserved_stock + quantity,
                Inventory.inventory_version:
                    Inventory.inventory_version + 1
            },
            synchronize_session=False
        )

        if updated == 0:
            db.rollback()
            return {"error": "Product not found or out of stock"}

        reservation_id = str(uuid4())

        reservation = Reservation(
            reservation_id=reservation_id,
            store_id=store_id,
            product_id=product_id,
            quantity=quantity,
            status="RESERVED",
            expires_at=datetime.now(timezone.utc)
            + timedelta(minutes=5)
        )

        db.add(reservation)

        product = db.query(Inventory).filter(
            Inventory.store_id == store_id,
            Inventory.product_id == product_id
        ).first()

        save_event(
            db,
            "inventory.reserved",
            product_id,
            {
                "reservation_id": reservation_id,
                "store_id": store_id,
                "product_id": product_id,
                "inventory_version": product.inventory_version,
                "product_name": product.product_name,
                "total_stock": product.total_stock,
                "available_stock": product.available_stock,
                "reserved_stock": product.reserved_stock,
                "sold_stock": product.sold_stock,
                "quantity": quantity,
                "status": "RESERVED"
            }
        )

        db.commit()

        return {
            "reservation_id": reservation_id,
            "status": "RESERVED",
            "expires_in_minutes": 5
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

def confirm_reservation(reservation_id):
    db = SessionLocal()

    try:
        # Read reservation details first.
        reservation = db.query(Reservation).filter(
            Reservation.reservation_id == reservation_id
        ).first()

        if reservation is None:
            return {"error": "Reservation not found"}

        # Lock inventory first.
        product = db.query(Inventory).filter(
            Inventory.store_id == reservation.store_id,
            Inventory.product_id == reservation.product_id
        ).with_for_update().first()

        if product is None:
            return {"error": "Inventory not found"}

        # Then lock and recheck the reservation.
        reservation = db.query(Reservation).filter(
            Reservation.reservation_id == reservation_id
        ).with_for_update().first()

        if reservation is None or reservation.status != "RESERVED":
            return {"error": "Reservation is not active"}

        if datetime.now(timezone.utc) >= reservation.expires_at:
            return {"error": "Reservation has expired"}

        if product.reserved_stock < reservation.quantity:
            return {"error": "Insufficient reserved stock"}

        product.reserved_stock -= reservation.quantity
        product.sold_stock += reservation.quantity
        product.inventory_version += 1
        reservation.status = "CONFIRMED"
        save_event(
    db,
    "inventory.confirmed",
    reservation.product_id,
    {
        "reservation_id": reservation.reservation_id,
        "store_id": reservation.store_id,
        "product_id": reservation.product_id,
        "product_name": getattr(product, "product_name", reservation.product_id),
        "total_stock": product.total_stock,
        "available_stock": product.available_stock,
        "reserved_stock": product.reserved_stock,
        "sold_stock": product.sold_stock,
        "inventory_version": product.inventory_version,
        "quantity": reservation.quantity,
        "status": "CONFIRMED"
    }
)
        db.commit()

        return {
            "message": "Reservation confirmed",
            "status": "CONFIRMED"
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
def cancel_reservation(reservation_id):
    db = SessionLocal()

    try:
        reservation = db.query(Reservation).filter(
            Reservation.reservation_id == reservation_id
        ).with_for_update().first()

        if reservation is None:
            return {"error": "Reservation not found"}

        if reservation.status != "RESERVED":
            return {"error": "Reservation is not active"}

        product = db.query(Inventory).filter(
            Inventory.store_id == reservation.store_id,
            Inventory.product_id == reservation.product_id
        ).with_for_update().first()

        if product is None:
            return {"error": "Inventory not found"}

        if product.reserved_stock < reservation.quantity:
            return {"error": "Insufficient reserved stock"}

        product.available_stock += reservation.quantity
        product.reserved_stock -= reservation.quantity
        product.inventory_version += 1

        reservation.status = "RELEASED"
        save_event(
    db,
    "inventory.released",
    reservation.product_id,
    {
        "reservation_id": reservation.reservation_id,
        "store_id": reservation.store_id,
        "product_id": reservation.product_id,
        "product_name": getattr(product, "product_name", reservation.product_id),
        "total_stock": product.total_stock,
        "available_stock": product.available_stock,
        "reserved_stock": product.reserved_stock,
        "sold_stock": product.sold_stock,
        "inventory_version": product.inventory_version,
        "quantity": reservation.quantity,
        "status": "RELEASED"
    }
)
        db.commit()

        return {
            "message": "Reservation cancelled",
            "status": "RELEASED"
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
def expire_reservations():
    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        expired = db.query(Reservation).filter(
            Reservation.status == "RESERVED",
            Reservation.expires_at <= now
        ).with_for_update(skip_locked=True).all()

        expired_count = 0

        for reservation in expired:

            product = db.query(Inventory).filter(
                Inventory.store_id == reservation.store_id,
                Inventory.product_id == reservation.product_id
            ).with_for_update().first()

            if product is None:
                continue

            if product.reserved_stock < reservation.quantity:
                continue

            product.available_stock += reservation.quantity
            product.reserved_stock -= reservation.quantity
            product.inventory_version += 1

            reservation.status = "RELEASED"
            save_event(
    db,
    "inventory.expired",
    reservation.product_id,
    {
        "reservation_id": reservation.reservation_id,
        "store_id": reservation.store_id,
        "product_id": reservation.product_id,
        "total_stock": product.total_stock,
        "available_stock": product.available_stock,
        "product_name": getattr(product, "product_name", reservation.product_id),
        "reserved_stock": product.reserved_stock,
        "sold_stock": product.sold_stock,
        "inventory_version": product.inventory_version,
        "quantity": reservation.quantity,
        "status": "EXPIRED"
    }
)
            expired_count += 1

        db.commit()

        return {
            "message": "Expiry check completed",
            "expired_reservations": expired_count
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
def get_reservation(reservation_id):
    db = SessionLocal()

    try:
        reservation = db.query(Reservation).filter(
            Reservation.reservation_id == reservation_id
        ).first()

        if reservation is None:
            return None

        return {
            "reservation_id": reservation.reservation_id,
            "store_id": reservation.store_id,
            "product_id": reservation.product_id,
            "quantity": reservation.quantity,
            "status": reservation.status,
            "expires_at": reservation.expires_at
        }

    finally:
        db.close()
