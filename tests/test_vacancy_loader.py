import json
from pathlib import Path
from typing import Any

from src.api.hh_api_client import HHApiError
from src.config import CompanyConfig
from src.services.vacancy_loader import VacancyLoader


class RecordingLoader(VacancyLoader):
    def __init__(self) -> None:
        super().__init__(None)
        self.saved: list[tuple[Any, list[Any]]] = []

    def _save(self, employer: Any, vacancies: list[Any]) -> int:
        self.saved.append((employer, vacancies))
        return len(vacancies)


def write_json(path: Path, data: Any) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def vacancy(vacancy_id: int, employer_id: int = 10) -> dict[str, Any]:
    return {
        "id": str(vacancy_id),
        "name": f"Vacancy {vacancy_id}",
        "employer": {"id": str(employer_id), "name": "Company"},
        "salary": {"from": 100_000, "currency": "RUR"},
        "alternate_url": f"https://hh.ru/vacancy/{vacancy_id}",
    }


def test_loads_root_list_without_duplicates(tmp_path: Path) -> None:
    loader = RecordingLoader()
    path = write_json(tmp_path / "vacancies.json", [vacancy(1), vacancy(1)])

    results = loader.load_from_json(path)

    assert len(results) == 1
    assert len(loader.saved) == 1
    employer, saved_vacancies = loader.saved[0]
    assert employer.employer_id == 10
    assert [item.vacancy_id for item in saved_vacancies] == [1]


def test_loads_items_and_flat_fields(tmp_path: Path) -> None:
    loader = RecordingLoader()
    path = write_json(
        tmp_path / "vacancies.json",
        {
            "items": [
                {
                    "vacancy_id": 2,
                    "vacancy_name": "Python developer",
                    "employer_id": 20,
                    "employer_name": "Flat Company",
                    "salary_from": 120_000,
                    "currency": "RUB",
                    "url": "https://example.test/2",
                }
            ]
        },
    )

    loader.load_from_json(path)

    employer, saved_vacancies = loader.saved[0]
    assert employer.name == "Flat Company"
    assert saved_vacancies[0].salary_from == 120_000


def test_loads_nested_employers_and_skips_bad_vacancy(
    tmp_path: Path, capsys: Any
) -> None:
    loader = RecordingLoader()
    path = write_json(
        tmp_path / "vacancies.json",
        [
            {
                "id": 30,
                "name": "Nested Company",
                "vacancies": [
                    {
                        "id": 3,
                        "name": "Analyst",
                        "salary": None,
                        "alternate_url": "https://example.test/3",
                    },
                    {"id": 4},
                ],
            }
        ],
    )

    loader.load_from_json(path)

    assert len(loader.saved[0][1]) == 1
    assert "Предупреждение" in capsys.readouterr().out


def test_loads_vacancies_key(tmp_path: Path) -> None:
    loader = RecordingLoader()
    path = write_json(tmp_path / "vacancies.json", {"vacancies": [vacancy(5)]})

    loader.load_from_json(path)

    assert loader.saved[0][1][0].vacancy_id == 5


def test_http_403_stops_requests_and_prints_fallback_hint(capsys: Any) -> None:
    class ForbiddenApi:
        calls = 0

        def get_employer(self, employer_id: int) -> Any:
            self.calls += 1
            raise HHApiError("HTTP 403", status_code=403)

    api = ForbiddenApi()
    loader = VacancyLoader(api)  # type: ignore[arg-type]
    companies = [CompanyConfig("One", 1), CompanyConfig("Two", 2)]

    loader.load_all_companies(companies)

    output = capsys.readouterr().out
    assert api.calls == 1
    assert "API hh.ru недоступен: HTTP 403 forbidden." in output
    assert "Используйте пункт загрузки из резервного файла." in output


def test_connection_error_stops_requests_and_prints_fallback_hint(
    capsys: Any,
) -> None:
    class OfflineApi:
        calls = 0

        def get_employer(self, employer_id: int) -> Any:
            self.calls += 1
            raise HHApiError("Ошибка соединения")

    api = OfflineApi()
    loader = VacancyLoader(api)  # type: ignore[arg-type]
    companies = [CompanyConfig("One", 1), CompanyConfig("Two", 2)]

    loader.load_all_companies(companies)

    output = capsys.readouterr().out
    assert api.calls == 1
    assert "API hh.ru недоступен из-за ошибки соединения." in output
    assert "Используйте пункт загрузки из резервного файла." in output
