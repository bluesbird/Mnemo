import json

import httpx
import pytest
from pydantic import ValidationError

from app.clients.groq_client import GroqClient
from app.clients.ollama_client import OllamaClient
from app.core.config import Settings
from app.schemas import ChatHistoryMessage


def settings():
    return Settings(chat_provider="groq", groq_api_key="test-key-not-a-real-secret")


def mock_client(handler):
    client = GroqClient(settings())
    client._client.close()
    client._client = httpx.Client(
        base_url="https://api.groq.com/openai/v1/",
        headers={"Authorization": "Bearer test-key-not-a-real-secret"},
        transport=httpx.MockTransport(handler),
    )
    return client


def test_groq_request_and_answer():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={
            "choices": [{"finish_reason": "stop", "message": {"content": " Answer. "}}],
        })

    client = mock_client(handler)
    history = [ChatHistoryMessage(role="user", content="Earlier question")]
    assert client.chat_answer("question", "retrieved text", history) == "Answer."
    assert str(requests[0].url) == "https://api.groq.com/openai/v1/chat/completions"
    assert requests[0].headers["Authorization"] == "Bearer test-key-not-a-real-secret"
    payload = json.loads(requests[0].content)
    assert payload["model"] == "qwen/qwen3.8-27b"
    assert payload["max_completion_tokens"] == 256
    assert payload["reasoning_effort"] == "none"
    assert payload["messages"][1] == {
        "role": "user",
        "content": "Earlier question",
    }
    assert payload["messages"][2] == {
        "role": "user",
        "content": "NOTES:\nretrieved text\n\nQUESTION: question",
    }
    assert "options" not in payload
    assert "think" not in payload


def test_groq_rejects_repeated_unsupported_numeric_claims(monkeypatch):
    client = GroqClient(Settings(groq_api_key="key"))
    responses = iter(["Version 2.0 is irrelevant.", "Model 2.1 is separate."])
    monkeypatch.setattr(client, "complete", lambda *_args, **_kwargs: next(responses))

    with pytest.raises(RuntimeError, match="unsupported numeric claims"):
        client.chat_answer("Question", "The 2017 paper introduced the Transformer.")


def test_completion_sends_supplied_messages_without_note_context():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={
            "choices": [{"finish_reason": "stop", "message": {"content": "Summary."}}],
        })

    messages = [
        {"role": "system", "content": "Summarize the transcript."},
        {"role": "user", "content": "Earlier question"},
    ]
    assert mock_client(handler).complete(messages) == "Summary."

    payload = json.loads(requests[0].content)
    assert payload["messages"] == messages


def test_routing_uses_json_mode_and_validates_choice_without_mutating_messages():
    requests = []

    def handler(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={
            "choices": [{"finish_reason": "stop", "message": {"content": '{"answer":"conversation"}'}}],
        })

    messages = [{"role": "user", "content": "Recap the chat"}]
    result = mock_client(handler).complete(messages, choices=["notes", "conversation"])

    assert result == "conversation"
    assert len(messages) == 1
    assert requests[0]["response_format"] == {"type": "json_object"}
    assert requests[0]["max_completion_tokens"] == 32
    assert requests[0]["temperature"] == 0


@pytest.mark.parametrize("content", [
    "not json", "[]", "{}", '{"answer":"maybe"}', '{"answer":null}',
])
def test_invalid_routing_output_is_an_upstream_error(content):
    client = mock_client(lambda _: httpx.Response(200, json={
        "choices": [{"finish_reason": "stop", "message": {"content": content}}],
    }))
    with pytest.raises(httpx.DecodingError):
        client.complete([{"role": "user", "content": "Recap"}], choices=["notes", "conversation"])


@pytest.mark.parametrize("choices", [
    [],
    [{"finish_reason": "length", "message": {"content": "Partial answer"}}],
    [{"finish_reason": "stop", "message": {"content": ""}}],
    [{"finish_reason": "stop", "message": {"content": None}}],
    [{"finish_reason": "stop", "message": {"content": " "}}],
    [{"finish_reason": "stop"}],
])
def test_empty_or_incomplete_answers_are_errors(choices):
    client = mock_client(lambda _: httpx.Response(200, json={"choices": choices}))
    with pytest.raises(httpx.DecodingError):
        client.chat_answer("question", "context")


@pytest.mark.parametrize("status", [401, 429, 500])
def test_provider_errors_are_not_hidden_or_retried(status):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(status, json={"error": {"message": "provider error"}})

    client = mock_client(handler)
    with pytest.raises(httpx.HTTPStatusError):
        client.chat_answer("question", "context")
    assert len(requests) == 1


def test_no_context_does_not_call_groq():
    def fail(_):
        pytest.fail("No request expected")

    assert "don't know" in mock_client(fail).chat_answer("question", "")


def test_invalid_json_is_an_upstream_error():
    client = mock_client(lambda _: httpx.Response(200, text="not json"))
    with pytest.raises(httpx.DecodingError):
        client.chat_answer("question", "context")


def test_local_defaults_and_secret_validation():
    assert Settings().chat_provider == "ollama"
    with pytest.raises(ValidationError, match="RAG_GROQ_API_KEY is required"):
        Settings(chat_provider="groq")
    with pytest.raises(ValidationError):
        Settings(chat_provider="unknown")
    assert "test-key-not-a-real-secret" not in repr(settings())


def test_embeddings_remain_on_ollama_with_groq_selected():
    assert settings().indexing_version == Settings().indexing_version
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"embeddings": [[1.0, 0.0]]})

    client = OllamaClient(settings())
    client._client.close()
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    assert client.embed_query("question") == [1.0, 0.0]
    assert requests[0].url.path == "/api/embed"
    assert json.loads(requests[0].content)["model"] == "qwen3-embedding:0.6b"
    assert "Authorization" not in requests[0].headers


def test_provider_url_and_timeouts_come_from_settings():
    configured = Settings(
        groq_api_key="key", groq_base_url="https://proxy.example/v1/", chat_timeout_seconds=12
    )

    groq = GroqClient(configured)
    ollama = OllamaClient(configured)

    assert str(groq._client.base_url) == "https://proxy.example/v1/"
    assert groq._client.timeout.read == 12
    assert ollama._client.timeout.read == 12


def metric(name, **labels):
    from prometheus_client import REGISTRY

    return REGISTRY.get_sample_value(name, labels) or 0.0


def test_groq_calls_and_tokens_are_measured():
    ok = {"gen_ai_system": "groq", "gen_ai_operation_name": "chat", "error": "none"}
    calls = metric("gen_ai_client_operation_seconds_count", **ok)
    tokens_in = metric("gen_ai_client_token_usage_total", gen_ai_system="groq", gen_ai_token_type="input")
    tokens_out = metric("gen_ai_client_token_usage_total", gen_ai_system="groq", gen_ai_token_type="output")

    client = mock_client(lambda request: httpx.Response(200, json={
        "choices": [{"finish_reason": "stop", "message": {"content": "Answer."}}],
        "usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150},
    }))
    assert client.complete([{"role": "user", "content": "question"}]) == "Answer."

    assert metric("gen_ai_client_operation_seconds_count", **ok) == calls + 1
    assert metric("gen_ai_client_token_usage_total", gen_ai_system="groq", gen_ai_token_type="input") == tokens_in + 120
    assert metric("gen_ai_client_token_usage_total", gen_ai_system="groq", gen_ai_token_type="output") == tokens_out + 30


def test_failed_groq_calls_are_measured_by_cause():
    quota = {"gen_ai_system": "groq", "gen_ai_operation_name": "chat", "error": "http_429"}
    before = metric("gen_ai_client_operation_seconds_count", **quota)

    client = mock_client(lambda request: httpx.Response(429, json={"error": "rate limited"}))
    with pytest.raises(httpx.HTTPStatusError):
        client.complete([{"role": "user", "content": "question"}])

    assert metric("gen_ai_client_operation_seconds_count", **quota) == before + 1
