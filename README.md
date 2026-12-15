## Состав проекта

| Папка | Назначение | Порт |
|---|---|---|
| `frontend/` | HTML-страница магазина | — |
| `gateway/` | API Gateway (FastAPI) | 8000 |
| `order-service/` | Сервис заказов, публикует событие в `order.fanout` | 8002 |
| `product-service/` | Склад/товары, слушает `inventory.queue`, публикует в `inventory.direct` | 8001 |
| `notification-service/` | Слушает 3 очереди, логирует уведомления и аналитику | — |
| `docker-compose.yml` | Оркестрация RabbitMQ и сервисов | 5672, 15672 |

## Требования

- Docker и Docker Compose v2 (`docker compose version`)
- Python 3.11+ (для локального запуска тестов и скрипта релиза)

## Запуск через Docker Compose

Из корня проекта выполните:

```bash
docker compose up --build -d