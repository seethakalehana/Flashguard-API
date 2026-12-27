from models import Inventory, Reservation, CatalogProduct
import threading
from collections import defaultdict, deque
from models import CatalogProduct
from database import SessionLocal
import json
from services.checkout_db import create_idempotent_order
import os
import secrets
from models import Inventory
from database import SessionLocal
from services.inventory_db import (
    get_stock as get_db_stock,
    reserve_stock as reserve_db_stock
)
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from fastapi.responses import JSONResponse
import asyncio
import hmac
import hashlib
import time
from fastapi import Request
from services.inventory import inventory
from services.inventory import cancel_reservation
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException
from services.inventory import get_stock, reserve_stock
from services.checkout import create_order, get_order
from services.payment import process_payment
from services.inventory import confirm_reservation
from services.inventory import expire_reservations
from fastapi import Header
from services.inventory import get_reservation
from datetime import datetime, timezone
from services.inventory_db import (
    get_reservation as get_db_reservation,
    confirm_reservation as confirm_db_reservation,
    cancel_reservation as cancel_db_reservation,
    expire_reservations as expire_db_reservations
)
from services.checkout_db import (
    create_order as create_db_order,
    get_order as get_db_order,
    update_order_status
)

EVAL_MODE = os.getenv("EVAL_MODE", "false").lower() == "true"
app = FastAPI(
    title="FlashGuard API",
    description="Zero-Oversell Flash Sale Management System",
    version="1.0.0"
)
eval_tokens = {}
idempotency_records = {}
limiter = Limiter(key_func=get_remote_address)
# Predictive Demand Shield: recent successful reservations
demand_history = defaultdict(deque)

DEMAND_WINDOW_SECONDS = 60
app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)
# Fairness-Based Smart Queue
fair_queue = deque()
queue_tickets = {}
active_queue_tickets = set()

QUEUE_CAPACITY = 10
QUEUE_TICKET_TTL_SECONDS = 120
queue_lock = threading.Lock()
@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request, exc):
    return JSONResponse(
        status_code=429,
        content={"detail": "Too many requests. Please wait."},
        headers={"Retry-After": "5"}
    )
class ReservationRequest(BaseModel):
    store_id: str
    product_id: str
    qty: int
    queue_ticket_id: str | None = None

class CheckoutRequest(BaseModel):
    reservation_id: str
class EvalSetupRequest(BaseModel):
    store_id: str
    product_id: str
    stock: int
    users: int
eval_tokens = {}
class QueueJoinRequest(BaseModel):
    store_id: str
    product_id: str
def promote_queue():
    """Admit waiting customers in FIFO order. Call while holding queue_lock."""
    while fair_queue and len(active_queue_tickets) < QUEUE_CAPACITY:
        ticket_id = fair_queue.popleft()
        ticket = queue_tickets.get(ticket_id)

        if ticket and ticket["status"] == "WAITING":
            ticket["status"] = "ACTIVE"
            ticket["active_until"] = time.time() + QUEUE_TICKET_TTL_SECONDS
            active_queue_tickets.add(ticket_id)


def cleanup_expired_queue_tickets():
    """Expire abandoned active tickets and promote waiting customers."""
    with queue_lock:
        now = time.time()

        for ticket_id in list(active_queue_tickets):
            ticket = queue_tickets.get(ticket_id)

            if (
                ticket
                and ticket["status"] == "ACTIVE"
                and now >= ticket["active_until"]
            ):
                ticket["status"] = "EXPIRED"
                active_queue_tickets.discard(ticket_id)

        promote_queue()


def finish_queue_ticket(ticket_id):
    """Release a queue slot after a reservation attempt."""
    with queue_lock:
        ticket = queue_tickets.get(ticket_id)

        if ticket and ticket["status"] == "PROCESSING":
            ticket["status"] = "COMPLETED"

        active_queue_tickets.discard(ticket_id)
        promote_queue()

def finish_queue_ticket(ticket_id):
    """Release a queue slot after one reservation attempt."""
    with queue_lock:
        ticket = queue_tickets.get(ticket_id)

        if ticket:
            ticket["status"] = "COMPLETED"

        active_queue_tickets.discard(ticket_id)

        promote_queue()

@app.get("/")
def home():
    return {
        "message": "Welcome to FlashGuard",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}

@app.post("/api/inventory/expire")
def expire_inventory():
    return expire_db_reservations()

@app.get("/api/inventory/{product_id}")
def check_inventory(product_id: str):
    product = get_stock(product_id)

    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    return product

@app.get("/api/stores/{store_id}/products")
def get_products(store_id: str):
    db = SessionLocal()

    try:
        products = db.query(CatalogProduct).filter(
            CatalogProduct.store_id == store_id
        ).all()

        return {
            "store_id": store_id,
            "products": [
                {
                    "product_id": p.product_id,
                    "product_name": p.product_name,
                    "total_stock": p.total_stock,
                    "available_stock": p.available_stock,
                    "reserved_stock": p.reserved_stock,
                    "sold_stock": p.sold_stock
                }
                for p in products
            ]
        }

    finally:
        db.close()




@app.post("/api/cart/reserve")
#@limiter.limit("10/minute")  # Local testing only
def reserve_inventory(request: Request, data: ReservationRequest):

    ticket_id = data.queue_ticket_id
    cleanup_expired_queue_tickets()
    queue_enabled = (
        os.getenv("QUEUE_MODE", "false").lower() == "true"
    )

    if queue_enabled:
        if not ticket_id:
            raise HTTPException(
                status_code=403,
                detail="Join the queue before reserving"
            )

        with queue_lock:
            ticket = queue_tickets.get(ticket_id)

            if (
                ticket is None
                or ticket["status"] != "ACTIVE"
                or ticket["store_id"] != data.store_id
                or ticket["product_id"] != data.product_id
            ):
                raise HTTPException(
                    status_code=403,
                    detail="Invalid or inactive queue ticket"
                )

            ticket["status"] = "PROCESSING"

    try:
        result = reserve_db_stock(
            data.store_id,
            data.product_id,
            data.qty
        )

        if "error" in result:
            raise HTTPException(
                status_code=409,
                detail=result["error"]
            )

        # Record successful reservation activity
        now = time.time()
        key = (data.store_id, data.product_id)

        history = demand_history[key]
        history.append(now)

        while history and now - history[0] > DEMAND_WINDOW_SECONDS:
            history.popleft()

        return result

    finally:
        if queue_enabled and ticket_id:
            finish_queue_ticket(ticket_id)


@app.post("/api/checkout")
def checkout(
    request: CheckoutRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key")
):
    result = create_idempotent_order(
        request.reservation_id,
        idempotency_key
    )

    if "error" in result:
        raise HTTPException(
            status_code=409,
            detail=result["error"]
        )

    return result



@app.get("/api/orders/{order_id}")
def order_status(order_id: str):
    order = get_db_order(order_id)

    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")

    return order



@app.post("/api/payments/{order_id}")
def make_payment(order_id: str, simulate_failure: bool = False):

    order = get_db_order(order_id)

    if order is None:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if order["status"] != "PENDING_PAYMENT":
        raise HTTPException(
            status_code=409,
            detail="Order cannot be paid"
        )

    payment = process_payment(
        order_id,
        should_fail=simulate_failure
    )

    if payment["status"] == "SUCCESS":

        result = confirm_db_reservation(
            order["reservation_id"]
        )

        if "error" in result:
            update_order_status(order_id, "PAYMENT_REVIEW")

            raise HTTPException(
                status_code=409,
                detail=result["error"]
            )

        updated_order = update_order_status(
            order_id,
            "CONFIRMED"
        )

    else:

        cancel_result = cancel_db_reservation(
            order["reservation_id"]
        )

        if "error" in cancel_result:
            update_order_status(order_id, "PAYMENT_REVIEW")

            raise HTTPException(
                status_code=409,
                detail=cancel_result["error"]
            )

        updated_order = update_order_status(
            order_id,
            "PAYMENT_FAILED"
        )

    return {
        "payment": payment,
        "order": updated_order
    }



WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")
processed_webhooks = set()



@app.post("/api/payments/webhook")
async def payment_webhook(request: Request):

    signature_header = request.headers.get("X-Signature", "")
    raw_body = await request.body()

    try:
        if not WEBHOOK_SECRET:
            raise HTTPException(
                status_code=503,
                detail="Webhook secret is not configured"
            )

        parts = dict(
            item.split("=", 1)
            for item in signature_header.split(",")
        )

        timestamp = parts["t"]
        received_signature = parts["v1"]

        signed_payload = timestamp.encode() + b"." + raw_body

        expected_signature = hmac.new(
            WEBHOOK_SECRET.encode(),
            signed_payload,
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(
            expected_signature,
            received_signature
        ):
            raise HTTPException(401, "Invalid signature")

        if abs(time.time() - int(timestamp)) > 300:
            raise HTTPException(401, "Webhook expired")

        event = json.loads(raw_body)

    except HTTPException:
        raise
    except (ValueError, KeyError, json.JSONDecodeError):
        raise HTTPException(400, "Invalid webhook format")

    event_id = event.get("event_id")
    order_id = event.get("order_id")
    event_type = event.get("type")

    if not event_id or not order_id or not event_type:
        raise HTTPException(400, "Missing event information")

    if event_id in processed_webhooks:
        return {"status": "ALREADY_PROCESSED"}

    order = get_db_order(order_id)

    if order is None:
        raise HTTPException(404, "Order not found")

    if order["status"] != "PENDING_PAYMENT":
        raise HTTPException(409, "Order is not awaiting payment")

    if event_type == "payment.succeeded":
        result = confirm_db_reservation(order["reservation_id"])

        if "error" in result:
            update_order_status(order_id, "PAYMENT_REVIEW")
            raise HTTPException(409, result["error"])

        update_order_status(order_id, "CONFIRMED")

    elif event_type == "payment.failed":
        result = cancel_db_reservation(order["reservation_id"])

        if "error" in result:
            update_order_status(order_id, "PAYMENT_REVIEW")
            raise HTTPException(409, result["error"])

        update_order_status(order_id, "PAYMENT_FAILED")

    else:
        raise HTTPException(400, "Unsupported event type")

    processed_webhooks.add(event_id)

    return {"status": "PROCESSED"}

@app.on_event("startup")
async def start_expiry_worker():
    asyncio.create_task(expiry_worker())

async def expiry_worker():
    while True:
        expire_db_reservations()
        cleanup_expired_queue_tickets()
        await asyncio.sleep(10)



@app.post("/api/eval/setup")
def eval_setup(data: EvalSetupRequest):

    if not EVAL_MODE:
        raise HTTPException(
            status_code=404,
            detail="Evaluation mode is disabled"
        )

    if data.stock < 0 or data.users <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid stock or user count"
        )

    db = SessionLocal()

    try:
        # 1. Invalidate old active reservations first.
        # This prevents the expiry worker from releasing them
        # after the inventory has been reset.
        db.query(Reservation).filter(
            Reservation.store_id == data.store_id,
            Reservation.product_id == data.product_id,
            Reservation.status == "RESERVED"
        ).update(
            {Reservation.status: "INVALIDATED"},
            synchronize_session=False
        )

        # 2. Find the inventory record.
        product = db.query(Inventory).filter_by(
            store_id=data.store_id,
            product_id=data.product_id
        ).first()

        # 3. Reset or create inventory.
        if product:
            product.total_stock = data.stock
            product.available_stock = data.stock
            product.reserved_stock = 0
            product.sold_stock = 0
        else:
            product = Inventory(
                store_id=data.store_id,
                product_id=data.product_id,
                product_name=data.product_id,
                total_stock=data.stock,
                available_stock=data.stock,
                reserved_stock=0,
                sold_stock=0
            )
            db.add(product)

        # Both changes commit together.
        db.commit()

        # 4. Generate evaluation users.
        users = []

        for _ in range(data.users):
            token = secrets.token_urlsafe(24)
            user_id = secrets.token_hex(8)

            eval_tokens[token] = user_id

            users.append({
                "id": user_id,
                "token": token
            })

        # Reset in-memory demand history for this product.
        demand_history.pop(
            (data.store_id, data.product_id),
            None
        )

        return {"users": users}

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

@app.get("/api/eval/inventory/{store_id}/{product_id}")
def verify_eval_inventory(store_id: str, product_id: str):

    if not EVAL_MODE:
        raise HTTPException(
            status_code=404,
            detail="Evaluation mode is disabled"
        )

    db = SessionLocal()

    try:
        item = db.query(Inventory).filter_by(
            store_id=store_id,
            product_id=product_id
        ).first()

        if item is None:
            raise HTTPException(
                status_code=404,
                detail="Inventory not found"
            )

        accounted_stock = (
            item.available_stock
            + item.reserved_stock
            + item.sold_stock
        )

        valid_inventory = (
            item.total_stock >= 0
            and item.available_stock >= 0
            and item.reserved_stock >= 0
            and item.sold_stock >= 0
            and item.available_stock <= item.total_stock
            and item.reserved_stock <= item.total_stock
            and item.sold_stock <= item.total_stock
            and accounted_stock == item.total_stock
        )

        return {
            "store_id": item.store_id,
            "product_id": item.product_id,
            "total_stock": item.total_stock,
            "available_stock": item.available_stock,
            "reserved_stock": item.reserved_stock,
            "sold_stock": item.sold_stock,
            "accounted_stock": accounted_stock,
            "stock_consistent": valid_inventory
        }

    finally:
        db.close()
@app.get("/api/demand/shield/{store_id}/{product_id}")
def predict_demand(store_id: str, product_id: str):

    db = SessionLocal()

    try:
        item = db.query(Inventory).filter_by(
            store_id=store_id,
            product_id=product_id
        ).first()

        if item is None:
            raise HTTPException(
                status_code=404,
                detail="Inventory not found"
            )

        now = time.time()
        key = (store_id, product_id)
        history = demand_history[key]

        while history and now - history[0] > DEMAND_WINDOW_SECONDS:
            history.popleft()

        timestamps = list(history)

        if len(timestamps) >= 2:
            elapsed = max(1, timestamps[-1] - timestamps[0])
            reservation_rate = len(timestamps) / elapsed
        else:
            reservation_rate = 0

        available = item.available_stock

        if available <= 0:
            risk = "SOLD_OUT"
            estimated_seconds = 0

        elif reservation_rate == 0:
            risk = "LOW"
            estimated_seconds = None

        else:
            estimated_seconds = round(
                available / reservation_rate, 2
            )

            if estimated_seconds <= 30:
                risk = "HIGH"
            elif estimated_seconds <= 120:
                risk = "MEDIUM"
            else:
                risk = "LOW"

        return {
            "store_id": store_id,
            "product_id": product_id,
            "available_stock": available,
            "recent_reservations": len(timestamps),
            "reservation_rate_per_second": round(
                reservation_rate, 3
            ),
            "estimated_seconds_to_sellout": estimated_seconds,
            "demand_risk": risk,
            "prediction_type": "rolling reservation velocity"
        }

    finally:
        db.close()


@app.post("/api/queue/join")
def join_fair_queue(data: QueueJoinRequest):
    cleanup_expired_queue_tickets()
    ticket_id = secrets.token_urlsafe(16)

    with queue_lock:
        queue_tickets[ticket_id] = {
            "store_id": data.store_id,
            "product_id": data.product_id,
            "status": "WAITING",
            "active_until": None
        }

        fair_queue.append(ticket_id)
        promote_queue()

        # The new ticket is at the end of the waiting queue.
        position = (
            len(fair_queue)
            if queue_tickets[ticket_id]["status"] == "WAITING"
            else 0
        )

        return {
            "ticket_id": ticket_id,
            "status": queue_tickets[ticket_id]["status"],
            "queue_position": position
        }


@app.get("/api/queue/status/{ticket_id}")
def queue_status(ticket_id: str):

    cleanup_expired_queue_tickets()

    with queue_lock:
        ticket = queue_tickets.get(ticket_id)

        if ticket is None:
            raise HTTPException(
                status_code=404,
                detail="Queue ticket not found"
            )

        return {
            "ticket_id": ticket_id,
            "status": ticket["status"],
            "queue_position": (
                None if ticket["status"] == "WAITING" else 0
            ),
            "active_until": ticket.get("active_until")
        }

@app.get("/api/inventory/reconcile/{store_id}/{product_id}")
def reconcile_inventory(store_id: str, product_id: str):

    db = SessionLocal()

    try:
        item = db.query(Inventory).filter_by(
            store_id=store_id,
            product_id=product_id
        ).first()

        if item is None:
            raise HTTPException(
                status_code=404,
                detail="Inventory not found"
            )

        accounted_stock = (
            item.available_stock
            + item.reserved_stock
            + item.sold_stock
        )

        difference = item.total_stock - accounted_stock

        return {
            "store_id": store_id,
            "product_id": product_id,
            "total_stock": item.total_stock,
            "available_stock": item.available_stock,
            "reserved_stock": item.reserved_stock,
            "sold_stock": item.sold_stock,
            "accounted_stock": accounted_stock,
            "discrepancy": difference,
            "reconciliation_status": (
                "CONSISTENT" if difference == 0
                else "DISCREPANCY_DETECTED"
            )
        }

    finally:
        db.close()

@app.get("/api/incidents/investigate/{store_id}/{product_id}")
def investigate_incident(store_id: str, product_id: str):

    db = SessionLocal()

    try:
        item = db.query(Inventory).filter_by(
            store_id=store_id,
            product_id=product_id
        ).first()

        if item is None:
            raise HTTPException(
                status_code=404,
                detail="Inventory not found"
            )

        accounted_stock = (
            item.available_stock
            + item.reserved_stock
            + item.sold_stock
        )

        discrepancy = item.total_stock - accounted_stock

        now = time.time()
        key = (store_id, product_id)
        history = demand_history[key]

        while history and now - history[0] > DEMAND_WINDOW_SECONDS:
            history.popleft()

        recent_reservations = len(history)

        issues = []
        recommendations = []

        if discrepancy != 0:
            issues.append("INVENTORY_DISCREPANCY")
            recommendations.append(
                "Pause new reservations and investigate inventory records."
            )

        if item.available_stock == 0:
            issues.append("PRODUCT_SOLD_OUT")
            recommendations.append(
                "Display sold-out status and stop accepting reservations."
            )

        if recent_reservations >= 20:
            issues.append("HIGH_RESERVATION_ACTIVITY")
            recommendations.append(
                "Monitor reservation pressure and queue waiting times."
            )

        if not issues:
            issues.append("NO_ACTIVE_INVENTORY_INCIDENT")
            recommendations.append(
                "Continue monitoring inventory and reservation activity."
            )

        return {
            "incident_report": {
                "store_id": store_id,
                "product_id": product_id,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "issues_detected": issues,
                "recommendations": recommendations,
                "metrics": {
                    "total_stock": item.total_stock,
                    "available_stock": item.available_stock,
                    "reserved_stock": item.reserved_stock,
                    "sold_stock": item.sold_stock,
                    "accounted_stock": accounted_stock,
                    "stock_discrepancy": discrepancy,
                    "recent_reservations_60s": recent_reservations
                }
            }
        }

    finally:
        db.close()
