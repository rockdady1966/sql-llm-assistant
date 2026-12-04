import re
from typing import Any

import pyodbc

from sql_llm.config import Settings, get_settings

_FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|EXEC|EXECUTE|MERGE|GRANT|REVOKE)\b",
    re.IGNORECASE,
)

_LIMIT_CLAUSE_PATTERN = re.compile(r"\bLIMIT\s+\d+(?:\s*,\s*\d+|\s+OFFSET\s+\d+)?\b", re.IGNORECASE)

def _strip_sql_literals(sql: str) -> str:
    """Replace single-quoted SQL string literals so keywords inside strings are ignored."""
    return re.sub(r"'(?:''|[^'])*'", "''", sql)

class SqlServerClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._conn_str = self._settings.build_odbc_connection_string()

    def _connect(self) -> pyodbc.Connection:
        conn = pyodbc.connect(self._conn_str, timeout=self._settings.sql_query_timeout)
        conn.timeout = self._settings.sql_query_timeout
        return conn

    def get_schema_summary(self, max_tables: int = 50) -> str:
        """Return a compact text summary of user tables and columns for prompt context."""
        query = """
            SELECT TOP (?)
                s.name AS schema_name,
                t.name AS table_name,
                c.name AS column_name,
                ty.name AS data_type,
                c.max_length,
                c.is_nullable
            FROM sys.tables AS t
            INNER JOIN sys.schemas AS s ON t.schema_id = s.schema_id
            INNER JOIN sys.columns AS c ON t.object_id = c.object_id
            INNER JOIN sys.types AS ty
                ON c.user_type_id = ty.user_type_id AND ty.user_type_id = ty.system_type_id
            WHERE t.is_ms_shipped = 0
            ORDER BY s.name, t.name, c.column_id
        """
        rows_by_table: dict[str, list[str]] = {}
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(query, max_tables * 20)
            for row in cursor.fetchall():
                schema_name, table_name, col_name, data_type, max_len, is_nullable = row
                full_name = f"{schema_name}.{table_name}"
                if full_name not in rows_by_table:
                    if len(rows_by_table) >= max_tables:
                        continue
                    rows_by_table[full_name] = []
                nullability = "NULL" if is_nullable else "NOT NULL"
                col_def = f"  {col_name} {data_type}({max_len}) {nullability}"
                rows_by_table[full_name].append(col_def)

        lines: list[str] = []
        for table, cols in rows_by_table.items():
            lines.append(f"TABLE {table} (")
            lines.append(",\n".join(cols))
            lines.append(")")
        return "\n".join(lines)

    @staticmethod
    def validate_read_only_sql(sql: str) -> str:
        """Ensure generated T-SQL is a single read-only query before execution."""
        cleaned = sql.strip().rstrip(";").strip()
        if not cleaned:
            raise ValueError("Empty SQL query.")

        # Reject multiple statements separated by semicolons
        if ";" in cleaned:
            raise ValueError("Multiple SQL statements are not allowed.")

        if _FORBIDDEN_SQL_PATTERN.search(cleaned):
            raise ValueError("Mutating or administrative SQL statements are blocked.")

        upper_start = cleaned.lstrip("(").upper()
        if not (upper_start.startswith("SELECT") or upper_start.startswith("WITH")):
            raise ValueError("Only SELECT or CTE (WITH) queries are allowed.")

        sql_without_literals = _strip_sql_literals(cleaned)
        if _LIMIT_CLAUSE_PATTERN.search(sql_without_literals):
            raise ValueError("LIMIT syntax is not valid T-SQL; use TOP (N) instead.")

        return cleaned

    def execute_read_only(self, sql: str, max_rows: int = 100) -> list[dict[str, Any]]:
        """Validate and run a read-only T-SQL query, returning rows as dictionaries."""
        safe_sql = self.validate_read_only_sql(sql)
        wrapped_sql = f"SELECT TOP ({int(max_rows)}) * FROM ({safe_sql}) AS subq"

        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(wrapped_sql)
            columns = [col[0] for col in cursor.description] if cursor.description else []
            return [dict(zip(columns, row, strict=False)) for row in cursor.fetchall()]