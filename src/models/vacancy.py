from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


def parse_datetime(value: str | None) -> datetime | None:
    """Преобразует ISO 8601 из API в datetime для psycopg2."""
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@dataclass(frozen=True)
class Vacancy:
    """Вакансия, полученная через API hh.ru."""

    vacancy_id: int
    employer_id: int
    name: str
    salary_from: int | None
    salary_to: int | None
    currency: str | None
    url: str
    requirement: str | None
    responsibility: str | None
    published_at: datetime | None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "Vacancy":
        """Создаёт вакансию из ответа API или совместимого JSON."""
        salary = data.get("salary") or {}
        snippet = data.get("snippet") or {}
        employer = data.get("employer") or {}

        return cls(
            vacancy_id=int(data["id"]),
            employer_id=int(employer["id"]),
            name=data["name"],
            salary_from=salary.get("from"),
            salary_to=salary.get("to"),
            currency=salary.get("currency"),
            url=data["alternate_url"],
            requirement=snippet.get("requirement"),
            responsibility=snippet.get("responsibility"),
            published_at=parse_datetime(data.get("published_at")),
        )
