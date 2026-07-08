from __future__ import annotations

import psycopg2

from src.database.database import Database
from src.models.employer import Employer
from src.models.vacancy import Vacancy


class VacancyRepository:
    """Сохраняет работодателей и вакансии в PostgreSQL."""

    def __init__(self, database: Database | None = None) -> None:
        """Принимает настроенный объект базы данных."""
        self._database = database or Database()

    def save(self, employer: Employer, vacancies: list[Vacancy]) -> int:
        """Добавляет или обновляет работодателя и его вакансии."""
        db_connection = None
        try:
            db_connection = self._database.connect()
            with db_connection:
                with db_connection.cursor() as cursor:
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
                            ) VALUES (
                                %s, %s, %s, %s, %s,
                                %s, %s, %s, %s, %s
                            )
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
            if db_connection is not None:
                db_connection.close()
