"""Creators named on the command line (``ofscraper --gui -u name1,name2``).

While there are any, the GUI loads only these creators instead of the whole
subscription list. They're read once at start-up: the run's ``usernames``
change later in the session (each scrape sets them to the creators it was
given). ``-u ALL`` names no one, so the full list loads as before. The
Load All Subscriptions button calls ``clear()``.
"""
from __future__ import annotations

import threading

_lock = threading.Lock()
_names: list[str] = []
# names the last fetch didn't find (set by the model-list worker)
_unmatched: list[str] = []


def parse(raw) -> list[str]:
    """Names from a ``usernames`` value: lowercase, in order, without
    duplicates or blanks; [] when it holds ALL."""
    items = raw if isinstance(raw, (list, tuple, set)) else [raw] if raw else []
    out: list[str] = []
    for item in items:
        for name in str(item).split(","):
            name = name.strip()
            if not name:
                continue
            if name.upper() == "ALL":
                return []
            name = name.lower()
            if name not in out:
                out.append(name)
    return out


def capture(args=None) -> list[str]:
    """Read the -u names from the run's arguments (call once, at launch)."""
    if args is None:
        try:
            import ofscraper.utils.args.accessors.read as read_args

            args = read_args.retriveArgs()
        except Exception:
            args = None
    names = parse(getattr(args, "usernames", None))
    set_names(names)
    return names


def set_names(names) -> None:
    global _names, _unmatched
    with _lock:
        _names = list(names or [])
        _unmatched = []


def names() -> list[str]:
    with _lock:
        return list(_names)


def active() -> bool:
    with _lock:
        return bool(_names)


def clear() -> None:
    """Load every subscription from now on."""
    set_names([])


def set_unmatched(unmatched) -> None:
    global _unmatched
    with _lock:
        _unmatched = list(unmatched or [])


def unmatched() -> list[str]:
    with _lock:
        return list(_unmatched)
