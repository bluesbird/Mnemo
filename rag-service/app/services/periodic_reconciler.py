import logging
import threading
from collections.abc import Callable

from app.core.metrics import DEAD_LETTER_MESSAGES
from app.schemas import IndexOperationResponse

logger = logging.getLogger(__name__)


class PeriodicReconciler:
    """Reconciles the index shortly after startup and then at a fixed interval.

    The event consumer dead-letters an event after a few seconds of retries, so a short
    Ollama or Knowledge service outage would otherwise leave the index stale until someone
    repairs it. Drift found here means the event path missed changes, so it is logged as a
    warning, together with the dead-letter queue depth when one is configured.
    """

    def __init__(
        self,
        reconcile: Callable[[], IndexOperationResponse],
        interval_seconds: float,
        initial_delay_seconds: float,
        dead_letter_depth: Callable[[], int] | None = None,
    ) -> None:
        if interval_seconds <= 0:
            raise ValueError("interval_seconds must be positive")
        self._reconcile = reconcile
        self._interval = interval_seconds
        self._initial_delay = max(0.0, initial_delay_seconds)
        self._dead_letter_depth = dead_letter_depth
        self._last_reported_depth = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="index-reconciler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            # A reconcile in progress finishes in the background; the thread is a daemon.
            self._thread.join(timeout=10)

    def _run(self) -> None:
        if self._stop.wait(self._initial_delay):
            return
        while True:
            self.run_once()
            if self._stop.wait(self._interval):
                return

    def run_once(self) -> None:
        self._reconcile_index()
        self._report_dead_letters()

    def _reconcile_index(self) -> None:
        try:
            result = self._reconcile()
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Periodic index reconciliation failed (%s); retrying in %.0fs",
                type(exc).__name__,
                self._interval,
            )
            return
        if result.indexed_note_ids or result.deleted_note_ids:
            logger.warning(
                "Periodic reconciliation repaired index drift: indexed=%s deleted=%s",
                result.indexed_note_ids,
                result.deleted_note_ids,
            )
        else:
            logger.info(
                "Periodic reconciliation found no drift (%s notes)", result.total_knowledge_notes
            )

    def _report_dead_letters(self) -> None:
        if self._dead_letter_depth is None:
            return
        try:
            depth = self._dead_letter_depth()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not read dead-letter queue depth (%s)", type(exc).__name__)
            return
        DEAD_LETTER_MESSAGES.set(depth)
        # Warn when the depth changes, not on every tick, so a known backlog does not flood the log.
        if depth > 0 and depth != self._last_reported_depth:
            logger.warning(
                "%s message(s) in the dead-letter queue; the index has been reconciled, "
                "but inspect and purge the queue once the cause is fixed",
                depth,
            )
        self._last_reported_depth = depth
