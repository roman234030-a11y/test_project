import os
from datetime import datetime

import httpx
import pika
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="Order Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ORDERS = []
_next_id = 1

PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL", "http://localhost:8001")
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "guest")


class OrderRequest(BaseModel):
    product_id: int
    quantity: int


@app.post("/orders")
def create_order(req: OrderRequest):
    global _next_id

    if req.quantity <= 0:
        raise HTTPException(
            status_code=400, detail="Количество должно быть больше нуля"
        )

    try:
        response = httpx.get(
            f"{PRODUCT_SERVICE_URL}/products/{req.product_id}", timeout=5.0
        )
    except httpx.RequestError as err:
        raise HTTPException(
            status_code=503, detail="Product Service недоступен"
        ) from err

    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="Товар не найден")

    product = response.json()
    price = product["price"]
    total = price * req.quantity

    order = {
        "id": _next_id,
        "product_id": req.product_id,
        "quantity": req.quantity,
        "total_price": total,
        "created_at": datetime.utcnow().isoformat(),
    }
    ORDERS.append(order)
    _next_id += 1

    try:
        credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
        connection = pika.BlockingConnection(
            pika.ConnectionParameters(
                host=RABBITMQ_HOST,
                port=RABBITMQ_PORT,
                credentials=credentials,
            )
        )
        channel = connection.channel()
        channel.exchange_declare(
            exchange="order.fanout", exchange_type="fanout", durable=True
        )
        event_data = {
            "order_id": order["id"],
            "product_id": order["product_id"],
            "quantity": order["quantity"],
        }
        channel.basic_publish(
            exchange="order.fanout",
            routing_key="",
            body=__import__("json").dumps(event_data),
            properties=pika.BasicProperties(delivery_mode=2),
        )
        connection.close()
        print(f"[Order Service] Событие отправлено в RabbitMQ: {event_data}")
    except Exception as e:
        print(f"[Order Service] Ошибка подключения к RabbitMQ: {e}")
        raise HTTPException(
            status_code=500, detail="Не удалось опубликовать событие заказа"
        ) from e

    return order


@app.get("/orders")
def get_orders():
    return ORDERS