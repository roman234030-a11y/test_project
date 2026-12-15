import pika
import json
import os
import time
import signal
import sys

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")


def start_notification_service():
    # Задержка, чтобы RabbitMQ успел стартовать
    time.sleep(5)

    while True:
        try:
            print("[Notification] Подключение к RabbitMQ...")
            connection = pika.BlockingConnection(pika.ConnectionParameters(host=RABBITMQ_HOST))
            channel = connection.channel()

            # 1. Объявляем биржи
            channel.exchange_declare(exchange='order.fanout', exchange_type='fanout', durable=True)
            channel.exchange_declare(exchange='inventory.direct', exchange_type='direct', durable=True)

            # 2. Очередь аналитики (слушает все заказы)
            channel.queue_declare(queue='analytics.raw.queue', durable=True)
            channel.queue_bind(exchange='order.fanout', queue='analytics.raw.queue')

            # 3. Очередь успешных уведомлений
            channel.queue_declare(queue='notification.success.queue', durable=True)
            channel.queue_bind(exchange='inventory.direct', queue='notification.success.queue',
                               routing_key='stock.available')

            # 4. Очередь неудачных уведомлений
            channel.queue_declare(queue='notification.fail.queue', durable=True)
            channel.queue_bind(exchange='inventory.direct', queue='notification.fail.queue',
                               routing_key='stock.out_of_stock')

            # ==========================================
            # CALLBACK-ФУНКЦИИ ДЛЯ ОЧЕРЕДЕЙ
            # ==========================================
            def callback_analytics(ch, method, properties, body):
                try:
                    data = json.loads(body)
                    print(
                        f"[Analytics] Новый заказ #{data.get('order_id')} на товар {data.get('product_id')} (кол-во: {data.get('quantity')})")
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                except Exception as e:
                    print(f"[Analytics] Ошибка: {e}")
                    ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

            def callback_success(ch, method, properties, body):
                try:
                    data = json.loads(body)
                    print(f"[Notification] УСПЕХ: Заказ #{data.get('order_id')} успешно принят и зарезервирован!")
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                except Exception as e:
                    print(f"[Notification] Ошибка: {e}")
                    ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

            def callback_fail(ch, method, properties, body):
                try:
                    data = json.loads(body)
                    print(f"[Notification] ОТКАЗ: Товар закончился, заказ #{data.get('order_id')} отменен.")
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                except Exception as e:
                    print(f"[Notification] Ошибка: {e}")
                    ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

            # Настраиваем справедливое распределение
            channel.basic_qos(prefetch_count=1)

            # Подписываемся на все три очереди
            channel.basic_consume(queue='analytics.raw.queue', on_message_callback=callback_analytics)
            channel.basic_consume(queue='notification.success.queue', on_message_callback=callback_success)
            channel.basic_consume(queue='notification.fail.queue', on_message_callback=callback_fail)

            # ==========================================
            # GRACEFUL SHUTDOWN (Мягкая остановка)
            # ==========================================
            def graceful_shutdown(signum, frame):
                print("\n[Notification] Получен сигнал остановки. Завершаем работу...")
                channel.stop_consuming()
                connection.close()
                sys.exit(0)

            signal.signal(signal.SIGINT, graceful_shutdown)  # Ctrl+C
            signal.signal(signal.SIGTERM, graceful_shutdown)  # docker stop

            print("[Notification] Ожидание сообщений во всех очередях...")
            channel.start_consuming()

        except pika.exceptions.AMQPConnectionError:
            print("[Notification] Нет связи с RabbitMQ. Повтор через 5 секунд...")
            time.sleep(5)


if __name__ == '__main__':
    start_notification_service()