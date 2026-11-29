import json
import time

import httpx

from app.clients.chat_client import grounded_answer
from app.core.config import Settings
from app.core.metrics import AI_OPERATION, AI_TOKENS
from app.schemas import ChatHistoryMessage


class GroqClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = httpx.Client(
            base_url=settings.groq_base_url,
            headers={"Authorization": f"Bearer {settings.groq_api_key.get_secret_value()}"},
            timeout=settings.chat_timeout_seconds,
        )

    def chat_answer(
        self,
        question: str,
        context: str,
        history: list[ChatHistoryMessage] | None = None,
    ) -> str:
        return grounded_answer(self, "Groq", question, context, history)

    def complete(
        self, messages: list[dict[str, str]], *, choices: list[str] | None = None,
    ) -> str:
        start = time.perf_counter()
        error = "none"
        try:
            return self._complete(messages, choices)
        except httpx.HTTPStatusError as exc:
            error = f"http_{exc.response.status_code}"  # e.g. http_429 when the quota is used up
            raise
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            AI_OPERATION.labels("groq", "chat", error).observe(time.perf_counter() - start)

    def _complete(self, messages: list[dict[str, str]], choices: list[str] | None) -> str:
        if choices:
            messages = [
                *messages,
                {
                    "role": "system",
                    "content": 'Return a JSON object with an "answer" string, one of: '
                    + json.dumps(choices),
                },
            ]
        response = self._client.post(
            "chat/completions",
            json={
                "model": self._settings.groq_model,
                "messages": messages,
                "temperature": 0 if choices else self._settings.chat_temperature,
                "max_completion_tokens": 32 if choices else self._settings.chat_num_predict,
                "reasoning_effort": "none",
                "stream": False,
                **({"response_format": {"type": "json_object"}} if choices else {}),
            },
        )
        response.raise_for_status()
        try:
            data = response.json()
        except json.JSONDecodeError as exc:
            raise httpx.DecodingError("Groq returned invalid JSON.", request=response.request) from exc
        usage = data.get("usage") if isinstance(data, dict) else None
        if isinstance(usage, dict):
            for token_type, key in (("input", "prompt_tokens"), ("output", "completion_tokens")):
                if isinstance(usage.get(key), int):
                    AI_TOKENS.labels("groq", token_type).inc(usage[key])
        returned_choices = data.get("choices") if isinstance(data, dict) else None
        choice = returned_choices[0] if isinstance(returned_choices, list) and returned_choices else None
        if not isinstance(choice, dict) or choice.get("finish_reason") != "stop":
            raise httpx.DecodingError("Groq returned an incomplete answer.", request=response.request)
        message = choice.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise httpx.DecodingError("Groq returned an empty answer.", request=response.request)
        if choices:
            try:
                result = json.loads(content)
            except json.JSONDecodeError as exc:
                raise httpx.DecodingError("Groq returned invalid JSON.", request=response.request) from exc
            content = result.get("answer") if isinstance(result, dict) else None
            if not isinstance(content, str) or content not in choices:
                raise httpx.DecodingError("Groq returned an invalid choice.", request=response.request)
        return content.strip()
