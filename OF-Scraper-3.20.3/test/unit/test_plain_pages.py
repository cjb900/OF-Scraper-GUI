"""Pages without PyQt6 (v583): under the Rust window they are plain objects,
and hold the same as the PyQt6 ones."""

import importlib
import json
import os
import pathlib
import subprocess
import sys
import threading
import time
import types

import pytest

from ofscraper.gui.core import describe, loop, widgets

PAGES = {
    "profiles": ("ofscraper.gui.dialogs.profile_dialog", "ProfilePage"),
    "merge": ("ofscraper.gui.dialogs.merge_dialog", "MergePage"),
    "tools": ("ofscraper.gui.pages.tools_page", "ToolsPage"),
    "help": ("ofscraper.gui.pages.help_page", "HelpPage"),
}
MODULES = ("ofscraper.gui.toolkit", "ofscraper.gui.dialogs.postgres_panel",
           "ofscraper.gui.dialogs.postgres_creators_panel", *(m for m, _ in PAGES.values()))


@pytest.fixture
def qapp():
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from ofscraper.gui.signals import ensure_app_signals

    ensure_app_signals()
    return app


@pytest.fixture
def plain(monkeypatch, qapp, tmp_path):
    """``plain(name)`` -> the page's module as the Rust window's process loads it."""
    from ofscraper.gui import site_context
    from ofscraper.gui.utils import postgres_setup as pg
    from ofscraper.gui.utils import tools_runner as tr
    from ofscraper.utils.profiles import data

    monkeypatch.setattr(site_context, "default_config_home", lambda: tmp_path, raising=False)
    monkeypatch.setattr(data, "get_profile_names", lambda: ["main_profile", "a_profile", "b_profile"])
    monkeypatch.setattr(data, "get_active_profile", lambda: "main_profile")
    monkeypatch.setattr(pg, "enabled", lambda: False)
    monkeypatch.setattr(pg, "active_url", lambda: "")
    monkeypatch.setattr(pg, "saved_url", lambda: "")
    monkeypatch.setattr(pg, "default_data_folder", lambda: "/d")
    monkeypatch.setattr(tr, "local_creators", lambda _f: [tr.Creator("alice", "/d/1/user_data.db")])
    from ofscraper.gui.utils import gui_settings

    from ofscraper.gui.utils import help_docs

    def no_network(*_a, **_k):
        raise RuntimeError("no network in tests")

    monkeypatch.setattr(help_docs, "_fetch", no_network)
    monkeypatch.setattr(help_docs, "default_cache_dir", lambda: tmp_path / "cache")
    kept: dict = {}
    monkeypatch.setattr(gui_settings, "load_gui_settings", lambda: json.loads(json.dumps(kept)))
    monkeypatch.setattr(gui_settings, "save_gui_settings", lambda d, **k: kept.update(d) or True)

    def load(name):
        module, _ = PAGES[name]
        with monkeypatch.context() as m:
            m.setenv("OFSC_GUI_RUST", "1:x")
            for loaded in MODULES:
                m.delitem(sys.modules, loaded, raising=False)
            # the package keeps its modules as attributes too: put those back
            for loaded in MODULES:
                package, _, short = loaded.rpartition(".")
                package = importlib.import_module(package)
                if hasattr(package, short):
                    m.setattr(package, short, getattr(package, short))
            found = importlib.import_module(module)
            for loaded in MODULES:
                sys.modules.pop(loaded, None)
        return found

    yield load
    del widgets.open_dialogs[:]


def _page(module, name):
    page = getattr(module, PAGES[name][1])()
    page.set_on_screen(True)
    return page


def _nodes(describer, page):
    describer.begin()

    def bare(node):
        if isinstance(node, dict):
            # Help's text has its own tests: each window gets its own HTML
            return {k: bare(v) for k, v in node.items() if k not in ("id", "html", "cut") or v == 1}
        return [bare(x) for x in node] if isinstance(node, list) else node

    return bare(json.loads(json.dumps(describer.widget(page))))


def _until(done, seconds=10):
    from PyQt6.QtWidgets import QApplication

    end = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < end, "nothing happened"
        QApplication.instance().processEvents()
        time.sleep(0.005)


@pytest.mark.parametrize("name", list(PAGES))
def test_a_plain_page_shows_what_the_pyqt6_one_does(plain, qapp, name):
    from ofscraper.gui import rust_bridge

    ours = _page(plain(name), name)
    module, cls = PAGES[name]
    theirs = getattr(importlib.import_module(module), cls)()
    theirs.show()
    qapp.processEvents()
    if name == "profiles":
        for page in (ours, theirs):  # Qt may choose the first row by itself
            page.profile_list.setCurrentRow(1)
    plain_view, qt_view = describe.Describer(widgets), rust_bridge.Describer()
    for at in range(ours.tabs.count() if name == "merge" else 1):
        if name == "merge":
            ours.tabs.setCurrentIndex(at)
            theirs.tabs.setCurrentIndex(at)
        assert _nodes(plain_view, ours) == _nodes(qt_view, theirs)
    if name == "tools":
        for at in range(ours.tool_combo.count()):
            ours.tool_combo.setCurrentIndex(at)
            theirs.tool_combo.setCurrentIndex(at)
            qapp.processEvents()  # Qt shows new controls a moment later
            assert _nodes(plain_view, ours) == _nodes(qt_view, theirs)
    theirs.deleteLater()


def test_ported_pages_never_import_pyqt6():
    import ofscraper.gui

    root = pathlib.Path(ofscraper.gui.__file__).parent
    for module in MODULES[1:]:
        text = (root / (module.removeprefix("ofscraper.gui.").replace(".", "/") + ".py")).read_text("utf-8")
        assert "import PyQt6" not in text and "from PyQt6" not in text, module
    for module in ("widgets", "describe", "events", "loop", "ask"):
        source = (root / "core" / f"{module}.py").read_text("utf-8")
        assert "from PyQt6" not in source and "import PyQt6" not in source, module


def test_profile_buttons_and_questions(plain, tmp_path, monkeypatch):
    from ofscraper.utils.paths import common

    monkeypatch.setattr(common, "get_config_home", lambda: tmp_path)
    (tmp_path / "a_profile").mkdir()
    page = _page(plain("profiles"), "profiles")
    view = describe.Describer(widgets)
    describe.apply_value(widgets, page.profile_list, {"v": True, "rows": [1]})
    assert page.delete_btn.isEnabled()

    seen = []

    def answer(button):
        def go():
            node = view.dialog(widgets.open_dialogs[-1])
            seen.append(node)
            view.widgets[next(b["id"] for b in node["buttons"] if b["text"] == button)].click()
        return go

    loop.call_later(10, answer("No"))
    page.delete_btn.click()
    assert (tmp_path / "a_profile").is_dir()
    loop.call_later(10, answer("Yes"))
    page.delete_btn.click()
    assert not (tmp_path / "a_profile").exists()
    assert seen[0]["title"] == "Delete Profile" and "'a_profile'" in seen[0]["text"] and seen[0]["modal"]
    assert not widgets.open_dialogs

    def name_it():
        dialog = widgets.open_dialogs[-1]
        node = view.dialog(dialog)
        assert node["focus"] == view.ident(dialog.box)
        describe.apply_value(widgets, dialog.box, {"v": "new", "done": True, "enter": True})

    loop.call_later(10, name_it)
    page.create_btn.click()
    assert (tmp_path / "new_profile").is_dir()
    # closed without an answer: nothing is made
    loop.call_later(10, lambda: widgets.open_dialogs[-1].close())
    page.create_btn.click()
    assert [p.name for p in tmp_path.iterdir()] == ["new_profile"]


def test_rich_text_is_told_apart_as_qt_does(qapp):
    from PyQt6.QtCore import Qt

    for text in ("", "a < b", "<b>x</b>", "see <i>this</i>", "<folder>/<creator id>/x", "a<br>b", "x <hr/>",
                 "<a href='x'>y</a>", "1 <2 > 3", "<folder> <b>x</b>", "</b>"):
        assert widgets.Qt.mightBeRichText(text) == Qt.mightBeRichText(text), text


def test_closing_a_question_is_the_careful_answer(qapp):
    box = widgets.QMessageBox
    buttons = box.StandardButton
    loop.call_later(10, lambda: widgets.open_dialogs[-1].close())
    assert box.question(None, "t", "x", buttons.Yes | buttons.No) == buttons.No
    loop.call_later(10, lambda: widgets.open_dialogs[-1].press_default())
    assert box.question(None, "t", "x", buttons.Yes | buttons.No, buttons.Yes) == buttons.Yes


def test_a_tools_output_arrives_as_it_runs_and_cancel_stops_it(plain, monkeypatch):
    page = _page(plain("tools"), "tools")
    code = "import time; print('caf\\u00e9', flush=True); time.sleep(30)"
    monkeypatch.setattr(page, "_command", lambda apply: [sys.executable, "-X", "utf8", "-c", code])
    page.preview_btn.click()
    assert page.cancel_btn.isEnabled() and not page.preview_btn.isEnabled()
    _until(lambda: "café" in page.output.toPlainText().split("\n"))
    page.cancel_btn.click()
    _until(lambda: page._process is None)
    assert page.output.toPlainText().endswith("Cancelled.")
    monkeypatch.setattr(page, "_command", lambda apply: ["/no/such/program"])
    page.preview_btn.click()
    _until(lambda: page._process is None)
    assert "Couldn't start the tool." in page.output.toPlainText()


def test_programs_end_with_the_gui(qapp):
    process = widgets.QProcess()
    ended = []
    process.finished.connect(lambda code, _s: ended.append(code))
    process.start(sys.executable, ["-c", "import time; time.sleep(30)"])
    widgets.stop_programs()
    _until(lambda: ended)
    assert ended[0] != 0


def test_background_work_answers_on_the_main_thread(qapp):
    got = []

    def work(x):
        if x is None:
            raise SystemExit("maintenance")
        return x, threading.current_thread() is threading.main_thread()

    for value in (1, None):
        worker = widgets.Worker(work, value)
        worker.signals.finished.connect(lambda r: got.append((r, threading.current_thread() is threading.main_thread())))
        worker.signals.error.connect(lambda e: got.append(e))
        widgets.QThreadPool.globalInstance().start(worker)
        _until(lambda: len(got) == (1 if value else 2))
    assert got == [((1, False), True), "SystemExit: maintenance"]


def test_creators_table_sorts_filters_and_deletes(plain, monkeypatch):
    module = importlib.import_module("ofscraper.gui.utils.postgres_creators")
    from ofscraper.gui.utils import postgres_setup as pg

    def creator(i, name, size):
        fields = dict(model_id=i, username=name, media=size, downloaded=1, missing=0, size=size, posts=1,
                      messages=0, stories=0, other=0, newest_post="2026-01-01", last_seen="2026-01-02")
        return types.SimpleNamespace(**fields)

    held = [creator(1, "amy", 9), creator(2, "zoe", 10), creator(3, "Bob", 8)]
    deleted = []
    monkeypatch.setattr(pg, "active_url", lambda: "postgresql://u:p@h/db")
    monkeypatch.setattr(pg, "driver_installed", lambda: True)
    monkeypatch.setattr(module, "list_creators", lambda *_: [c for c in held if c.model_id not in deleted])
    monkeypatch.setattr(module, "creator_details", lambda *_: types.SimpleNamespace(
        names=[("bob", "", "")], breakdown=[("Posts", "images", 8, 1, 8)]))
    monkeypatch.setattr(module, "delete_creators", lambda _u, _s, ids, forget_names: deleted.extend(ids) or {"t": 4})
    page = _page(plain("merge"), "merge")
    page.tabs.setCurrentIndex(2)
    panel = page.creators_panel
    _until(lambda: panel.table.rowCount() == 3)
    names = [panel.table.item(r, 0).text() for r in range(3)]
    assert names == ["zoe", "Bob", "amy"]
    describe.apply_value(widgets, panel.table, {"row": 1})
    _until(lambda: panel.names_label.text() == "Usernames: bob")
    panel.filter_input.setText("bo")
    node = describe.Describer(widgets).widget(panel.table)
    assert [r["cells"][0] for r in node["rows"]] == ["Bob"] and node["rows"][0]["i"] == 1
    _until(panel.delete_btn.isEnabled)
    b = widgets.QMessageBox.StandardButton
    loop.call_later(10, lambda: widgets.open_dialogs[-1].button(b.Yes).click())
    panel.delete_btn.click()
    _until(lambda: panel.table.rowCount() == 2)
    assert deleted == [3]


def test_help_finds_and_jumps_for_the_window(plain):
    page = _page(plain("help"), "help")
    viewer = page.viewer
    page._rendered = None
    viewer.setHtml('<ul><li>Docker</li></ul><p>x</p><h2><a name="d">Docker</a></h2><p>Use the <b>right</b> docker</p>'
                   "<table><tr><td>docker</td><td>y</td></tr></table>")
    page._scroll_to_name("d", 12)  # only keeps its place
    assert viewer.jump is None
    page._scroll_to_name("d")
    assert viewer.jump == {"name": "d"}
    page.find_edit.setText("docker")

    def found(shift=False):
        describe.apply_value(widgets, page.find_edit, {"v": page.find_edit.text(), "enter": True, "shift": shift})
        return viewer.jump

    assert found() == {"text": "Docker", "nth": 1}  # the heading, not the list above it
    assert found() == {"text": "Use the right docker", "nth": 0}
    assert found() == {"text": "docker", "nth": 0}
    assert found() == {"text": "Docker", "nth": 0}  # round to the top
    assert found(True) == {"text": "docker", "nth": 0} and found(True)["text"] == "Use the right docker"
    assert page.find_result.isHidden()
    page.find_edit.setText("nothing like it")
    assert found() == {"text": "", "nth": 0} and not page.find_result.isHidden()
    page.find_edit.setText("docker")
    assert page.find_result.isHidden()


def test_help_links_question_marks_and_text_size(plain):
    page = _page(plain("help"), "help")
    sizes = []
    page.main_window = types.SimpleNamespace(_set_gui_font_size=sizes.append)
    page.viewer.anchorClicked.emit("docs/docker.md")
    assert page._current == "docs/docker.md" and page.back_btn.isEnabled()
    page.back_btn.click()
    assert page._current == "README.md" and page.forward_btn.isEnabled()
    name = next(iter(page._build_anchor_index()))
    page.scroll_to_anchor(name)  # a ? button
    _until(lambda: page.viewer.jump)
    assert page._current == "docs/gui-reference.md" and page.viewer.jump["name"] in page._rendered.anchors.values()
    page.font_larger_btn.click()
    assert sizes == [14]
    opened = []
    widgets.open_url, before = opened.append, widgets.open_url
    try:
        page.viewer.anchorClicked.emit("https://example.com/a?b=c")
        page.viewer.anchorClicked.emit("javascript:x()")
        page.github_btn.click()
    finally:
        widgets.open_url = before
    assert opened == ["https://example.com/a?b=c",
                      "https://github.com/cjb900/OF-Scraper-GUI/blob/main/docs/gui-reference.md"]


def test_helps_code_keeps_its_lines_and_pictures_are_recognised():
    from ofscraper.gui.core.help_view import for_the_window

    got = for_the_window('<html><head><style>x</style></head><body><pre><code class="sh">a  b\n\n  c &lt;\n</code></pre>'
                         '<p class="summary"><a href="toggle:0">S</a></p><img data-done="1" src="file:///a.png" width="9">')
    assert got == ('<html><body><pre><code>a&nbsp;&nbsp;b</code></pre><pre><code>&nbsp;&nbsp;c&nbsp;&lt;</code></pre>'
                   '<p><b><a href="toggle:0">S</a></b></p><img src="file:///a.png" width="9">')


def test_help_reads_the_same_as_the_pyqt6_page(plain, qapp):
    """Every page's paragraphs, in order, as the PyQt6 page has them."""
    from ofscraper.gui.utils import help_docs

    ours = _page(plain("help"), "help")
    theirs = importlib.import_module(PAGES["help"][0]).HelpPage()
    for path, _title in help_docs.DOC_PAGES:
        for page in (ours, theirs):
            page._expanded[path] = set(range(99))
            page._current, page._rendered = path, None
            page._render()
        block, qt = theirs.viewer.document().begin(), []
        while block.isValid():
            qt.append(" ".join(block.text().replace("\u2028", " ").split()))
            block = block.next()
        assert [t for t in ours.viewer._w_paragraphs().texts if t] == [t for t in qt if t], path
    theirs.deleteLater()


_WINDOW = r'''
import json, os, sys, time, types
os.environ.update(QT_QPA_PLATFORM="offscreen", OFSC_GUI_RUST="1:x")
sys.argv = ["ofscraper", "--gui", "--site", sys.argv[1]]
import ofscraper.utils.args.accessors.read  # noqa: F401
from PyQt6.QtWidgets import QApplication
app = QApplication(["x"])
from ofscraper.gui.signals import app_signals, ensure_app_signals
ensure_app_signals()
from ofscraper.gui import rust_bridge
from ofscraper.gui.core import loop, widgets
from ofscraper.gui.main_window import MainWindow
from ofscraper.gui.devtools.tools import GuiTools, ToolError
from ofscraper.gui.utils import help_docs
help_docs._fetch = lambda url: b""
MainWindow._maybe_run_startup_dialogs = MainWindow._maybe_check_for_updates = lambda self: None
sent = []

class Link(rust_bridge.QObject):
    received = rust_bridge.pyqtSignal(object)
    def __init__(self, parent, address):
        super().__init__(parent)
    def send(self, message):
        sent.append(json.loads(json.dumps(message, default=str)))

rust_bridge._Link = Link
window = MainWindow()
window.show()
bridge = rust_bridge.install(app, window)

def run(done, seconds=10):
    end = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < end, "nothing happened"
        app.processEvents()
        time.sleep(0.005)

def body():
    bridge._tick()
    return bridge._last["body"]

def find(node, text):
    if isinstance(node, dict):
        if node.get("text") == text and "id" in node:
            return node
        node = list(node.values())
    return next((f for n in node if isinstance(n, (dict, list)) for f in [find(n, text)] if f), None) if isinstance(node, list) else None

tools = GuiTools(window, lambda: {"screenshots": True})
seen = {}
assert sorted(window._views) == ["help", "merge", "profiles", "tools"]
for page in window._views:
    bridge._on_message({"c": "nav", "page": page})
    run(lambda: window.current_view() is window._views[page])
    assert window.current_view().isVisible() and tools.status()["page"] == page
    seen[page] = body()["c"][0]["text"]
    assert all(number >= rust_bridge.PLAIN_IDS for number in bridge.plain.widgets)
    texts = [c["text"] for c in tools.list_controls()["controls"]]
    assert seen[page] in texts and seen[page].lower() and tools.page_text(seen[page]), texts

# a button pressed in the window asks, and the answer goes back
window._navigate("profiles")
button = find(body(), "Create Profile")
answered = []

def close_it():  # runs while the question waits
    bridge._tick()
    dialog = bridge._last["dialogs"][-1]
    assert dialog["title"] == "Create Profile" and dialog["modal"] and dialog["focus"]
    assert tools.status()["modal_dialog"] == "Create Profile"
    answered.append(1)
    bridge._on_message({"c": "close", "id": dialog["id"]})

loop.call_later(100, close_it)
bridge._on_message({"c": "click", "id": button["id"]})
run(lambda: answered and not widgets.open_dialogs)
# the same by test control
loop.call_later(100, lambda: answered.append(2) or tools.press_key("Escape"))
tools.click("Create Profile")
run(lambda: len(answered) == 2 and not widgets.open_dialogs)

# a secret typed in plain sight stops a screenshot; dots don't
window._navigate("merge")
merge = window._views["merge"]
merge.tabs.setCurrentIndex(1)
merge.postgres_panel.password_input.setText("hunter2")
assert tools._secret_on_screen(tools._windows()[0]) == ""
assert "hunter2" not in json.dumps(tools.list_controls())
merge.postgres_panel.show_password.click()
assert tools._secret_on_screen(tools._windows()[0])
tools.select("Merge user_data.db files | PostgreSQL | PostgreSQL creators", "creators")
run(lambda: merge.tabs.currentIndex() == 2)
assert tools.read(tools._handle(merge.creators_panel.table))["total_rows"] == 0

# a ? button anywhere opens Help at its place
sent.clear()
window._navigate("scraper")
app_signals.help_anchor_requested.emit("theme")
run(lambda: any(m["e"] == "jump" for m in sent))
jump = next(m for m in sent if m["e"] == "jump")
assert jump["id"] == bridge.plain.ident(window._views["help"].viewer) and jump["name"]
size = window._views["help"]._font_size
window._views["help"].font_larger_btn.click()
run(lambda: window._views["help"]._font_size > size)
print("RESULT" + json.dumps(seen))
sys.stdout.flush()
os._exit(0)
'''


@pytest.mark.parametrize("site", ["onlyfans", "fansly"])
def test_the_whole_window_with_plain_pages(tmp_path, site):
    pytest.importorskip("PyQt6")
    script = tmp_path / "window.py"
    script.write_text(_WINDOW, encoding="utf-8")
    root = str(pathlib.Path(__file__).resolve().parents[2])
    env = {**os.environ, "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / ".config"),
           "USERPROFILE": str(tmp_path), "PYTHONPATH": root}
    done = subprocess.run([sys.executable, "-P", str(script), site], env=env, cwd=tmp_path,
                          capture_output=True, text=True, timeout=60)
    line = next((x for x in done.stdout.splitlines() if x.startswith("RESULT")), None)
    assert line, done.stdout[-1500:] + done.stderr[-3000:]
    assert json.loads(line[len("RESULT"):]) == {
        "profiles": "Profile Manager", "merge": "Manage Databases", "tools": "Tools", "help": "Help / README"}
