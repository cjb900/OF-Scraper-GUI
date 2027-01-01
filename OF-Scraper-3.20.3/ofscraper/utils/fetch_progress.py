"""A heartbeat for long paged fetches.

Paging code calls ``beat()`` each time a page arrives. A caller with a
timeout (the GUI model list) reads ``last_beat()`` to tell a fetch that is
slow but moving, such as a long subscription list under rate limits, from
one that has stopped.
"""
from __future__ import annotations

import time

_last = 0.0


def beat() -> None:
    global _last
    _last = time.monotonic()


def last_beat() -> float:
    """time.monotonic() of the last page, 0.0 if none yet."""
    return _last
