"""Signals without PyQt6, used the way ``pyqtSignal`` is.

    class Hub:
        changed = Signal(str)

    hub.changed.connect(slot); hub.changed.emit("x")

What carries over from Qt: a slot runs on the main thread, whichever thread
emits (at once when that is the main thread, otherwise queued); a slot may
take fewer arguments than the signal has; an object whose method is connected
isn't kept alive by it; and a slot that fails doesn't stop the others.
"""
from __future__ import annotations

import inspect
import sys
import threading
import weakref

from ofscraper.gui.core import loop as _loop


def _positional_room(slot) -> int | None:
    """How many positional arguments ``slot`` takes; None = any number."""
    try:
        params = inspect.signature(slot).parameters.values()
    except (TypeError, ValueError):  # some built-in functions don't say
        return None
    if any(p.kind is p.VAR_POSITIONAL for p in params):
        return None
    return sum(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) for p in params)


def _qt_object_gone(obj) -> bool:
    """Whether ``obj`` is a PyQt6 object Qt has already deleted."""
    sip = sys.modules.get("PyQt6.sip")
    try:
        return sip is not None and isinstance(obj, sip.simplewrapper) and sip.isdeleted(obj)
    except Exception:
        return False


class _Connection:
    __slots__ = ("_ref", "_slot", "_room", "mode", "active")

    def __init__(self, slot, mode):
        self.mode = mode
        self.active = True
        self._room = _positional_room(slot)
        self._ref = self._slot = None
        if inspect.ismethod(slot):
            try:
                self._ref = weakref.WeakMethod(slot)
                return
            except TypeError:  # the object can't be weakly referenced
                pass
        self._slot = slot

    def slot(self):
        """The function to call, or None when its object is gone."""
        slot = self._ref() if self._ref is not None else self._slot
        if slot is None or _qt_object_gone(getattr(slot, "__self__", None)):
            return None
        return slot

    def call(self, args) -> None:
        slot = self.slot() if self.active else None
        if slot is None:
            return
        try:
            slot(*(args if self._room is None else args[: self._room]))
        except Exception:
            _loop.report_exception()


class BoundSignal:
    """One object's signal."""

    def __init__(self, name: str, types: tuple):
        self.name = name
        self.types = types
        self._lock = threading.RLock()
        self._connections: list[_Connection] = []

    def __repr__(self):
        return f"<signal {self.name}>"

    def connect(self, slot, mode=None) -> _Connection:
        """Call ``slot`` on every emit. ``mode`` is for the exceptions:
        "direct" (on the emitting thread, at once) or "queued" (always later);
        Qt's own connection types are understood as well."""
        if isinstance(slot, BoundSignal):
            slot = slot.emit
        if not callable(slot):
            raise TypeError(f"{self.name}: can't connect {type(slot).__name__}, it isn't callable")
        kind = str(getattr(mode, "name", mode) or "").lower()
        kind = next((k for k in ("direct", "queued") if kind.startswith(k)), "")
        connection = _Connection(slot, kind)
        with self._lock:
            self._connections = [c for c in self._connections if c.slot() is not None]
            self._connections.append(connection)
        return connection

    def disconnect(self, slot=None) -> None:
        """Forget ``slot`` (or a connection ``connect`` returned, or all)."""
        if isinstance(slot, BoundSignal):
            slot = slot.emit
        with self._lock:
            if slot is None:
                gone = list(self._connections)
            else:
                gone = [c for c in self._connections if c is slot or c.slot() == slot]
            if not gone:
                raise TypeError(f"{self.name}: that slot isn't connected")
            for connection in gone:
                connection.active = False
            self._connections = [c for c in self._connections if c.active]

    def emit(self, *args) -> None:
        if len(args) != len(self.types):
            raise TypeError(f"{self.name} has {len(self.types)} argument(s), {len(args)} given")
        # as Qt does: a whole number sent as a float arrives as one
        args = tuple(t(a) if t in (float, bool) else a for t, a in zip(self.types, args))
        with self._lock:
            connections = list(self._connections)
        here = _loop.on_main_thread()
        for connection in connections:
            if connection.mode == "direct" or (here and connection.mode != "queued"):
                connection.call(args)
            else:
                _loop.post(lambda c=connection: c.call(args))


class Signal:
    """Declares a signal in a class; each instance gets its own."""

    def __init__(self, *types):
        self.types = types
        self.name = "signal"
        self._key = ""

    def __set_name__(self, owner, name):
        self.name = name
        self._key = f"_signal_{name}"

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        bound = obj.__dict__.get(self._key)
        if bound is None:
            # setdefault: two threads asking first get the same one
            bound = obj.__dict__.setdefault(self._key, BoundSignal(self.name, self.types))
        return bound
