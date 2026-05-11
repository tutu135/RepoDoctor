from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class LLMConfigurationError(RuntimeError):
    pass


class LLMRequestError(RuntimeError):
    pass


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    api_key: str
    model: str
    temperature: float = 0.2
    timeout: int = 120

    @classmethod
    def from_env(cls) -> "LLMConfig":
        base_url = os.getenv("REPO_DOCTOR_LLM_BASE_URL", "").strip()
        api_key = os.getenv("REPO_DOCTOR_LLM_API_KEY", "").strip()
        model = os.getenv("REPO_DOCTOR_LLM_MODEL", "").strip()

        if not base_url:
            raise LLMConfigurationError("Missing REPO_DOCTOR_LLM_BASE_URL.")
        if not api_key or api_key == "your_api_key_here":
            raise LLMConfigurationError("Missing REPO_DOCTOR_LLM_API_KEY.")
        if not model:
            raise LLMConfigurationError("Missing REPO_DOCTOR_LLM_MODEL.")

        temperature = float(os.getenv("REPO_DOCTOR_LLM_TEMPERATURE", "0.2"))
        timeout = int(os.getenv("REPO_DOCTOR_LLM_TIMEOUT", "120"))

        return cls(
            base_url=base_url.rstrip("/"),
            api_key=api_key,
            model=model,
            temperature=temperature,
            timeout=timeout,
        )


@dataclass(frozen=True)
class LLMResponse:
    content: str
    usage: dict[str, Any]
    raw: dict[str, Any]


class OpenAICompatibleLLMClient:
    def __init__(self, config: LLMConfig) -> None:
        self.config = config

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature if temperature is None else temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        request = Request(
            url=self._chat_completions_url(),
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.config.timeout) as response:
                response_data = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise LLMRequestError(f"LLM HTTP {exc.code}: {detail}") from exc
        except URLError as exc:
            raise LLMRequestError(f"LLM request failed: {exc.reason}") from exc
        except json.JSONDecodeError as exc:
            raise LLMRequestError("LLM returned invalid JSON.") from exc

        content = _extract_content(response_data)
        usage = response_data.get("usage") or {}
        return LLMResponse(content=content, usage=usage, raw=response_data)

    def _chat_completions_url(self) -> str:
        if self.config.base_url.endswith("/chat/completions"):
            return self.config.base_url
        return f"{self.config.base_url}/chat/completions"


def build_default_llm_client() -> OpenAICompatibleLLMClient:
    return OpenAICompatibleLLMClient(LLMConfig.from_env())


def _extract_content(response_data: dict[str, Any]) -> str:
    choices = response_data.get("choices") or []
    if not choices:
        raise LLMRequestError("LLM response did not include choices.")

    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        text_parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text_parts.append(str(item.get("text", "")))
        return "\n".join(part for part in text_parts if part)

    raise LLMRequestError("LLM response did not include text content.")

