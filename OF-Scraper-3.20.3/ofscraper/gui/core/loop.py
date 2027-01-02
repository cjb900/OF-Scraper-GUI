"""The GUI's main loop: run things on the main thread, now or later.

``current()`` is the loop in use. While a Qt application exists that's a thin
layer over Qt's own event loop (``qt_front``), so calls also run inside
dialogs; without one it's ``MainLoop``, plain Python.
"""
from __future__ import annotations

import heapq
import itertools
import logging
import sys
import threading
import time

log = logging.getLogger("shared")

_lock = threading.Lock()
_plain: "MainLoop | None" = None


def on_main_thread() -> bool:
    return threading.current_thread() is threading.main_thread()


def object_gone(obj) -> bool:
    """Whether ``obj`` is a control that was deleted, by Qt or from a plain page."""
    sip = sys.modules.get("PyQt6.sip")
    if sip is not None and isinstance(obj, sip.simplewrapper):
        return sip.isdeleted(obj)
    return getattr(obj, "_w_deleted", False) is True


def report_exception() -> None:
    """An error in a callback: say so and go on, as Qt does with a slot's."""
    try:
        sys.excepthook(*sys.exc_info())
    except Exception:
        log.debug("[GUI] a callback failed", exc_info=True)


class Handle:
    """A call that is still to come."""

    __slots__ = ("fn", "cancelled")

    def __init__(self, fn):
        self.fn = fn
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True
        self.fn = None

    def run(self) -> None:
        fn = self.fn
        if self.cancelled or fn is None:
            return
        self.fn = None
        if object_gone(getattr(fn, "__self__", None)):
            return  # as Qt's own timers do
        try:
            fn()
        except Exception:
            report_exception()


class MainLoop:
    """A plain main loop. ``post`` and ``call_later`` work from any thread."""

    def __init__(self):
        # a signal handler can post while this thread holds the lock
        self._cond = threading.Condition(threading.RLock())
        self._heap: list = []
        self._order = itertools.count()
        self._quit = False
        self._at_quit: list = []

    def post(self, fn) -> Handle:
        return self.call_later(0, fn)

    def call_later(self, ms: float, fn) -> Handle:
        handle = Handle(fn)
        when = time.monotonic() + max(0.0, ms) / 1000
        with self._cond:
            heapq.heappush(self._heap, (when, next(self._order), handle))
            self._cond.notify_all()
        return handle

    def _take_due(self) -> list:
        now = time.monotonic()
        due = []
        with self._cond:
            while self._heap and self._heap[0][0] <= now:
                due.append(heapq.heappop(self._heap)[2])
        return due

    def run_pending(self) -> int:
        """Run what is due now; what those calls post waits for the next time."""
        due = self._take_due()
        for handle in due:
            handle.run()
        return len(due)

    def nested(self) -> _Nested:
        return _Nested(self)

    def run(self) -> None:
        """Run until ``quit``."""
        self.run_while(lambda: True)
        self._quit = False
        at_quit, self._at_quit = self._at_quit, []
        for fn in at_quit:
            Handle(fn).run()

    def on_quit(self, fn) -> None:
        self._at_quit.append(fn)

    def run_while(self, going) -> None:
        """Run while ``going()``, and no longer than until ``quit``."""
        while going():
            with self._cond:
                if self._quit:
                    return
                wait = self._heap[0][0] - time.monotonic() if self._heap else None
                if wait is None or wait > 0:
                    # never for long: Python runs signal handlers between waits
                    self._cond.wait(0.25 if wait is None else min(wait, 0.25))
            self.run_pending()

    def quit(self) -> None:
        with self._cond:
            self._quit = True
            self._cond.notify_all()


class _Nested:
    """Waiting inside a call (an open dialog) while everything else goes on."""

    def __init__(self, loop: MainLoop):
        self._loop = loop
        self._done = False

    def exec(self) -> None:
        self._loop.run_while(lambda: not self._done)

    def quit(self) -> None:
        self._done = True
        self._loop.post(lambda: None)  # wakes the loop


def current():
    """The loop in use (see the top of this file)."""
    qt_core = sys.modules.get("PyQt6.QtCore")
    if qt_core is not None and qt_core.QCoreApplication.instance() is not None:
        from ofscraper.gui.core import qt_front

        return qt_front.loop()
    global _plain
    with _lock:
        if _plain is None:
            _plain = MainLoop()
        return _plain


def post(fn):
    """Run ``fn`` on the main thread soon."""
    return current().post(fn)


def call_later(ms: float, fn):
    """Run ``fn`` on the main thread in ``ms`` milliseconds."""
    return current().call_later(ms, fn)


def nested():
    """Something to wait on inside a call: ``exec()`` returns after ``quit()``."""
    return current().nested()


def on_quit(fn) -> None:
    """Run ``fn`` when the GUI closes."""
    current().on_quit(fn)


class Timer:
    """Calls ``fn`` on the main thread every ``ms`` milliseconds until stopped,
    or only the first time (``once``; starting it again starts the wait again)."""

    def __init__(self, ms: float, fn, once: bool = False):
        self._once = once
        self._ms = max(1, int(ms))
        self._fn = fn
        self._next = None

    def interval(self) -> int:
        return self._ms

    def isActive(self) -> bool:
        return self._next is not None

    def start(self) -> None:
        self.stop()
        self._next = call_later(self._ms, self._tick)

    def stop(self) -> None:
        handle, self._next = self._next, None
        if handle is not None:
            handle.cancel()

    def _tick(self) -> None:
        if object_gone(getattr(self._fn, "__self__", None)):
            self._next = None
            return
        # the next one first, so a callback can stop the timer
        self._next = None if self._once else call_later(self._ms, self._tick)
        self._fn()
