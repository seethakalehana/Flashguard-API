from sqlalchemy import (
    Column, String, Integer, DateTime,
    ForeignKey, ForeignKeyConstraint, PrimaryKeyConstraint
)
from sqlalchemy import (
    Column, String, Integer, DateTime,
    ForeignKeyConstraint, PrimaryKeyConstraint
)
from database import Base
from sqlalchemy import Text

class Inventory(Base):
    __tablename__ = "inventory"

    store_id = Column(String, nullable=False)
    product_id = Column(String, nullable=False)
    product_name = Column(String, nullable=False)

    total_stock = Column(Integer, nullable=False)
    available_stock = Column(Integer, nullable=False)
    reserved_stock = Column(Integer, default=0, nullable=False)
    sold_stock = Column(Integer, default=0, nullable=False)
    inventory_version = Column(Integer, nullable=False, default=0)

    __table_args__ = (
        PrimaryKeyConstraint("store_id", "product_id"),
    )


class Reservation(Base):
    __tablename__ = "reservations"

    reservation_id = Column(String, primary_key=True)
    store_id = Column(String, nullable=False)
    product_id = Column(String, nullable=False)
    quantity = Column(Integer, nullable=False)
    status = Column(String, default="RESERVED")
    expires_at = Column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["store_id", "product_id"],
            ["inventory.store_id", "inventory.product_id"]
        ),
    )


class Order(Base):
    __tablename__ = "orders"

    order_id = Column(String, primary_key=True)

    reservation_id = Column(
        String,
        ForeignKey("reservations.reservation_id"),
        nullable=False
    )

    status = Column(
        String,
        default="PENDING_PAYMENT",
        nullable=False
    )

class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"

    idempotency_key = Column(String, primary_key=True)
    request_hash = Column(String, nullable=False)

    order_id = Column(
        String,
        ForeignKey("orders.order_id"),
        nullable=False
    )
class OutboxEvent(Base):
    __tablename__ = "outbox_events"

    event_id = Column(String, primary_key=True)
    event_type = Column(String, nullable=False)
    aggregate_id = Column(String, nullable=False)
    payload = Column(Text, nullable=False)
    status = Column(String, default="PENDING", nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False
    )
class CatalogProduct(Base):
    __tablename__ = "catalog_products"

    store_id = Column(String, primary_key=True)
    product_id = Column(String, primary_key=True)
    product_name = Column(String, nullable=False)
    total_stock = Column(Integer, nullable=False)
    available_stock = Column(Integer, nullable=False)
    reserved_stock = Column(Integer, nullable=False, default=0)
    sold_stock = Column(Integer, nullable=False, default=0)
    inventory_version = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), nullable=False)
    
class ProcessedEvent(Base):
    __tablename__= "processed_events"

    event_id = Column(String, primary_key=True)
    processed_at = Column(DateTime(timezone=True), nullable=False)