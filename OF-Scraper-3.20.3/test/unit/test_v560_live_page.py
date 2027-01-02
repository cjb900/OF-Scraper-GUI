"""v560: the Live page, livestream recording without a browser (ofscraper's
own --live-watch recorder, gui/utils/live_recorder.py and pages/live_page.py)."""

import asyncio
import copy
import json
import pathlib
import sys
import threading
import time
from unittest import mock

import pytest

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

import ofscraper.main.open.load  # noqa: E402,F401
import ofscraper.utils.args.accessors.read as read_args  # noqa: E402
import ofscraper.utils.args.mutators.write as write_args  # noqa: E402
import ofscraper.utils.settings as settings  # noqa: E402
from ofscraper.gui.utils import gui_settings  # noqa: E402
from ofscraper.gui.utils import live_recorder as lr  # noqa: E402
from ofscraper.utils import events  # noqa: E402


@pytest.fixture
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    elif not isinstance(app, QtWidgets.QApplication):
        pytest.skip("a QCoreApplication from another test is already running")
    return app


@pytest.fixture
def restore_args():
    saved = copy.deepcopy(read_args.retriveArgs())
    yield
    write_args.setArgs(saved)
    settings.update_settings()


@pytest.fixture
def stored(monkeypatch):
    """gui_settings.json in memory."""
    data = {}
    monkeypatch.setattr(gui_settings, "load_gui_settings", lambda: copy.deepcopy(data))

    def save(new, quiet=False):
        data.clear()
        data.update(copy.deepcopy(new))
        return True

    monkeypatch.setattr(gui_settings, "save_gui_settings", save)
    return data


@pytest.fixture
def sent(monkeypatch):
    messages = []
    monkeypatch.setattr(lr, "send_discord", lambda text: messages.append(text) or True)
    return messages


class FakeThread:
    """What start_watch_thread gives: stop() ends it, as LiveThread's does."""

    def __init__(self):
        self.finished = threading.Event()
        self.stopped_with = None

    def stop(self, timeout=30):
        self.stopped_with = timeout
        self.finished.set()


def _wait(qapp, condition, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.005)
    return condition()


def _from_thread(name, **kw):
    """Send an event from another thread, as the recorder does."""
    t = threading.Thread(target=events.emit_sync, args=(name,), kwargs=kw)
    t.start()
    t.join()


# --- settings ----------------------------------------------------------------------

def test_settings_get_defaults_and_stay_in_range():
    v = lr.normalized({"interval": 5, "max_concurrent": 99, "usernames": "@Alice, bob alice", "chat": 1})
    assert v["interval"] == lr.INTERVAL_RANGE[0]
    assert v["max_concurrent"] == lr.MAX_RANGE[1]
    assert v["usernames"] == ["alice", "bob"]
    assert v["chat"] is True and v["all_creators"] is True
    assert lr.normalized({"interval": "not a number"})["interval"] == lr.DEFAULTS["interval"]


@pytest.mark.parametrize(
    "values, usernames",
    [
        ({"all_creators": True, "usernames": ["alice"]}, ["ALL"]),
        ({"all_creators": False, "usernames": ["alice", "bob"]}, ["alice", "bob"]),
        # nobody named: everyone, as -u ALL
        ({"all_creators": False, "usernames": []}, ["ALL"]),
    ],
)
def test_a_watch_gets_the_page_s_options(restore_args, values, usernames):
    lr.apply_args({**values, "excluded": ["carol"], "interval": 90, "max_concurrent": 3, "chat": True})
    s = settings.get_settings()
    assert list(s.usernames) == usernames
    assert list(s.excluded_username) == ["carol"]
    assert (s.live_interval, s.live_max, s.live_chat, s.live_view) == (90, 3, True, False)
    # the GUI's thread records, not the run: a scrape must not start one
    assert not s.live and not s.live_watch
    import ofscraper.utils.live.runtime as runtime

    opts = runtime.options()
    assert (opts["interval"], opts["max_concurrent"], opts["chat"]) == (90, 3, True)
    assert runtime.wants_all_usernames(opts["usernames"]) is (usernames == ["ALL"])


# --- the recorder --------------------------------------------------------------------

def _recorder(qapp, restore_args, **values):
    thread = FakeThread()
    rec = lr.LiveRecorder(start_thread=lambda: thread)
    assert rec.start(values)
    return rec, thread


def test_rows_follow_the_recorder_s_events_from_its_thread(qapp, restore_args, sent):
    rec, thread = _recorder(qapp, restore_args)
    try:
        site = rec.site
        _from_thread("live_poll", state="targets", site=site,
                     targets=[{"username": "alice", "accountId": 1}, {"username": "bob", "accountId": 2}])
        assert _wait(qapp, lambda: len(rec.rows()) == 2)
        _from_thread("live_stream", site=site, account_id="1", username="alice",
                     status="recording", title="hello", part_path="/x/alice_1.mp4", part_num=1)
        assert _wait(qapp, lambda: rec.recording_count() == 1)
        assert rec.rows()[0].username == "alice"  # recordings first
        assert rec.rows()[0].title == "hello"
        assert sent == []  # Discord messages are off by default
    finally:
        rec.stop()
        _wait(qapp, lambda: not rec.running())
        assert thread.stopped_with == 30


def test_discord_says_once_when_a_recording_starts_and_when_it_ends(qapp, restore_args, sent):
    rec, _ = _recorder(qapp, restore_args, discord_start=True, discord_end=True, discord_here=True)
    try:
        site = rec.site
        for status in ("joining", "recording", "retrying", "recording"):
            _from_thread("live_stream", site=site, account_id="1", username="alice", status=status)
        assert _wait(qapp, lambda: len(sent) == 1)
        assert sent[0].startswith("@here 🔴 alice") and "recording" in sent[0]
        _from_thread("live_stream", site=site, account_id="1", username="alice", status="stopped",
                     reason="Stream ended")
        assert _wait(qapp, lambda: len(sent) == 2)
        assert "ended" in sent[1]
    finally:
        rec.stop()
        _wait(qapp, lambda: not rec.running())


def test_another_site_s_events_are_left_out(qapp, restore_args):
    rec, _ = _recorder(qapp, restore_args)
    try:
        other = "fansly" if rec.site == "onlyfans" else "onlyfans"
        _from_thread("live_stream", site=other, account_id="9", username="zed", status="recording")
        _from_thread("live_stream", site=rec.site, account_id="1", username="alice", status="recording")
        assert _wait(qapp, lambda: len(rec.rows()) == 1)
        assert rec.rows()[0].username == "alice"
    finally:
        rec.stop()
        _wait(qapp, lambda: not rec.running())


def test_a_watch_that_ends_by_itself_is_reported(qapp, restore_args):
    rec, thread = _recorder(qapp, restore_args)
    said = []
    rec.message.connect(said.append)
    thread.finished.set()  # the recorder's thread ended (an error, a lost login)
    assert _wait(qapp, lambda: not rec.running(), seconds=3)
    assert said and "by itself" in said[0]
    assert rec.poll["state"] == "stopped"


def test_the_buttons_reach_the_watcher_on_its_own_loop(qapp, restore_args):
    from ofscraper.utils.live.runtime import LiveWatcher

    rec, _ = _recorder(qapp, restore_args)
    loop = asyncio.new_event_loop()
    ran = threading.Event()
    runner = threading.Thread(target=lambda: (loop.call_soon(ran.set), loop.run_forever()), daemon=True)
    runner.start()
    assert ran.wait(2)
    watcher = mock.create_autospec(LiveWatcher, instance=True, spec_set=True)
    calls = []
    watcher.stop_creator.side_effect = lambda aid: calls.append(("stop", aid, threading.current_thread()))
    watcher.request_poll.side_effect = lambda: calls.append(("poll", None, threading.current_thread()))
    try:
        assert not rec.check_now()  # not started yet
        _from_thread("live_watcher", state="started", site=rec.site, watcher=watcher, loop=loop)
        assert _wait(qapp, lambda: rec._watcher is watcher)
        _from_thread("live_stream", site=rec.site, account_id="1", username="alice", status="recording")
        assert _wait(qapp, lambda: rec.recording_count() == 1)
        assert rec.check_now()
        assert rec.stop_recording(rec.rows()[0])
        assert _wait(qapp, lambda: len(calls) == 2)
        assert [(c[0], c[1]) for c in calls] == [("poll", None), ("stop", "1")]
        assert all(c[2] is runner for c in calls)
        assert rec.rows()[0].status == "stopping" and rec.rows()[0].user_stopped
    finally:
        loop.call_soon_threadsafe(loop.stop)
        runner.join(2)
        loop.close()
        rec.stop()
        _wait(qapp, lambda: not rec.running())


def test_the_discord_messages_read_well():
    start = lr.discord_text("start", "onlyfans", "alice", title="hi", here=False)
    assert start == "🔴 alice (OnlyFans) is live, recording: hi"
    end = lr.discord_text("end", "fansly", "bob", path="/x/y/bob_live.mp4", status="ended")
    assert end == "⏹ bob (Fansly): the livestream recording ended, saved as bob_live.mp4"


# --- config.json's lists -------------------------------------------------------------

def test_the_onlyfans_lists_are_written_to_config_json(tmp_path, monkeypatch):
    import ofscraper.utils.config.data as config_data
    import ofscraper.utils.config.file as config_file
    import ofscraper.utils.paths.common as common_paths

    path = tmp_path / "config.json"
    path.write_text(json.dumps({"live_options": {"save_location": "keep me"}}), encoding="utf-8")
    monkeypatch.setattr(common_paths, "get_config_path", lambda *a, **k: path)
    monkeypatch.setattr(config_file, "_cached_config", None, raising=False)
    lr.save_config_lists("@Alice, bob", ["Carol"])
    written = json.loads(path.read_text(encoding="utf-8"))["live_options"]
    assert written["download_new"] == ["alice", "bob"]
    assert written["mark_read"] == ["carol"]
    assert written["save_location"] == "keep me"
    assert config_data.get_live_download_new(config=json.loads(path.read_text(encoding="utf-8"))) == ["alice", "bob"]


# --- the page ------------------------------------------------------------------------

def test_the_page_starts_and_stops_watching_and_remembers_it(qapp, restore_args, stored):
    from ofscraper.gui.pages.live_page import LivePage

    thread = FakeThread()
    rec = lr.LiveRecorder(start_thread=lambda: thread)
    page = LivePage(recorder=rec)
    try:
        page.some_radio.setChecked(True)
        page.usernames_edit.setText("Alice, @bob")
        page.usernames_edit.editingFinished.emit()
        page.start_btn.click()
        assert rec.running()
        assert page.start_btn.text() == "Stop watching"
        assert stored[lr.SETTINGS_KEY]["usernames"] == ["alice", "bob"]
        assert stored[lr.SETTINGS_KEY]["watching"] is True
        assert list(settings.get_settings().usernames) == ["alice", "bob"]
        page.start_btn.click()
        assert _wait(qapp, lambda: not rec.running())
        assert page.start_btn.text() == "Start watching"
        assert stored[lr.SETTINGS_KEY]["watching"] is False
    finally:
        page.deleteLater()


def test_only_these_with_nobody_named_doesn_t_start(qapp, restore_args, stored):
    from ofscraper.gui.pages.live_page import LivePage

    rec = lr.LiveRecorder(start_thread=FakeThread)
    page = LivePage(recorder=rec)
    try:
        page.some_radio.setChecked(True)
        page.usernames_edit.setText("")
        page.start_btn.click()
        assert not rec.running()
        assert "Name the creators" in page.status_label.text()
    finally:
        page.deleteLater()


def test_closing_the_gui_finishes_the_recordings_first(qapp, restore_args, stored):
    from ofscraper.gui.pages.live_page import LivePage

    thread = FakeThread()
    rec = lr.LiveRecorder(start_thread=lambda: thread)
    page = LivePage(recorder=rec)
    try:
        page.start_btn.click()
        page._on_quit()
        assert thread.stopped_with == 30  # waited, not in the background
        # still "watching": Start with the GUI starts it again next time
        assert stored[lr.SETTINGS_KEY]["watching"] is True
    finally:
        _wait(qapp, lambda: not rec.running())
        page.deleteLater()


def test_upstream_s_live_thread_starts_reports_and_stops_cleanly(qapp, restore_args):
    # the real LiveThread (start_watch_thread), with a runner standing in for
    # the site's: it says it started, records one stream, and waits for Stop
    from ofscraper.sites.fansly import live as fansly_live

    seen = {}

    async def runner(watch, stop):
        seen["watch"] = watch
        loop = asyncio.get_running_loop()
        site = lr._site()
        events.emit_sync("live_watcher", state="started", site=site, watcher=None, loop=loop)
        events.emit_sync("live_stream", site=site, account_id="1", username="alice", status="recording")
        await stop.wait()
        events.emit_sync("live_stream", site=site, account_id="1", username="alice", status="stopped")
        events.emit_sync("live_watcher", state="stopped", site=site)

    rec = lr.LiveRecorder(start_thread=lambda: fansly_live.start_watch_thread(runner=runner))
    assert rec.start({})
    assert _wait(qapp, lambda: rec.recording_count() == 1)
    assert seen["watch"] is True
    rec.stop()
    assert _wait(qapp, lambda: not rec.running(), seconds=10)
    assert rec.rows()[0].status == "stopped"


def test_opening_the_page_saves_nothing(qapp, restore_args, stored):
    from ofscraper.gui.pages.live_page import LivePage

    page = LivePage(recorder=lr.LiveRecorder(start_thread=FakeThread))
    try:
        assert lr.SETTINGS_KEY not in stored
    finally:
        page.deleteLater()


def test_named_creators_stay_listed_while_they_aren_t_live(qapp, restore_args):
    rec, _ = _recorder(qapp, restore_args, all_creators=False, usernames=["alice"])
    try:
        site = rec.site
        _from_thread("live_poll", state="targets", site=site, targets=[{"username": "alice", "accountId": 1}])
        _from_thread("live_poll", state="ok", site=site, online=[])
        assert _wait(qapp, lambda: rec.poll["state"] == "idle")
        assert [(e.username, e.status) for e in rec.rows()] == [("alice", "offline")]
    finally:
        rec.stop()
        _wait(qapp, lambda: not rec.running())


def test_the_status_says_everyone_when_the_site_lists_nobody(qapp, restore_args, stored):
    # Fansly lists only the creators who are live, unless its terminal screen is open
    from ofscraper.gui.pages.live_page import LivePage

    rec = lr.LiveRecorder(start_thread=FakeThread)
    page = LivePage(recorder=rec)
    try:
        page.start_btn.click()
        rec.poll.update(state="waiting", next_at=time.time() + 30)
        assert page._status_line().startswith("Watching everyone you follow: 0 recording")
    finally:
        rec.stop()
        _wait(qapp, lambda: not rec.running())
        page.deleteLater()


def test_an_onlyfans_recording_and_its_mp4_count_as_one_file(qapp, restore_args, stored, monkeypatch):
    from ofscraper.classes.live_tui.state import StreamRowState
    from ofscraper.gui.pages.live_page import LivePage

    page = LivePage()
    try:
        for paths, shown in ((["a_1.mkv", "a_1.mp4"], "1"), (["a_1.mp4", "a_2.mp4"], "2"), ([], "")):
            entry = StreamRowState("1", "onlyfans", "1", "alice")
            entry.part_paths = [pathlib.Path("/x") / p for p in paths]
            monkeypatch.setattr(page.recorder, "rows", lambda: [entry])
            page._refresh()
            assert page.table.item(0, 4).text() == shown
    finally:
        page.deleteLater()


def test_stopping_a_fansly_recording_lets_ffmpeg_finish_at_once():
    """Since Python 3.12 its stdin was closed too early for the "q"."""
    from ofscraper.sites.fansly.live import run_ffmpeg

    # like ffmpeg: goes on after stdin ends, stops on "q"
    code = ("import sys, time\n"
            "for line in sys.stdin:\n"
            "    if line.strip() == 'q': sys.exit(0)\n"
            "time.sleep(60)\n")

    async def record():
        stop = asyncio.Event()
        running = asyncio.ensure_future(run_ffmpeg([sys.executable, "-c", code], stop))
        await asyncio.sleep(0.3)
        assert not running.done()
        began = time.monotonic()
        stop.set()
        return await running, time.monotonic() - began

    code_, took = asyncio.run(record())
    assert code_ == 0 and took < 10
