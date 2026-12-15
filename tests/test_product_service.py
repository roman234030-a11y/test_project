import sys
from pathlib import Path

# Добавляем корень проекта в sys.path, чтобы Python нашёл пакет product_service
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient

from product_service.main import app

client = TestClient(app)


def test_get_products():
    res = client.get("/products")
    assert res.status_code == 200
    assert isinstance(res.json(), list)
