import json

import httpx

from app.clients.chat_client import ChatClient
from app.core.config import Settings
from app.schemas import ChatHistoryMessage

NO_CHAT_HISTORY = "There isn't any earlier chat to summarize yet."

_ROUTING_INSTRUCTION = (
    "Choose the source needed to answer the CURRENT request, in any language.\n"
    "notes: information from saved notes or documents. Use this for topic questions, "
    "factual follow-ups, and summaries of a note/document.\n"
    "conversation: a recap of the messages exchanged between the user and assistant "
    "in this chat session, not a summary of a document.\n"
    "Choose notes unless the request is about reviewing the conversation itself. "
    "Return only the source label.\n"
    "Example: 'Give me the key points from my meeting document' -> notes.\n"
    "Example: 'What were the key points of our exchange?' -> conversation."
)

_SUMMARY_INSTRUCTION = (
    "Summarize conversations for the user. Return a finished user-facing summary, "
    "never a plan, explanation, or description of the summarization process. Use the "
    "current request's language and format; default to one short paragraph. Merge the "
    "previous summary with the additional transcript in chronological order, preserving "
    "earlier important topics and decisions. Attribute claims to their speakers; "
    "assistant statements are not automatically verified facts. Use only the supplied "
    "information. Return only the summary."
)

_COMPLETION_INSTRUCTION = "\n\nWrite the complete summary for the user."


def is_chat_summary_request(client: ChatClient, question: str) -> bool:
    messages = [
        {"role": "system", "content": _ROUTING_INSTRUCTION},
        {"role": "user", "content": question},
    ]
    intent = client.complete(messages, choices=["notes", "conversation"]).strip()
    if intent not in {"conversation", "notes"}:
        raise httpx.DecodingError("The chat provider returned an invalid request intent.")
    return intent == "conversation"


def _truncate_utf8(text: str, max_bytes: int) -> str:
    """Longest prefix of text within max_bytes; never splits a character."""
    return text.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")


def _recent_tail(transcript: str, max_bytes: int) -> str:
    """Most recent part of the transcript within max_bytes, starting at a message when possible.

    Message contents are JSON-encoded, so a raw newline only ever separates two messages.
    """
    encoded = transcript.encode("utf-8")
    if len(encoded) <= max_bytes:
        return transcript
    tail = encoded[-max_bytes:].decode("utf-8", errors="ignore")
    boundary = tail.find("\n")
    return tail[boundary + 1:] if boundary != -1 else tail


def _summary_messages(question: str, previous_summary: str, segment: str) -> list[dict[str, str]]:
    header = (
        f"User's request: {json.dumps(question, ensure_ascii=False)}\n\n"
        f"Previous summary: {previous_summary}\n\n"
        "Additional conversation transcript:\n"
    )
    return [
        {"role": "system", "content": _SUMMARY_INSTRUCTION},
        {"role": "user", "content": header + segment + _COMPLETION_INSTRUCTION},
    ]


def summarize_chat(
    client: ChatClient,
    settings: Settings,
    question: str,
    history: list[ChatHistoryMessage],
) -> str:
    """Rolling summary of the chat in at most settings.chat_summary_max_calls model calls.

    Each call gets the next transcript segment plus the previous summary. If the whole
    transcript does not fit into that many calls, only its most recent part is summarized,
    so the cost of one request is bounded no matter how long the submitted history is.
    """
    if not history:
        return NO_CHAT_HISTORY

    transcript = "\n".join(
        f"{message.role}: {json.dumps(message.content, ensure_ascii=False)}"
        for message in history
    )
    # The previous summary is carried into the next prompt capped at this many bytes, so
    # every call has the same fixed overhead and the segment budget below is exact.
    summary_reserve = 4 * settings.chat_num_predict
    overhead = sum(
        len(message["content"].encode("utf-8"))
        for message in _summary_messages(question, "x" * summary_reserve, "")
    )
    # UTF-8 bytes conservatively bound input tokens for the Qwen byte-level
    # tokenizers. Reserve context for generation and message framing too.
    segment_budget = settings.chat_num_ctx - settings.chat_num_predict - 128 - overhead
    if segment_budget < 4:
        raise RuntimeError(
            "Chat summary context is too small. Increase RAG_CHAT_NUM_CTX "
            "or reduce RAG_CHAT_NUM_PREDICT."
        )
    # A segment can lose up to 3 bytes at a split character, so each call consumes at
    # least segment_budget - 3 bytes; this tail is therefore consumed within the call limit.
    max_calls = settings.chat_summary_max_calls
    transcript = _recent_tail(transcript, max_calls * (segment_budget - 3))

    summary = ""
    for _ in range(max_calls):
        previous = _truncate_utf8(json.dumps(summary, ensure_ascii=False), summary_reserve)
        segment = _truncate_utf8(transcript, segment_budget)
        # Advance only by decoded characters; retain any split Unicode character.
        transcript = transcript[len(segment):]
        summary = client.complete(_summary_messages(question, previous, segment))
        if not transcript:
            return summary
    raise RuntimeError("Chat summary exceeded its model call limit.")
