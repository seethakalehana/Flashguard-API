
import os
import asyncio
import httpx
import time

BASE_URL = "http://127.0.0.1:8000"

STORE_ID = "twin_test_store"
PRODUCT_ID = "twin_test_product"

CUSTOMERS = int(os.getenv("CUSTOMERS", "200"))
STOCK = int(os.getenv("STOCK", "50"))


async def main():

    print("\n========== FLASHGUARD FULL DEMO ==========")

    async with httpx.AsyncClient(timeout=60) as client:

        # 1. Reset inventory
        response = await client.post(
            f"{BASE_URL}/api/eval/setup",
            json={
                "store_id": STORE_ID,
                "product_id": PRODUCT_ID,
                "stock": STOCK,
                "users": 1
            }
        )

        if response.status_code != 200:
            print("Setup failed:", response.text)
            return

        print("\n1. Inventory initialized.")

        # 2. Customers join FIFO queue concurrently
        print("\n2. Customers joining FIFO queue...")

        join_semaphore = asyncio.Semaphore(50)

        async def join_queue():
            async with join_semaphore:
                response = await client.post(
                    f"{BASE_URL}/api/queue/join",
                    json={
                        "store_id": STORE_ID,
                        "product_id": PRODUCT_ID
                    }
                )

                if response.status_code != 200:
                    return None

                return response.json()["ticket_id"]

        tickets = await asyncio.gather(
            *[join_queue() for _ in range(CUSTOMERS)]
        )

        if any(ticket is None for ticket in tickets):
            print("Some customers failed to join the queue.")
            return

        print("Customers joined queue:", len(tickets))

        # 3. Customers wait for admission and reserve
        async def customer(ticket_id):

            while True:
                status_response = await client.get(
                    f"{BASE_URL}/api/queue/status/{ticket_id}"
                )

                if status_response.status_code != 200:
                    return "STATUS_ERROR"

                status = status_response.json()["status"]

                if status == "ACTIVE":
                    break

                if status in ("COMPLETED", "PROCESSING"):
                    return "INVALID_STATE"

                await asyncio.sleep(0.25)

            reservation = await client.post(
                f"{BASE_URL}/api/cart/reserve",
                json={
                    "store_id": STORE_ID,
                    "product_id": PRODUCT_ID,
                    "qty": 1,
                    "queue_ticket_id": ticket_id
                }
            )

            return reservation.status_code

        start = time.perf_counter()

        results = await asyncio.gather(
            *[customer(ticket) for ticket in tickets]
        )

        duration = time.perf_counter() - start

        success = results.count(200)
        sold_out = results.count(409)
        errors = len(results) - success - sold_out

        print("\n3. QUEUE AND RESERVATION RESULTS")
        print("Customers:", CUSTOMERS)
        print("Successful reservations:", success)
        print("Sold-out responses:", sold_out)
        print("Other responses:", errors)
        print("Duration:", round(duration, 2), "seconds")

        # 4. Verify inventory
        inventory_response = await client.get(
            f"{BASE_URL}/api/eval/inventory/"
            f"{STORE_ID}/{PRODUCT_ID}"
        )

        inventory = inventory_response.json()

        print("\n4. INVENTORY TRUTH ENGINE")
        print(inventory)

        # 5. Demand prediction
        demand_response = await client.get(
            f"{BASE_URL}/api/demand/shield/"
            f"{STORE_ID}/{PRODUCT_ID}"
        )

        print("\n5. PREDICTIVE DEMAND SHIELD")
        print(demand_response.json())

        # 6. Reconciliation
        reconcile_response = await client.get(
            f"{BASE_URL}/api/inventory/reconcile/"
            f"{STORE_ID}/{PRODUCT_ID}"
        )

        print("\n6. INVENTORY RECONCILIATION")
        print(reconcile_response.json())

        # 7. Incident investigation
        incident_response = await client.get(
            f"{BASE_URL}/api/incidents/investigate/"
            f"{STORE_ID}/{PRODUCT_ID}"
        )

        print("\n7. INCIDENT INVESTIGATOR")
        print(incident_response.json())

        # 8. Final result
        expected_success = min(CUSTOMERS, STOCK)
        expected_sold_out = max(0, CUSTOMERS - STOCK)

        passed = (
            success == expected_success
            and sold_out == expected_sold_out
            and errors == 0
            and inventory["stock_consistent"]
            and inventory["available_stock"] == max(0, STOCK - CUSTOMERS)
            and inventory["reserved_stock"] == expected_success
        )

        print("\n========== FINAL RESULT ==========")
        print("FLASHGUARD:", "PASS" if passed else "FAIL")
        print("Zero overselling:", passed)
        print("==================================")


if __name__ == "__main__":
    asyncio.run(main())
