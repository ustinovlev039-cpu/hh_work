from __future__ import annotations

import time
from typing import Any

import requests

from src.config import (
    HH_API_BASE_URL,
    REQUEST_DELAY,
    REQUEST_HEADERS,
    REQUEST_TIMEOUT,
    VACANCIES_PER_EMPLOYER,
)
from src.models.employer import Employer
from src.models.vacancy import Vacancy


class HHApiError(Exception):
    """Ошибка при работе с API hh.ru."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        """Сохраняет сообщение и необязательный HTTP-код."""
        super().__init__(message)
        self.status_code = status_code


class HHApiClient:
    """Клиент публичного API hh.ru."""

    def __init__(self, session: requests.Session | None = None) -> None:
        """Создаёт клиент с общей HTTP-сессией и заголовками."""
        self.base_url = HH_API_BASE_URL
        self.timeout = REQUEST_TIMEOUT
        self.delay = REQUEST_DELAY
        self.session = session or requests.Session()
        self.session.headers.update(REQUEST_HEADERS)
        self._last_request_at: float | None = None

    def _get(
        self,
        endpoint: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Выполняет GET и сообщает код и тело ошибочного ответа."""
        if self._last_request_at is not None:
            elapsed = time.monotonic() - self._last_request_at
            if elapsed < self.delay:
                time.sleep(self.delay - elapsed)

        url = f"{self.base_url}{endpoint}"
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
            self._last_request_at = time.monotonic()
        except requests.RequestException as error:
            raise HHApiError(f"Не удалось выполнить запрос к hh.ru: {error}") from error

        if not response.ok:
            body = response.text.strip() or "<пустой ответ>"
            raise HHApiError(
                f"HH API вернул HTTP {response.status_code}. Ответ сервера: {body}",
                status_code=response.status_code,
            )

        try:
            data = response.json()
        except ValueError as error:
            raise HHApiError(
                "API hh.ru вернул ответ, который не удалось прочитать как JSON."
            ) from error

        if not isinstance(data, dict):
            raise HHApiError("API hh.ru вернул JSON неожиданного формата.")
        return data

    def get_employer(self, employer_id: int) -> Employer:
        """Получает работодателя по заранее известному ID."""
        return Employer.from_api(self._get(f"/employers/{employer_id}"))

    def get_vacancies_by_employer(
        self,
        employer_id: int,
        limit: int = VACANCIES_PER_EMPLOYER,
    ) -> list[Vacancy]:
        """Получает до limit вакансий, переходя по страницам API."""
        if limit <= 0:
            return []

        vacancies: list[Vacancy] = []
        page = 0
        while len(vacancies) < limit:
            per_page = min(100, limit - len(vacancies))
            data = self._get(
                "/vacancies",
                params={
                    "employer_id": employer_id,
                    "per_page": per_page,
                    "page": page,
                },
            )
            items = data.get("items", [])
            vacancies.extend(Vacancy.from_api(item) for item in items)

            pages = int(data.get("pages", 1))
            page += 1
            if not items or page >= pages:
                break

        return vacancies[:limit]

    def close(self) -> None:
        """Закрывает HTTP-сессию."""
        self.session.close()

    def __enter__(self) -> "HHApiClient":
        """Возвращает клиент для использования в context manager."""
        return self

    def __exit__(self, *_: object) -> None:
        """Закрывает клиент при выходе из context manager."""
        self.close()
