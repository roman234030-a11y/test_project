import json
import os
import threading
import time

import pika
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Product Service (Inventory)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

PRODUCTS = [
    {
        "id": 1,
        "name": "Товар 1",
        "price": 100.0,
        "description": "Описание первого товара",
        "stock": 5,
    },
    {
        "id": 2,
        "name": "Товар 2",
        "price": 250.0,
        "description": "Описание второго товара",
        "stock": 50,
    },
]

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "guest")


@app.get("/products")
def get_products():
    return PRODUCTS


@app.get("/products/{product_id}")
def get_product(product_id: int):
    for p in PRODUCTS:
        if p["id"] == product_id:
            return p
    raise HTTPException(status_code=404, detail="Товар не найден")


def start_rabbitmq_consumer():
    time.sleep(5)

    while True:
        try:
            print("[Inventory] Подключение к RabbitMQ...")
            credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
            connection = pika.BlockingConnection(
                pika.ConnectionParameters(
                    host=RABBITMQ_HOST,
                    port=RABBITMQ_PORT,
                    credentials=credentials,
                )
            )
            channel = connection.channel()

            # 1. Основные биржи
            channel.exchange_declare(
                exchange="order.fanout", exchange_type="fanout", durable=True
            )
            channel.exchange_declare(
                exchange="inventory.direct",
                exchange_type="direct",
                durable=True,
            )

            # 2. DLX — «запасной выход» для отравленных сообщений
            channel.exchange_declare(
                exchange="inventory.dlx",
                exchange_type="direct",
                durable=True,
            )
            channel.queue_declare(
                queue="inventory.dead.queue",
                durable=True,
            )
            channel.queue_bind(
                exchange="inventory.dlx",
                queue="inventory.dead.queue",
                routing_key="dead",
            )

            # 3. Основная очередь с привязкой к DLX
            channel.queue_declare(
                queue="inventory.queue",
                durable=True,
                arguments={
                    "x-dead-letter-exchange": "inventory.dlx",
                    "x-dead-letter-routing-key": "dead",
                },
            )
            channel.queue_bind(
                exchange="order.fanout", queue="inventory.queue"
            )

            channel.basic_qos(prefetch_count=1)

            def callback(ch, method, properties, body):
                try:
                    data = json.loads(body)
                    print(f"[Inventory] Получен заказ: {data}")

                    quantity = data.get("quantity", 0)

                    if quantity <= 10:
                        routing_key = "stock.out_of_stock"
                        result_msg = {
                            "order_id": data.get("order_id"),
                            "status": "out_of_stock",
                        }
                    else:
                        routing_key = "stock.available"
                        result_msg = {
                            "order_id": data.get("order_id"),
                            "status": "available",
                        }

                    ch.basic_publish(
                        exchange="inventory.direct",
                        routing_key=routing_key,
                        body=json.dumps(result_msg),
                        properties=pika.BasicProperties(delivery_mode=2),
                    )
                    print(
                        f"[Inventory] Отправлен результат: {result_msg} "
                        f"с ключом {routing_key}"
                    )

                    ch.basic_ack(delivery_tag=method.delivery_tag)

                except Exception as e:
                    print(
                        f"[Inventory] Ошибка обработки сообщения: {e}. "
                        "Сообщение отправляется в DLX."
                    )
                    # requeue=False: не возвращаем в inventory.queue,
                    # а отправляем в inventory.dlx → inventory.dead.queue
                    ch.basic_nack(
                        delivery_tag=method.delivery_tag, requeue=False
                    )

            channel.basic_consume(
                queue="inventory.queue", on_message_callback=callback
            )
            print("[Inventory] Ожидание сообщений из inventory.queue...")
            channel.start_consuming()

        except pika.exceptions.AMQPConnectionError:
            print(
                "[Inventory] Нет связи с RabbitMQ. Повтор через 5 секунд..."
            )
            time.sleep(5)


@app.on_event("startup")
def startup_event():
    thread = threading.Thread(target=start_rabbitmq_consumer, daemon=True)
    thread.start()