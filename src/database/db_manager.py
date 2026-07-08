from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import psycopg2
from psycopg2.extensions import connection

from src.database.database import Database


SALARY_EXPRESSION = """
CASE
    WHEN v.salary_from IS NOT NULL AND v.salary_to IS NOT NULL
        THEN (v.salary_from + v.salary_to) / 2
    WHEN v.salary_from IS NOT NULL THEN v.salary_from
    WHEN v.salary_to IS NOT NULL THEN v.salary_to
END
"""


class DBManager:
    """Запросы к сохранённым работодателям и вакансиям."""

    def __init__(
        self,
        connection_factory: Callable[[], connection] | None = None,
    ) -> None:
        """Принимает фабрику подключений для удобства тестирования."""
        self._connection_factory = connection_factory or Database().connect

    def _fetch_all(
        self,
        query: str,
        params: tuple[Any, ...] | None = None,
    ) -> list[tuple[Any, ...]]:
        """Выполняет SELECT и возвращает все строки результата."""
        db_connection = None
        try:
            db_connection = self._connection_factory()
            with db_connection.cursor() as cursor:
                cursor.execute(query, params)
                return cursor.fetchall()
        except psycopg2.Error as error:
            raise RuntimeError(f"Ошибка запроса к PostgreSQL: {error}") from error
        finally:
            if db_connection is not None:
                db_connection.close()

    def get_companies_and_vacancies_count(self) -> list[tuple[str, int]]:
        """Возвращает компании и число сохранённых вакансий каждой из них."""
        query = """
            SELECT e.name, COUNT(v.vacancy_id)
            FROM employers AS e
            LEFT JOIN vacancies AS v ON v.employer_id = e.employer_id
            GROUP BY e.employer_id, e.name
            ORDER BY e.name;
        """
        return self._fetch_all(query)

    def get_all_vacancies(self) -> list[tuple[Any, ...]]:
        """Возвращает компании, вакансии, зарплаты и ссылки."""
        query = """
            SELECT e.name, v.name, v.salary_from, v.salary_to,
                   v.currency, v.url
            FROM vacancies AS v
            JOIN employers AS e ON e.employer_id = v.employer_id
            ORDER BY e.name, v.name;
        """
        return self._fetch_all(query)

    def get_avg_salary(self) -> Decimal | None:
        """Возвращает среднюю расчётную зарплату рублёвых вакансий."""
        query = f"""
            SELECT AVG({SALARY_EXPRESSION})
            FROM vacancies AS v
            WHERE v.currency IN ('RUR', 'RUB')
              AND (v.salary_from IS NOT NULL OR v.salary_to IS NOT NULL);
        """
        rows = self._fetch_all(query)
        return rows[0][0] if rows else None

    def get_vacancies_with_higher_salary(self) -> list[tuple[Any, ...]]:
        """Возвращает вакансии с расчётной зарплатой выше средней."""
        query = f"""
            WITH rub_vacancies AS (
                SELECT e.name AS employer_name, v.name, v.salary_from,
                       v.salary_to, v.currency, v.url,
                       {SALARY_EXPRESSION} AS calculated_salary
                FROM vacancies AS v
                JOIN employers AS e ON e.employer_id = v.employer_id
                WHERE v.currency IN ('RUR', 'RUB')
                  AND (v.salary_from IS NOT NULL OR v.salary_to IS NOT NULL)
            )
            SELECT employer_name, name, salary_from, salary_to, currency, url
            FROM rub_vacancies
            WHERE calculated_salary > (SELECT AVG(calculated_salary)
                                       FROM rub_vacancies)
            ORDER BY calculated_salary DESC;
        """
        return self._fetch_all(query)

    def get_vacancies_with_keyword(self, keyword: str) -> list[tuple[Any, ...]]:
        """Ищет вакансии по регистронезависимой части названия."""
        if not keyword.strip():
            return []
        query = """
            SELECT e.name, v.name, v.salary_from, v.salary_to,
                   v.currency, v.url
            FROM vacancies AS v
            JOIN employers AS e ON e.employer_id = v.employer_id
            WHERE v.name ILIKE %s
            ORDER BY e.name, v.name;
        """
        return self._fetch_all(query, (f"%{keyword.strip()}%",))
