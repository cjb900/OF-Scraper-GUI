"""v529: one test control server for the tab window (devtools/window.py).

Each site's tab is its own GUI process with its own server. The window's
server switches tabs, starts sites, passes every site tool to the tab named
by ``site`` (default: the one showing), hands the sites their settings with
a token only it knows, and takes screenshots of the whole window with the
showing site's page drawn into its tab.
"""
from __future__ import annotations

import json
import os
import stat

import pytest

pytestmark = pytest.mark.unit

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
QtGui = pytest.importorskip("PyQt6.QtGui")

from test.unit.test_gui_devtools import (  # noqa: E402
    FakeWindow,
    _free_port,
    _post,
    _text,
    _tool,
    gui_settings,  # noqa: F401  (fixture)
    qapp,  # noqa: F401  (fixture)
)

from ofscraper.gui import site_context  # noqa: E402
from ofscraper.gui.devtools import settings as dev_settings  # noqa: E402
from ofscraper.gui.devtools import window as win_mod  # noqa: E402


class FakeProcess:
    def __init__(self):
        self.written = []

    def write(self, data):
        self.written.append(data)


class FakeTab(QtWidgets.QWidget):
    def __init__(self, site, label):
        super().__init__()
        self.site = site
        self.label = label
        self.busy = False
        self.ready = False
        self.started = False
        self.process = FakeProcess()
        self.container = QtWidgets.QWidget(self)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.container)

    def send(self, data):  # as SiteTab.send (v538): the stdin fallback here
        self.process.write(data)
        return True

    def running(self):
        return self.started


class FakeHost(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("OF-Scraper")
        self.embed = True
        self.tabs = QtWidgets.QTabWidget(self)
        self.site_tabs = {}
        for site, label in (("onlyfans", "OnlyFans"), ("fansly", "Fansly")):
            tab = FakeTab(site, label)
            self.site_tabs[site] = tab
            self.tabs.addTab(tab, label)
        self.setCentralWidget(self.tabs)
        self.started = []

    def start_site(self, site, extra=None):
        self.started.append(site)
        self.tabs.setCurrentWidget(self.site_tabs[site])
        self.site_tabs[site].started = True


@pytest.fixture
def window_setup(qapp, gui_settings, monkeypatch, tmp_path):  # noqa: F811
    from ofscraper.gui.devtools.server import TestControl

    ports = {"onlyfans": _free_port(), "fansly": _free_port()}
    monkeypatch.setattr(dev_settings, "DEFAULT_PORTS", ports)
    monkeypatch.setattr(win_mod, "settings_path", lambda: tmp_path / win_mod.SETTINGS_FILE)
    monkeypatch.setattr(win_mod, "_site_devtools", lambda site: {})

    host = FakeHost()
    host.resize(900, 600)
    host.show()
    control = win_mod.WindowTestControl(host)
    host._ofs_test_control = control
    values = dict(control.values, enabled=True, port=_free_port(), screenshots=True, token="secret-token")
    control.values = values

    sites = {}
    colors = {"onlyfans": "#0000ff", "fansly": "#ff0000"}
    for site in ("onlyfans", "fansly"):
        page = FakeWindow()
        page.setWindowTitle(f"{site} page")
        # every widget of the page, not just the window: on GitHub's runner
        # the page's child widgets painted over a window-only background
        page.setStyleSheet(f"background: {colors[site]};")
        page.resize(400, 300)
        page.show()
        child = TestControl(page)
        child.managed = True
        child.values = dev_settings.normalize(control.site_values(site))
        assert child.start()
        sites[site] = (page, child)
        tab = host.site_tabs[site]
        tab.started = tab.ready = True
    assert control.start()
    yield host, control, sites
    control.stop()
    for page, child in sites.values():
        child.stop()
        page.close()
    host.close()


# --- what it offers --------------------------------------------------------------------

def test_one_server_offers_window_and_site_tools(window_setup):
    host, control, _ = window_setup
    reply = _post(control, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                            "params": {"protocolVersion": "2025-06-18"}})
    assert reply["body"]["result"]["serverInfo"]["name"] == "ofscraper-gui"
    tools = _post(control, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["body"]["result"]["tools"]
    names = [t["name"] for t in tools]
    for name in ("list_tabs", "switch_tab", "start_site", "gui_status", "click", "wait_for", "screenshot"):
        assert name in names
    click = next(t for t in tools if t["name"] == "click")
    assert click["inputSchema"]["properties"]["site"]["enum"] == ["onlyfans", "fansly"]


def test_list_and_switch_tabs(window_setup):
    host, control, _ = window_setup
    host.site_tabs["fansly"].busy = True
    tabs = json.loads(_text(_tool(control, "list_tabs")))
    assert tabs["showing"] == "onlyfans"
    fansly = next(t for t in tabs["tabs"] if t["site"] == "fansly")
    assert fansly == {"site": "fansly", "label": "Fansly", "started": True, "ready": True,
                      "downloading": True, "showing": False}
    _tool(control, "switch_tab", site="fansly")
    assert host.tabs.currentWidget() is host.site_tabs["fansly"]


def test_site_tools_go_to_the_showing_tab_or_the_one_named(window_setup):
    # both test pages share this process, so which site's server answered is
    # what tells the call went to the right tab
    host, control, sites = window_setup
    _tool(control, "read_log")
    assert sites["onlyfans"][1].last_request > 0 and sites["fansly"][1].last_request == 0
    _tool(control, "read_log", site="fansly")
    assert sites["fansly"][1].last_request > 0
    _tool(control, "switch_tab", site="fansly")
    before = sites["onlyfans"][1].last_request
    _tool(control, "read_log")
    assert sites["onlyfans"][1].last_request == before
    status = json.loads(_text(_tool(control, "gui_status", site="fansly")))
    assert status["site"] == "fansly" and status["window"]["showing"] == "fansly"
    assert status["site_status"]["status_bar"] == "Ready"


def test_a_site_that_isnt_started_says_so(window_setup):
    host, control, _ = window_setup
    host.site_tabs["fansly"].started = False
    result = _tool(control, "read_log", site="fansly")
    assert result.get("isError") and "start_site" in _text(result)
    _tool(control, "start_site", site="fansly")
    assert host.started == ["fansly"]
    assert host.tabs.currentWidget() is host.site_tabs["fansly"]


def test_like_rules_are_the_sites(window_setup):
    host, control, sites = window_setup
    result = _tool(control, "click", control="Like")
    assert result.get("isError") and "Like" in _text(result)
    assert not any("like" in page.clicked for page, _ in sites.values())


# --- screenshots ------------------------------------------------------------------------

def _image(result, index=0):
    images = [c for c in result["content"] if c["type"] == "image"]
    import base64

    img = QtGui.QImage()
    img.loadFromData(base64.b64decode(images[index]["data"]), "PNG")
    return img


def test_screenshots_only_when_allowed(window_setup):
    host, control, _ = window_setup
    control.values["screenshots"] = False
    result = _tool(control, "screenshot")
    assert result.get("isError") and "turned off" in _text(result)


def test_screenshot_shows_the_window_with_the_site_in_its_tab(window_setup):
    host, control, _ = window_setup
    result = _tool(control, "screenshot", site="fansly", max_width=3840)
    texts = [c["text"] for c in result["content"] if c["type"] == "text"]
    assert any("Tab showing: Fansly" in t for t in texts)
    assert host.tabs.currentWidget() is host.site_tabs["fansly"]
    img = _image(result)
    frame = host.grab()
    ratio = frame.devicePixelRatio() or 1
    assert img.width() == frame.width()
    container = host.site_tabs["fansly"].container
    # the Fansly page (red) fills its tab. Count red over a grid rather than
    # testing one point: the page's own controls sit where the fonts put
    # them (on GitHub's runner the centre fell on a drop-down)
    origin = container.mapTo(host, container.rect().topLeft())
    samples = red = 0
    for fx in range(1, 20):
        for fy in range(1, 20):
            x = int((origin.x() + container.width() * fx / 20) * ratio)
            y = int((origin.y() + container.height() * fy / 20) * ratio)
            c = img.pixelColor(x, y)
            samples += 1
            red += (c.red(), c.green(), c.blue()) == (255, 0, 0)
    # about half are red (the rest are the page's controls); none without the page
    assert red > samples // 4, f"{red} of {samples} points in the tab are the Fansly page's red"
    # above the page: the window's own tab bar, not the page
    bar = host.tabs.tabBar()
    top = bar.mapTo(host, bar.rect().center())
    colour = img.pixelColor(int(top.x() * ratio), int(top.y() * ratio))
    assert (colour.red(), colour.green(), colour.blue()) != (255, 0, 0)


def test_window_screenshots_leave_the_test_control_button_out(window_setup):
    host, control, _ = window_setup
    corner = QtWidgets.QPushButton("Test control: connected")
    host.tabs.setCornerWidget(corner)
    corner.show()
    seen = []
    original = host.grab

    def grab():
        seen.append(corner.isVisible())
        return original()

    host.grab = grab
    result = _tool(control, "screenshot")
    assert not result.get("isError")
    # the window's own picture (the first grab); a later one here is a site's
    # server finding this window too, as all of them share one test process
    assert seen[0] is False and corner.isVisible()


def test_site_screenshots_leave_the_sidebar_button_out(qapp):  # noqa: F811
    from ofscraper.gui.devtools.tools import _grab_without_devtools

    page = FakeWindow()
    button = QtWidgets.QPushButton("Test control: via window")
    page._pages["scraper"].layout().addWidget(button)
    page._ofs_devtools_button = button
    page.show()
    seen = []
    original = page.grab

    def grab():
        seen.append(button.isVisible())
        return original()

    page.grab = grab
    assert not _grab_without_devtools(page, page).isNull()
    assert seen == [False] and button.isVisible()
    page.close()


def test_hide_the_buttons_reaches_the_sites(qapp, gui_settings, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(win_mod, "settings_path", lambda: tmp_path / win_mod.SETTINGS_FILE)
    monkeypatch.setattr(win_mod, "_site_devtools", lambda site: {})
    host = FakeHost()
    control = win_mod.WindowTestControl(host)
    assert control.values["hide_button"] is False
    control.values["hide_button"] = True
    values = dev_settings.normalize(control.site_values("onlyfans"))
    assert values["hide_button"] is True
    win_mod.save_settings(control.values)
    assert win_mod.load_settings()["hide_button"] is True
    host.close()


def test_a_managed_sites_button_is_short(qapp, gui_settings):  # noqa: F811
    from ofscraper.gui.devtools.server import TestControl

    page = FakeWindow()
    child = TestControl(page)
    port = _free_port()
    child.apply_managed({"enabled": True, "port": port, "token": "t"})
    assert child.state_text() == "Test control: via window"
    child.stop()
    page.close()


def test_compose_scales_down():
    img = QtGui.QImage(2000, 1000, QtGui.QImage.Format.Format_ARGB32)
    img.fill(QtGui.QColor("white"))
    page = QtGui.QImage(10, 10, QtGui.QImage.Format.Format_ARGB32)
    page.fill(QtGui.QColor("red"))
    out = win_mod.compose(img, (1000, 0, 1000, 1000), page, max_width=1000)
    assert out.width() == 1000
    assert out.pixelColor(750, 250).red() == 255 and out.pixelColor(250, 250).green() == 255


# --- settings ----------------------------------------------------------------------------

def test_window_settings_start_from_the_sites_and_stay_private(monkeypatch, tmp_path):
    path = tmp_path / win_mod.SETTINGS_FILE
    monkeypatch.setattr(win_mod, "settings_path", lambda: path)
    monkeypatch.setattr(
        win_mod, "_site_devtools",
        lambda site: {"enabled": True, "screenshots": True} if site == "fansly" else {"enabled": False},
    )
    values = win_mod.load_settings()
    assert values["enabled"] and values["screenshots"] and not values["account_actions"]
    assert values["port"] == win_mod.DEFAULT_PORT and values["token"]
    saved = json.loads(path.read_text())
    assert saved["token"] == values["token"]
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    # once saved, the file is what counts
    monkeypatch.setattr(win_mod, "_site_devtools", lambda site: {})
    assert win_mod.load_settings()["enabled"]


def test_the_window_never_touches_a_sites_settings(qapp, gui_settings, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(win_mod, "settings_path", lambda: tmp_path / win_mod.SETTINGS_FILE)
    monkeypatch.setattr(win_mod, "_site_devtools", lambda site: {})
    host = FakeHost()
    win_mod.WindowTestControl(host)
    assert gui_settings == {}
    host.close()


def test_sites_get_their_settings_from_the_window(qapp, gui_settings, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(win_mod, "settings_path", lambda: tmp_path / win_mod.SETTINGS_FILE)
    monkeypatch.setattr(win_mod, "_site_devtools", lambda site: {})
    host = FakeHost()
    control = win_mod.WindowTestControl(host)
    control.values.update(enabled=True, account_actions=True)
    env = control.site_environment("fansly")
    monkeypatch.setenv(site_context.ENV_DEVTOOLS, env[site_context.ENV_DEVTOOLS])
    monkeypatch.setenv(site_context.ENV_CHILD, "1")
    got = dev_settings.managed()
    assert got["enabled"] and got["account_actions"] and not got["screenshots"]
    assert got["port"] == control.site_ports["fansly"]
    assert got["token"] == control.site_token != control.values["token"]
    # a change is passed to the running sites
    host.site_tabs["fansly"].started = True
    control.values["port"] = _free_port()
    control.apply_settings(dict(control.values, screenshots=True))
    line = host.site_tabs["fansly"].process.written[-1].decode()
    kind, _, data = line.strip().partition(" ")
    assert kind == "devtools" and site_context.decode_payload(data)["screenshots"] is True
    assert host.site_tabs["onlyfans"].process.written == []  # not started
    control.stop()
    host.close()


def test_outside_the_tab_window_a_site_uses_its_own_settings(monkeypatch):
    monkeypatch.delenv(site_context.ENV_DEVTOOLS, raising=False)
    assert dev_settings.managed() is None
    monkeypatch.setenv(site_context.ENV_DEVTOOLS, site_context.encode_payload({"enabled": True}))
    monkeypatch.delenv(site_context.ENV_CHILD, raising=False)
    assert dev_settings.managed() is None  # not a tab
    assert site_context.ENV_DEVTOOLS not in site_context.standalone_environment(
        {site_context.ENV_DEVTOOLS: "x", "PATH": "p"}
    )


def test_a_site_follows_the_windows_messages(qapp, gui_settings):  # noqa: F811
    from ofscraper.gui.devtools.server import TestControl

    page = FakeWindow()
    child = TestControl(page)
    seen = []
    site_context.on_message("devtools_test", seen.append)
    line = site_context.child_message("devtools_test", {"a": 1}).decode()
    kind, _, data = line.strip().partition(" ")
    site_context._dispatch_message(kind, site_context.decode_payload(data))
    assert seen == [{"a": 1}]
    port = _free_port()
    child.apply_managed({"enabled": True, "port": port, "token": "t", "screenshots": False})
    assert child.running and child.managed and child.state_text() == "Test control: via window"
    child.apply_managed({"enabled": False, "port": port, "token": "t"})
    assert not child.running
    site_context._message_handlers.pop("devtools_test", None)
    page.close()


def test_a_taken_site_port_gives_way(monkeypatch):
    import socket

    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        taken = busy.getsockname()[1]
        got = win_mod._port_for(taken)
        assert got != taken and got > 0
    free = _free_port()
    assert win_mod._port_for(free) == free


def test_the_patch_ships_the_window_server():
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[2]
    src = (root / "patch_ofscraper_3.18.2_gui.py").read_text(encoding="utf-8")
    dev = re.search(r"^DEV_FILES\s*=\s*(\[.*?\])", src, re.MULTILINE).group(1)
    assert "gui/devtools/window.py" in dev
