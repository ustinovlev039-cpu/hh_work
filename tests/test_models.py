from datetime import datetime

from src.models.employer import Employer
from src.models.vacancy import Vacancy


def test_employer_from_api() -> None:
    employer = Employer.from_api(
        {
            "id": "1740",
            "name": "Яндекс",
            "alternate_url": "https://hh.ru/employer/1740",
            "open_vacancies": 42,
        }
    )

    assert employer == Employer(
        employer_id=1740,
        name="Яндекс",
        url="https://hh.ru/employer/1740",
        open_vacancies=42,
    )


def test_vacancy_from_api_converts_datetime() -> None:
    vacancy = Vacancy.from_api(
        {
            "id": "100",
            "name": "Python-разработчик",
            "employer": {"id": "1740"},
            "salary": {"from": 100000, "to": 180000, "currency": "RUR"},
            "alternate_url": "https://hh.ru/vacancy/100",
            "snippet": {"requirement": "Python", "responsibility": "Разработка"},
            "published_at": "2026-07-01T12:30:00+03:00",
        }
    )

    assert vacancy.vacancy_id == 100
    assert vacancy.employer_id == 1740
    assert vacancy.salary_from == 100000
    assert vacancy.published_at == datetime.fromisoformat(
        "2026-07-01T12:30:00+03:00"
    )


def test_missing_salary_becomes_none() -> None:
    vacancy = Vacancy.from_api(
        {
            "id": "101",
            "name": "Аналитик",
            "employer": {"id": "3529"},
            "salary": None,
            "alternate_url": "https://hh.ru/vacancy/101",
            "snippet": None,
            "published_at": None,
        }
    )

    assert vacancy.salary_from is None
    assert vacancy.salary_to is None
    assert vacancy.currency is None
    assert vacancy.published_at is None

