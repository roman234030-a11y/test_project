import sys
from pathlib import Path

# Добавляем корень проекта в sys.path, чтобы Python нашёл пакет product_service
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pytest

from product_service.domain import check_stock


@pytest.mark.parametrize(
    "qty, expected",
    [
        (1, "stock.out_of_stock"),
        (10, "stock.out_of_stock"),
        (11, "stock.available"),
        (50, "stock.available"),
    ],
)
def test_check_stock(qty, expected):
    assert check_stock(qty) == expected
