from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg2

from src.api.hh_api_client import HHApiClient, HHApiError
from src.config import CompanyConfig
from src.database.database import Database
from src.models.employer import Employer
from src.models.vacancy import Vacancy


@dataclass(frozen=True)
class LoadResult:
    company_name: str
    success: bool
    vacancies_received: int = 0
    vacancies_saved: int = 0
    error: str | None = None


class VacancyLoader:
    """Получает, проверяет и сохраняет данные без создания дублей."""

    def __init__(
        self,
        api_client: HHApiClient | None,
        database: Database | None = None,
    ) -> None:
        self.api_client = api_client
        self.database = database or Database()

    @staticmethod
    def _validate_employer(company: CompanyConfig, employer: Employer) -> None:
        if employer.employer_id != company.employer_id:
            raise ValueError(
                f"ожидался employer_id={company.employer_id}, "
                f"получен {employer.employer_id}"
            )
        if not company.matches_api_name(employer.name):
            raise ValueError(
                f"имя '{employer.name}' не соответствует ожидаемой "
                f"компании '{company.name}'"
            )

    def _save(self, employer: Employer, vacancies: list[Vacancy]) -> int:
        connection = None
        try:
            connection = self.database.connect()
            with connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO employers (
                            employer_id, name, url, open_vacancies
                        ) VALUES (%s, %s, %s, %s)
                        ON CONFLICT (employer_id) DO UPDATE SET
                            name = EXCLUDED.name,
                            url = EXCLUDED.url,
                            open_vacancies = EXCLUDED.open_vacancies;
                        """,
                        (
                            employer.employer_id,
                            employer.name,
                            employer.url,
                            employer.open_vacancies,
                        ),
                    )
                    for vacancy in vacancies:
                        cursor.execute(
                            """
                            INSERT INTO vacancies (
                                vacancy_id, employer_id, name, salary_from,
                                salary_to, currency, url, requirement,
                                responsibility, published_at
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (vacancy_id) DO UPDATE SET
                                employer_id = EXCLUDED.employer_id,
                                name = EXCLUDED.name,
                                salary_from = EXCLUDED.salary_from,
                                salary_to = EXCLUDED.salary_to,
                                currency = EXCLUDED.currency,
                                url = EXCLUDED.url,
                                requirement = EXCLUDED.requirement,
                                responsibility = EXCLUDED.responsibility,
                                published_at = EXCLUDED.published_at;
                            """,
                            (
                                vacancy.vacancy_id,
                                vacancy.employer_id,
                                vacancy.name,
                                vacancy.salary_from,
                                vacancy.salary_to,
                                vacancy.currency,
                                vacancy.url,
                                vacancy.requirement,
                                vacancy.responsibility,
                                vacancy.published_at,
                            ),
                        )
            return len(vacancies)
        except psycopg2.Error as error:
            raise RuntimeError(f"не удалось сохранить данные: {error}") from error
        finally:
            if connection is not None:
                connection.close()

    def load_company(self, company: CompanyConfig) -> LoadResult:
        if self.api_client is None:
            raise RuntimeError("API-клиент не настроен")
        employer = self.api_client.get_employer(company.employer_id)
        self._validate_employer(company, employer)
        vacancies = self.api_client.get_vacancies_by_employer(
            company.employer_id
        )
        foreign_vacancies = [
            item for item in vacancies if item.employer_id != company.employer_id
        ]
        if foreign_vacancies:
            raise ValueError("API вернул вакансию другого работодателя")

        saved = self._save(employer, vacancies)
        return LoadResult(company.name, True, len(vacancies), saved)

    def load_all_companies(
        self,
        companies: list[CompanyConfig],
    ) -> list[LoadResult]:
        results: list[LoadResult] = []
        for company in companies:
            print(f"\nЗагрузка: {company.name}")
            try:
                result = self.load_company(company)
                print(
                    f"Компания проверена: employer_id={company.employer_id}\n"
                    f"Получено вакансий: {result.vacancies_received}\n"
                    f"Добавлено или обновлено: {result.vacancies_saved}"
                )
            except HHApiError as error:
                result = LoadResult(company.name, False, error=str(error))
                print(f"Предупреждение: компания пропущена: {error}")
                results.append(result)
                if error.status_code == 403:
                    print(
                        "API hh.ru недоступен: HTTP 403 forbidden.\n"
                        "Используйте пункт загрузки из резервного файла."
                    )
                    break
                continue
            except (RuntimeError, ValueError, KeyError, TypeError) as error:
                result = LoadResult(company.name, False, error=str(error))
                print(f"Предупреждение: компания пропущена: {error}")
            results.append(result)

        self._print_summary(results)
        return results

    def load_from_json(
        self,
        path: Path,
        companies: list[CompanyConfig] | None = None,
    ) -> list[LoadResult]:
        """Читает распространённые JSON-форматы и сохраняет корректные записи."""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise RuntimeError(f"Файл резервных данных не найден: {path}") from error
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Не удалось прочитать {path}: {error}") from error

        configs = {
            company.employer_id: company for company in (companies or [])
        }
        groups = self._extract_json_groups(data)
        employers: dict[int, Employer] = {}
        vacancies: dict[int, dict[int, Vacancy]] = {}
        vacancy_owners: dict[int, int] = {}
        raw_vacancies = 0

        for group_number, (employer_hint, items) in enumerate(groups, start=1):
            group_valid = 0
            for item_number, item in enumerate(items, start=1):
                raw_vacancies += 1
                label = f"группа {group_number}, вакансия {item_number}"
                try:
                    employer = self._employer_from_json(
                        item, employer_hint, configs, len(items)
                    )
                    vacancy = self._vacancy_from_json(item, employer.employer_id)
                    previous_owner = vacancy_owners.get(vacancy.vacancy_id)
                    if (
                        previous_owner is not None
                        and previous_owner != employer.employer_id
                    ):
                        raise ValueError(
                            f"vacancy_id={vacancy.vacancy_id} уже относится к "
                            f"employer_id={previous_owner}"
                        )
                except (KeyError, TypeError, ValueError) as error:
                    print(f"Предупреждение: {label} пропущена: {error}")
                    continue

                employers[employer.employer_id] = self._merge_employers(
                    employers.get(employer.employer_id), employer
                )
                vacancies.setdefault(employer.employer_id, {})[
                    vacancy.vacancy_id
                ] = vacancy
                vacancy_owners[vacancy.vacancy_id] = employer.employer_id
                group_valid += 1

            if employer_hint is not None and group_valid == 0:
                try:
                    employer = self._employer_from_json(
                        None, employer_hint, configs, 0
                    )
                except (KeyError, TypeError, ValueError) as error:
                    print(
                        f"Предупреждение: работодатель в группе {group_number} "
                        f"пропущен: {error}"
                    )
                else:
                    employers[employer.employer_id] = self._merge_employers(
                        employers.get(employer.employer_id), employer
                    )

        results: list[LoadResult] = []
        for employer_id, employer in employers.items():
            employer_vacancies = list(vacancies.get(employer_id, {}).values())
            try:
                saved = self._save(employer, employer_vacancies)
                result = LoadResult(
                    employer.name, True, len(employer_vacancies), saved
                )
                print(
                    f"{employer.name}: получено {len(employer_vacancies)}, "
                    f"добавлено или обновлено {saved}"
                )
            except RuntimeError as error:
                result = LoadResult(employer.name, False, error=str(error))
                print(
                    f"Предупреждение: работодатель {employer.name} "
                    f"не сохранён: {error}"
                )
            results.append(result)

        if not groups:
            print("Файл резервных данных пуст: в нём нет записей для загрузки.")
        elif raw_vacancies and not employers:
            print("В файле не найдено ни одной корректной вакансии.")
        self._print_summary(results)
        return results

    @classmethod
    def _extract_json_groups(
        cls, data: Any
    ) -> list[tuple[dict[str, Any] | None, list[Any]]]:
        """Возвращает пары (данные работодателя, список вакансий)."""
        if isinstance(data, list):
            return cls._groups_from_list(data)
        if not isinstance(data, dict):
            raise RuntimeError("Корень JSON должен быть объектом или списком.")

        for key in ("companies", "employers"):
            if key in data:
                entries = data[key]
                if not isinstance(entries, list):
                    raise RuntimeError(f"Ключ '{key}' должен содержать список.")
                return cls._groups_from_list(entries, employers_expected=True)

        for key in ("items", "vacancies"):
            if key in data:
                items = data[key]
                if not isinstance(items, list):
                    raise RuntimeError(f"Ключ '{key}' должен содержать список.")
                hint = cls._container_employer_hint(data)
                return [(hint, items)] if items or hint is not None else []

        if cls._looks_like_vacancy(data):
            return [(None, [data])]
        if not data:
            return []
        raise RuntimeError(
            "Не найдены вакансии: ожидается список либо ключ items, "
            "vacancies, companies или employers."
        )

    @classmethod
    def _groups_from_list(
        cls,
        entries: list[Any],
        employers_expected: bool = False,
    ) -> list[tuple[dict[str, Any] | None, list[Any]]]:
        groups: list[tuple[dict[str, Any] | None, list[Any]]] = []
        loose_vacancies: list[Any] = []
        for entry in entries:
            if isinstance(entry, dict):
                nested_key = next(
                    (
                        key
                        for key in ("vacancies", "items")
                        if isinstance(entry.get(key), list)
                    ),
                    None,
                )
                if nested_key is not None and (
                    employers_expected or cls._container_employer_hint(entry)
                ):
                    groups.append(
                        (
                            cls._container_employer_hint(entry),
                            entry[nested_key],
                        )
                    )
                    continue
            loose_vacancies.append(entry)
        if loose_vacancies:
            groups.append((None, loose_vacancies))
        return groups

    @staticmethod
    def _looks_like_vacancy(data: dict[str, Any]) -> bool:
        return ("id" in data or "vacancy_id" in data) and "name" in data

    @staticmethod
    def _container_employer_hint(
        container: dict[str, Any],
    ) -> dict[str, Any] | None:
        nested = container.get("employer")
        if isinstance(nested, dict):
            return nested
        if any(key in container for key in ("employer_id", "id")) and any(
            key in container for key in ("employer_name", "name")
        ):
            return container
        return None

    @classmethod
    def _employer_from_json(
        cls,
        vacancy_data: Any,
        employer_hint: dict[str, Any] | None,
        configs: dict[int, CompanyConfig],
        vacancy_count: int,
    ) -> Employer:
        if vacancy_data is not None and not isinstance(vacancy_data, dict):
            raise TypeError("запись вакансии должна быть объектом")

        raw: dict[str, Any] = dict(employer_hint or {})
        if vacancy_data:
            nested = vacancy_data.get("employer")
            if isinstance(nested, dict):
                raw.update(
                    {
                        key: value
                        for key, value in nested.items()
                        if value is not None
                    }
                )
            elif nested is not None:
                raw.setdefault("id", nested)
            for source, target in (
                ("employer_id", "id"),
                ("employer_name", "name"),
                ("employer_url", "alternate_url"),
            ):
                if vacancy_data.get(source) is not None:
                    raw[target] = vacancy_data[source]

        employer_id = cls._required_int(
            raw.get("id", raw.get("employer_id")), "employer_id"
        )
        config = configs.get(employer_id)
        name = raw.get("name") or raw.get("employer_name")
        if not name and config is not None:
            name = config.name
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"для employer_id={employer_id} не указано имя")
        if config is not None and not config.matches_api_name(name):
            raise ValueError(
                f"имя '{name}' не соответствует employer_id={employer_id}"
            )

        open_vacancies = raw.get("open_vacancies")
        return Employer.from_api(
            {
                "id": employer_id,
                "name": name.strip(),
                "alternate_url": (
                    raw.get("alternate_url")
                    or raw.get("site_url")
                    or raw.get("url")
                    or (config.official_url if config else None)
                ),
                "open_vacancies": (
                    vacancy_count if open_vacancies is None else open_vacancies
                ),
            }
        )

    @staticmethod
    def _vacancy_from_json(data: Any, employer_id: int) -> Vacancy:
        if not isinstance(data, dict):
            raise TypeError("запись вакансии должна быть объектом")

        vacancy_id = VacancyLoader._required_int(
            data.get("id", data.get("vacancy_id")), "vacancy_id"
        )
        name = data.get("name") or data.get("vacancy_name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"для vacancy_id={vacancy_id} не указано название")

        nested_employer = data.get("employer")
        if (
            isinstance(nested_employer, dict)
            and nested_employer.get("id") is not None
        ):
            nested_id = VacancyLoader._required_int(
                nested_employer["id"], "employer_id вакансии"
            )
            if nested_id != employer_id:
                raise ValueError(
                    f"у вакансии employer_id={nested_id}, ожидался {employer_id}"
                )

        salary = data.get("salary")
        if not isinstance(salary, dict):
            salary = {}
        snippet = data.get("snippet")
        if not isinstance(snippet, dict):
            snippet = {}
        url = (
            data.get("alternate_url")
            or data.get("url")
            or f"https://hh.ru/vacancy/{vacancy_id}"
        )
        if not isinstance(url, str):
            raise ValueError(f"у vacancy_id={vacancy_id} некорректный URL")
        currency = salary.get("currency", data.get("currency"))
        if currency is not None and not isinstance(currency, str):
            raise ValueError(f"у vacancy_id={vacancy_id} некорректная валюта")
        published_at = data.get("published_at")
        if published_at is not None and not isinstance(published_at, str):
            raise ValueError(f"у vacancy_id={vacancy_id} некорректная дата")
        return Vacancy.from_api(
            {
                "id": vacancy_id,
                "name": name.strip(),
                "employer": {"id": employer_id},
                "salary": {
                    "from": VacancyLoader._optional_int(
                        salary.get("from", data.get("salary_from")),
                        "salary_from",
                    ),
                    "to": VacancyLoader._optional_int(
                        salary.get("to", data.get("salary_to")), "salary_to"
                    ),
                    "currency": currency,
                },
                "alternate_url": url,
                "snippet": {
                    "requirement": snippet.get(
                        "requirement", data.get("requirement")
                    ),
                    "responsibility": snippet.get(
                        "responsibility", data.get("responsibility")
                    ),
                },
                "published_at": published_at,
            }
        )

    @staticmethod
    def _required_int(value: Any, field: str) -> int:
        if isinstance(value, bool):
            raise ValueError(f"поле {field} должно быть целым числом")
        try:
            return int(value)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"поле {field} должно быть целым числом"
            ) from error

    @classmethod
    def _optional_int(cls, value: Any, field: str) -> int | None:
        if value is None:
            return None
        return cls._required_int(value, field)

    @staticmethod
    def _merge_employers(
        current: Employer | None,
        new: Employer,
    ) -> Employer:
        if current is None:
            return new
        return Employer(
            employer_id=current.employer_id,
            name=current.name,
            url=current.url or new.url,
            open_vacancies=max(current.open_vacancies, new.open_vacancies),
        )

    @staticmethod
    def _print_summary(results: list[LoadResult]) -> None:
        successful = sum(result.success for result in results)
        received = sum(result.vacancies_received for result in results)
        saved = sum(result.vacancies_saved for result in results)
        print(
            "\nИтоги загрузки:\n"
            f"Компаний успешно обработано: {successful}\n"
            f"Компаний с ошибками: {len(results) - successful}\n"
            f"Всего получено вакансий: {received}\n"
            f"Всего сохранено вакансий: {saved}"
        )
