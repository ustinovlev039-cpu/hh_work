from pathlib import Path
from unittest.mock import Mock

from src.config import BASE_DIR, COMPANIES
from src.services.vacancy_loader import VacancyLoader


def test_ten_unique_companies_are_configured() -> None:
    assert len(COMPANIES) >= 10
    assert len({company.employer_id for company in COMPANIES}) == len(COMPANIES)


def test_fallback_contains_all_configured_companies() -> None:
    loader = VacancyLoader(None)
    save = Mock(side_effect=lambda employer, vacancies: len(vacancies))
    loader._save = save
    path: Path = BASE_DIR / "data" / "hh_vacancies.json"

    results = loader.load_from_json(path, COMPANIES)

    assert len(results) == len(COMPANIES)
    assert all(result.success for result in results)
    assert all(result.vacancies_received >= 1 for result in results)
    assert save.call_count == len(COMPANIES)
