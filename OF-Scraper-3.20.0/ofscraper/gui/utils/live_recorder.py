"""The Live page's recorder: ofscraper's own livestream recording
(--live-watch) in the GUI's process, for this tab's site.

No browser: OnlyFans streams are joined through Agora and Fansly's are read
from their playlist (ofscraper.sites.onlyfans.live, ofscraper.sites.fansly.live).
The recorder runs on a thread of its own (runtime.LiveThread) and says what it
does through ofscraper.utils.events (live_watcher, live_poll, live_stream);
those arrive here on its thread and go on to the Qt thread through a signal,
into the same LiveStore the command line's live screen keeps its rows in.

The page's settings are kept in this tab's gui_settings.json under
``live_recording``. The OnlyFans creators whose new posts are downloaded and
whose chats are marked read while watching are the ``live_options.download_new``
and ``live_options.mark_read`` lists of config.json, which a running watch
reads again every few seconds.
"""

from __future__ import annotations

import logging
import pathlib
import threading
import time

from PyQt6.QtCore import QObject, QTimer, pyqtSignal, pyqtSlot

log = logging.getLogger("shared")

SETTINGS_KEY = "live_recording"
DEFAULTS = {
    "all_creators": True,  # every followed creator, else only `usernames`
    "usernames": [],
    "excluded": [],
    "interval": 60,  # seconds between checks (--live-interval)
    "max_concurrent": 2,  # recordings at the same time (--live-max)
    "chat": False,  # --live-chat
    "view": False,  # --live-view: each recording opens in VLC
    "discord_start": False,
    "discord_end": False,
    "discord_here": False,  # @here in the "is live" message
    "start_with_gui": False,
    "watching": False,  # was watching when the GUI closed (for start_with_gui)
}
INTERVAL_RANGE = (30, 3600)
MAX_RANGE = (1, 10)
# a row's status in these: its stream is being recorded (as live_tui/state.py)
RECORDING = frozenset({"recording", "joining", "retrying", "remuxing", "stopping"})
# a recording that ends in one of these was announced as started: say it ended
FINAL = frozenset({"ended", "failed", "stopped", "offline"})
PLUGIN_NAME = "Live Stream Monitor"


def _site() -> str:
    from ofscraper.gui import site_context

    return "fansly" if site_context.is_fansly() else "onlyfans"


def site_label(site: str | None = None) -> str:
    return "Fansly" if (site or _site()) == "fansly" else "OnlyFans"


def names(text) -> list[str]:
    """Usernames from a comma- or space-separated text or a list: lower case,
    without @, each once, in the order given."""
    items = text.replace(",", " ").split() if isinstance(text, str) else list(text or ())
    out = []
    for item in items:
        clean = str(item).strip().lstrip("@").lower()
        if clean and clean not in out:
            out.append(clean)
    return out


def _clamp(value, low, high, default):
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


def normalized(values: dict | None) -> dict:
    """The page's settings with defaults for what's missing or unusable."""
    values = dict(values or {})
    out = dict(DEFAULTS)
    for key, default in DEFAULTS.items():
        if key not in values:
            continue
        if isinstance(default, bool):
            out[key] = bool(values[key])
        elif isinstance(default, list):
            out[key] = names(values[key])
    out["interval"] = _clamp(values.get("interval"), *INTERVAL_RANGE, DEFAULTS["interval"])
    out["max_concurrent"] = _clamp(values.get("max_concurrent"), *MAX_RANGE, DEFAULTS["max_concurrent"])
    return out


def load_settings() -> dict:
    try:
        from ofscraper.gui.utils.gui_settings import load_gui_settings

        return normalized(load_gui_settings().get(SETTINGS_KEY))
    except Exception as e:
        log.debug(f"[GUI Live] settings not read: {e}")
        return normalized(None)


def save_settings(values: dict) -> bool:
    try:
        from ofscraper.gui.utils.gui_settings import (
            load_gui_settings,
            save_gui_settings,
        )

        stored = load_gui_settings()
        stored[SETTINGS_KEY] = normalized(values)
        return bool(save_gui_settings(stored, quiet=True))
    except Exception as e:
        log.debug(f"[GUI Live] settings not saved: {e}")
        return False


def apply_args(values: dict) -> None:
    """The run's options for a watch with these settings, as --live-watch with
    -u, -eu, --live-interval, --live-max, --live-chat and --live-view. The
    watcher reads them as it starts; a scrape that starts later sets its own."""
    import ofscraper.utils.args.accessors.read as read_args
    import ofscraper.utils.args.mutators.write as write_args
    import ofscraper.utils.settings as settings

    values = normalized(values)
    args = read_args.retriveArgs()
    args.usernames = ["ALL"] if values["all_creators"] or not values["usernames"] else list(values["usernames"])
    args.excluded_username = list(values["excluded"])
    args.live_interval = values["interval"]
    args.live_max = values["max_concurrent"]
    args.live_chat = values["chat"]
    args.live_view = values["view"]
    # config.json's live_options lists are read while it watches
    args.download_new = []
    args.mark_read = []
    # the recorder is the GUI's thread, not the run's: a scrape mustn't record
    args.live = False
    args.live_watch = False
    write_args.setArgs(args)
    settings.update_settings()


# --- config.json's lists (OnlyFans) ---------------------------------------------------

def config_lists() -> tuple[list[str], list[str]]:
    """(download_new, mark_read) from config.json's live_options."""
    try:
        import ofscraper.utils.config.data as config_data

        return names(config_data.get_live_download_new()), names(config_data.get_live_mark_read())
    except Exception as e:
        log.debug(f"[GUI Live] live_options not read: {e}")
        return [], []


def save_config_lists(download_new, mark_read) -> None:
    """Write live_options.download_new and live_options.mark_read; a running
    watch takes them within about 5 seconds. Raises when it can't be written."""
    from ofscraper.utils.config.file import open_config, write_config

    config = open_config()
    live = config.get("live_options")
    if not isinstance(live, dict):
        live = config["live_options"] = {}
    live["download_new"] = names(download_new)
    live["mark_read"] = names(mark_read)
    write_config(config)


# --- what else could record -------------------------------------------------------

def plugin_capturing() -> bool:
    """The Live Stream Monitor plugin is watching too: a stream could be
    recorded twice."""
    try:
        from ofscraper.plugins.manager import plugin_manager

        for plugin in plugin_manager.plugins:
            if (getattr(plugin, "metadata", None) or {}).get("name") != PLUGIN_NAME:
                continue
            worker = getattr(plugin, "worker", None)
            if worker is not None and getattr(worker, "running", False):
                return True
    except Exception:
        pass
    return False


def ffmpeg_found() -> bool:
    try:
        import ofscraper.utils.system.ffmpeg as ffmpeg_finder

        return bool(ffmpeg_finder.get_ffmpeg())
    except Exception:
        return False


# --- Discord -------------------------------------------------------------------------

def discord_text(kind: str, site: str, username: str, *, title: str = "", path=None,
                 status: str = "", here: bool = False) -> str:
    """The message for a recording that started ("start") or ended ("end")."""
    who = f"{username} ({site_label(site)})"
    if kind == "start":
        text = f"🔴 {who} is live, recording"
        if title:
            text += f": {title}"
        return ("@here " if here else "") + text
    text = f"⏹ {who}: the livestream recording " + (
        "failed" if status == "failed" else "stopped" if status == "stopped" else "ended"
    )
    if path:
        text += f", saved as {pathlib.Path(path).name}"
    return text


def send_discord(text: str) -> bool:
    """Send one message to the webhook in config.json, if there is one."""
    try:
        import ofscraper.utils.config.data as config_data
        import ofscraper.utils.logs.other as other_logs

        if not config_data.get_discord():
            return False
        other_logs._shared_discord_handler().send_message(text)
        return True
    except Exception as e:
        log.debug(f"[GUI Live] Discord message not sent: {e}")
        return False


def has_webhook() -> bool:
    try:
        import ofscraper.utils.config.data as config_data

        return bool(config_data.get_discord())
    except Exception:
        return False


# --- the recorder --------------------------------------------------------------------

class LiveRecorder(QObject):
    """Starts and stops the watch, keeps its rows, and passes the page's
    buttons on to the watcher (on the watcher's own loop)."""

    changed = pyqtSignal()  # rows or poll state
    running_changed = pyqtSignal(bool)
    message = pyqtSignal(str)  # for the page's status line
    _event = pyqtSignal(str, object)  # from the recorder's thread

    def __init__(self, parent=None, *, start_thread=None):
        super().__init__(parent)
        from ofscraper.classes.live_tui.state import LiveStore

        self.store = LiveStore()
        self.site = _site()
        self.values = normalized(None)
        self.poll = {"state": "stopped", "error": "", "last_ok": None, "next_at": None,
                     "online": 0, "targets": 0}
        self._thread = None
        self._watcher = None
        self._loop = None
        self._stopping = False
        self._announced: set[str] = set()
        self._start_thread = start_thread or self._default_start
        self._subscribed = False
        self._event.connect(self._on_event)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._check_thread)

    # --- start / stop

    @staticmethod
    def _default_start():
        from ofscraper.sites.fansly import live as fansly_live

        return fansly_live.start_watch_thread()

    def running(self) -> bool:
        return self._thread is not None

    def start(self, values: dict) -> bool:
        if self._thread is not None:
            return False
        self.values = normalized(values)
        self.store = type(self.store)()
        # the named creators stay listed while they aren't live, as on the
        # command line's live screen: without the mark a check drops them
        if not self.values["all_creators"]:
            self.store.mark_explicit(self.site, self.values["usernames"])
        self._announced.clear()
        self.poll.update(state="starting", error="", last_ok=None, next_at=None, online=0, targets=0)
        apply_args(self.values)
        self._subscribe()
        try:
            self._thread = self._start_thread()
        except Exception as e:
            self._unsubscribe()
            self.poll["state"] = "stopped"
            self.message.emit(f"Watching didn't start: {e}")
            log.warning(f"[GUI Live] watching didn't start: {e}")
            return False
        self._stopping = False
        self._timer.start()
        log.info(
            f"[GUI Live] watching {site_label(self.site)} livestreams "
            f"(every {self.values['interval']}s, at most {self.values['max_concurrent']} at a time)"
        )
        self.running_changed.emit(True)
        self.changed.emit()
        return True

    def stop(self, wait: float = 0) -> None:
        """Stop watching; recordings are finished (and converted) first. With
        ``wait``, block up to that long (closing the GUI)."""
        thread = self._thread
        if thread is None or self._stopping:
            if thread is not None and wait:
                thread.finished.wait(wait)
            return
        self._stopping = True
        self.poll["state"] = "stopping"
        self.changed.emit()
        if wait:
            thread.stop(timeout=wait)
        else:
            threading.Thread(target=thread.stop, name="live-stop", daemon=True).start()

    def _check_thread(self):
        thread = self._thread
        if thread is None or not thread.finished.is_set():
            return
        self._thread = self._watcher = self._loop = None
        self._timer.stop()
        self._unsubscribe()
        was_stopping, self._stopping = self._stopping, False
        self.poll.update(state="stopped", next_at=None)
        for entry in self.store.streams.values():
            if entry.status in RECORDING:
                entry.status, entry.reason = "stopped", "Watching stopped"
            self._announce_end(entry)
        if not was_stopping:
            self.message.emit("Watching stopped by itself: see the log for why.")
        self.running_changed.emit(False)
        self.changed.emit()

    # --- events, from the recorder's thread

    def _subscribe(self):
        if self._subscribed:
            return
        from ofscraper.utils import events

        events.subscribe("live_watcher", self._from_watcher)
        events.subscribe("live_poll", self._from_poll)
        events.subscribe("live_stream", self._from_stream)
        self._subscribed = True

    def _unsubscribe(self):
        if not self._subscribed:
            return
        from ofscraper.utils import events

        events.unsubscribe("live_watcher", self._from_watcher)
        events.unsubscribe("live_poll", self._from_poll)
        events.unsubscribe("live_stream", self._from_stream)
        self._subscribed = False

    def _from_watcher(self, **kw):
        self._event.emit("watcher", kw)

    def _from_poll(self, **kw):
        self._event.emit("poll", kw)

    def _from_stream(self, **kw):
        self._event.emit("stream", kw)

    @pyqtSlot(str, object)
    def _on_event(self, kind, kw):
        try:
            if kind == "watcher":
                self._on_watcher(kw)
            elif kind == "poll":
                self._on_poll(kw)
            elif kind == "stream":
                self._on_stream(kw)
        except Exception as e:
            log.debug(f"[GUI Live] {kind} event not shown: {e}")
        self.changed.emit()

    def _on_watcher(self, kw):
        if kw.get("site") and kw["site"] != self.site:
            return
        if kw.get("state") == "started":
            self._watcher = kw.get("watcher")
            self._loop = kw.get("loop")
            self.poll["state"] = "polling"
        elif kw.get("state") == "stopped":
            self._watcher = self._loop = None

    def _on_poll(self, kw):
        if kw.get("site") and kw["site"] != self.site:
            return
        state = kw.get("state")
        if state == "polling":
            self.poll.update(state="polling", next_at=None)
        elif state == "targets":
            targets = kw.get("targets") or []
            self.store.apply_targets(self.site, targets)
            self.poll["targets"] = len(targets)
        elif state == "ok":
            from ofscraper.classes.live_tui.formatters import _epoch_seconds

            online = kw.get("online") or []
            self.store.apply_poll_ok(
                self.site, online, parse_epoch=_epoch_seconds,
                include_following=self.values["all_creators"],
            )
            self.poll.update(state="idle", error="", last_ok=time.time(), online=len(online))
        elif state == "error":
            self.poll.update(state="error", error=str(kw.get("error") or "the check failed"))
        elif state == "waiting":
            paused = bool(kw.get("paused"))
            timeout = float(kw.get("timeout") or 0)
            if self.poll["state"] != "error":
                self.poll["state"] = "paused" if paused else "waiting"
            self.poll["next_at"] = None if paused else time.time() + timeout

    def _on_stream(self, kw):
        site = str(kw.get("site") or self.site).lower()
        if site != self.site:
            return
        from ofscraper.classes.live_tui.formatters import _epoch_seconds

        entry, was, now = self.store.apply_stream_event(site, kw, parse_epoch=_epoch_seconds)
        if entry is None:
            return
        if now == "recording" and entry.key not in self._announced:
            self._announced.add(entry.key)
            log.info(f"[GUI Live] recording {entry.username}")
            if self.values["discord_start"]:
                send_discord(discord_text("start", site, entry.username, title=entry.title,
                                          here=self.values["discord_here"]))
        elif now in FINAL:
            self._announce_end(entry)

    def _announce_end(self, entry):
        if entry.key not in self._announced:
            return
        self._announced.discard(entry.key)
        path = entry.latest_existing_file()
        # the recorders say "stopped" also for a stream that ended
        how = "failed" if entry.status == "failed" else "stopped" if entry.user_stopped else "ended"
        log.info(f"[GUI Live] {entry.username}: recording {how}" + (f" ({path})" if path else ""))
        if self.values["discord_end"]:
            send_discord(discord_text("end", self.site, entry.username, path=path, status=how))

    # --- the page's buttons

    def _call(self, method: str, *args) -> bool:
        """Run a watcher method on its loop; False when it isn't watching."""
        loop, watcher = self._loop, self._watcher
        if watcher is None or loop is None or not loop.is_running():
            return False
        try:
            loop.call_soon_threadsafe(getattr(watcher, method), *args)
            return True
        except RuntimeError:
            return False

    def check_now(self) -> bool:
        return self._call("request_poll")

    def set_chat(self, on: bool) -> bool:
        self.values["chat"] = bool(on)
        return self._call("set_chat_enabled", bool(on))

    def set_max_concurrent(self, count: int) -> bool:
        self.values["max_concurrent"] = _clamp(count, *MAX_RANGE, DEFAULTS["max_concurrent"])
        return self._call("set_max_concurrent", self.values["max_concurrent"])

    def stop_recording(self, entry) -> bool:
        if not self._call("stop_creator", entry.account_id):
            return False
        self.store.mark_stopped(entry)
        self.changed.emit()
        return True

    def resume_recording(self, entry) -> bool:
        if not self._call("resume_creator", entry.account_id):
            return False
        self.store.mark_resumed(entry)
        self.changed.emit()
        return True

    def watch_in_vlc(self, entry) -> bool:
        """Show a recording in VLC from about now. Raises FileNotFoundError
        without VLC or a recorded file."""
        from ofscraper.utils.live import view

        path = entry.latest_existing_file()
        if path is None:
            raise FileNotFoundError("Nothing of this stream is recorded yet.")
        return view.watch(self.site, entry.username, path, chat=self.values["chat"])

    def rows(self) -> list:
        """The rows to show: recordings first, then the creators being watched."""
        entries = [e for e in self.store.streams.values() if not str(e.key).startswith("lookup:")]

        def order(e):
            return (0 if e.status in RECORDING else 1 if e.is_online else 2, e.username.lower())

        return sorted(entries, key=order)

    def recording_count(self) -> int:
        return sum(1 for e in self.store.streams.values() if e.status in RECORDING)


def recordings_folder(site: str, username: str | None = None) -> pathlib.Path | None:
    """Where recordings go: the folder of a creator's last recording is better
    (Open folder on a row with a file uses that); this is the default layout,
    <save location>/<Site>/<username>/Livestreams."""
    try:
        import ofscraper.utils.config.data as config_data
        import ofscraper.utils.paths.common as common_paths

        root = config_data.get_live_save_location() or common_paths.get_save_location()
        if not root:
            return None
        base = pathlib.Path(str(root)).expanduser() / site_label(site)
        return base / username / "Livestreams" if username else base
    except Exception as e:
        log.debug(f"[GUI Live] no recordings folder: {e}")
        return None
