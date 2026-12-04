import re
from pathlib import Path
from typing import Any

from sql_llm.db import SqlServerClient
from sql_llm.llm import OpenAICompatibleClient

DEFAULT_SYSTEM_PROMPT = """You write read-only T-SQL queries for Microsoft SQL Server ONLY.
Output ONLY one raw T-SQL query. Do not use markdown fences, comments, prose, or semicolons.
Rules:
- Never write LIMIT or OFFSET/FETCH. SQL Server fails with a syntax error on LIMIT.
- Always use SQL Server TOP (N) immediately after SELECT or SELECT DISTINCT.
- Qualify tables with schema names from the schema summary
  (such as Sales.Customers and Sales.Orders).
- Example:
SELECT TOP (5) c.CustomerID, COUNT(o.OrderID) AS OrderCount
FROM Sales.Customers AS c
INNER JOIN Sales.Orders AS o ON c.CustomerID = o.CustomerID
GROUP BY c.CustomerID
ORDER BY OrderCount DESC"""


def _resolve_prompts_dir() -> Path:
    """Locate the prompts directory from repo root, current working directory, or /app."""
    candidates = [
        Path(__file__).resolve().parents[2] / "prompts",
        Path.cwd() / "prompts",
        Path("/app/prompts"),
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


def load_few_shot_examples(filename: str = "few_shot_tsql.md") -> str:
    """Load optional few-shot T-SQL examples from the prompts directory."""
    path = _resolve_prompts_dir() / filename
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return ""


def extract_sql(raw_response: str) -> str:
    """Strip optional markdown code fences if the model wraps its SQL output."""
    text = raw_response.strip()
    fenced = re.search(r"```(?:sql|tsql)?\s*(.*?)\s*```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced.group(1).strip()
    return text


class TextToSqlPipeline:
    def __init__(
        self,
        db_client: SqlServerClient | None = None,
        llm_client: OpenAICompatibleClient | None = None,
        system_prompt_path: Path | None = None,
    ) -> None:
        self.db = db_client or SqlServerClient()
        self.llm = llm_client or OpenAICompatibleClient()
        self.system_prompt = self._load_system_prompt(system_prompt_path)

    @staticmethod
    def _load_system_prompt(prompt_path: Path | None) -> str:
        if prompt_path and prompt_path.exists():
            return prompt_path.read_text(encoding="utf-8").strip()
        return DEFAULT_SYSTEM_PROMPT

    def ask(self, question: str, execute: bool = True, max_rows: int = 100) -> dict[str, Any]:
        schema = self.db.get_schema_summary()
        few_shot = load_few_shot_examples()

        prompt_parts = [f"Database Schema:\n{schema}"]
        if few_shot:
            prompt_parts.append(f"T-SQL Examples:\n{few_shot}")
        prompt_parts.append(f"Question:\n{question}")
        user_prompt = "\n\n".join(prompt_parts)

        raw_sql = self.llm.chat(system_prompt=self.system_prompt, user_prompt=user_prompt)
        sql = extract_sql(raw_sql)

        try:
            validated_sql = self.db.validate_read_only_sql(sql)
        except ValueError as exc:
            repair_prompt = (
                f"{user_prompt}\n\n"
                f"Your previous SQL failed validation:\n{sql}\n"
                f"Error: {exc}\n"
                "Rewrite ONLY the single read-only SQL Server T-SQL query "
                "using TOP (N) instead of LIMIT."
            )
            raw_sql = self.llm.chat(system_prompt=self.system_prompt, user_prompt=repair_prompt)
            sql = extract_sql(raw_sql)
            validated_sql = self.db.validate_read_only_sql(sql)

        rows: list[dict[str, Any]] | None = None
        if execute:
            rows = self.db.execute_read_only(validated_sql, max_rows=max_rows)

        return {
            "question": question,
            "raw_sql": raw_sql,
            "sql": validated_sql,
            "rows": rows,
            "row_count": len(rows) if rows is not None else None,
        }