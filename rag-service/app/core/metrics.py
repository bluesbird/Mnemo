"""Prometheus metrics beyond HTTP, served on RAG_METRICS_PORT with the HTTP metrics.

The AI metric names follow the OpenTelemetry GenAI conventions that Spring AI
uses in the Knowledge service, so dashboards can add up both services' Groq usage.
Ollama (local development only) is not measured.
"""

from prometheus_client import Counter, Gauge, Histogram

AI_OPERATION = Histogram(
    "gen_ai_client_operation_seconds",
    "Duration of chat model calls; error is 'none' on success.",
    ["gen_ai_system", "gen_ai_operation_name", "error"],
    buckets=(0.25, 0.5, 1, 2.5, 5, 10, 30, 60),
)
AI_TOKENS = Counter(
    "gen_ai_client_token_usage",
    "Tokens sent to (input) and received from (output) the chat model.",
    ["gen_ai_system", "gen_ai_token_type"],
)
DEAD_LETTER_MESSAGES = Gauge(
    "rag_dead_letter_messages",
    "Messages in the note-events dead-letter queue, read at each periodic reconciliation.",
)
