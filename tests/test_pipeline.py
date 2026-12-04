from pathlib import Path
from typing import Any

import pytest

from sql_llm import pipeline as pipeline_module
from sql_llm.pipeline import TextToSqlPipeline, load_few_shot_examples




class FakeDbClient:
    def __init__(self, rows: list[dict[str, Any]] | None = None) -> None:
        self.rows = rows if rows is not None else [{"CustomerID": 1, "OrderCount": 42}]
        self.executed_queries: list[tuple[str, int]] = []

    def get_schema_summary(self) -> str:
        return "Sales.Customers(CustomerID), Sales.Orders(OrderID, CustomerID)"

    def validate_read_only_sql(self, sql: str) -> str:
        if "LIMIT" in sql.upper():
            raise ValueError("LIMIT syntax is not valid T-SQL; use TOP (N) instead.")
        return sql.strip()

    def execute_read_only(self, sql: str, max_rows: int = 100) -> list[dict[str, Any]]:
        self.executed_queries.append((sql, max_rows))
        return self.rows[:max_rows]


class FakeLlmClient:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, str]] = []

    def chat(self, system_prompt: str, user_prompt: str, temperature: float = 0.1) -> str:
        self.calls.append((system_prompt, user_prompt))
        return self._responses.pop(0)


def test_load_few_shot_examples_reads_file_and_handles_missing(
    tmp_path: Path, monkeypatch: Any
) -> None:
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    sample_file = prompts_dir / "few_shot_tsql.md"
    sample_file.write_text(
        "### Example\nSELECT TOP (3) CustomerID FROM Sales.Customers\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(pipeline_module, "_resolve_prompts_dir", lambda: prompts_dir)
    assert "TOP (3)" in load_few_shot_examples()

    sample_file.unlink()
    assert load_few_shot_examples() == ""


def test_ask_retries_once_on_limit_error_and_executes_repaired_sql(
    tmp_path: Path, monkeypatch: Any
) -> None:
    empty_prompts = tmp_path / "empty_prompts"
    empty_prompts.mkdir()
    monkeypatch.setattr(pipeline_module, "_resolve_prompts_dir", lambda: empty_prompts)

    db = FakeDbClient()
    llm = FakeLlmClient(
        [
            (
                "SELECT CustomerID, COUNT(*) AS OrderCount "
                "FROM Sales.Orders GROUP BY CustomerID LIMIT 5"
            ),
            (
                "SELECT TOP (5) CustomerID, COUNT(*) AS OrderCount "
                "FROM Sales.Orders GROUP BY CustomerID"
            ),
        ]
    )

    pipe = TextToSqlPipeline(db_client=db, llm_client=llm)
    result = pipe.ask("Top 5 customers by orders", execute=True, max_rows=5)

    assert len(llm.calls) == 2
    assert "failed validation" in llm.calls[1][1]
    assert result["sql"].startswith("SELECT TOP (5)")
    assert result["row_count"] == 1
    assert db.executed_queries == [(result["sql"], 5)]


def test_ask_without_execute_skips_database_execution(
    tmp_path: Path, monkeypatch: Any
) -> None:
    empty_prompts = tmp_path / "empty_prompts"
    empty_prompts.mkdir()
    monkeypatch.setattr(pipeline_module, "_resolve_prompts_dir", lambda: empty_prompts)

    db = FakeDbClient()
    llm = FakeLlmClient(["SELECT TOP (5) CustomerID FROM Sales.Customers"])

    pipe = TextToSqlPipeline(db_client=db, llm_client=llm)
    result = pipe.ask("List 5 customers", execute=False, max_rows=5)

    assert result["rows"] is None
    assert result["row_count"] is None
    assert db.executed_queries == []


def test_ask_raises_value_error_when_repair_fails_validation(
    tmp_path: Path, monkeypatch: Any
) -> None:
    empty_prompts = tmp_path / "empty_prompts"
    empty_prompts.mkdir()
    monkeypatch.setattr(pipeline_module, "_resolve_prompts_dir", lambda: empty_prompts)

    db = FakeDbClient()
    llm = FakeLlmClient(
        [
            "SELECT CustomerID FROM Sales.Customers LIMIT 5",
            "SELECT CustomerID FROM Sales.Customers LIMIT 10",
        ]
    )

    pipe = TextToSqlPipeline(db_client=db, llm_client=llm)

    with pytest.raises(ValueError, match="LIMIT"):
        pipe.ask("Top 5 customers", execute=True, max_rows=5)

    assert len(llm.calls) == 2
    assert db.executed_queries == []