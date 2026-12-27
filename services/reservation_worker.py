import time
from services.inventory_db import expire_reservations


def run_worker():
    print("FlashGuard Reservation Expiry Worker started")

    while True:
        try:
            released = expire_reservations()

            if released:
                print(f"Expired reservations released: {released}")

        except Exception as error:
            print("Reservation worker error:", error)

        time.sleep(10)


if __name__ == "__main__":
    run_worker()
