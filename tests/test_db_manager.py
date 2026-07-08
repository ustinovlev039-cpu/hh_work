from decimal import Decimal
from unittest.mock import Mock

from src.database.db_manager import DBManager


def test_keyword_search_uses_sql_parameter() -> None:
    manager = DBManager()
    manager._fetch_all = Mock(return_value=[])

    manager.get_vacancies_with_keyword("Python")

    query, params = manager._fetch_all.call_args.args
    assert "ILIKE %s" in query
    assert "Python" not in query
    assert params == ("%Python%",)


def test_companies_count_uses_join() -> None:
    manager = DBManager()
    manager._fetch_all = Mock(return_value=[("Компания", 2)])

    result = manager.get_companies_and_vacancies_count()

    query = manager._fetch_all.call_args.args[0]
    assert result == [("Компания", 2)]
    assert "JOIN vacancies" in query
    assert "COUNT(v.vacancy_id)" in query


def test_all_vacancies_uses_join_and_returns_rows() -> None:
    row = ("Компания", "Python developer", 100000, 150000, "RUR", "url")
    manager = DBManager()
    manager._fetch_all = Mock(return_value=[row])

    result = manager.get_all_vacancies()

    query = manager._fetch_all.call_args.args[0]
    assert result == [row]
    assert "JOIN employers" in query
    assert "v.salary_from" in query
    assert "v.url" in query


def test_average_salary_uses_avg() -> None:
    manager = DBManager()
    manager._fetch_all = Mock(return_value=[(Decimal("140100"),)])

    result = manager.get_avg_salary()

    query = manager._fetch_all.call_args.args[0]
    assert result == Decimal("140100")
    assert "AVG(" in query


def test_higher_salary_uses_average_and_where() -> None:
    manager = DBManager()
    manager._fetch_all = Mock(return_value=[])

    manager.get_vacancies_with_higher_salary()

    query = manager._fetch_all.call_args.args[0]
    assert "JOIN employers" in query
    assert "WHERE calculated_salary >" in query
    assert "AVG(calculated_salary)" in query
