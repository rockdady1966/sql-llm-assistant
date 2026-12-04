from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # SQL Server settings
    sql_server: str = "localhost"
    sql_database: str = "master"
    sql_driver: str = "ODBC Driver 18 for SQL Server"
    sql_trusted_connection: bool = True
    sql_username: str | None = None
    sql_password: str | None = None
    sql_trust_server_certificate: bool = True
    sql_query_timeout: int = 30

    # OpenAI-compatible LLM endpoint (e.g., Ollama)
    llm_base_url: str = "http://localhost:11434/v1"
    llm_api_key: str = "ollama"
    llm_model: str = "qwen2.5-coder:7b"
    llm_timeout: float = 120.0

    def build_odbc_connection_string(self) -> str:
        parts = [
            f"DRIVER={{{self.sql_driver}}}",
            f"SERVER={self.sql_server}",
            f"DATABASE={self.sql_database}",
        ]
        if self.sql_trusted_connection and not self.sql_username:
            parts.append("Trusted_Connection=yes")
        else:
            if self.sql_username:
                parts.append(f"UID={self.sql_username}")
            if self.sql_password:
                parts.append(f"PWD={self.sql_password}")
        if self.sql_trust_server_certificate:
            parts.append("TrustServerCertificate=yes")
        return ";".join(parts) + ";"


@lru_cache
def get_settings() -> Settings:
    return Settings()