"""Test control for the tab window: one MCP server for both sites.

The OnlyFans and Fansly tabs are separate GUI processes (site_host.py), each
with its own test control server (server.py). With this, a client adds one
server, the tab window's, instead of one per tab:

- one switch: the window's settings (the Test control button beside the tabs)
  turn both sites' servers on or off and set what they allow. Each site gets
  its settings from the window (site_context.ENV_DEVTOOLS at start, a
  "devtools" message after) with a token only the window knows, so the
  client can't reach a site's server on its own.
- window tools: list_tabs, switch_tab, start_site.
- every site tool (click, read, wait_for, ...) takes an optional ``site``;
  without it, the call goes to the tab that is showing.
- screenshot: the window with its tabs, the showing site's page put in its
  tab (the window's own grab can't see another process's window), so a
  picture shows which tab it is.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import secrets
import time
import urllib.error
import urllib.request

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QPoint, QRect, Qt
from PyQt6.QtGui import QImage, QPainter

from ofscraper.gui.devtools import settings as dev_settings
from ofscraper.gui.devtools.bridge import CallTimeout, MainThreadBridge
from ofscraper.gui.devtools.server import TestControl, _text
from ofscraper.gui.devtools.tools import TOOL_SPECS, ToolError

log = logging.getLogger("shared")

SERVER_NAME = "ofscraper-gui"
DEFAULT_PORT = 8764
SETTINGS_FILE = "gui_test_control.json"
SITES = ("onlyfans", "fansly")
# site tools that run on the Qt main thread quickly; wait_for gets its own
FORWARD_TIMEOUT = 40.0

INSTRUCTIONS = (
    "This server controls the OF-Scraper GUI window for testing: an OnlyFans tab "
    "and a Fansly tab, each its own GUI. Start with list_tabs and gui_status. "
    "Every site tool takes an optional site (onlyfans or fansly); without it the "
    "call goes to the tab that is showing. switch_tab shows a tab, start_site "
    "starts a site that isn't running. Actions are queued in the GUI: confirm what "
    "they did with list_controls, read or wait_for. Screenshots show the whole "
    "window with its tabs. Like/Unlike and screenshots are refused unless the "
    "person allowed them in the Test control panel."
)

_SITE_ARG = {
    "type": "string",
    "enum": list(SITES),
    "description": "Which tab: onlyfans or fansly (default: the tab that is showing)",
}

WINDOW_TOOL_SPECS = [
    {
        "name": "list_tabs",
        "description": "The window's tabs: each site, whether it's started and ready, whether it's downloading (the dot on the tab), and which tab is showing.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "switch_tab",
        "description": "Show a site's tab, as clicking it would.",
        "inputSchema": {
            "type": "object",
            "properties": {"site": {**_SITE_ARG, "description": "onlyfans or fansly"}},
            "required": ["site"],
        },
    },
    {
        "name": "start_site",
        "description": "Start a site that isn't running (its Start button) and show its tab. It takes a few seconds: wait until list_tabs says ready.",
        "inputSchema": {
            "type": "object",
            "properties": {"site": {**_SITE_ARG, "description": "onlyfans or fansly"}},
            "required": ["site"],
        },
    },
]


def _site_specs() -> list:
    """The sites' tools, each with the optional site argument; gui_status and
    screenshot describe what the window adds."""
    out = []
    for spec in TOOL_SPECS:
        spec = json.loads(json.dumps(spec))
        props = spec["inputSchema"].setdefault("properties", {})
        props["site"] = dict(_SITE_ARG)
        if spec["name"] == "gui_status":
            spec["description"] = (
                "The window's tabs (which one is showing) and the site's state: page and "
                "the pages there are, status bar text, whether a scrape or model load is "
                "running, open windows and any modal dialog."
            )
        elif spec["name"] == "screenshot":
            spec["description"] = (
                "A PNG of the whole window: the tab bar (showing which tab it is) with the "
                "site's page in its tab. A dialog open in that site comes as a second "
                "picture. site shows that tab first. With window, only that site's window "
                "of that title. Only when screenshots are turned on in the Test control panel."
            )
            props.pop("main_window", None)
        out.append(spec)
    return out


# --- settings ------------------------------------------------------------------------

DEFAULTS = {
    "enabled": False,
    "port": DEFAULT_PORT,
    "screenshots": False,
    "account_actions": False,
    "token": "",
    "hide_button": False,
}


def settings_path():
    from ofscraper.gui import site_context

    return site_context.default_config_home() / SETTINGS_FILE


def _site_devtools(site: str) -> dict:
    """A site's own saved Developer settings (from before the window had one)."""
    try:
        from ofscraper.gui import site_context

        path = site_context.site_config_home(site) / "gui_settings.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        value = data.get(dev_settings.KEY)
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def load_settings() -> dict:
    """The window's settings. The first time, test control, screenshots and
    Like / Unlike are on if they were on for either site before."""
    stored = None
    try:
        stored = json.loads(settings_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        stored = None
    except Exception as e:
        log.warning(f"[Developer] {SETTINGS_FILE} couldn't be read ({e}); using defaults")
        stored = {}
    if stored is None:
        olds = [_site_devtools(s) for s in SITES]
        stored = {k: any(bool(o.get(k)) for o in olds) for k in ("enabled", "screenshots", "account_actions")}
    values = {**DEFAULTS, **{k: stored[k] for k in DEFAULTS if k in stored}}
    try:
        values["port"] = int(values["port"]) or DEFAULT_PORT
    except (TypeError, ValueError):
        values["port"] = DEFAULT_PORT
    for k in ("enabled", "screenshots", "account_actions", "hide_button"):
        values[k] = bool(values[k])
    if not values["token"]:
        values["token"] = dev_settings.new_token()
        save_settings(values)
    return values


def save_settings(values: dict) -> bool:
    path = settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps({k: values.get(k, DEFAULTS[k]) for k in DEFAULTS}, indent=2)
        # the token: readable only by this user
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return True
    except Exception as e:
        log.warning(f"[Developer] {SETTINGS_FILE} couldn't be saved: {e}")
        return False


def _port_for(preferred: int) -> int:
    """``preferred`` when it's free on this computer, else any free port: the
    sites' servers are only for the window, and an old GUI may hold 8765/8766."""
    import socket

    for port in (preferred, 0):
        try:
            with socket.socket() as sock:
                sock.bind((dev_settings.HOST, port))
                return sock.getsockname()[1]
        except OSError:
            continue
    return preferred


def _png(image: QImage) -> str:
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buf, "PNG")
    buf.close()
    return base64.b64encode(bytes(data)).decode("ascii")


def compose(frame: QImage, rect, page: QImage | None, max_width: int = 1600) -> QImage:
    """The window picture with ``page`` drawn into ``rect`` (x, y, w, h in the
    frame's pixels), scaled down to max_width."""
    image = frame.convertToFormat(QImage.Format.Format_ARGB32)
    if page is not None and rect and not page.isNull():
        x, y, w, h = rect
        painter = QPainter(image)
        try:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(QRect(int(x), int(y), int(w), int(h)), page)
        finally:
            painter.end()
    if image.width() > max_width:
        image = image.scaledToWidth(int(max_width), Qt.TransformationMode.SmoothTransformation)
    return image


# --- the server ------------------------------------------------------------------------

class WindowTestControl(TestControl):
    """The tab window's server. Create it on the main thread."""

    window_wide = True

    def __init__(self, host):
        # not TestControl.__init__: that reads and writes a site's own settings
        QObject.__init__(self, host)
        self.window = host
        self.bridge = MainThreadBridge(self)
        self.managed = False
        self.values = load_settings()
        self.tools = None  # the window has no site pages of its own
        self._server = None
        self._thread = None
        self.last_request = 0.0
        self.error = ""
        # the sites' servers take only this; the client never sees it
        self.site_token = secrets.token_urlsafe(24)
        self.site_ports = {s: _port_for(dev_settings.DEFAULT_PORTS.get(s, 8765)) for s in SITES}

    # --- what it offers ----------------------------------------------------------------

    def server_name(self) -> str:
        return SERVER_NAME

    def instructions(self) -> str:
        return INSTRUCTIONS

    def tool_specs(self) -> list:
        return WINDOW_TOOL_SPECS + _site_specs()

    def connect_command(self, values: dict) -> str:
        return dev_settings.connect_command(values, name=SERVER_NAME)

    # --- the sites' settings -----------------------------------------------------------

    def site_values(self, site: str) -> dict:
        return {
            "enabled": bool(self.values.get("enabled")),
            "port": self.site_ports.get(site, 8765),
            "screenshots": bool(self.values.get("screenshots")),
            "account_actions": bool(self.values.get("account_actions")),
            "hide_button": bool(self.values.get("hide_button")),
            "token": self.site_token,
        }

    def site_environment(self, site: str) -> dict:
        from ofscraper.gui import site_context

        return {site_context.ENV_DEVTOOLS: site_context.encode_payload(self.site_values(site))}

    def _tell_sites(self) -> None:
        from ofscraper.gui import site_context

        for site, tab in self.window.site_tabs.items():
            if tab.running():
                try:
                    tab.send(site_context.child_message("devtools", self.site_values(site)))
                except Exception as e:
                    log.warning(f"[Developer] couldn't pass test control settings to {site}: {e}")

    def apply_settings(self, values: dict) -> None:
        restart = self.running and (
            values["port"] != self.values["port"] or values["token"] != self.values["token"]
        )
        self.values = dict(values)
        save_settings(self.values)
        if restart or not values["enabled"]:
            self.stop()
        if values["enabled"]:
            self.start()
        self._tell_sites()
        self.status_changed.emit(self.state_text())

    # --- tools ---------------------------------------------------------------------------

    def call_tool(self, name, args):
        if not isinstance(args, dict):
            args = {}
        log.info(f"[Developer] MCP window {name}({', '.join(sorted(args))})")
        try:
            if name == "list_tabs":
                return {"content": [_text(self.bridge.run(self._tabs))]}
            if name == "switch_tab":
                return {"content": [_text(self.bridge.run(lambda: self._switch(args.get("site"))))]}
            if name == "start_site":
                return {"content": [_text(self.bridge.run(lambda: self._start(args.get("site"))))]}
            if name == "gui_status":
                return self._status(args)
            if name == "screenshot":
                return self._screenshot(args)
            if not any(s["name"] == name for s in TOOL_SPECS):
                raise ToolError(f"unknown tool {name!r}")
            site = self._site_for(args.pop("site", None))
            timeout = FORWARD_TIMEOUT
            if name == "wait_for":
                try:
                    timeout = min(float(args.get("timeout") or 30), 1800.0) + 20.0
                except (TypeError, ValueError):
                    timeout = 50.0
            return self._forward(site, name, args, timeout)
        except (ToolError, CallTimeout, TypeError, ValueError) as e:
            return {"content": [_text(str(e))], "isError": True}

    # main thread ----------------------------------------------------------------------

    def _tab_info(self, site, tab, showing) -> dict:
        return {
            "site": site,
            "label": tab.label,
            "started": tab.running(),
            "ready": bool(tab.running() and getattr(tab, "ready", False)),
            "downloading": bool(tab.busy),
            "showing": tab is showing,
        }

    def _tabs(self) -> dict:
        showing = self.window.tabs.currentWidget()
        return {
            "window": self.window.windowTitle(),
            "tabs": [self._tab_info(s, t, showing) for s, t in self.window.site_tabs.items()],
            "showing": getattr(showing, "site", None),
        }

    def _showing_site(self) -> str:
        return getattr(self.window.tabs.currentWidget(), "site", None) or SITES[0]

    def _switch(self, site) -> dict:
        tab = self.window.site_tabs.get(str(site or "").lower())
        if tab is None:
            raise ToolError("site must be onlyfans or fansly")
        self.window.tabs.setCurrentWidget(tab)
        return {"showing": tab.site, "started": tab.running()}

    def _start(self, site) -> dict:
        tab = self.window.site_tabs.get(str(site or "").lower())
        if tab is None:
            raise ToolError("site must be onlyfans or fansly")
        if tab.running():
            self.window.tabs.setCurrentWidget(tab)
            return {"site": tab.site, "already_running": True, "ready": bool(getattr(tab, "ready", False))}
        self.window.start_site(tab.site)
        return {"site": tab.site, "starting": True, "next": "call list_tabs until it says ready"}

    def _site_for(self, site) -> str:
        site = str(site or "").lower() or self.bridge.run(self._showing_site)
        if site not in SITES:
            raise ToolError("site must be onlyfans or fansly")
        state = self.bridge.run(lambda: (self.window.site_tabs[site].running(),
                                         getattr(self.window.site_tabs[site], "ready", False)))
        if not state[0]:
            raise ToolError(f"{site} isn't started: use start_site")
        if not state[1]:
            raise ToolError(f"{site} is still starting: try again in a moment (list_tabs says when it's ready)")
        return site

    # forwarding ---------------------------------------------------------------------------

    def _forward(self, site, name, args, timeout=FORWARD_TIMEOUT) -> dict:
        """Call a tool on a site's own server and hand back its result."""
        port = self.site_ports.get(site, 8765)
        body = json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": name, "arguments": args},
        }).encode("utf-8")
        request = urllib.request.Request(
            f"http://{dev_settings.HOST}:{port}/mcp",
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.site_token}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as reply:
                message = json.loads(reply.read())
        except urllib.error.HTTPError as e:
            code = e.code
            e.close()  # the error reply holds an open response
            raise ToolError(f"the {site} tab's test control refused the call (HTTP {code})") from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise ToolError(
                f"the {site} tab's test control isn't answering on port {port} "
                f"(still starting, or the port is taken?): {getattr(e, 'reason', e)}"
            ) from None
        if "error" in message:
            raise ToolError(f"{site}: {message['error'].get('message', 'error')}")
        return message.get("result") or {"content": [_text("no result")], "isError": True}

    @staticmethod
    def _first_text(result) -> str:
        for item in (result or {}).get("content", []):
            if item.get("type") == "text":
                return item.get("text", "")
        return ""

    def _status(self, args) -> dict:
        tabs = self.bridge.run(self._tabs)
        site = str(args.get("site") or "").lower() or tabs["showing"]
        out = {"window": tabs, "site": site}
        tab = next((t for t in tabs["tabs"] if t["site"] == site), None)
        if tab and tab["ready"]:
            result = self._forward(site, "gui_status", {})
            text = self._first_text(result)
            try:
                out["site_status"] = json.loads(text)
            except ValueError:
                out["site_status"] = text
        else:
            out["site_status"] = f"{site} isn't {'ready' if tab and tab['started'] else 'started'}"
        return {"content": [_text(out)]}

    # screenshots --------------------------------------------------------------------------

    def _frame(self) -> dict:
        """The window as drawn, and where the showing site's page goes in it."""
        win = self.window
        # the Test control button stays out of pictures (docs screenshots)
        corner = win.tabs.cornerWidget(Qt.Corner.TopRightCorner)
        shown = corner is not None and corner.isVisible()
        if shown:
            corner.hide()
        try:
            pixmap = win.grab()
        finally:
            if shown:
                corner.show()
        ratio = pixmap.devicePixelRatio() or 1.0
        tab = win.tabs.currentWidget()
        rect = None
        container = getattr(tab, "container", None)
        if container is not None and container.isVisible():
            corner = container.mapTo(win, QPoint(0, 0))
            rect = (
                round(corner.x() * ratio), round(corner.y() * ratio),
                round(container.width() * ratio), round(container.height() * ratio),
            )
        showing = getattr(tab, "site", None)
        return {
            "image": pixmap.toImage(),
            "rect": rect,
            "site": showing,
            "ready": bool(tab is not None and tab.running() and getattr(tab, "ready", False)),
            "tabs": self._tabs()["tabs"],
        }

    def _screenshot(self, args) -> dict:
        if not self.values.get("screenshots"):
            raise ToolError(
                "Screenshots are turned off. A screenshot leaves the computer with whatever "
                "the window shows; turn them on in the Test control panel to use this."
            )
        try:
            max_width = max(320, min(int(args.get("max_width") or 1600), 3840))
        except (TypeError, ValueError):
            max_width = 1600
        site = str(args.get("site") or "").lower()
        if args.get("window"):
            # one of that site's own windows (a dialog, the login window) by title
            target = self._site_for(site or None)
            return self._forward(target, "screenshot", {"window": args["window"], "max_width": max_width})
        if site:
            if site not in SITES:
                raise ToolError("site must be onlyfans or fansly")
            shown = self.bridge.run(self._showing_site)
            if shown != site:
                self.bridge.run(lambda: self._switch(site))
                time.sleep(0.6)  # let the tab show and the site redraw
        frame = self.bridge.run(self._frame)
        page = None
        dialog = None
        if frame["rect"] and frame["ready"]:
            result = self._forward(frame["site"], "screenshot", {"max_width": 3840, "main_window": True})
            if result.get("isError"):
                return result  # e.g. the Authentication page is open: no picture
            page = self._image_of(result)
            status = self._first_text(self._forward(frame["site"], "gui_status", {}))
            try:
                windows = json.loads(status).get("windows") or []
            except ValueError:
                windows = []
            if len(windows) > 1:
                extra = self._forward(frame["site"], "screenshot", {"max_width": max_width})
                if not extra.get("isError"):
                    dialog = extra
        image = self.bridge.run(lambda: compose(frame["image"], frame["rect"], page, max_width))
        tab_words = []
        for t in frame["tabs"]:
            state = "showing" if t["showing"] else ("running" if t["started"] else "not started")
            if t["downloading"]:
                state += ", downloading"
            tab_words.append(f"{t['label']} ({state})")
        label = next((t["label"] for t in frame["tabs"] if t["site"] == frame["site"]), frame["site"])
        content = [
            {"type": "image", "data": _png(image), "mimeType": "image/png"},
            _text(f"Tab showing: {label}. Tabs: {'; '.join(tab_words)}. {image.width()}x{image.height()}"),
        ]
        if dialog is not None:
            content += [item for item in dialog.get("content", []) if item.get("type") == "image"]
            content.append(_text(f"Second picture: a dialog open in the {label} tab ({self._first_text(dialog)})"))
        return {"content": content}

    @staticmethod
    def _image_of(result) -> QImage | None:
        for item in (result or {}).get("content", []):
            if item.get("type") == "image":
                image = QImage()
                image.loadFromData(base64.b64decode(item["data"]), "PNG")
                return image
        return None


def install(host) -> WindowTestControl | None:
    """Add test control to the tab window: the button beside the tabs, and the
    server when it was left on. Only with embedded tabs (one window)."""
    if not getattr(host, "embed", False):
        return None
    from PyQt6.QtWidgets import QApplication

    from ofscraper.gui.devtools.dialog import DeveloperDialog
    from ofscraper.gui.widgets.styled_button import StyledButton

    control = WindowTestControl(host)
    host._ofs_test_control = control
    button = StyledButton("")
    button.setToolTip("Developer tools: test control (MCP) for this window, both tabs")
    host.tabs.setCornerWidget(button, Qt.Corner.TopRightCorner)

    def show_state(text=None):
        try:
            button.setText(text or control.state_text())
            button.setVisible(not control.values.get("hide_button"))
        except RuntimeError:
            pass

    control.status_changed.connect(show_state)
    from PyQt6.QtCore import QTimer
    from PyQt6.QtGui import QKeySequence, QShortcut

    timer = QTimer(button)
    timer.setInterval(5000)
    timer.timeout.connect(lambda: show_state())
    timer.start()

    def open_panel():
        if getattr(host, "_ofs_test_panel_open", False):
            return
        host._ofs_test_panel_open = True
        try:
            DeveloperDialog(control, host).exec()
        finally:
            host._ofs_test_panel_open = False

    host._ofs_open_test_panel = open_panel
    button.clicked.connect(open_panel)
    # the way back while the button is hidden (a site's own Ctrl+Alt+T asks
    # the window too: keys go to the site showing in the tab)
    shortcut = QShortcut(QKeySequence("Ctrl+Alt+T"), host)
    shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
    shortcut.activated.connect(open_panel)
    host._ofs_test_shortcut = shortcut
    app = QApplication.instance()
    if app is not None:
        app.aboutToQuit.connect(control.stop)
    if control.values.get("enabled"):
        control.start()
    show_state()
    return control
