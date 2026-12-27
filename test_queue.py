from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

tickets = []

for i in range(11):
    response = client.post(
        "/api/queue/join",
        json={
            "store_id": "queue_test_store",
            "product_id": "queue_test_product"
        }
    )

    tickets.append(response.json())

active = sum(t["status"] == "ACTIVE" for t in tickets)
waiting = sum(t["status"] == "WAITING" for t in tickets)

print("Active:", active)
print("Waiting:", waiting)

assert active == 10
assert waiting == 1

print("FIFO QUEUE ADMISSION: PASS")