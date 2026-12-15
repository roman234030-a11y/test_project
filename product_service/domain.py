"""Бизнес-логика склада без FastAPI."""


def check_stock(quantity: int) -> str:
    """Возвращает routing key для RabbitMQ в зависимости от количества."""
    if quantity <= 10:
        return "stock.out_of_stock"
    return "stock.available"
