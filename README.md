Updated README with the **Validation Results** section removed.

# FlashGuard API

### High-Concurrency Flash Sale & Inventory Management System

FlashGuard is an event-driven backend system designed to prevent inventory overselling, handle traffic spikes, and maintain accurate stock availability during high-demand flash sales.

## Objectives

- Prevent inventory overselling during concurrent purchase requests.
- Handle traffic spikes through controlled customer admission.
- Ensure reliable checkout and payment processing.
- Maintain consistent inventory data across services.
- Support asynchronous event processing and recovery.

## Core Features

- **Atomic Inventory Reservation** – Prevents overselling through concurrency-safe database operations.
- **Checkout Saga & Idempotency** – Manages payment outcomes and prevents duplicate orders.
- **FIFO Admission Queue** – Controls customer admission during traffic spikes.
- **Event-Driven Synchronization** – Uses RabbitMQ and the transactional outbox pattern.
- **Event Versioning** – Prevents stale events from overwriting newer inventory data.
- **Demand Monitoring** – Estimates sell-out risk using reservation activity.
- **Inventory Reconciliation** – Detects inventory inconsistencies.

## System Architecture

```
Customers → FastAPI → Queue / Checkout
                         |
                   Inventory Service
                         |
                     PostgreSQL
                         |
                Transactional Outbox
                         |
                     RabbitMQ
                         |
                  Catalog Consumer
                         |
                  Catalog Read Model
```

## Technology Stack

Python | FastAPI | PostgreSQL | SQLAlchemy | RabbitMQ | Docker

## Highlights

- Concurrency-safe inventory management.
- Saga-based checkout and payment coordination.
- Reliable asynchronous event publishing.
- Version-based event processing.
- FIFO traffic management.

## How to Run

**1. Clone the repository**

```
git clone <YOUR_REPOSITORY_URL>
cd blinkit-flash-sale
```

**2. Create and activate a virtual environment**

```
python -m venv venv
venv\Scripts\activate
```

**3. Install dependencies**

```
pip install -r requirements.txt
```

**4. Configure environment variables**

Set the required PostgreSQL and RabbitMQ connection settings in your environment or `.env` file.

**5. Initialize the database**

```
python init_db.py
```

**6. Start the API**

```
uvicorn main:app --reload
```

**API Documentation:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

*Ensure PostgreSQL and RabbitMQ are running and their connection settings are configured before starting the application.*