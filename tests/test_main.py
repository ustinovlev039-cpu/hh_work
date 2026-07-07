from decimal import Decimal

from src.main import format_salary


def test_format_salary() -> None:
    assert format_salary(100000, 150000, "RUR") == "100 000–150 000 ₽"
    assert format_salary(Decimal("90000"), None, "RUB") == "от 90 000 ₽"
    assert format_salary(None, None, None) == "зарплата не указана"

