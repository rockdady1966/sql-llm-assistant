# sql-llm-assistant

Local Text-to-SQL assistant targeting Microsoft SQL Server (`WideWorldImporters`) via an OpenAI-compatible endpoint (`qwen2.5-coder:7b` on Ollama), with read-only T-SQL validation, `LIMIT` rejection, few-shot prompt injection, and a single repair retry loop.

## Local Setup

1. Create and activate a Python 3.12 virtual environment and install dependencies:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -e ".[dev]"