from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Employer:
    """Работодатель, полученный через API hh.ru."""

    employer_id: int
    name: str
    url: str | None
    open_vacancies: int

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "Employer":
        """Создаёт работодателя из ответа API или совместимого JSON."""
        return cls(
            employer_id=int(data["id"]),
            name=data["name"],
            url=(
                data.get("alternate_url")
                or data.get("site_url")
                or data.get("url")
            ),
            open_vacancies=int(data.get("open_vacancies") or 0),
        )
