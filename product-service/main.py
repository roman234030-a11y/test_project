from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Product Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # для учебного проекта ок
    allow_methods=["*"],
    allow_headers=["*"],
)


# Пока просто список в памяти
PRODUCTS = [
    {"id": 1, "name": "Товар 1", "price": 100.0, "description": "Описание первого товара"},
    {"id": 2, "name": "Товар 2", "price": 250.0, "description": "Описание второго товара"},
]

@app.get("/products")
def get_products():
    return PRODUCTS

@app.get("/products/{product_id}")
def get_product(product_id: int):
    for p in PRODUCTS:
        if p["id"] == product_id:
            return p
    raise HTTPException(status_code=404, detail="Товар не найден")