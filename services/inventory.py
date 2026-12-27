
from datetime import datetime, timedelta, timezone
from uuid import uuid4

inventory = {
    "101": {
        "product_name": "Festival Gift Box",
        "total_stock": 7,
        "available_stock": 7,
        "reserved_stock": 0,
        "sold_stock": 0
    }
}

reservations = {}


def get_stock(product_id):
    return inventory.get(product_id)


def reserve_stock(product_id, quantity):
    product = inventory.get(product_id)

    if product is None:
        return {"error": "Product not found"}

    if quantity <= 0:
        return {"error": "Quantity must be greater than zero"}

    if product["available_stock"] < quantity:
        return {"error": "Out of stock"}

    product["available_stock"] -= quantity
    product["reserved_stock"] += quantity

    reservation_id = str(uuid4())

    reservations[reservation_id] = {
        "product_id": product_id,
        "quantity": quantity,
        "status": "RESERVED",
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5)
    }

    return {
        "reservation_id": reservation_id,
        "status": "RESERVED",
        "expires_in_minutes": 5
    }


def release_reservation(reservation_id):
    reservation = reservations.get(reservation_id)

    if reservation is None:
        return {"error": "Reservation not found"}

    if reservation["status"] != "RESERVED":
        return {"error": "Reservation is not active"}

    if datetime.now(timezone.utc) < reservation["expires_at"]:
        return {"error": "Reservation has not expired yet"}

    product = inventory[reservation["product_id"]]
    product["available_stock"] += reservation["quantity"]
    product["reserved_stock"] -= reservation["quantity"]

    reservation["status"] = "RELEASED"

    return {"message": "Expired reservation released successfully"}

def confirm_reservation(reservation_id):
    reservation = reservations.get(reservation_id)

    if reservation is None:
        return {"error": "Reservation not found"}

    if reservation["status"] != "RESERVED":
        return {"error": "Reservation is not active"}

    if datetime.now(timezone.utc) >= reservation["expires_at"]:
        return {"error": "Reservation has expired"}

    product = inventory[reservation["product_id"]]

    product["reserved_stock"] -= reservation["quantity"]
    product["sold_stock"] += reservation["quantity"]

    reservation["status"] = "CONFIRMED"

    return {
        "message": "Reservation confirmed",
        "status": "CONFIRMED"
    }

def expire_reservations():
    expired_count = 0

    for reservation_id, reservation in reservations.items():
        if (
            reservation["status"] == "RESERVED"
            and datetime.now(timezone.utc) >= reservation["expires_at"]
        ):
            product = inventory[reservation["product_id"]]

            product["available_stock"] += reservation["quantity"]
            product["reserved_stock"] -= reservation["quantity"]

            reservation["status"] = "RELEASED"
            expired_count += 1

    return {
        "message": "Expiry check completed",
        "expired_reservations": expired_count
    }

def get_reservation(reservation_id):
    reservation = reservations.get(reservation_id)

    if reservation is None:
        return None

    return reservation

def cancel_reservation(reservation_id):
    reservation = reservations.get(reservation_id)

    if reservation is None:
        return {"error": "Reservation not found"}

    if reservation["status"] != "RESERVED":
        return {"error": "Reservation is not active"}

    product = inventory[reservation["product_id"]]

    product["available_stock"] += reservation["quantity"]
    product["reserved_stock"] -= reservation["quantity"]

    reservation["status"] = "RELEASED"

    return {
        "message": "Reservation cancelled and stock released",
        "status": "RELEASED"
    }
