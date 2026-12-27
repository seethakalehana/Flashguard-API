
import uuid
from datetime import datetime, timezone

from database import SessionLocal
from models import CatalogProduct
from services.catalog_consumer import process_event


STORE = "version_test_store"
PRODUCT = "version_test_product"


def send_event(version, available, reserved, sold):
    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": "inventory.reserved",
        "aggregate_id": PRODUCT,
        "payload": {
            "store_id": STORE,
            "product_id": PRODUCT,
            "product_name": PRODUCT,
            "total_stock": 10,
            "available_stock": available,
            "reserved_stock": reserved,
            "sold_stock": sold,
            "inventory_version": version
        }
    }

    process_event(event)
    print(f"Submitted event version {version}")


def main():
    db = SessionLocal()

    try:
        db.query(CatalogProduct).filter_by(
            store_id=STORE,
            product_id=PRODUCT
        ).delete()
        db.commit()
    finally:
        db.close()

    # Newest event first
    send_event(5, 5, 5, 0)

    # Older event must be ignored
    send_event(3, 7, 3, 0)

    # Newest version must be accepted
    send_event(6, 4, 6, 0)

    db = SessionLocal()

    try:
        product = db.query(CatalogProduct).filter_by(
            store_id=STORE,
            product_id=PRODUCT
        ).first()

        print("\nFINAL RESULT")
        print("Catalog version:", product.inventory_version)
        print("Available:", product.available_stock)
        print("Reserved:", product.reserved_stock)

        assert product.inventory_version == 6
        assert product.available_stock == 4
        assert product.reserved_stock == 6

        print("\nOUT-OF-ORDER TEST: PASS")

    finally:
        db.close()


if __name__ == "__main__":
    main()
