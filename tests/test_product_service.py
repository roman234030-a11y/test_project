# tests/test_product_service.py
from fastapi.testclient import TestClient
from product_service.main import app  # если пакет импортируется

client = TestClient(app)

def test_products_list():
    response = client.get("/products")
    assert response.status_code == 200
    assert len(response.json()) >= 1