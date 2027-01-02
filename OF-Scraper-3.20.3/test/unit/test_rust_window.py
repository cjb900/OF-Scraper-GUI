"""The Rust window (trial): it gets every control, and falls back to PyQt6."""

import json
import os
import pathlib
import subprocess
import sys
import types

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]

_EVERY_CONTROL = r'''
import json, os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.argv = ["ofscraper", "--gui", "--site", sys.argv[1]]
import ofscraper.utils.args.accessors.read  # noqa: F401
from PyQt6.QtWidgets import *
app = QApplication(["x"])
from ofscraper.gui.signals import ensure_app_signals
ensure_app_signals()
from ofscraper.gui.main_window import MainWindow
from ofscraper.gui.rust_bridge import Describer
MainWindow._maybe_run_startup_dialogs = MainWindow._maybe_check_for_updates = lambda self: None
window = MainWindow()
window.show()
KINDS = (QAbstractButton, QLineEdit, QComboBox, QAbstractSpinBox, QTextEdit, QPlainTextEdit, QListWidget,
         QTableWidget, QSlider, QProgressBar)
PARTS = (QAbstractSpinBox, QComboBox, QTabBar, QAbstractItemView, QLineEdit, QCalendarWidget, QScrollBar)
describe = Describer()
counts, missing = {}, []

def shown(control, root):
    w = control
    while w is not None and w is not root:
        parent = w.parentWidget()
        if w.isHidden() or isinstance(parent, PARTS):
            return False
        if isinstance(parent, QStackedWidget) and parent.indexOf(w) >= 0 and parent.currentWidget() is not w:
            return False
        w = parent
    return True

def check(name, root):
    describe.begin()
    json.dumps(describe.widget(root))
    got = set(map(id, describe.widgets.values()))
    wanted = [c for c in root.findChildren(QWidget) if isinstance(c, KINDS) and shown(c, root)]
    counts[name] = len(wanted)
    missing.extend(f"{name}: {type(c).__name__}" for c in wanted if id(c) not in got)

window.stack.setCurrentWidget(window.scraper_stack)
for name in ("action_page", "model_page", "area_page", "url_input_page"):
    page = getattr(window, name)
    window.scraper_stack.setCurrentWidget(page)
    check(name, page)
window.scraper_stack.setCurrentWidget(window.table_page)
check("filters", window.table_page.sidebar)
for name, page in window._pages.items():
    if name == "scraper":
        continue
    window.stack.setCurrentWidget(page)
    tabs = page.findChildren(QTabWidget)
    for i in range(tabs[0].count() if tabs else 1):
        if tabs:
            tabs[0].setCurrentIndex(i)
        check(f"{name} {tabs[0].tabText(i) if tabs else ''}".strip(), page)
print("RESULT" + json.dumps({"counts": counts, "missing": missing}))
sys.stdout.flush()
os._exit(0)
'''


@pytest.mark.parametrize("site", ["onlyfans", "fansly"])
def test_every_control_of_every_page_is_described(tmp_path, site):
    script = tmp_path / "every_control.py"
    script.write_text(_EVERY_CONTROL)
    env = {**os.environ, "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / ".config"),
           "USERPROFILE": str(tmp_path), "PYTHONPATH": str(ROOT)}
    done = subprocess.run([sys.executable, "-P", str(script), site], env=env, cwd=tmp_path,
                          capture_output=True, text=True, timeout=120)
    line = next((x for x in done.stdout.splitlines() if x.startswith("RESULT")), None)
    assert line, done.stdout[-1500:] + done.stderr[-1500:]
    result = json.loads(line[len("RESULT"):])
    assert result["missing"] == []
    assert sum(result["counts"].values()) > 350
    assert ("config CDM" in result["counts"]) is (site == "onlyfans")


@pytest.fixture
def host():
    pytest.importorskip("PyQt6")
    from ofscraper.gui import rust_host

    return rust_host


def test_qt_can_be_chosen(host, monkeypatch):
    monkeypatch.setenv(host.ENV_FRONTEND, "qt")
    monkeypatch.setattr(host.subprocess, "Popen", lambda *a, **k: pytest.fail("started the Rust window"))
    assert host.run() is False


def test_no_program_for_this_system_uses_qt(host, monkeypatch):
    monkeypatch.delenv(host.ENV_FRONTEND, raising=False)
    monkeypatch.setattr(host, "binary", lambda: None)
    assert host.run() is False


@pytest.mark.parametrize(("code", "handled"), [(97, False), (127, False), (1, False), (0, True), (-15, True)])
def test_a_window_that_cannot_open_uses_qt(host, monkeypatch, tmp_path, code, handled):
    program = tmp_path / "window"
    program.write_text("x")
    seen = {}

    def popen(command, env):
        seen.update(json.loads(env[host.ENV_PLAN]))
        return types.SimpleNamespace(wait=lambda: code, terminate=lambda: None)

    monkeypatch.delenv(host.ENV_FRONTEND, raising=False)
    monkeypatch.setattr(host, "binary", lambda: program)
    monkeypatch.setattr(host.subprocess, "Popen", popen)
    monkeypatch.setattr(host.signal, "signal", lambda *a: None)
    monkeypatch.setattr("ofscraper.utils.args.accessors.read.retriveArgs",
                        lambda: types.SimpleNamespace(site="fansly", config=None))
    monkeypatch.setattr(sys, "argv", ["ofscraper", "--gui", "--site", "fansly", "-u", "someone"])
    assert host.run() is handled
    # the command line's options go to the site that starts, and only there
    assert [s["site"] for s in seen["start"]] == ["fansly"]
    assert seen["start"][0]["command"][-2:] == ["-u", "someone"]
    assert all("someone" not in s["command"] for s in seen["sites"])
    assert all(s["env"]["OFSC_GUI_CHILD"] == "1" and s["env"]["OFSC_GUI_EMBED"] == "0" for s in seen["sites"])


def test_the_hidden_platform_is_not_passed_on(monkeypatch):
    pytest.importorskip("PyQt6")
    from ofscraper.gui import rust_bridge

    monkeypatch.setenv("QT_QPA_PLATFORM", "xcb")
    rust_bridge.hide_windows()
    assert os.environ["QT_QPA_PLATFORM"] == "offscreen"
    rust_bridge.restore_environment()
    assert os.environ["QT_QPA_PLATFORM"] == "xcb"


def test_cancel_confirmed_after_the_run_ended_does_nothing(monkeypatch):
    pytest.importorskip("PyQt6")
    from ofscraper.gui.pages import table_page as tp

    page = types.SimpleNamespace(_scrape_active=True, _cancelling=False,
                                 _enter_cancelling_ui=lambda: pytest.fail("stuck on Cancelling…"))

    def question(*args):
        page._scrape_active = False  # it finishes while the question is open
        return tp.QMessageBox.StandardButton.Yes

    monkeypatch.setattr(tp.QMessageBox, "question", question)
    tp.TablePage._on_cancel_scrape_clicked(page)


@pytest.mark.parametrize(("system", "machine", "expected"), [
    ("Linux", "x86_64", "GUI window: the native Rust window"),
    ("Windows", "AMD64", "GUI window: the native Rust window"),
    ("Linux", "aarch64", "GUI window: PyQt6"),
    ("Darwin", "x86_64", "GUI window: PyQt6"),
])
def test_the_patch_script_says_which_window_opens(monkeypatch, system, machine, expected):
    import importlib.util

    spec = importlib.util.spec_from_file_location("_patch", ROOT / "patch_ofscraper_3.20.3_gui.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod.platform, "system", lambda: system)
    monkeypatch.setattr(mod.platform, "machine", lambda: machine)
    monkeypatch.setattr(mod.os, "confstr", lambda name: "glibc 2.39", raising=False)
    assert expected in mod._window_line()
    if system == "Linux" and machine == "x86_64":
        monkeypatch.setattr(mod.os, "confstr", lambda name: "glibc 2.36", raising=False)
        assert "needs a newer Linux" in mod._window_line()


def test_the_desktop_entry_names_the_window_and_its_icon(host, monkeypatch, tmp_path):
    monkeypatch.setattr(host.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    host._write_desktop_entry()
    text = (tmp_path / "applications" / f"{host.APP_ID}.desktop").read_text()
    icon = next(x[5:] for x in text.splitlines() if x.startswith("Icon="))
    assert pathlib.Path(icon).is_file()
    assert "NoDisplay=true" in text
    main = ROOT / "rust_native" / "src" / "main.rs"
    if main.is_file():
        assert f'APP_ID: &str = "{host.APP_ID}"' in main.read_text()


@pytest.fixture
def tools(monkeypatch):
    pytest.importorskip("PyQt6")
    from PyQt6.QtCore import QBuffer
    from PyQt6.QtGui import QPixmap
    from PyQt6.QtWidgets import QApplication, QWidget

    app = QApplication.instance() or QApplication(["x"])
    from ofscraper.gui.devtools.tools import GuiTools

    pixmap = QPixmap(2000, 1000)
    pixmap.fill()
    buffer = QBuffer()
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    asked = []

    def picture():
        asked.append(1)
        return bytes(buffer.data())

    monkeypatch.setattr(app, "_ofs_rust_bridge", types.SimpleNamespace(picture=picture), raising=False)
    window = QWidget()
    settings = {"screenshots": True}
    made = GuiTools(window, lambda: settings)
    made.for_test = types.SimpleNamespace(window=window, asked=asked, settings=settings)
    yield made
    window.deleteLater()


def test_a_screenshot_is_of_the_rust_window(tools):
    assert tools.screenshot(max_width=800)["size"] == "800x400"


def test_no_rust_screenshot_when_off_or_with_a_secret_behind_a_dialog(tools, monkeypatch):
    from ofscraper.gui.devtools.tools import ToolError

    tools.for_test.settings["screenshots"] = False
    with pytest.raises(ToolError, match="turned off"):
        tools.screenshot()
    tools.for_test.settings["screenshots"] = True
    # the page behind a dialog is in the picture too
    monkeypatch.setattr(tools, "_secret_on_screen",
                        lambda top: "the Authentication page is open" if top is tools.for_test.window else "")
    with pytest.raises(ToolError, match="Authentication"):
        tools.screenshot()
    assert tools.for_test.asked == []


def test_copying_reaches_the_rust_window(tmp_path):
    # its own process: QClipboard is changed for the whole process
    script = tmp_path / "copy.py"
    script.write_text("""
import types
from PyQt6.QtWidgets import QApplication
app = QApplication(["x", "-platform", "offscreen"])
from ofscraper.gui.rust_bridge import RustBridge
sent = []
RustBridge._install_clipboard(types.SimpleNamespace(app=app, link=types.SimpleNamespace(send=sent.append)))
for text in ("one", "two"):
    app.clipboard().setText(text)
print(sent)
""")
    done = subprocess.run([sys.executable, "-P", str(script)], capture_output=True, text=True, timeout=60,
                          env={**os.environ, "HOME": str(tmp_path), "PYTHONPATH": str(ROOT)}, cwd=tmp_path)
    assert done.returncode == 0, done.stderr[-800:]
    assert "{'e': 'copy', 'text': 'one'}, {'e': 'copy', 'text': 'two'}" in done.stdout


@pytest.fixture
def private_run(monkeypatch):
    """A bridge's sending part, with one creator loaded."""
    pytest.importorskip("PyQt6")
    from collections import deque

    from ofscraper.gui import rust_bridge
    from ofscraper.gui.utils import privacy_mode
    from ofscraper.gui.widgets import console_log

    monkeypatch.setattr(privacy_mode, "_loaded_subs_dicts", lambda: [{"jane_doe": types.SimpleNamespace(id="")}])
    monkeypatch.setattr(privacy_mode, "_KNOWN_CACHE", {"key": None, "names": None, "ids": None})
    monkeypatch.setattr(privacy_mode, "_enabled", True)
    monkeypatch.setattr(console_log, "_verbose", False)
    sent = []
    me = types.SimpleNamespace(
        _events=[], _latest={}, _said={}, _log=deque(maxlen=100), _log_new=0, _log_all=False,
        link=types.SimpleNamespace(send=sent.append),
    )
    bridge = rust_bridge.RustBridge
    return types.SimpleNamespace(
        me=me, sent=sent, privacy=privacy_mode,
        log=lambda level, text: bridge._on_log(me, level, text),
        send=lambda: bridge._send_events(me), switched=lambda on: bridge._on_privacy(me, on),
    )


def test_privacy_mode_hides_names_in_the_log_and_status(private_run):
    run = private_run
    run.log("INFO", "[bold]Fetching jane_doe[/bold] now")
    run.me._latest["status_message"] = ["Downloading jane_doe"]
    run.send()
    assert "jane_doe" not in json.dumps(run.sent)
    assert run.sent[0]["list"] == [["log", [["INFO", "Fetching [Hidden for Privacy] now"]]]]


def test_switching_privacy_mode_changes_what_is_already_shown(private_run):
    run = private_run
    run.privacy._enabled = False
    run.log("INFO", "Fetching jane_doe")
    run.me._latest["status_message"] = ["Downloading jane_doe"]
    run.send()
    assert json.dumps(run.sent).count("jane_doe") == 2
    run.sent.clear()
    run.privacy._enabled = True
    run.switched(True)
    run.send()
    assert [e[0] for e in run.sent[0]["list"]] == ["log_clear", "log"]
    assert "status_message" in run.sent[0]["latest"]
    assert "jane_doe" not in json.dumps(run.sent)


def test_debug_lines_need_verbose_log(private_run):
    private_run.log("DEBUG", "pacing")
    private_run.send()
    assert private_run.sent == []


def test_badges_are_masked_and_keep_their_state(private_run, monkeypatch):
    from PyQt6.QtWidgets import QApplication, QWidget

    app = QApplication.instance() or QApplication(["x"])
    from ofscraper.gui.signals import ensure_app_signals

    ensure_app_signals()
    from ofscraper.gui.rust_bridge import RustBridge
    from ofscraper.gui.widgets.model_badge_bar import ModelBadgeBar

    page = QWidget()
    bar = ModelBadgeBar(page)
    bar.reset_models(["jane_doe", "other"])
    bar.set_running("jane_doe")
    bar.set_result("jane_doe", False, "jane_doe: HTTP 500")
    me = types.SimpleNamespace(window=types.SimpleNamespace(table_page=page))
    shown = RustBridge._badges(me)
    assert [b[:2] for b in shown] == [["[Hidden for Privacy]", "fail"], ["[Hidden for Privacy]", "pending"]]
    assert "jane_doe" not in json.dumps(shown)
    private_run.privacy._enabled = False
    assert RustBridge._badges(me)[0][0] == "jane_doe"
    page.deleteLater()
    app.processEvents()


def test_privacy_mode_keeps_the_time_of_a_log_line(private_run):
    # ofscraper's IPv6 rule is a function; its text used to replace the time
    private_run.log("INFO", "16:37:46 [INFO] Fetching jane_doe from fe80::1ff:fe23:4567:890a")
    private_run.send()
    line = private_run.sent[0]["list"][0][1][0][1]
    assert line.startswith("16:37:46 [INFO] Fetching [Hidden for Privacy] from ")
    assert "function" not in line and "4567" not in line


def test_creators_pictures_are_sent_once_and_never_in_privacy_mode(monkeypatch):
    pytest.importorskip("PyQt6")
    import base64

    from PyQt6.QtGui import QColor, QIcon, QPixmap
    from PyQt6.QtWidgets import QApplication

    from ofscraper.gui import rust_bridge
    from ofscraper.gui.utils import privacy_mode

    app = QApplication.instance() or QApplication([])
    picture = QPixmap(40, 30)
    picture.fill(QColor(255, 0, 0))
    page = types.SimpleNamespace(_show_avatars=True, _avatar_cache={"jane_doe": QIcon(picture)})
    sent = []
    me = types.SimpleNamespace(
        window=types.SimpleNamespace(model_page=page), _faces_sent=set(),
        link=types.SimpleNamespace(send=sent.append),
    )
    me._faces_shown = lambda: rust_bridge.RustBridge._faces_shown(me)

    monkeypatch.setattr(privacy_mode, "_enabled", True)
    rust_bridge.RustBridge._send_faces(me)
    assert sent == []

    monkeypatch.setattr(privacy_mode, "_enabled", False)
    rust_bridge.RustBridge._send_faces(me)
    rust_bridge.RustBridge._send_faces(me)
    [[name, width, height, data]] = sent[0]["faces"]
    assert len(sent) == 1 and name == "jane_doe"
    pixels = base64.b64decode(data)
    assert len(pixels) == width * height * 4 and pixels[:4] == b"\xff\x00\x00\xff"

    page._show_avatars = False
    me._faces_sent.clear()
    rust_bridge.RustBridge._send_faces(me)
    assert len(sent) == 1 and app is not None


def test_avatars_load_when_privacy_mode_is_turned_off():
    pytest.importorskip("PyQt6")
    from ofscraper.gui.pages.model_selector_page import ModelSelectorPage

    loads = []
    page = types.SimpleNamespace(
        _filtered_names=[], _all_models={}, _show_avatars=True, _toggle_avatars=loads.append
    )
    ModelSelectorPage._on_privacy_mode_changed(page, True)
    assert loads == []
    ModelSelectorPage._on_privacy_mode_changed(page, False)
    assert loads == [True]
    page._show_avatars = False
    ModelSelectorPage._on_privacy_mode_changed(page, False)
    assert loads == [True]


def test_on_windows_the_programs_output_reaches_the_terminal(monkeypatch, capfd):
    import time

    from ofscraper.gui import rust_host

    code = ("import sys; sys.stdout.buffer.write('[OnlyFans] caf\\u00e9\\n'.encode()); "
            "sys.stdout.flush(); print('Traceback: broken', file=sys.stderr)")
    monkeypatch.setattr(rust_host.sys, "platform", "win32")
    process = rust_host._start([sys.executable, "-c", code], dict(os.environ))
    monkeypatch.undo()
    assert process.wait(20) == 0
    seen, end = "", time.monotonic() + 10
    while "broken" not in seen and time.monotonic() < end:
        seen += capfd.readouterr().out
        time.sleep(0.05)
    assert "[OnlyFans] caf\u00e9" in seen and "Traceback: broken" in seen


def test_the_scrape_clock_is_sent_when_it_changes():
    pytest.importorskip("PyQt6")
    from ofscraper.gui.rust_bridge import RustBridge

    label = types.SimpleNamespace(text=lambda: "1:05", isHidden=lambda: False)
    page = types.SimpleNamespace(findChild=lambda _kind: types.SimpleNamespace(elapsed_label=label))
    me = types.SimpleNamespace(window=types.SimpleNamespace(table_page=page), _elapsed="", _latest={})
    RustBridge._note_elapsed(me)
    assert me._latest == {"elapsed": ["1:05"]}
    me._latest = {}
    RustBridge._note_elapsed(me)
    assert me._latest == {}
    label.isHidden = lambda: True
    RustBridge._note_elapsed(me)
    assert me._latest == {"elapsed": [""]}


@pytest.fixture
def table_bridge(tmp_path, monkeypatch):
    """The results table with four rows, and the parts of the bridge it uses."""
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication

    from ofscraper.gui import rust_bridge
    from ofscraper.gui.utils import gui_settings
    from ofscraper.gui.widgets.data_table import MediaDataTable

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(gui_settings, "_settings_path", lambda: tmp_path / "gui_settings.json")
    table = MediaDataTable()
    prices = ["5", "Free", "20", "3"]
    table.load_data([
        {"index": i, "number": i + 1, "download_cart": "[]", "username": "jane", "downloaded": i == 2,
         "price": price, "post_id": 100 + i, "media_id": 200 + i, "text": "hi"}
        for i, price in enumerate(prices)
    ])
    bridge = rust_bridge.RustBridge
    me = types.SimpleNamespace(
        app=app, window=types.SimpleNamespace(table_page=types.SimpleNamespace(data_table=table)),
        _rows_reset=False, _rows_sent=4, _sorting=False, _sorted=False, _cells={}, _log=[], _log_new=0,
        _log_all=False, _log_height=0,
    )
    me._on_item = lambda item: bridge._on_item(me, item)
    bridge._install_table_hooks(me)
    yield types.SimpleNamespace(
        me=me, table=table, bridge=bridge, do=lambda **m: bridge._on_table(me, table, m),
        column=lambda c: [table.item(r, c).text() for r in range(table.rowCount())],
    )
    table.deleteLater()


def test_a_heading_sorts_the_results_both_ways(table_bridge):
    from ofscraper.gui.widgets.data_table import COLUMNS

    t, price = table_bridge, COLUMNS.index("Price")
    t.do(do="sort", col=price)
    assert t.column(COLUMNS.index("Media_ID")) == ["201", "203", "200", "202"]
    assert t.me._rows_reset and t.bridge._media_node(t.me, t.table, 1)["sort"] == [price, False]
    t.do(do="sort", col=price)
    assert t.column(COLUMNS.index("Media_ID")) == ["202", "200", "203", "201"]
    assert t.bridge._media_node(t.me, t.table, 1)["sort"] == [price, True]
    t.table.reset_filter()  # back in the order of the run
    assert "sort" not in t.bridge._media_node(t.me, t.table, 1)


def test_cart_clicks_reach_the_right_rows(table_bridge):
    from ofscraper.gui.widgets.data_table import COLUMNS

    t, cart = table_bridge, COLUMNS.index("Download_Cart")
    t.do(do="click", row=1, col=cart, media="201", rows=[[1, 1]])
    assert t.column(cart) == ["[]", "[added]", "[]", "[]"]
    assert (1, cart) in t.me._cells  # so the native table shows it
    # the rows were sorted while the click was on its way: nothing happens
    t.do(do="click", row=1, col=cart, media="999", rows=[[1, 1]])
    assert t.column(cart) == ["[]", "[added]", "[]", "[]"]
    t.do(do="toggle", row=0, col=0, media="200", rows=[[0, 0], [2, 3]])
    assert t.column(cart) == ["[added]"] * 4


def test_the_tables_menus_work_from_the_native_window(table_bridge):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication

    from ofscraper.gui import rust_bridge
    from ofscraper.gui.widgets.data_table import COLUMNS

    t, cart, seen = table_bridge, COLUMNS.index("Download_Cart"), []

    def choose(text):
        def _run():
            menu = QApplication.activePopupWidget()
            items = rust_bridge._menu_items(menu)
            seen.append([i["text"] for i in items if "text" in i])
            t.bridge._choose(t.me, menu, next(i["i"] for i in items if i.get("text") == text))
        QTimer.singleShot(50, _run)

    choose("Add selected to cart (3)")
    t.do(do="menu", row=0, col=cart, media="200", rows=[[0, 2]])
    assert t.column(cart) == ["[added]", "[added]", "[]", "[]"]  # the third is downloaded already

    choose('Hide "Price"')
    t.do(do="columns", col=COLUMNS.index("Price"))
    assert t.table.isColumnHidden(COLUMNS.index("Price"))
    choose("Price")  # in the "Show column" submenu
    t.do(do="columns", col=0)
    assert not t.table.isColumnHidden(COLUMNS.index("Price"))
    assert "Show column" in seen[2] and "Sticky columns" not in seen[2]


def test_links_for_manual_download_are_copied_from_the_table(table_bridge, monkeypatch):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication

    from ofscraper.gui import rust_bridge, site_context
    from ofscraper.gui.widgets.data_table import COLUMNS

    monkeypatch.setattr(site_context, "current_site", lambda: "onlyfans")
    t, copied = table_bridge, []
    monkeypatch.setattr(type(t.table), "_copy_links", lambda self, links: copied.append(links))
    for row, (post, chat, area) in zip(
        t.table._display_data, [("11", "77", "Messages"), ("12", "", "Timeline"), ("12", "", "Timeline"), ("13", "", "Stories")]
    ):
        row.update(post_id=post, chat_id=chat, responsetype=area, username="bob")
    texts = []

    def choose(start):
        def _run():
            menu = QApplication.activePopupWidget()
            items = [i for i in rust_bridge._menu_items(menu) if "text" in i]
            texts.append([i["text"] for i in items])
            pick = next((i["i"] for i in items if i["text"].startswith(start)), None)
            menu.close() if pick is None else t.bridge._choose(t.me, menu, pick)
        QTimer.singleShot(50, _run)

    choose("Copy 2 links for manual download")
    t.do(do="menu", row=0, col=3, media="200", rows=[[0, 3]])
    choose("Copy link")
    t.do(do="menu", row=3, col=3, media=t.table.item(3, COLUMNS.index("Media_ID")).text(), rows=[[3, 3]])
    assert copied == [["https://onlyfans.com/my/chats/chat/77/?firstId=11", "https://onlyfans.com/12/bob"]]
    assert not any(x.startswith("Copy") for x in texts[1])  # a story has no such link


def test_the_speed_follows_the_data_as_it_arrives(monkeypatch):
    pytest.importorskip("PyQt6")
    import asyncio

    from ofscraper.gui.rust_bridge import Speed
    from ofscraper.managers.sessionmanager.ofsession import download_session

    monkeypatch.setattr(download_session, "get_token", download_session.get_token)
    speed, asked = Speed(), []
    speed.install()

    async def acquire(size):
        asked.append(size)

    async def chunks():
        for _ in range(4):
            yield b"x" * 250

    session = types.SimpleNamespace(leaky_bucket=types.SimpleNamespace(acquire=acquire))
    session.get_token = lambda size: download_session.get_token(session, size)

    async def download():
        return [len(c) async for c in download_session.chunk_with_limit(session, chunks)()]

    assert speed.now(0.0) == 0.0
    assert asyncio.run(download()) == asked == [250] * 4
    assert speed.now(0.2) is None  # too soon for a new figure
    assert speed.now(2.0) == 500.0
    for at in range(3, 12):
        last = speed.now(float(at))
    assert last == 0.0  # nothing has arrived for a while


def test_the_log_height_is_kept(table_bridge):
    from ofscraper.gui.utils import gui_settings

    gui_settings.save_gui_settings({"theme": "dark"})
    table_bridge.bridge._keep_log_height(table_bridge.me, 240)
    assert gui_settings.load_gui_settings() == {"theme": "dark", "native_log_height": 240}
    assert table_bridge.bridge._saved_log_height(table_bridge.me) == 240


def test_docker_keeps_the_pyqt6_window(host, monkeypatch):
    from ofscraper.gui.utils import install_info

    monkeypatch.delenv(host.ENV_FRONTEND, raising=False)
    monkeypatch.setattr(install_info, "in_docker", lambda: False)
    assert host.wanted()
    monkeypatch.setattr(install_info, "in_docker", lambda: True)
    assert not host.wanted()
    monkeypatch.setenv(host.ENV_FRONTEND, "rust")
    assert host.wanted()


def test_help_pictures_are_sent_at_the_size_they_are_drawn(tmp_path):
    pytest.importorskip("PyQt6")
    import base64

    from PyQt6.QtCore import QUrl
    from PyQt6.QtGui import QColor, QImage
    from PyQt6.QtWidgets import QApplication, QTextBrowser

    from ofscraper.gui import rust_bridge

    app = QApplication.instance() or QApplication([])
    for name in ("a picture.png", "other.png"):
        image = QImage(800, 400, QImage.Format.Format_RGB32)
        image.fill(QColor(255, 0, 0))
        assert image.save(str(tmp_path / name))
    src = QUrl.fromLocalFile(str(tmp_path / "a picture.png")).toString()
    viewer = QTextBrowser()
    viewer.setHtml(f'<p><img src="{src}" width="600"></p>')
    found = rust_bridge._pictures(viewer.toHtml())
    assert list(found.values()) == [[800, 400]]
    sent = []
    me = types.SimpleNamespace(app=app, link=types.SimpleNamespace(send=sent.append))
    send = lambda *a: rust_bridge.RustBridge._send_picture(me, viewer, *a)
    send(next(iter(found)), 300)
    name, width, height, data = sent[0]["faces"][0]
    assert (name, width, height) == (next(iter(found)), 300, 150)
    assert base64.b64decode(data)[:4] == bytes([255, 0, 0, 255])
    # only pictures of the page shown
    send(QUrl.fromLocalFile(str(tmp_path / "other.png")).toString(), 300)
    assert len(sent) == 1


def test_help_links_and_search_move_the_native_page(monkeypatch):
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication

    from ofscraper.gui import rust_bridge
    from ofscraper.gui.pages import help_page

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(help_page.HelpPage, "_scroll_to_name", help_page.HelpPage._scroll_to_name)
    monkeypatch.setattr(help_page.HelpBrowser, "find", help_page.HelpBrowser.find)
    sent = []
    me = types.SimpleNamespace(
        app=app, _help_jump=None, link=types.SimpleNamespace(send=sent.append),
        describe=types.SimpleNamespace(ident=lambda w: 7),
    )
    rust_bridge.RustBridge._install_help_hooks(me)
    viewer = help_page.HelpBrowser()
    viewer.setHtml('<h2><a name="set-up"></a>Set up</h2><p>Use the <b>right</b> button.</p>')
    page = types.SimpleNamespace(
        viewer=viewer, _rendered=types.SimpleNamespace(anchors={"old": "set-up"}),
        _scroll_to_anchor_manual=lambda *a: True,
    )
    help_page.HelpPage._scroll_to_name(page, "set-up", 12)  # only keeps its place
    rust_bridge.RustBridge._send_jump(me)
    help_page.HelpPage._scroll_to_name(page, "old")
    rust_bridge.RustBridge._send_jump(me)
    assert viewer.find("right")
    rust_bridge.RustBridge._send_jump(me)
    assert sent == [
        {"e": "jump", "id": 7, "name": "set-up"},
        {"e": "jump", "id": 7, "text": "Use the right button.", "nth": 0},
    ]


def test_find_goes_on_from_a_jump_and_says_when_nothing_is_found(monkeypatch):
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication

    from ofscraper.gui import rust_bridge
    from ofscraper.gui.pages import help_page

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(help_page.HelpPage, "_scroll_to_name", help_page.HelpPage._scroll_to_name)
    monkeypatch.setattr(help_page.HelpBrowser, "find", help_page.HelpBrowser.find)
    me = types.SimpleNamespace(app=app, _help_jump=None)
    rust_bridge.RustBridge._install_help_hooks(me)
    page = help_page.HelpPage()
    page._rendered = None
    page.viewer.setHtml('<ul><li>Docker</li></ul><p>x</p><h2><a name="d"></a>Docker</h2><p>Docker too</p>')
    page._scroll_to_name("d")
    page.find_edit.setText("docker")

    def found():
        page._find()
        return me._help_jump[1]

    assert found() == {"text": "Docker", "nth": 1}  # the heading, not the list above it
    assert found() == {"text": "Docker too", "nth": 0}
    assert found() == {"text": "Docker", "nth": 0}  # round to the top
    assert page.find_result.isHidden()
    page.find_edit.setText("nothing like it")
    assert found() == {"text": "", "nth": 0}
    assert not page.find_result.isHidden() and not page.viewer.textCursor().hasSelection()
    page.find_edit.setText("docker")
    assert page.find_result.isHidden()
    page.deleteLater()


def test_clicking_a_profile_selects_it(tmp_path, monkeypatch):
    """Its rows look plain: every list item may have a tick box, these have none."""
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication

    from ofscraper.gui import rust_bridge
    from ofscraper.gui.dialogs import profile_dialog
    from ofscraper.utils.profiles import data

    app = QApplication.instance() or QApplication([])
    from ofscraper.gui.signals import ensure_app_signals

    ensure_app_signals()
    monkeypatch.setattr(data, "get_profile_names", lambda: ["main_profile", "a_profile", "b_profile"])
    monkeypatch.setattr(data, "get_active_profile", lambda: "main_profile")
    page = profile_dialog.ProfilePage()
    describe = rust_bridge.Describer()

    def shown():
        return describe.widget(page.profile_list)["items"]

    assert not any("on" in row for row in shown())
    for row in (1, 2, 2):  # the chosen one stays chosen when clicked again
        rust_bridge.apply_value(page.profile_list, {"v": row != 2 or not shown()[2].get("sel"), "rows": [row]})
        assert [r["i"] for r in shown() if r.get("sel")] == [row]
        assert page._get_selected_profile() == ("a_profile", "b_profile")[row - 1]
        assert page.delete_btn.isEnabled() and page.rename_btn.isEnabled() and page.set_default_btn.isEnabled()
    rust_bridge.apply_value(page.profile_list, {"v": True, "rows": [0]})
    assert not page.delete_btn.isEnabled()
    assert app is not None


def test_list_rows_with_a_tick_box_are_still_ticked():
    pytest.importorskip("PyQt6")
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication, QListWidget

    from ofscraper.gui import rust_bridge

    app = QApplication.instance() or QApplication([])
    box = QListWidget()
    box.addItems(["one", "two"])
    box.show()
    for i in range(2):
        box.item(i).setCheckState(Qt.CheckState.Unchecked)
    rust_bridge.apply_value(box, {"v": True, "rows": [0, 1]})
    assert [r["on"] for r in rust_bridge.Describer().widget(box)["items"]] == [True, True]
    assert app is not None


def test_enter_in_a_small_box_presses_ok():
    pytest.importorskip("PyQt6")
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication, QInputDialog, QLineEdit

    from ofscraper.gui import rust_bridge

    app = QApplication.instance() or QApplication([])
    seen = []

    def answer():
        dialog = app.activeModalWidget()
        me = types.SimpleNamespace(app=app, window=None, describe=rust_bridge.Describer())
        node = next(n for n in rust_bridge.RustBridge._dialogs(me) if n["id"] == dialog.property("_rust_id"))
        box = dialog.findChild(QLineEdit)
        seen.append(node["focus"] == box.property("_rust_id"))
        rust_bridge.apply_value(box, {"v": "testing", "done": True, "enter": True})
        if dialog.isVisible():  # Enter did nothing: don't wait for ever
            dialog.reject()

    QTimer.singleShot(50, answer)
    assert QInputDialog.getText(None, "Create Profile", "Name:") == ("testing", True)
    assert seen == [True]


def test_shift_enter_searches_back(monkeypatch):
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication

    from ofscraper.gui import rust_bridge
    from ofscraper.gui.pages import help_page

    app = QApplication.instance() or QApplication([])
    from ofscraper.gui.signals import ensure_app_signals

    ensure_app_signals()
    found = []
    monkeypatch.setattr(help_page.HelpPage, "_find", lambda self, backward=False: found.append(backward))
    page = help_page.HelpPage()
    assert rust_bridge.Describer().widget(page.find_edit)["stay"] == 1
    for shift in (False, True, False):
        rust_bridge.apply_value(page.find_edit, {"v": "x", "done": True, "enter": True, "shift": shift})
    assert found == [False, True, False]
    assert app is not None
