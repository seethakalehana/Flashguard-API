
import asyncio
import time
import statistics
import httpx

BASE_URL = "http://127.0.0.1:8000"

STORE_ID = "twin_test_store"
PRODUCT_ID = "twin_test_product"

CUSTOMERS = 200
STOCK = 50
CONCURRENCY = 50


async def run_simulation():
    print("\n========== FLASHGUARD DIGITAL TWIN ==========")

    async with httpx.AsyncClient(timeout=60) as client:

        setup = await client.post(
            f"{BASE_URL}/api/eval/setup",
            json={
                "store_id": STORE_ID,
                "product_id": PRODUCT_ID,
                "stock": STOCK,
                "users": CUSTOMERS
            }
        )

        if setup.status_code != 200:
            print("Setup failed:", setup.status_code, setup.text)
            return

        print("Test inventory initialized.")

        semaphore = asyncio.Semaphore(CONCURRENCY)
        response_times = []

        async def virtual_customer():
            async with semaphore:
                start = time.perf_counter()

                try:
                    response = await client.post(
                        f"{BASE_URL}/api/cart/reserve",
                        json={
                            "store_id": STORE_ID,
                            "product_id": PRODUCT_ID,
                            "qty": 1
                        }
                    )

                    response_times.append(
                        (time.perf_counter() - start) * 1000
                    )

                    return response.status_code

                except httpx.HTTPError as error:
                    print("Request error:", error)
                    return "ERROR"

        start_time = time.perf_counter()

        results = await asyncio.gather(
            *[virtual_customer() for _ in range(CUSTOMERS)]
        )

        duration = time.perf_counter() - start_time

        success = results.count(200)
        sold_out = results.count(409)
        rate_limited = results.count(429)
        errors = results.count("ERROR")
        other = CUSTOMERS - success - sold_out - rate_limited - errors

        print("\n========== LOAD TEST RESULTS ==========")
        print("Virtual customers:", CUSTOMERS)
        print("Initial stock:", STOCK)
        print("Successful reservations:", success)
        print("Sold-out responses:", sold_out)
        print("Rate-limited responses:", rate_limited)
        print("Other responses:", other)
        print("Network errors:", errors)
        print("Duration:", round(duration, 2), "seconds")
        print("Throughput:", round(CUSTOMERS / duration, 2), "requests/sec")

        if response_times:
            ordered = sorted(response_times)
            p95_index = min(
                int(0.95 * (len(ordered) - 1)),
                len(ordered) - 1
            )

            print(
                "Average latency:",
                round(statistics.mean(response_times), 2), "ms"
            )
            print(
                "P95 latency:",
                round(ordered[p95_index], 2), "ms"
            )

        # Verify actual database inventory
        verification = await client.get(
            f"{BASE_URL}/api/eval/inventory/{STORE_ID}/{PRODUCT_ID}"
        )

        print("\n========== DATABASE VERIFICATION ==========")

        if verification.status_code == 200:
            inventory = verification.json()

            for key, value in inventory.items():
                print(f"{key}: {value}")

            actual_stock = inventory["total_stock"]
            accounted_stock = inventory["accounted_stock"]

            passed = (
                success <= STOCK
                and inventory["stock_consistent"]
                and actual_stock == accounted_stock
            )

            print("\nZERO-OVERSELL CHECK:", "PASS" if passed else "FAIL")

        else:
            print(
                "Verification failed:",
                verification.status_code,
                verification.text
            )

        print("===========================================")


if __name__ == "__main__":
    asyncio.run(run_simulation())
