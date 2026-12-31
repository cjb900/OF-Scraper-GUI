"""Background-safe subscription model fetch for the GUI.

The worker returns a list of **plain dicts** only. ``Model`` objects are built
on the Qt main thread after cleanup. Crossing the thread boundary with live
``Model`` instances (64+) was associated with Windows access violations after
``worker_done`` and before ``ui_poll_done``.

Hardening:
- Serialized fetches + asyncio timeout
- NullLive / quiet console prepared on the main thread only
- Safe Model ctor during API parse (worker); results converted to dicts before return
- Thread-safe handoff box so the Worker object need not retain the payload
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import threading
from typing import Any, Iterable, Optional

from ofscraper.gui.utils.auth_errors import (
    CREATORS_NOT_FOUND_PREFIX,
    NETWORK_PROBLEM_PREFIX,
    USER_LIST_PROBLEM_PREFIX,
    network_problem_message,
)

log = logging.getLogger("shared")

_FETCH_LOCK = threading.RLock()
_DEFAULT_TIMEOUT_SEC = 180.0
# Once pages are arriving, the fetch goes on while each page comes within this
# many seconds of the last: a long subscription list under rate limits (429s,
# about one page every 2 s) needs far more than the timeout above in all.
_STALL_SEC = 120.0
# ... but never longer than this in all
_MAX_TOTAL_SEC = 1800.0
_SKIPPED_NAME = "__gui_model_skip__"

_env_lock = threading.Lock()
_env_depth = 0
_RealModel = None
_activity_restores: list = []
_suppress_worker_gui_logs = False

# Thread-safe payload handoff (worker → main). Cleared by take_handoff().
_handoff_lock = threading.Lock()
_handoff: dict[str, Any] = {
    "gen": 0,
    "payload": None,
    "error": None,
    "ready": False,
}

# Worker waits on this after publishing so QThreadPool does not tear the thread
# down while the main thread is still uninstalling NullLive / Model patches.
_ui_ack = threading.Event()
_ui_ack.set()  # idle default: not blocking


def prepare_model_fetch_environment() -> None:
    """Install NullLive / quiet console / safe Model — call on Qt main thread."""
    global _env_depth, _RealModel, _activity_restores, _suppress_worker_gui_logs
    from ofscraper.gui.utils.crash_diagnostics import breadcrumb, set_model_fetch_active
    from ofscraper.gui.utils.workflow import _install_gui_live_stubs
    import ofscraper.classes.of.models as models_cls
    from ofscraper.utils.live import updater as live_updater

    with _env_lock:
        if _env_depth == 0:
            _suppress_worker_gui_logs = True
            RealModel = models_cls.Model
            _RealModel = RealModel
            _activity_restores = []

            class _SkippedModel:
                name = _SKIPPED_NAME
                id = None

                def __init__(self, *_a, **_k):
                    pass

            def _safe_model(data):
                try:
                    return RealModel(data)
                except Exception:
                    return _SkippedModel()

            try:
                for attr in ("update_task", "update_activity", "update_activity_task"):
                    obj = getattr(live_updater, "activity", None)
                    if obj is None or not hasattr(obj, attr):
                        continue
                    old = getattr(obj, attr)
                    setattr(obj, attr, lambda *a, **k: None)
                    _activity_restores.append((obj, attr, old))
            except Exception as e:
                log.debug(f"[GUI model fetch] Could not mute live updater: {e}")

            _install_gui_live_stubs()
            models_cls.Model = _safe_model
            clear_ui_ack()
            set_model_fetch_active(True)
        _env_depth += 1
    breadcrumb("env_prepared", f"depth={_env_depth}")


def cleanup_model_fetch_environment() -> None:
    """Undo prepare — call on Qt main thread after the worker finishes."""
    global _env_depth, _RealModel, _activity_restores, _suppress_worker_gui_logs
    from ofscraper.gui.utils.crash_diagnostics import breadcrumb, set_model_fetch_active
    from ofscraper.gui.utils.workflow import _uninstall_gui_live_stubs
    import ofscraper.classes.of.models as models_cls

    with _env_lock:
        if _env_depth <= 0:
            signal_ui_ack()
            return
        _env_depth -= 1
        if _env_depth == 0:
            if _RealModel is not None:
                models_cls.Model = _RealModel
                _RealModel = None
            for obj, attr, old in _activity_restores:
                try:
                    setattr(obj, attr, old)
                except Exception:
                    pass
            _activity_restores = []
            try:
                _uninstall_gui_live_stubs()
            except Exception as e:
                log.debug(f"[GUI model fetch] Live stub uninstall failed: {e}")
            _suppress_worker_gui_logs = False
            set_model_fetch_active(False)
    breadcrumb("env_cleaned", f"depth={_env_depth}")
    # Release the pool worker only after patches are gone.
    signal_ui_ack()


def publish_handoff(*, gen: int, payload=None, error: str | None = None) -> None:
    """Worker publishes result; main thread takes it via ``take_handoff``."""
    with _handoff_lock:
        _handoff["gen"] = int(gen)
        _handoff["payload"] = payload
        _handoff["error"] = error
        _handoff["ready"] = True


def handoff_ready(expected_gen: int) -> bool:
    """True when the worker has published a handoff for *expected_gen*."""
    with _handoff_lock:
        return bool(_handoff["ready"]) and int(_handoff["gen"]) == int(expected_gen)


def take_handoff(expected_gen: int) -> dict | None:
    """Return ``{payload, error}`` once, or None if not ready / wrong gen."""
    with _handoff_lock:
        if not _handoff["ready"]:
            return None
        if int(_handoff["gen"]) != int(expected_gen):
            return None
        out = {"payload": _handoff["payload"], "error": _handoff["error"]}
        _handoff["payload"] = None
        _handoff["error"] = None
        _handoff["ready"] = False
        return out


def clear_handoff() -> None:
    with _handoff_lock:
        _handoff["payload"] = None
        _handoff["error"] = None
        _handoff["ready"] = False
        _handoff["gen"] = 0


def clear_ui_ack() -> None:
    """Reset ack so the next worker will block until the UI signals."""
    _ui_ack.clear()


def wait_for_ui_ack(timeout: float = 60.0) -> bool:
    """Block the worker thread until main-thread cleanup calls ``signal_ui_ack``."""
    from ofscraper.gui.utils.crash_diagnostics import breadcrumb

    breadcrumb("worker_wait_ack_start")
    ok = _ui_ack.wait(timeout=max(1.0, float(timeout)))
    breadcrumb("worker_wait_ack_done", f"acked={int(bool(ok))}")
    return bool(ok)


def signal_ui_ack() -> None:
    """Allow a waiting model-fetch worker to exit its QRunnable."""
    from ofscraper.gui.utils.crash_diagnostics import breadcrumb

    _ui_ack.set()
    try:
        breadcrumb("ui_ack_signaled")
    except Exception:
        pass


def _to_plain_dicts(raw: Any) -> list[dict]:
    """Convert Model/dict API results to plain dicts (safe to cross threads)."""
    if raw is None:
        return []
    if isinstance(raw, dict):
        items = list(raw.values())
    else:
        try:
            items = list(raw)
        except TypeError:
            items = [raw]

    out: list[dict] = []
    for item in items:
        if item is None:
            continue
        try:
            if isinstance(item, dict):
                d = dict(item)
            else:
                try:
                    if getattr(item, "name", None) == _SKIPPED_NAME:
                        continue
                except Exception:
                    continue
                inner = getattr(item, "model", None)
                if not isinstance(inner, dict):
                    continue
                d = dict(inner)
            if not d.get("username") and d.get("name"):
                d["username"] = d["name"]
            if not d.get("username"):
                continue
            out.append(d)
        except Exception:
            continue
    return out


def dicts_to_models(dicts: Any) -> list:
    """Build Model objects on the Qt main thread only."""
    import ofscraper.classes.of.models as models_cls

    Model = models_cls.Model
    if not isinstance(Model, type):
        # Environment still patched — use saved class if available.
        Model = _RealModel if isinstance(_RealModel, type) else None
    if Model is None:
        return []

    out = []
    for d in dicts or []:
        if not isinstance(d, dict):
            continue
        try:
            out.append(Model(d))
        except Exception as e:
            log.debug(f"[GUI model fetch] UI Model build failed: {e}")
    return out


class _FetchTimeout(asyncio.TimeoutError):
    pass


async def _watched(coro, timeout: float):
    """Run *coro*, ending it after *timeout* seconds unless pages are still
    arriving (fetch_progress.beat()); then it ends after _STALL_SEC with no
    new page, or after _MAX_TOTAL_SEC in all."""
    import time

    from ofscraper.utils import fetch_progress

    start = time.monotonic()
    task = asyncio.ensure_future(coro)
    try:
        while True:
            now = time.monotonic()
            last = fetch_progress.last_beat()
            deadline = start + timeout
            moving = last >= start and _STALL_SEC > 0
            if moving:
                deadline = max(deadline, last + _STALL_SEC)
            if _MAX_TOTAL_SEC > 0:
                deadline = min(deadline, start + max(_MAX_TOTAL_SEC, timeout))
            if now >= deadline:
                break
            await asyncio.wait({task}, timeout=min(0.1, deadline - now))
            if task.done():
                return task.result()
    except BaseException:
        task.cancel()
        raise
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    elapsed = int(time.monotonic() - start)
    if not moving:
        raise _FetchTimeout(f"Model list fetch timed out after {elapsed}s.")
    if now - last >= _STALL_SEC:
        raise _FetchTimeout(
            f"Model list fetch timed out: no new page for {int(_STALL_SEC)}s "
            f"({elapsed}s in all)."
        )
    raise _FetchTimeout(
        f"Model list fetch timed out after {elapsed}s, still getting pages."
    )


def _run_coro(coro, timeout: float):
    """Run *coro* on a fresh event loop with a timeout (see _watched).

    On Windows, prefer ``SelectorEventLoop`` over the default Proactor/IOCP
    loop — Proactor teardown from a QThreadPool worker has hard-crashed Qt's
    event loop (access violation after worker_done, before ui_poll_done).
    """
    import sys
    from ofscraper.gui.utils.crash_diagnostics import breadcrumb

    breadcrumb("loop_create_start", f"platform={sys.platform}")
    if sys.platform == "win32":
        # Avoid asyncio.windows_events.ProactorEventLoop (IOCP) under Qt.
        loop = asyncio.SelectorEventLoop()
    else:
        loop = asyncio.new_event_loop()
    try:
        asyncio.set_event_loop(loop)
        breadcrumb("loop_run_start")
        return loop.run_until_complete(_watched(coro, timeout))
    finally:
        breadcrumb("loop_cleanup_start")
        try:
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            if pending:
                loop.run_until_complete(
                    asyncio.gather(*pending, return_exceptions=True)
                )
        except Exception:
            pass
        try:
            loop.run_until_complete(loop.shutdown_asyncgens())
        except Exception:
            pass
        try:
            # Python 3.9+
            shutdown_exec = getattr(loop, "shutdown_default_executor", None)
            if callable(shutdown_exec):
                loop.run_until_complete(shutdown_exec())
        except Exception:
            pass
        try:
            loop.close()
        except Exception as e:
            breadcrumb("loop_close_err", str(e))
        try:
            asyncio.set_event_loop(None)
        except Exception:
            pass
        breadcrumb("loop_cleanup_done")


def fetch_subscription_models(
    *,
    userlist: Optional[Iterable[str]] = None,
    timeout_sec: float = _DEFAULT_TIMEOUT_SEC,
) -> list[dict]:
    """Fetch subscriptions; return plain dicts (not Model instances)."""
    from ofscraper.gui.utils.crash_diagnostics import breadcrumb

    ul_preview = [str(u).lower() for u in (userlist or []) if u][:5]
    breadcrumb(
        "fetch_enter",
        f"userlist={ul_preview!r} timeout={timeout_sec} thread={threading.current_thread().name}",
    )
    # a fetch holding the lock can run up to _MAX_TOTAL_SEC while pages arrive
    acquired = _FETCH_LOCK.acquire(
        timeout=max(5.0, float(timeout_sec), _MAX_TOTAL_SEC) + 5.0
    )
    if not acquired:
        breadcrumb("fetch_lock_timeout")
        raise Exception(
            "Timed out waiting for another model-list fetch to finish. "
            "Please retry in a moment."
        )
    breadcrumb("fetch_lock_acquired")
    try:
        result = _fetch_subscription_models_locked(
            userlist=userlist, timeout_sec=timeout_sec
        )
        breadcrumb("fetch_ok", f"dicts={len(result or [])}")
        return result
    except Exception as e:
        breadcrumb("fetch_error", f"{type(e).__name__}: {e}")
        raise
    except BaseException as e:
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        breadcrumb("fetch_baseexception", f"{type(e).__name__}: {e}")
        raise Exception(f"Model list fetch failed unexpectedly: {e}") from e
    finally:
        try:
            _FETCH_LOCK.release()
        except Exception:
            pass
        breadcrumb("fetch_exit")


def _check_onlyfans_auth(common_paths, auth_dict_mod, breadcrumb) -> None:
    try:
        auth_path = common_paths.get_auth_file()
        auth_data = auth_dict_mod.get_auth_dict()
        filled = {k: ("set" if v else "EMPTY") for k, v in (auth_data or {}).items()}
        breadcrumb("auth_ok", f"path={auth_path} fields={filled}")
        required = ["sess", "auth_id", "user_agent", "x-bc"]
        missing = [k for k in required if not (auth_data or {}).get(k)]
        if missing:
            raise Exception(
                f"Auth fields not configured: {', '.join(missing)}. "
                "Please fill in your auth credentials first."
            )
    except Exception as e:
        breadcrumb("auth_fail", str(e))
        raise


@contextlib.contextmanager
def _without_named_creators():
    """Leave out the run's --username names (kept from the last scrape) for
    the time of the subscription fetch, and put them back after. "ALL" means
    every subscription already, so it's left as it is."""
    import ofscraper.utils.args.accessors.read as read_args
    import ofscraper.utils.args.mutators.write as write_args
    import ofscraper.utils.settings as settings_mod

    args = read_args.retriveArgs()
    saved = list(getattr(args, "usernames", None) or [])
    if not saved or any(str(u).upper() == "ALL" for u in saved):
        yield
        return
    args.usernames = []
    write_args.setArgs(args)
    settings_mod.update_settings()
    try:
        yield
    finally:
        args = read_args.retriveArgs()
        args.usernames = saved
        write_args.setArgs(args)
        settings_mod.update_settings()


async def _explain_empty_user_lists(lists_mod, names):
    """The User Lists names loaded no creators: raise saying which names are
    no list on the account (and what lists there are), or that the lists
    are empty. Returns when the lists can't be read, or a name is one of
    ofscraper's own (main / active / expired)."""
    import ofscraper.utils.of_env.of_env as of_env

    own = {
        str(of_env.getattr(k) or "").lower()
        for k in (
            "OFSCRAPER_RESERVED_LIST",
            "OFSCRAPER_RESERVED_LIST_ALT",
            "OFSCRAPER_ACTIVE_LIST",
            "OFSCRAPER_ACTIVE_LIST_ALT",
            "OFSCRAPER_EXPIRED_LIST",
            "OFSCRAPER_EXPIRED_LIST_ALT",
        )
    }
    if any(n in own for n in names):
        return
    try:
        found = await lists_mod.get_lists()
    except Exception as e:
        log.debug(f"[GUI model fetch] couldn't read the user lists: {e}")
        return
    existing = [str(x.get("name") or "") for x in (found or []) if x.get("name")]
    keys = {n.lower() for n in existing}
    missing = [n for n in names if n.lower() not in keys]
    if missing:
        log.warning(f"[GUI] No user list named: {', '.join(missing)}")
        detail = (
            f"No user list on your account is named: {', '.join(missing)}.\n"
            f"Your lists: {', '.join(existing) if existing else '(none)'}"
        )
    else:
        detail = f"The user list(s) {', '.join(names)} have no creators in them."
    raise Exception(f"{USER_LIST_PROBLEM_PREFIX}{detail}")


async def _fetch_named(names, fansly: bool):
    """The creators named with -u, looked up one by one."""
    if fansly:
        from ofscraper.sites.fansly import scrape as fansly_scrape

        # named creators: no list filtering (lists=False), as on OnlyFans
        return await fansly_scrape.get_models(usernames=list(names))
    import ofscraper.classes.of.models as models
    import ofscraper.data.api.subscriptions.individual as individual

    raw = individual.get_subscription(accounts=list(names))
    if asyncio.iscoroutine(raw):
        raw = await raw
    return [models.Model(x) for x in (raw or [])]


def _check_named(names, data) -> list:
    """Note the -u names that found no creator; raise when none did."""
    from ofscraper.gui.utils import startup_creators
    from ofscraper.utils.username_match import username_key, username_keys

    found = set()
    for item in data or []:
        d = item if isinstance(item, dict) else getattr(item, "model", None) or {}
        found.add(username_key(d.get("username") or d.get("name") or ""))
        if d.get("id") is not None:
            found.add(str(d["id"]))
        found |= username_keys(d.get("looked_up_as"))
    unmatched = [n for n in names if username_key(n) not in found]
    startup_creators.set_unmatched(unmatched)
    if unmatched:
        log.warning(f"[GUI] Creators named with -u not found: {', '.join(unmatched)}")
    if not data:
        raise Exception(f"{CREATORS_NOT_FOUND_PREFIX}{', '.join(unmatched or names)}")
    return list(data)


def _fetch_subscription_models_locked(
    *,
    userlist: Optional[Iterable[str]],
    timeout_sec: float,
) -> list[dict]:
    from ofscraper.gui.utils.crash_diagnostics import breadcrumb
    import ofscraper.utils.auth.utils.dict as auth_dict_mod
    import ofscraper.utils.paths.common as common_paths

    from ofscraper.gui import site_context

    if site_context.is_fansly():
        import ofscraper.sites.fansly.auth as fansly_auth

        issues = fansly_auth.problems(fansly_auth.read_auth())
        if issues:
            breadcrumb("auth_fail", "fansly: " + "; ".join(issues))
            raise Exception(
                "Fansly auth not configured: " + "; ".join(issues)
                + ". Please fill in your Fansly credentials first."
            )
        breadcrumb("auth_ok", f"path={fansly_auth.auth_path()} site=fansly")
    else:
        _check_onlyfans_auth(common_paths, auth_dict_mod, breadcrumb)

    ul = [str(u).lower() for u in (userlist or []) if u]
    timeout = float(timeout_sec) if timeout_sec and timeout_sec > 0 else _DEFAULT_TIMEOUT_SEC
    # ofscraper --gui -u name1,name2: only those creators, looked up one by
    # one, even with a user list chosen (as -u does on the command line)
    from ofscraper.gui.utils import startup_creators

    named = startup_creators.names()

    mode = "named" if named else "userlist" if ul else "all_subs"
    breadcrumb("api_phase_enter", f"mode={mode}")
    try:
        if named:
            breadcrumb("coro_run_start", f"timeout={timeout} named={len(named)}")
            data = _run_coro(_fetch_named(named, site_context.is_fansly()), timeout)
            breadcrumb("coro_run_done", f"raw={len(data or [])}")
        elif site_context.is_fansly():
            # the My lists names from the first page, or every followed and
            # subscribed creator. Passed explicitly: the run's settings can
            # still hold the last scrape's creators (a fetch then returned
            # only those) and the list names were dropped here (h12)
            from ofscraper.sites.fansly import scrape as fansly_scrape

            async def _do_fetch_fansly():
                breadcrumb("api_get_models_start", f"fansly lists={len(ul)}")
                out = await fansly_scrape.get_models(usernames=[], userlists=ul)
                breadcrumb("api_get_models_done", f"raw={len(out or [])}")
                return out

            breadcrumb("coro_run_start", f"timeout={timeout}")
            data = _run_coro(_do_fetch_fansly(), timeout)
            breadcrumb("coro_run_done", f"raw={len(data or [])}")
        elif ul:
            import ofscraper.data.api.subscriptions.lists as _lists_mod

            async def _do_fetch_list():
                breadcrumb("api_userlist_start")
                raw = _lists_mod.get_otherlist()
                if asyncio.iscoroutine(raw):
                    raw = await raw
                breadcrumb("api_userlist_done", f"raw={len(raw or [])}")
                if not raw:
                    await _explain_empty_user_lists(_lists_mod, ul)
                return list(raw or [])

            breadcrumb("coro_run_start", f"timeout={timeout}")
            data = _run_coro(_do_fetch_list(), timeout)
            breadcrumb("coro_run_done", f"raw={len(data or [])}")
        else:
            import ofscraper.data.models.utils.retriver as retriver

            async def _do_fetch_all():
                breadcrumb("api_get_models_start")
                # the subscription list, not the last scrape's creators: the
                # run's settings keep the names a scrape was given, and the
                # retriever fetches only those when there are any (n6)
                with _without_named_creators():
                    out = await retriver.get_models()
                breadcrumb("api_get_models_done", f"raw={len(out or [])}")
                return out

            breadcrumb("coro_run_start", f"timeout={timeout}")
            data = _run_coro(_do_fetch_all(), timeout)
            breadcrumb("coro_run_done", f"raw={len(data or [])}")
    except asyncio.TimeoutError as e:
        reason = str(e) or f"Model list fetch timed out after {int(timeout)}s."
        breadcrumb("api_timeout", reason)
        raise Exception(
            f"{NETWORK_PROBLEM_PREFIX}{reason} "
            "Check your network / Dynamic Mode and retry."
        ) from e
    except Exception as e:
        msg = str(e).strip() or e.__class__.__name__
        breadcrumb("api_error", f"{type(e).__name__}: {msg}")
        # the page gets this as text, so mark a network or server problem
        # for the dialog: it isn't a sign of bad auth
        problem = network_problem_message(e)
        if problem:
            raise Exception(f"{NETWORK_PROBLEM_PREFIX}{problem}") from e
        raise Exception(f"Model list fetch failed: {msg}") from e

    if named:
        data = _check_named(named, data)

    breadcrumb("to_dicts_start")
    out = _to_plain_dicts(data)
    # Drop references to Model instances as soon as possible on the worker.
    try:
        del data
    except Exception:
        pass
    breadcrumb("to_dicts_done", f"count={len(out)}")
    return out
