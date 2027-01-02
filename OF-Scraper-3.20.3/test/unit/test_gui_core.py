"""The GUI's own signals, timers and questions (gui/core), which need no PyQt6."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from ofscraper.gui.core import ask as ask_mod
from ofscraper.gui.core import loop as loop_mod
from ofscraper.gui.core.ask import Answer, Question, ask
from ofscraper.gui.core.events import Signal
from ofscraper.gui.core.loop import MainLoop, Timer

pytestmark = pytest.mark.unit
ROOT = Path(__file__).resolve().parents[2]


class Hub:
    changed = Signal(str)
    done = Signal()
    speed = Signal(float)


@pytest.fixture
def plain(monkeypatch):
    """The plain loop, also when another test left a Qt application behind."""
    loop = MainLoop()
    monkeypatch.setattr(loop_mod, "current", lambda: loop)
    return loop


def _in_thread(fn):
    t = threading.Thread(target=fn)
    t.start()
    t.join(5)
    assert not t.is_alive()


def test_each_object_has_its_own_signal(plain):
    a, b, got = Hub(), Hub(), []
    a.changed.connect(got.append)
    b.changed.emit("b")
    a.changed.emit("a")
    assert got == ["a"]


def test_a_slot_may_take_fewer_arguments(plain):
    hub, got = Hub(), []
    hub.changed.connect(lambda: got.append("none"))
    hub.changed.connect(lambda *a: got.append(a))
    hub.changed.emit("x")
    assert got == ["none", ("x",)]


def test_emit_checks_the_number_of_arguments(plain):
    with pytest.raises(TypeError):
        Hub().changed.emit()
    with pytest.raises(TypeError):
        Hub().done.emit(1)


def test_a_whole_number_sent_as_a_float_arrives_as_one(plain):
    hub, got = Hub(), []
    hub.speed.connect(got.append)
    hub.speed.emit(5)
    assert isinstance(got[0], float)


def test_from_another_thread_the_slot_waits_for_the_main_thread(plain):
    hub, got = Hub(), []
    hub.changed.connect(lambda v: got.append((v, loop_mod.on_main_thread())))
    _in_thread(lambda: [hub.changed.emit(str(i)) for i in range(3)])
    assert got == []
    plain.run_pending()
    assert got == [("0", True), ("1", True), ("2", True)]


def test_direct_and_queued(plain):
    hub, direct, queued = Hub(), [], []
    hub.changed.connect(lambda _v: direct.append(loop_mod.on_main_thread()), "direct")
    hub.changed.connect(queued.append, "queued")
    hub.changed.emit("x")
    assert direct == [True] and queued == []
    plain.run_pending()
    assert queued == ["x"]
    _in_thread(lambda: hub.changed.emit("y"))
    assert direct == [True, False]


def test_qt_connection_types_are_understood(plain):
    QtCore = pytest.importorskip("PyQt6.QtCore")
    hub, got = Hub(), []
    hub.changed.connect(got.append, QtCore.Qt.ConnectionType.QueuedConnection)
    hub.changed.emit("x")
    assert got == []
    plain.run_pending()
    assert got == ["x"]


def test_a_disconnected_slot_gets_nothing_that_was_still_waiting(plain):
    hub, got = Hub(), []
    hub.changed.connect(got.append)
    _in_thread(lambda: hub.changed.emit("x"))
    hub.changed.disconnect(got.append)
    plain.run_pending()
    assert got == []
    with pytest.raises(TypeError):
        hub.changed.disconnect(got.append)


def test_a_connected_object_is_not_kept_alive(plain):
    import gc
    import weakref

    class Page:
        def slot(self, _v):
            raise AssertionError("called after it was gone")

    hub, page = Hub(), Page()
    hub.changed.connect(page.slot)
    ref = weakref.ref(page)
    del page
    gc.collect()
    assert ref() is None
    hub.changed.emit("x")


def test_a_widget_qt_deleted_is_left_alone(plain):
    QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6 import sip

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    assert app is not None
    label, hub = QtWidgets.QLabel(), Hub()
    hub.changed.connect(label.setText)
    hub.changed.emit("x")
    assert label.text() == "x"
    sip.delete(label)
    hub.changed.emit("y")


def test_one_failing_slot_does_not_stop_the_next(plain, monkeypatch):
    errors, got, hub = [], [], Hub()
    monkeypatch.setattr(sys, "excepthook", lambda kind, *_: errors.append(kind))
    hub.done.connect(lambda: 1 / 0)
    hub.done.connect(lambda: got.append(1))
    hub.done.emit()
    assert errors == [ZeroDivisionError] and got == [1]


def test_the_plain_loop_runs_in_order_and_quits(plain):
    got = []
    plain.call_later(40, lambda: (got.append("later"), plain.quit()))
    plain.call_later(20, lambda: got.append("cancelled")).cancel()
    _in_thread(lambda: plain.post(lambda: got.append("posted")))
    plain.run()
    assert got == ["posted", "later"]


def test_timer_repeats_until_stopped(plain):
    got = []
    timer = Timer(10, lambda: (got.append(1), timer.stop() if len(got) == 3 else None))
    timer.start()
    end = time.monotonic() + 3
    while timer.isActive() and time.monotonic() < end:
        plain.run_pending()
        time.sleep(0.002)
    time.sleep(0.03)
    plain.run_pending()
    assert len(got) == 3


def test_calls_and_timers_run_in_qts_loop():
    QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
    from ofscraper.gui.core import qt_front

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    assert loop_mod.current() is qt_front.loop()
    got = []
    _in_thread(lambda: loop_mod.call_later(20, lambda: got.append(loop_mod.on_main_thread())))
    loop_mod.call_later(20, lambda: got.append("cancelled")).cancel()
    timer = Timer(10, lambda: got.append("tick"))
    timer.start()
    end = time.monotonic() + 3
    while (got.count("tick") < 2 or True not in got) and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)
    timer.stop()
    assert got.count("tick") >= 2 and True in got and "cancelled" not in got


def test_a_front_end_answers_questions(monkeypatch):
    asked = []

    class Front:
        @staticmethod
        def ask(question, parent):
            asked.append(question.title)
            return Answer(yes=True, checked=True)

    monkeypatch.setattr(ask_mod, "_front", Front)
    assert ask(Question("T", "text")) == Answer(True, True)
    assert asked == ["T"]


def test_with_nobody_to_ask_the_answer_is_no(monkeypatch):
    monkeypatch.setattr(ask_mod, "_current_front", lambda: None)
    assert not ask(Question("T", "text", default_yes=True)).yes


def test_the_pyqt6_box_shows_the_whole_question(monkeypatch):
    QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
    from ofscraper.gui.core import qt_front

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    assert app is not None
    Box, seen = QtWidgets.QMessageBox, {}

    def fake_exec(box):
        yes, no = box.button(Box.StandardButton.Yes), box.button(Box.StandardButton.No)
        seen.update(text=box.text(), more=box.informativeText(), yes=yes.text(), no=no.text(),
                    default=box.defaultButton() is yes, icon=box.icon())
        box.checkBox().setChecked(True)
        return Box.StandardButton.Yes

    monkeypatch.setattr(Box, "exec", fake_exec)
    answer = qt_front.ask(Question("T", "<b>x</b>", details="more", rich=True, icon="warning", yes="Start",
                                   no="Cancel", default_yes=True, checkbox="Don't ask"))
    assert answer == Answer(True, True)
    assert seen == {"text": "<b>x</b>", "more": "more", "yes": "Start", "no": "Cancel",
                    "default": True, "icon": Box.Icon.Warning}


NO_QT = r"""
import sys, threading

class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] == "PyQt6":
            raise ModuleNotFoundError(f"No module named {name!r}", name="PyQt6")

sys.meta_path.insert(0, Block())

from ofscraper.gui.core import ask, loop
from ofscraper.gui.signals import app_signals
from ofscraper.gui.utils import (
    cart_confirm, config_validation, crash_diagnostics, disk_space_check, host_callbacks,
    key_mode_warning, live_recorder, progress_bridge, scrape_confirm, shutdown, workflow,
)

asked, seen = [], []

class Front:
    @staticmethod
    def ask(question, parent):
        asked.append(question.title)
        return ask.Answer(yes=True)

    @staticmethod
    def tell(title, text, icon, parent):
        asked.append(title)

ask.set_front(Front)
wf = workflow.GUIWorkflow(None)
wf._run_scraper_thread = lambda: (app_signals.status_message.emit("from the scraper"),
                                  app_signals.scraping_finished.emit())
wf._set_args = lambda *a, **k: None
app_signals.status_message.connect(lambda t: seen.append((t, loop.on_main_thread())))
main = loop.current()
assert type(main) is loop.MainLoop
app_signals.scraping_finished.connect(main.quit)
app_signals.action_selected.emit({"metadata"})
app_signals.metadata_options_changed.emit({"mode": "complete"})
main.call_later(20000, main.quit)
wf._start_scraping()
main.run()
assert ("from the scraper", True) in seen, seen
assert "Mark everything as downloaded?" in asked, asked
live_recorder.LiveRecorder()
assert not [m for m in sys.modules if m.startswith("PyQt6")]
print("OK")
"""


def test_the_scraping_workflow_runs_without_pyqt6(tmp_path):
    """A run from the action to its end, in a Python where PyQt6 can't be imported."""
    env = {**os.environ, "PYTHONPATH": str(ROOT), "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path)}
    out = subprocess.run([sys.executable, "-c", NO_QT], env=env, cwd=tmp_path, capture_output=True,
                         text=True, timeout=120)
    assert out.stdout.strip().endswith("OK"), out.stdout[-2000:] + out.stderr[-4000:]


def test_only_the_qt_front_mentions_pyqt6():
    for path in (ROOT / "ofscraper/gui/core").glob("*.py"):
        if path.name != "qt_front.py":
            lines = [x.strip() for x in path.read_text(encoding="utf-8").splitlines()]
            assert not [x for x in lines if x.startswith(("import PyQt6", "from PyQt6"))], path.name
