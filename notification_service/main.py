import json
import os
import signal
import sys
import time

import pika

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "guest")


def start_notification_service():
    time.sleep(5)

    while True:
        try:
            print("[Notification] Подключение к RabbitMQ...")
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
            channel.exchange_declare(
                exchange="inventory.direct",
                exchange_type="direct",
                durable=True,
            )

            channel.queue_declare(queue="analytics.raw.queue", durable=True)
            channel.queue_bind(
                exchange="order.fanout", queue="analytics.raw.queue"
            )

            channel.queue_declare(
                queue="notification.success.queue", durable=True
            )
            channel.queue_bind(
                exchange="inventory.direct",
                queue="notification.success.queue",
                routing_key="stock.available",
            )

            channel.queue_declare(queue="notification.fail.queue", durable=True)
            channel.queue_bind(
                exchange="inventory.direct",
                queue="notification.fail.queue",
                routing_key="stock.out_of_stock",
            )

            def callback_analytics(ch, method, properties, body):
                try:
                    data = json.loads(body)
                    print(
                        f"[Analytics] Новый заказ #{data.get('order_id')} "
                        f"на товар {data.get('product_id')} "
                        f"(кол-во: {data.get('quantity')})"
                    )
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                except Exception as e:
                    print(f"[Analytics] Ошибка: {e}")
                    ch.basic_nack(
                        delivery_tag=method.delivery_tag, requeue=False
                    )

            def callback_success(ch, method, properties, body):
                try:
                    data = json.loads(body)
                    print(
                        f"[Notification] УСПЕХ: Заказ #{data.get('order_id')} "
                        "успешно принят и зарезервирован!"
                    )
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                except Exception as e:
                    print(f"[Notification] Ошибка: {e}")
                    ch.basic_nack(
                        delivery_tag=method.delivery_tag, requeue=False
                    )

            def callback_fail(ch, method, properties, body):
                try:
                    data = json.loads(body)
                    print(
                        f"[Notification] ОТКАЗ: Товар закончился, "
                        f"заказ #{data.get('order_id')} отменен."
                    )
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                except Exception as e:
                    print(f"[Notification] Ошибка: {e}")
                    ch.basic_nack(
                        delivery_tag=method.delivery_tag, requeue=False
                    )

            channel.basic_qos(prefetch_count=1)

            channel.basic_consume(
                queue="analytics.raw.queue",
                on_message_callback=callback_analytics,
            )
            channel.basic_consume(
                queue="notification.success.queue",
                on_message_callback=callback_success,
            )
            channel.basic_consume(
                queue="notification.fail.queue",
                on_message_callback=callback_fail,
            )

            def graceful_shutdown(
                signum, frame, ch=channel, conn=connection
            ):
                print(
                    "\n[Notification] Получен сигнал остановки. "
                    "Завершаем работу..."
                )
                ch.stop_consuming()
                conn.close()
                sys.exit(0)

            signal.signal(signal.SIGINT, graceful_shutdown)
            signal.signal(signal.SIGTERM, graceful_shutdown)

            print(
                "[Notification] Ожидание сообщений во всех очередях..."
            )
            channel.start_consuming()

        except pika.exceptions.AMQPConnectionError:
            print(
                "[Notification] Нет связи с RabbitMQ. "
                "Повтор через 5 секунд..."
            )
            time.sleep(5)


if __name__ == "__main__":
    start_notification_service()