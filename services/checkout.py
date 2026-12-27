
from uuid import uuid4

orders = {}

def create_order(reservation_id):
    order_id = str(uuid4())

    order = {
        "order_id": order_id,
        "reservation_id": reservation_id,
        "status": "PENDING_PAYMENT"
    }

    orders[order_id] = order

    return order


def get_order(order_id):
    return orders.get(order_id)
