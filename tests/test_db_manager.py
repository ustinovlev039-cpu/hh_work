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

