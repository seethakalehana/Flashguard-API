
from uuid import uuid4

payments = {}

def process_payment(order_id, should_fail=False):
    payment_id = str(uuid4())

    payment = {
        "payment_id": payment_id,
        "order_id": order_id,
        "status": "FAILED" if should_fail else "SUCCESS"
    }

    payments[payment_id] = payment

    return payment


def get_payment(payment_id):
    return payments.get(payment_id)
