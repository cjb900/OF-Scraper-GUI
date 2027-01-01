"""v538: the private channel to each tab, and fixes from the v537 screenshot round.

1. The tab window sends its messages over a private local channel (a named
   pipe on Windows), stdin is the fallback: the OnlyFans tab's stdin ended
   seconds after every start on one Windows PC.
2. OF-Scraper's caught tracebacks (TRACEBACK_) stay out of the log panel
   without Verbose Log (v533 bug 7).
3. Privacy mode hides names in log lines as [Hidden for Privacy], not {model}.
4. Help page: an opened Screenshot's picture stays under its line; the
   GitHub Actions badge shows its text.
5. New Scrape clears the footer's Failed badge.
6. Test control doesn't tick plain list items.
"""
import inspect
import logging

import pytest

pytestmark = pytest.mark.unit


@pytest.fixture
def qapp():
    from PyQt6 import QtWidgets

    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    elif not isinstance(app, QtWidgets.QApplication):
        pytest.skip("a QCoreApplication from another test is already running")
    return app


def _spin(app, until, ms=3000):
    from PyQt6.QtCore import QElapsedTimer

    t = QElapsedTimer()
    t.start()
    while not until() and t.elapsed() < ms:
        app.processEvents()
    return until()


# --- 1. private channel -----------------------------------------------------------------------

def test_site_reads_messages_from_the_private_channel(qapp, monkeypatch):
    from PyQt6.QtNetwork import QLocalServer

    from ofscraper.gui import site_context

    name = site_context.local_channel_name("onlyfans")
    server = QLocalServer()
    assert server.listen(name)
    monkeypatch.setenv(site_context.ENV_LOCAL_CHANNEL, name)
    got = []
    sock = site_context._connect_local_channel(qapp, lambda line: got.append(line) or line == "quit")
    try:
        assert site_context.local_connected(sock)
        assert _spin(qapp, server.hasPendingConnections)
        conn = server.nextPendingConnection()
        payload = site_context.child_message("shared_setting", {"key": "privacy_mode", "value": True})
        # split across writes: lines are put back together
        conn.write(payload[:7])
        conn.flush()
        conn.write(payload[7:] + b"quit\nnot read\n")
        conn.flush()
        assert _spin(qapp, lambda: len(got) >= 2)
        assert got[0] == payload.decode().rstrip("\n")
        assert got[1] == "quit"
        assert "not read" not in got  # nothing after quit
    finally:
        sock.abort()
        server.close()


def test_no_private_channel_without_the_variable(qapp, monkeypatch):
    from ofscraper.gui import site_context

    monkeypatch.delenv(site_context.ENV_LOCAL_CHANNEL, raising=False)
    assert site_context._connect_local_channel(qapp, lambda line: False) is None
    assert site_context.local_connected(None) is False


def test_window_sends_over_the_channel_once_connected(qapp):
    from PyQt6.QtNetwork import QLocalSocket

    from ofscraper.gui import site_context, site_host

    SiteTab = site_host._define_classes()[0]

    class Host:
        onlyfans_config = None
        closing = False

    tab = SiteTab(Host(), "onlyfans", False)

    class Proc:
        def __init__(self):
            self.lines = []

        def write(self, data):
            self.lines.append(bytes(data))

    tab.process = Proc()
    tab.running = lambda: True
    env = {}
    tab._open_channel(env)
    try:
        name = env[site_context.ENV_LOCAL_CHANNEL]
        # before the site connects: stdin
        tab.send(b"before\n")
        assert tab.process.lines == [b"before\n"]
        client = QLocalSocket()
        client.connectToServer(name)
        assert client.waitForConnected(2000)
        assert _spin(qapp, lambda: tab._channel is not None)
        tab.send(b"quit\n")
        assert _spin(qapp, lambda: client.bytesAvailable() > 0 or client.waitForReadyRead(50))
        assert bytes(client.readAll()) == b"quit\n"
        assert tab.process.lines == [b"before\n"]  # not on stdin too
        client.abort()
        assert _spin(qapp, lambda: tab._channel is None)
        tab.send(b"after\n")
        assert tab.process.lines[-1] == b"after\n"
    finally:
        tab._close_channel()
        tab.deleteLater()


def test_every_window_message_goes_through_send():
    from ofscraper.gui import site_host
    from ofscraper.gui.devtools import window

    host_src = inspect.getsource(site_host)
    assert 'self.send(b"quit\\n")' in host_src
    assert 'tab.send(site_context.child_message("shared_setting", payload))' in host_src
    assert "tab.send(site_context.child_message(\"devtools\"" in inspect.getsource(window)
    # stdin is written in one place only: send()'s fallback
    assert host_src.count(".process.write(") == 1


def test_stdin_end_with_the_channel_up_is_not_a_warning():
    from ofscraper.gui import site_context

    src = inspect.getsource(site_context.install_child_channel)
    assert "if local_connected(local):" in src
    assert "_connect_local_channel(app, _handle_line)" in src
    assert site_context.ENV_LOCAL_CHANNEL in inspect.getsource(site_context.standalone_environment) or (
        "ENV_LOCAL_CHANNEL" in inspect.getsource(site_context.standalone_environment)
    )


# --- 2. tracebacks in the log panel -----------------------------------------------------------

def test_traceback_records_go_in_as_trace():
    from ofscraper.gui.utils.progress_bridge import panel_level

    rec = logging.LogRecord("shared", logging.DEBUG + 1, __file__, 1, "Traceback …", None, None)
    rec.levelname = "TRACEBACK_"
    assert panel_level(rec) == "TRACE"
    rec2 = logging.LogRecord("shared", logging.ERROR, __file__, 1, "x", None, None)
    assert panel_level(rec2) == "ERROR"


def test_panel_hides_tracebacks_without_verbose():
    from ofscraper.gui.widgets import console_log as cl

    cl.set_verbose(False)
    try:
        for level in ("TRACEBACK_", "TRACE", "DEBUG"):
            assert cl._show_line(level, "12:00:00 [X] File \"x.py\", line 1") is False
        assert cl._show_line("ERROR", "12:00:00 [ERROR] Couldn't check the auth") is True
        cl.set_verbose(True)
        assert cl._show_line("TRACEBACK_", "Traceback") is True
    finally:
        cl.set_verbose(False)


# --- 3. privacy words in log lines ------------------------------------------------------------

def test_masked_names_read_hidden_for_privacy():
    from ofscraper.gui.utils import privacy_mode as pm

    src = inspect.getsource(pm.redact_known_models)
    assert "name_re.sub(PRIVACY_PLACEHOLDER, message)" in src
    assert "id_re.sub(PRIVACY_PLACEHOLDER, message)" in src
    assert 'sub("{model}"' not in src and 'sub("{model_id}"' not in src


# --- 4. Help page rendering -------------------------------------------------------------------

def test_opened_screenshot_picture_stays_under_its_line():
    from ofscraper.gui.utils import help_docs as h

    md = (
        "Text before.\n\n<details><summary>Screenshot</summary>\n\n"
        '<img src="images/A.png" width="500" alt="A">\n\n</details>\n\nAfter.\n'
    )
    page = h.render_markdown(
        md, current="docs/x.md", expanded={0}, image_state=lambda u: ("ready", "/tmp/a.png", (500, 300))
    )
    i_line = page.html.index("▾ Screenshot")
    i_img = page.html.index("<img")
    assert i_line < i_img
    assert "<p><img" in page.html  # in a paragraph of its own


def test_indented_pictures_are_left_in_their_block():
    from ofscraper.gui.utils import help_docs as h

    md = '<p align="center">\n  <img src="images/A.png" width="100" alt="A">\n</p>\n'
    page = h.render_markdown(md, current="README.md", image_state=lambda u: ("ready", "/tmp/a.png", (100, 50)))
    assert "<p><img" not in page.html and "<p align=\"center\">" in page.html


def test_actions_badge_shows_its_text():
    from ofscraper.gui.utils import help_docs as h

    md = (
        '<a href="https://github.com/o/r/actions/workflows/ci.yml">'
        '<img alt="tests (testing branch)" src="https://github.com/o/r/actions/workflows/ci.yml/badge.svg?branch=testing"></a>\n'
    )
    asked = []
    page = h.render_markdown(md, current="README.md", image_state=lambda u: asked.append(u) or ("pending", "", None))
    assert "tests (testing branch)" in page.html and "<img" not in page.html
    assert asked == [] and page.images == []


# --- 5. footer after New Scrape ---------------------------------------------------------------

def test_new_scrape_sets_the_footer_back_to_ready():
    from ofscraper.gui.pages.table_page import TablePage

    src = inspect.getsource(TablePage._on_new_scrape)
    i_reset = src.index("self._reset_scrape_controls()")
    i_phase = src.index('self.status_strip.set_phase("ready")')
    i_nav = src.index("self._navigate_to_action_page()")
    assert i_reset < i_phase < i_nav


# --- 6. test control and plain list items -----------------------------------------------------

def test_plain_list_items_are_not_checkboxes(qapp):
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QListWidgetItem

    from ofscraper.gui.devtools.tools import _has_checkbox

    plain = QListWidgetItem("README")
    assert plain.flags() & Qt.ItemFlag.ItemIsUserCheckable  # Qt's default
    assert _has_checkbox(plain) is False
    box = QListWidgetItem("creator")
    box.setCheckState(Qt.CheckState.Unchecked)
    assert _has_checkbox(box) is True


def test_help_page_list_items_cant_be_ticked():
    from ofscraper.gui.pages import help_page

    src = inspect.getsource(help_page.HelpPage._setup_ui)
    assert "item.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)" in src
