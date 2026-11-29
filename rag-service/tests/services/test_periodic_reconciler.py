import logging
import threading
from unittest.mock import Mock

import pytest

from app.schemas import IndexOperationResponse
from app.services.periodic_reconciler import PeriodicReconciler


def result(indexed=(), deleted=(), skipped=(1,)) -> IndexOperationResponse:
    return IndexOperationResponse(
        indexed_note_ids=list(indexed),
        deleted_note_ids=list(deleted),
        skipped_note_ids=list(skipped),
        total_knowledge_notes=len(indexed) + len(skipped),
    )


def reconciler(reconcile, dead_letter_depth=None, interval=60.0, initial_delay=0.0):
    return PeriodicReconciler(
        reconcile,
        interval_seconds=interval,
        initial_delay_seconds=initial_delay,
        dead_letter_depth=dead_letter_depth,
    )


def test_repaired_drift_is_reported_as_a_warning(caplog):
    caplog.set_level(logging.INFO)
    reconciler(Mock(return_value=result(indexed=[3], deleted=[2]))).run_once()

    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert warnings == ["Periodic reconciliation repaired index drift: indexed=[3] deleted=[2]"]


def test_no_drift_is_logged_quietly(caplog):
    caplog.set_level(logging.INFO)
    reconciler(Mock(return_value=result())).run_once()

    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_failed_reconcile_is_logged_and_does_not_skip_the_dead_letter_check(caplog):
    depth = Mock(return_value=0)
    reconciler(Mock(side_effect=RuntimeError("Ollama down")), dead_letter_depth=depth).run_once()

    assert "Periodic index reconciliation failed (RuntimeError)" in caplog.text
    depth.assert_called_once_with()


def test_dead_letters_are_reported_once_per_change(caplog):
    depths = iter([2, 2, 3, 0, 1])
    periodic = reconciler(Mock(return_value=result()), dead_letter_depth=lambda: next(depths))

    for _ in range(5):
        periodic.run_once()

    reported = [r.getMessage() for r in caplog.records if "dead-letter queue" in r.getMessage()]
    assert [message.split(" ")[0] for message in reported] == ["2", "3", "1"]


def test_unreadable_dead_letter_queue_is_logged_not_raised(caplog):
    reconciler(Mock(return_value=result()), dead_letter_depth=Mock(side_effect=OSError)).run_once()

    assert "Could not read dead-letter queue depth (OSError)" in caplog.text


def test_runs_after_the_initial_delay_and_stops_promptly():
    ran = threading.Event()
    reconcile = Mock(side_effect=lambda: ran.set() or result())
    periodic = reconciler(reconcile, interval=3600.0, initial_delay=0.0)

    periodic.start()
    assert ran.wait(timeout=5)
    periodic.stop()

    assert periodic._thread is not None and not periodic._thread.is_alive()
    reconcile.assert_called_once_with()


def test_stopping_during_the_initial_delay_skips_reconciliation():
    reconcile = Mock(return_value=result())
    periodic = reconciler(reconcile, initial_delay=3600.0)

    periodic.start()
    periodic.stop()

    reconcile.assert_not_called()


@pytest.mark.parametrize("interval", [0, -1])
def test_rejects_non_positive_intervals(interval):
    with pytest.raises(ValueError):
        reconciler(Mock(), interval=interval)


def test_dead_letter_depth_is_exported_as_a_metric():
    from prometheus_client import REGISTRY

    reconciler(Mock(return_value=result()), dead_letter_depth=lambda: 4).run_once()

    assert REGISTRY.get_sample_value("rag_dead_letter_messages") == 4
