from typing import Any

from src.api.hh_api_client import HHApiClient, HHApiError


class FakeResponse:
    """Минимальный ответ, совместимый с requests.Response."""

    def __init__(
        self,
        data: Any,
        status_code: int = 200,
        text: str = "",
    ) -> None:
        self._data = data
        self.status_code = status_code
        self.text = text
        self.ok = status_code < 400

    def json(self) -> Any:
        """Возвращает подготовленные данные."""
        return self._data


class FakeSession:
    """Записывает HTTP-вызовы и выдаёт подготовленные ответы."""

    def __init__(self, responses: list[FakeResponse]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, dict[str, Any] | None, int]] = []
        self.headers: dict[str, str] = {}

    def get(
        self,
        url: str,
        params: dict[str, Any] | None,
        timeout: int,
    ) -> FakeResponse:
        """Возвращает следующий ответ и записывает аргументы."""
        self.calls.append((url, params, timeout))
        return self.responses.pop(0)

    def close(self) -> None:
        """Имитирует закрытие сессии."""


def vacancy(vacancy_id: int) -> dict[str, Any]:
    return {
        "id": vacancy_id,
        "name": f"Vacancy {vacancy_id}",
        "employer": {"id": 1740},
        "salary": None,
        "alternate_url": f"https://hh.ru/vacancy/{vacancy_id}",
    }


def test_client_paginates_vacancies() -> None:
    session = FakeSession(
        [
            FakeResponse({"items": [vacancy(1)], "pages": 2}),
            FakeResponse({"items": [vacancy(2)], "pages": 2}),
        ]
    )
    client = HHApiClient(session)  # type: ignore[arg-type]
    client.delay = 0

    result = client.get_vacancies_by_employer(1740, limit=2)

    assert [item.vacancy_id for item in result] == [1, 2]
    assert [call[1]["page"] for call in session.calls] == [0, 1]


def test_client_preserves_http_status_in_error() -> None:
    session = FakeSession([FakeResponse({}, 403, '{"type":"forbidden"}')])
    client = HHApiClient(session)  # type: ignore[arg-type]

    try:
        client.get_employer(1740)
    except HHApiError as error:
        assert error.status_code == 403
        assert "forbidden" in str(error)
    else:
        raise AssertionError("Ожидалась ошибка HHApiError")
