from __future__ import annotations

import logging

import psycopg2
from psycopg2 import sql
from psycopg2.extensions import connection

from src.config import DB_CONFIG

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Database:
    """Создание базы данных и таблиц проекта."""

    def _connect_to_postgres(self) -> connection:
        """Подключается к служебной базе postgres."""
        return psycopg2.connect(
            host=DB_CONFIG.host,
            port=DB_CONFIG.port,
            database="postgres",
            user=DB_CONFIG.user,
            password=DB_CONFIG.password,
        )

    def _connect_to_project_database(self) -> connection:
        """Подключается к рабочей базе данных."""
        return psycopg2.connect(
            host=DB_CONFIG.host,
            port=DB_CONFIG.port,
            database=DB_CONFIG.name,
            user=DB_CONFIG.user,
            password=DB_CONFIG.password,
        )

    def connect(self) -> connection:
        """Возвращает новое подключение к рабочей базе."""
        return self._connect_to_project_database()

    def create_database(self) -> None:
        """Создаёт рабочую базу данных, если она отсутствует."""
        connection = None
        cursor = None

        try:
            connection = self._connect_to_postgres()
            connection.autocommit = True
            cursor = connection.cursor()

            cursor.execute(
                """
                SELECT 1
                FROM pg_database
                WHERE datname = %s;
                """,
                (DB_CONFIG.name,),
            )

            database_exists = cursor.fetchone()

            if database_exists:
                logger.info("База данных '%s' уже существует.", DB_CONFIG.name)
                return

            cursor.execute(
                sql.SQL("CREATE DATABASE {}").format(
                    sql.Identifier(DB_CONFIG.name)
                )
            )

            logger.info("База данных '%s' успешно создана.", DB_CONFIG.name)

        except psycopg2.Error as error:
            raise RuntimeError(
                f"Не удалось создать базу данных '{DB_CONFIG.name}': {error}"
            ) from error

        finally:
            if cursor is not None:
                cursor.close()

            if connection is not None:
                connection.close()

    def create_tables(self) -> None:
        """Создаёт таблицы employers и vacancies."""
        connection = None
        cursor = None

        try:
            connection = self._connect_to_project_database()
            cursor = connection.cursor()

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS employers (
                    employer_id BIGINT PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    url VARCHAR(500),
                    open_vacancies INTEGER NOT NULL DEFAULT 0,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS vacancies (
                    vacancy_id BIGINT PRIMARY KEY,
                    employer_id BIGINT NOT NULL,
                    name VARCHAR(500) NOT NULL,
                    salary_from NUMERIC(12, 2),
                    salary_to NUMERIC(12, 2),
                    currency VARCHAR(10),
                    url VARCHAR(500) NOT NULL,
                    requirement TEXT,
                    responsibility TEXT,
                    published_at TIMESTAMP,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

                    CONSTRAINT fk_vacancies_employer
                        FOREIGN KEY (employer_id)
                        REFERENCES employers (employer_id)
                        ON DELETE CASCADE
                );
                """
            )

            cursor.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_vacancies_employer_id
                ON vacancies (employer_id);
                """
            )

            cursor.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_vacancies_name
                ON vacancies (name);
                """
            )

            connection.commit()
            logger.info("Таблицы employers и vacancies готовы к работе.")

        except psycopg2.Error as error:
            if connection is not None:
                connection.rollback()

            raise RuntimeError(
                f"Не удалось создать таблицы в БД '{DB_CONFIG.name}': {error}"
            ) from error

        finally:
            if cursor is not None:
                cursor.close()

            if connection is not None:
                connection.close()

    def setup(self) -> None:
        """Создаёт базу и таблицы, если их ещё нет."""
        self.create_database()
        self.create_tables()
