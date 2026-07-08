from __future__ import annotations

from decimal import Decimal
from typing import Any

from src.api.hh_api_client import HHApiClient
from src.config import BASE_DIR, COMPANIES, DB_CONFIG
from src.database.database import Database
from src.database.db_manager import DBManager
from src.database.vacancy_repository import VacancyRepository
from src.services.vacancy_loader import VacancyLoader


def _format_number(value: int | float | Decimal) -> str:
    """Форматирует число с пробелами между разрядами."""
    decimal_value = Decimal(str(value))
    if decimal_value == decimal_value.to_integral():
        text = f"{int(decimal_value):,}"
    else:
        text = f"{decimal_value:,.2f}".rstrip("0").rstrip(".")
    return text.replace(",", " ")


def format_salary(
    salary_from: int | float | Decimal | None,
    salary_to: int | float | Decimal | None,
    currency: str | None,
) -> str:
    """Форматирует диапазон зарплаты для консольного интерфейса."""
    if salary_from is None and salary_to is None:
        return "зарплата не указана"
    currency_label = "₽" if currency in {"RUR", "RUB"} else (currency or "")
    suffix = f" {currency_label}" if currency_label else ""
    if salary_from is not None and salary_to is not None:
        return f"{_format_number(salary_from)}–{_format_number(salary_to)}{suffix}"
    if salary_from is not None:
        return f"от {_format_number(salary_from)}{suffix}"
    return f"до {_format_number(salary_to)}{suffix}"


def print_vacancies(rows: list[tuple[Any, ...]]) -> None:
    """Печатает вакансии в человекочитаемом виде."""
    if not rows:
        print("Вакансии не найдены. Сначала выполните загрузку вакансий.")
        return
    for company, vacancy, salary_from, salary_to, currency, url in rows:
        print(
            f"{company} — {vacancy}\n"
            f"  {format_salary(salary_from, salary_to, currency)}\n"
            f"  {url}"
        )


def load_vacancies(database: Database) -> None:
    """Загружает вакансии через API hh.ru."""
    with HHApiClient() as api_client:
        repository = VacancyRepository(database)
        VacancyLoader(api_client, repository).load_all_companies(COMPANIES)


def load_json_vacancies(database: Database) -> None:
    """Загружает резервный файл, не создавая HTTP-клиент."""
    path = BASE_DIR / "data" / "hh_vacancies.json"
    try:
        repository = VacancyRepository(database)
        VacancyLoader(None, repository).load_from_json(path, COMPANIES)
    except RuntimeError as error:
        print(f"Ошибка резервной загрузки: {error}")


def run_menu(database: Database) -> None:
    """Показывает меню и вызывает прикладные классы проекта."""
    manager = DBManager(database.connect)
    menu = (
        "\n1 — Загрузить или обновить вакансии из hh.ru\n"
        "2 — Загрузить резервные данные из data/hh_vacancies.json\n"
        "3 — Показать компании и число вакансий\n"
        "4 — Показать все вакансии\n"
        "5 — Показать среднюю зарплату\n"
        "6 — Показать вакансии с зарплатой выше средней\n"
        "7 — Найти вакансии по ключевому слову\n"
        "0 — Выход"
    )

    while True:
        print(menu)
        choice = input("Выберите действие: ").strip()
        try:
            if choice == "0":
                print("До встречи!")
                return
            if choice == "1":
                load_vacancies(database)
            elif choice == "2":
                load_json_vacancies(database)
            elif choice == "3":
                rows = manager.get_companies_and_vacancies_count()
                if not rows:
                    print("Сначала выполните загрузку вакансий.")
                for company, count in rows:
                    print(f"{company}: {count}")
            elif choice == "4":
                print_vacancies(manager.get_all_vacancies())
            elif choice == "5":
                average = manager.get_avg_salary()
                if average is None:
                    print("Нет вакансий с зарплатой в рублях.")
                else:
                    print(f"Средняя зарплата: {_format_number(average)} ₽")
            elif choice == "6":
                print_vacancies(manager.get_vacancies_with_higher_salary())
            elif choice == "7":
                keyword = input("Ключевое слово: ").strip()
                if not keyword:
                    print("Ключевое слово не должно быть пустым.")
                else:
                    print_vacancies(manager.get_vacancies_with_keyword(keyword))
            else:
                print("Введите число от 0 до 7.")
        except RuntimeError as error:
            print(f"Ошибка: {error}")


def main() -> None:
    """Подготавливает PostgreSQL и запускает консольное меню."""
    print(
        "Подготавливаем PostgreSQL...\n"
        f"База данных: {DB_CONFIG.name}\n"
        f"Адрес PostgreSQL: {DB_CONFIG.host}:{DB_CONFIG.port}"
    )
    database = Database()
    try:
        database.setup()
        run_menu(database)
    except RuntimeError as error:
        print(f"Не удалось запустить приложение: {error}")
    except (KeyboardInterrupt, EOFError):
        print("\nРабота завершена.")


if __name__ == "__main__":
    main()
