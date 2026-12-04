from __future__ import annotations

import httpx

from sql_llm.config import Settings, get_settings


class OpenAICompatibleClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def chat(self, system_prompt: str, user_prompt: str, temperature: float = 0.1) -> str:
        base_url = self._settings.llm_base_url.rstrip("/")
        v1_url = base_url if base_url.endswith("/v1") else f"{base_url}/v1"
        url = f"{v1_url}/chat/completions"

        headers = {
            "Authorization": f"Bearer {self._settings.llm_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._settings.llm_model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        with httpx.Client(timeout=self._settings.llm_timeout) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()

        return data["choices"][0]["message"]["content"].strip()