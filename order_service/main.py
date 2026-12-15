from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from datetime import datetime
import httpx
import os
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Order Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # для учебного проекта ок
    allow_methods=["*"],
    allow_headers=["*"],
)



# Пока заказы храним в памяти
ORDERS = []
_next_id = 1

# Заглушка: как будто это цены из Product Service
PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL", "http://localhost:8001")


class OrderRequest(BaseModel):
    product_id: int
    quantity: int


@app.post("/orders")
def create_order(req: OrderRequest):
    global _next_id

    if req.quantity <= 0:
        raise HTTPException(status_code=400, detail="Количество должно быть больше нуля")

    # РЕАЛЬНЫЙ запрос к Product Service
    try:
        response = httpx.get(f"{PRODUCT_SERVICE_URL}/products/{req.product_id}", timeout=5.0)
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail="Product Service недоступен")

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
    return order


@app.get("/orders")
def get_orders():
    return ORDERS