"""Run blocking service calls on a QThreadPool and deliver results on the Qt main thread."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PyQt5.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal, pyqtSlot


class WorkerSignals(QObject):
    result = pyqtSignal(object)
    error = pyqtSignal(object)
    done = pyqtSignal()


class Worker(QRunnable):
    def __init__(self, fn: Callable[..., Any], args: tuple, kwargs: dict, signals: WorkerSignals):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs
        self.signals = signals

    def run(self) -> None:
        try:
            try:
                value = self._fn(*self._args, **self._kwargs)
            except Exception as exc:  # surfaced to the caller via on_error
                self.signals.error.emit(exc)
            else:
                self.signals.result.emit(value)
        except RuntimeError:
            pass  # Qt shut down while the task was running; nobody is listening
        finally:
            try:
                self.signals.done.emit()
            except RuntimeError:
                pass


class _Callbacks(QObject):
    """Lives in the main thread, so the signal connections are queued across threads."""

    def __init__(
        self,
        on_result: Callable[[Any], None] | None,
        on_error: Callable[[Exception], None] | None,
        on_done: Callable[[], None] | None,
        cleanup: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self._on_result = on_result
        self._on_error = on_error
        self._on_done = on_done
        self._cleanup = cleanup

    @pyqtSlot(object)
    def handle_result(self, value: Any) -> None:
        if self._on_result is not None:
            try:
                self._on_result(value)
            except RuntimeError:
                pass  # page was rebuilt (theme switch) while the task was in flight

    @pyqtSlot(object)
    def handle_error(self, exc: Exception) -> None:
        if self._on_error is not None:
            try:
                self._on_error(exc)
            except RuntimeError:
                pass

    @pyqtSlot()
    def handle_done(self) -> None:
        if self._on_done is not None:
            self._on_done()
        if self._cleanup is not None:
            self._cleanup()


# Strong references keep the Python wrappers alive while the pool thread runs.
_ACTIVE: set[tuple[Worker, WorkerSignals, _Callbacks]] = set()


def run_task(
    fn: Callable[..., Any],
    *args: Any,
    on_result: Callable[[Any], None] | None = None,
    on_error: Callable[[Exception], None] | None = None,
    on_done: Callable[[], None] | None = None,
    **kwargs: Any,
) -> Worker:
    """Execute ``fn`` on the global QThreadPool; callbacks run on the GUI thread."""
    signals = WorkerSignals()
    entry: tuple = ()
    callbacks = _Callbacks(on_result, on_error, on_done, cleanup=lambda: _ACTIVE.discard(entry))
    signals.result.connect(callbacks.handle_result)
    signals.error.connect(callbacks.handle_error)
    signals.done.connect(callbacks.handle_done)
    worker = Worker(fn, args, kwargs, signals)
    entry = (worker, signals, callbacks)
    _ACTIVE.add(entry)
    QThreadPool.globalInstance().start(worker)
    return worker
