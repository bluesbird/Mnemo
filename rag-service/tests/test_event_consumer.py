import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.config import Settings
from app.messaging.consumer import NoteEventConsumer


def note_event(note_id: int) -> bytes:
    return json.dumps({
        "schema_version": 1,
        "event_id": "d791fcee-26ce-4a88-a1c1-1548f9a0dc44",
        "event_type": "NoteUpdated",
        "occurred_at": "2026-01-01T12:00:00Z",
        "note_id": note_id,
    }).encode()


def rebuild_event(note_id=None) -> bytes:
    return json.dumps({
        "schema_version": 1,
        "event_id": "0c8a0dfb-14aa-44fa-aab3-8269a8dc92b0",
        "event_type": "IndexRebuildRequested",
        "occurred_at": "2026-01-01T12:00:00Z",
        "note_id": note_id,
    }).encode()


@pytest.mark.parametrize(
    ("body", "delivery_tag", "expected_handler", "expected_args"),
    [
        (note_event(42), 7, "note", (42,)),
        (rebuild_event(), 8, "rebuild", ()),
    ],
)
def test_supported_events_invoke_handler_and_acknowledge(body, delivery_tag, expected_handler, expected_args):
    note_handler = Mock()
    rebuild_handler = Mock()
    consumer = NoteEventConsumer(Settings(), note_handler, rebuild_handler)
    channel = Mock()
    consumer._on_message(channel, SimpleNamespace(delivery_tag=delivery_tag), None, body)

    expected = note_handler if expected_handler == "note" else rebuild_handler
    unexpected = rebuild_handler if expected_handler == "note" else note_handler
    expected.assert_called_once_with(*expected_args)
    unexpected.assert_not_called()
    channel.basic_ack.assert_called_once_with(delivery_tag=delivery_tag)
    channel.basic_reject.assert_not_called()


def test_invalid_rebuild_event_with_note_id_is_dead_lettered():
    note_handler = Mock()
    rebuild_handler = Mock()
    consumer = NoteEventConsumer(Settings(), note_handler, rebuild_handler)
    channel = Mock()

    consumer._on_message(channel, SimpleNamespace(delivery_tag=9), None, rebuild_event(5))

    note_handler.assert_not_called()
    rebuild_handler.assert_not_called()
    channel.basic_reject.assert_called_once_with(delivery_tag=9, requeue=False)


def no_backoff_settings() -> Settings:
    return Settings(events_max_attempts=3, events_retry_backoff_seconds=0)


def test_handler_failing_every_attempt_is_dead_lettered_without_ack():
    note_handler = Mock(side_effect=RuntimeError("Ollama unavailable"))
    consumer = NoteEventConsumer(no_backoff_settings(), note_handler, Mock())
    channel = Mock()

    consumer._on_message(channel, SimpleNamespace(delivery_tag=11), None, note_event(42))

    assert note_handler.call_count == 3
    channel.basic_reject.assert_called_once_with(delivery_tag=11, requeue=False)
    channel.basic_ack.assert_not_called()


def test_handler_succeeding_on_retry_is_acknowledged():
    note_handler = Mock(side_effect=[RuntimeError("Ollama unavailable"), None])
    consumer = NoteEventConsumer(no_backoff_settings(), note_handler, Mock())
    channel = Mock()

    consumer._on_message(channel, SimpleNamespace(delivery_tag=12), None, note_event(42))

    assert note_handler.call_count == 2
    channel.basic_ack.assert_called_once_with(delivery_tag=12)
    channel.basic_reject.assert_not_called()
