import pytest

from sql_llm.db import SqlServerClient


def _make_client() -> SqlServerClient:
    """Instantiate SqlServerClient without opening a live ODBC connection."""
    client = object.__new__(SqlServerClient)
    return client


def test_validate_rejects_limit_clause() -> None:
    client = _make_client()
    sql = "SELECT CustomerID FROM Sales.Customers ORDER BY CustomerID LIMIT 5"

    with pytest.raises(ValueError, match="LIMIT"):
        client.validate_read_only_sql(sql)


def test_validate_allows_limit_inside_string_literal() -> None:
    client = _make_client()
    sql = "SELECT TOP (5) CustomerName FROM Sales.Customers WHERE CustomerName <> 'LIMIT 10'"

    assert client.validate_read_only_sql(sql) == sql


def test_validate_allows_select_top_and_cte() -> None:
    client = _make_client()
    top_sql = "SELECT TOP (5) CustomerID FROM Sales.Customers ORDER BY CustomerID DESC"
    cte_sql = (
        "WITH RecentOrders AS ("
        "SELECT CustomerID, OrderID FROM Sales.Orders"
        ") SELECT TOP (3) CustomerID FROM RecentOrders"
    )

    assert client.validate_read_only_sql(top_sql) == top_sql
    assert client.validate_read_only_sql(cte_sql) == cte_sql