"""Connects a site's GUI process to the Rust window (trial).

The pages, their checks and the scrape are the normal GUI's: its windows are
created but never shown. This module describes what they contain as plain data
("view"), sends that to the Rust window whenever it changes, and applies the
user's clicks and edits to the same controls. Dialogs are passed on the same
way, so no question is ever left waiting out of sight.

Messages are JSON lines over a local connection the Rust window opened, with a
one-time token; nothing else can use it.
"""

from __future__ import annotations

import json
import logging
import os
import socket
import re
import threading
import time
import types
from collections import deque

from PyQt6 import sip
from PyQt6.QtCore import QDate, QDateTime, QEvent, QEventLoop, QObject, Qt, QTime, QTimer, pyqtSignal
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QRadioButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QWidget,
)

from ofscraper.gui.core import describe, widgets
from ofscraper.gui.core.describe import _alive, _plain

log = logging.getLogger("shared")

ENV_RUST = "OFSC_GUI_RUST"
TICK_MS = 120
PLAIN_IDS = 1_000_000  # core.widgets controls are numbered from here
FACES_AT_ONCE = 60  # creators' pictures sent per tick
LOG_LINES = 1500  # at most, at a time
LOG_KEPT = 3000  # to send again when Privacy mode changes


LOG_HEIGHT = "native_log_height"  # gui_settings.json: px, 0 = its share of the window


class Speed:
    """Download speed, from the data as it arrives: the "downloaded" total only
    grows when a whole file is finished."""

    WINDOW = 5.0  # seconds it is averaged over
    EVERY = 0.5

    def __init__(self):
        self._lock = threading.Lock()
        self._total = 0
        self._samples: deque = deque()

    def count(self, size: int) -> None:
        with self._lock:
            self._total += size

    def now(self, at: float | None = None) -> float | None:
        """Bytes per second, or None when it isn't time for a new figure."""
        at = time.monotonic() if at is None else at
        if self._samples and at - self._samples[-1][0] < self.EVERY:
            return None
        with self._lock:
            total = self._total
        self._samples.append((at, total))
        while len(self._samples) > 2 and at - self._samples[1][0] >= self.WINDOW:
            self._samples.popleft()
        began, before = self._samples[0]
        return (total - before) / (at - began) if at > began else 0.0

    def install(self) -> None:
        """Every download's data passes download_session.get_token."""
        from ofscraper.managers.sessionmanager.ofsession import download_session

        get_token = download_session.get_token

        async def counted(session, size):
            await get_token(session, size)
            self.count(size)

        download_session.get_token = counted


_PICTURE = re.compile(r'<img src="(file:[^"]+)"')
_picture_sizes: dict = {}


def _pictures(html: str) -> dict:
    """{address: [width, height]} of a page's pictures, which are on disk."""
    from PyQt6.QtCore import QUrl

    from ofscraper.gui.utils.help_docs import _image_size

    found = {}
    for src in _PICTURE.findall(html):
        if src not in _picture_sizes:
            size = _image_size(QUrl(src).toLocalFile())
            if not size:
                continue
            _picture_sizes[src] = list(size)
        found[src] = _picture_sizes[src]
    return found


def _small_picture(data, size):
    """(width, height, RGBA) of a downloaded picture made to fit ``size``, or
    None if it isn't one. Any thread: a QImage needs no window."""
    from PyQt6.QtGui import QImage

    image = QImage()
    image.loadFromData(data)
    if image.isNull():
        return None
    image = image.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    return image.width(), image.height(), image.constBits().asstring(image.sizeInBytes())


def _menu_actions(menu) -> list:
    """[heading or None, action] of a menu, with its submenus' choices in place."""
    found = []
    for action in menu.actions():
        if not action.isVisible():
            continue
        inner = action.menu()
        if inner is None:
            found.append((None, action))
        # the native table has no sticky columns
        elif action.isEnabled() and action.text() != "Sticky columns":
            found.extend((_plain(action.text()), a) for a in inner.actions() if a.isVisible())
    return found


def _menu_items(menu) -> list:
    items, heading = [], None
    for i, (group, action) in enumerate(_menu_actions(menu)):
        if group and group != heading:
            items.append({"text": group, "head": 1})
        heading = group
        if action.isSeparator():
            if items and not items[-1].get("line"):
                items.append({"i": i, "line": True})
            continue
        item = {"i": i, "text": _plain(action.text()), "off": not action.isEnabled(), "line": False}
        if group:
            item["sub"] = 1
        if action.isCheckable():
            item["on"] = action.isChecked()
        items.append(item)
    return items


def active() -> bool:
    return bool(os.environ.get(ENV_RUST))


def _private(text):
    """Text for the Rust window, as Privacy mode shows it in the log."""
    from ofscraper.gui.utils.privacy_mode import redact_log_message

    return redact_log_message(text) if isinstance(text, str) else text


# --- hiding the Qt windows -------------------------------------------------------------

_saved_platform: list = []


def hide_windows() -> None:
    """Before QApplication exists: Qt draws nothing on screen."""
    _saved_platform.append(os.environ.get("QT_QPA_PLATFORM"))
    os.environ["QT_QPA_PLATFORM"] = "offscreen"


def restore_environment() -> None:
    """After QApplication exists: programs started from here (a browser, a file
    manager) must not inherit the hidden platform."""
    if not _saved_platform:
        return
    before = _saved_platform.pop()
    if before is None:
        os.environ.pop("QT_QPA_PLATFORM", None)
    else:
        os.environ["QT_QPA_PLATFORM"] = before


# --- describing widgets ----------------------------------------------------------------

# the classes of the pages that are still PyQt6's
_QT = types.SimpleNamespace(**{k: v for k, v in globals().items() if k.startswith("Q")})


class Describer(describe.Describer):
    def __init__(self, custom=None):
        super().__init__(_QT, custom)


def apply_value(w, message: dict) -> None:
    """Set a control as typing or clicking in the window would."""
    describe.apply_value(widgets if isinstance(w, widgets.QWidget) else _QT, w, message)


# --- the connection --------------------------------------------------------------------


class _Link(QObject):
    received = pyqtSignal(object)
    lost = pyqtSignal()

    def __init__(self, parent, address: str):
        super().__init__(parent)
        port, _, token = address.partition(":")
        self.sock = socket.create_connection(("127.0.0.1", int(port)), timeout=10)
        self.sock.settimeout(None)
        self._out: list = []
        self._ready = threading.Condition()
        self._closed = False
        from ofscraper.gui import site_context

        self.send({"e": "hello", "token": token, "site": site_context.current_site()})
        threading.Thread(target=self._read, name="rust-read", daemon=True).start()
        threading.Thread(target=self._write, name="rust-write", daemon=True).start()

    def send(self, message: dict) -> None:
        line = json.dumps(message, ensure_ascii=False, separators=(",", ":"), default=str)
        with self._ready:
            self._out.append(line.encode("utf-8", "replace") + b"\n")
            self._ready.notify()

    def _write(self) -> None:
        # on its own thread: a busy Rust window must never hold up the GUI
        while True:
            with self._ready:
                while not self._out:
                    self._ready.wait()
                data, self._out = b"".join(self._out), []
            try:
                self.sock.sendall(data)
            except OSError:
                return

    def _read(self) -> None:
        try:
            with self.sock.makefile("r", encoding="utf-8", errors="replace") as stream:
                for line in stream:
                    try:
                        self.received.emit(json.loads(line))
                    except ValueError:
                        continue
        except (OSError, RuntimeError):
            pass
        try:
            self.lost.emit()
        except RuntimeError:
            pass


# --- the bridge ------------------------------------------------------------------------

# the latest value is enough for these; the others are all passed on
_LATEST = ("overall_progress_updated", "total_bytes_updated", "download_speed_updated",
           "status_message", "scrape_phase_changed", "daemon_next_run", "daemon_last_run")
_ALL = ("scrape_started", "scraping_finished", "daemon_run_starting", "daemon_stopped")
# text that can name a creator: sent again when Privacy mode changes
_SAID = ("status_message", "scrape_phase_changed")


class RustBridge(QObject):
    def __init__(self, app, window, address: str):
        super().__init__(app)
        self.app = app
        self.window = window
        self.link = _Link(self, address)
        self.link.received.connect(self._on_message)
        self.describe = Describer()
        # the pages that are plain objects; their own numbers, so none is used twice
        self.plain = describe.Describer(widgets, {
            "MediaDataTable": self._media_node,
            "ConsoleLogWidget": lambda w, n: {"t": "console"},
            "StatusStrip": lambda w, n: {"t": "strip"},
            "ModelBadgeBar": lambda w, n: {"t": "badges"},
        }, first=PLAIN_IDS)
        self.plain.skip.append(window.model_page._model_list_header)
        self._last: dict = {}
        self._events: list = []
        self._latest: dict = {}
        self._said: dict = {}
        self._elapsed = ""
        self._log: deque = deque(maxlen=LOG_KEPT)  # (level, text) as logged
        self._log_new = 0  # how many of them are still to be sent
        self._log_all = False
        self._rows_sent = 0
        self._rows_reset = True
        self._sorting = self._sorted = False
        self._log_height = self._saved_log_height()
        self._speed = Speed()
        self._speed_sent = 0.0
        self._cells: dict = {}
        self._faces_sent: set = set()
        self._picks: dict = {}
        self._install_signals()
        self._install_table_hooks()
        self._speed.install()
        self._install_file_dialogs()
        self._install_clipboard()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(TICK_MS)

    # --- events from the GUI

    def _install_signals(self):
        from ofscraper.gui.signals import app_signals

        for name in _LATEST:
            getattr(app_signals, name).connect(lambda *a, _n=name: self._latest.__setitem__(_n, list(a)))
        for name in _ALL:
            getattr(app_signals, name).connect(lambda *a, _n=name: self._event(_n, a))
        app_signals.privacy_mode_changed.connect(self._on_privacy)
        app_signals.log_message.connect(self._on_log)
        app_signals.cell_update.connect(lambda key, col, _v: self._on_cells([(key, col, _v)]))
        app_signals.batch_cell_update.connect(self._on_cells)

    def _event(self, name, args):
        self._events.append([name, [a if isinstance(a, (int, float, bool)) else _private(str(a)) for a in args]])

    def _on_log(self, level, message):
        if "propagateSizeHints" in message:  # Qt, about its hidden windows
            return
        from ofscraper.gui.widgets.console_log import _show_line, _strip_markup

        if _show_line(level, message):
            self._log.append((level, _strip_markup(message)))
            self._log_new += 1

    def _on_privacy(self, _on):
        """What is already on screen follows the setting too."""
        self._log_all = True
        self._latest = {**self._said, **self._latest}

    def _note_elapsed(self):
        """The run's clock, from the status strip (hidden when there is none)."""
        from ofscraper.gui.widgets.status_strip import StatusStrip

        strip = self.window.table_page.findChild(StatusStrip)
        label = getattr(strip, "elapsed_label", None)
        text = label.text() if label is not None and not label.isHidden() else ""
        if text != self._elapsed:
            self._elapsed = text
            self._latest["elapsed"] = [text]

    def _note_speed(self):
        speed = self._speed.now()
        if speed is not None and round(speed) != self._speed_sent:
            self._speed_sent = round(speed)
            self._latest["download_speed_updated"] = [self._speed_sent]

    def _send_events(self):
        events, self._events = self._events, []
        new, self._log_new = self._log_new, 0
        if self._log_all:
            self._log_all = False
            events.append(["log_clear", []])
            new = len(self._log)
        elif new > LOG_LINES:
            new = LOG_LINES
        if new:
            lines = list(self._log)[-new:]
            events.append(["log", [[level, _private(text)] for level, text in lines]])
        latest, self._latest = self._latest, {}
        self._said.update({k: v for k, v in latest.items() if k in _SAID})
        if events or latest:
            self.link.send({"e": "events", "list": events, "latest": {
                name: [_private(a) for a in args] for name, args in latest.items()
            }})

    # --- the results table

    def _install_table_hooks(self):
        table = self.window.table_page.data_table
        rebuild, clear = table._rebuild_table, table.clear_all

        def _rebuild(*a, **k):
            self._rows_reset = True
            self._sorted = self._sorting
            return rebuild(*a, **k)

        def _clear(*a, **k):
            self._rows_reset = True
            self._log.clear()
            self._log_new, self._log_all = 0, True
            return clear(*a, **k)

        table._rebuild_table, table.clear_all = _rebuild, _clear
        table.itemChanged.connect(self._on_item)

    def _send_jump(self):
        """Help was asked to go somewhere: the window scrolls."""
        viewer = getattr(self.window._views.get("help"), "viewer", None)
        # once the page it is on has been sent
        if viewer is not None and viewer.jump and viewer.isVisible():
            to, viewer.jump = viewer.jump, None
            self.link.send({"e": "jump", "id": self.plain.ident(viewer), **to})

    def _send_picture(self, viewer, src, width):
        """A picture of the page shown, at the size it is drawn."""
        import base64

        from PyQt6.QtCore import QSize, QUrl
        from PyQt6.QtGui import QImage, QImageReader

        if src not in _pictures(viewer.toHtml()):
            return
        natural = QSize(*_picture_sizes[src])
        size = natural.scaled(QSize(min(max(int(width), 8), 2000), 4000), Qt.AspectRatioMode.KeepAspectRatio)
        path = QUrl(src).toLocalFile()
        reader = QImageReader(path)
        if size.width() < natural.width() or path.endswith(".svg"):
            reader.setScaledSize(size)
        image = reader.read().convertToFormat(QImage.Format.Format_RGBA8888)
        if image.isNull():
            return
        data = image.constBits().asstring(image.sizeInBytes())
        self.link.send({"e": "faces", "faces": [
            [src, image.width(), image.height(), base64.b64encode(data).decode("ascii")]]})

    def _on_item(self, item):
        """A cell the table changed itself (the cart, likes)."""
        if not self._rows_reset and item.row() < self._rows_sent:
            self._cells[(item.row(), item.column())] = None

    def _on_table(self, table, message):
        """The user's clicks in the native table, done by the page's own."""
        from ofscraper.gui.widgets.data_table import COLUMNS

        kind, column = message.get("do"), int(message.get("col", 0))
        if not 0 <= column < len(COLUMNS):
            return
        if kind == "sort":
            self._sorting = True
            try:
                table._on_header_clicked(column)
            finally:
                self._sorting = False
            return
        if kind == "columns":
            table.open_header_menu(column, None)
            return
        row = int(message.get("row", -1))
        media = table.item(row, COLUMNS.index("Media_ID"))
        if media is None or media.text() != message.get("media"):
            return  # the rows changed while the click was on its way
        picked, last = set(), table.rowCount() - 1
        for first, end in message.get("rows") or [[row, row]]:
            if 0 <= first <= end <= last:
                picked.update(range(first, end + 1))
        table.select_rows(picked)
        if kind == "click":
            table._on_cell_clicked(row, column)
        elif kind == "toggle":
            table.toggle_selected_cart()
        elif kind == "menu":
            table.open_cell_menu(table.item(row, column) or media, None)

    # --- the height of the log

    def _saved_log_height(self) -> int:
        from ofscraper.gui.utils.gui_settings import load_gui_settings

        try:
            return max(0, int(load_gui_settings().get(LOG_HEIGHT) or 0))
        except (TypeError, ValueError):
            return 0

    def _keep_log_height(self, height):
        from ofscraper.gui.utils.gui_settings import load_gui_settings, save_gui_settings

        self._log_height = max(0, int(height))
        save_gui_settings({**load_gui_settings(), LOG_HEIGHT: self._log_height}, quiet=True)

    def _on_cells(self, updates):
        """After the table applied them (it was connected first), note which
        shown cells to send; the table decides what a duplicate or locked row shows."""
        from ofscraper.gui.widgets.data_table import COLUMNS

        columns = {name.lower(): i for i, name in enumerate(COLUMNS)}
        index = self.window.table_page.data_table._media_id_index
        for key, column, _value in updates or []:
            c = columns.get(str(column).lower())
            if c is None:
                continue
            for row in index.get(key, []):
                self._cells[(row, c)] = None

    def _media_node(self, w, number):
        from ofscraper.gui.widgets.data_table import COLUMNS

        node = {"t": "media", "id": number, "heads": list(COLUMNS),
                "hidden": [c for c in range(w.columnCount()) if w.isColumnHidden(c)]}
        if self._sorted:
            node["sort"] = [w._sort_column, w._sort_order == widgets.Qt.SortOrder.DescendingOrder]
        return node

    def _send_rows(self):
        table = self.window.table_page.data_table
        total, columns = table.rowCount(), table.columnCount()
        if total < self._rows_sent:
            self._rows_reset = True
        reset, self._rows_reset = self._rows_reset, False
        first = 0 if reset else self._rows_sent

        def text(r, c):
            it = table.item(r, c)
            return it.text() if it is not None else ""

        if reset or total > first:
            rows = [[text(r, c) for c in range(columns)] for r in range(first, total)]
            self.link.send({"e": "rows", "reset": reset, "rows": rows})
            self._rows_sent = total
        if self._cells:
            cells, self._cells = self._cells, {}
            self.link.send({"e": "cells", "cells": [
                [r, c, text(r, c)] for r, c in cells if r < first
            ]})

    # --- what is on screen

    def _creators_node(self):
        """The creator list with its own columns (names as privacy mode shows them)."""
        from ofscraper.gui.utils.privacy_mode import mask_username

        page = self.window.model_page
        items = []
        for i in range(page.model_list.count()):
            it = page.model_list.item(i)
            if it.isHidden():
                continue
            name = it.data(widgets.Qt.ItemDataRole.UserRole)
            model = page._all_models.get(name)
            items.append([
                i, mask_username(str(name)) or str(name),
                str(getattr(model, "subscribed_string", "") or ""),
                str(getattr(model, "final_current_price", 0) or 0),
                it.checkState() == widgets.Qt.CheckState.Checked,
            ])
        node = {"t": "creators", "id": self.plain.ident(page.model_list), "items": items}
        if self._faces_shown():
            node["faces"] = 1
        return node

    def _faces_shown(self) -> bool:
        from ofscraper.gui.utils.privacy_mode import is_privacy_mode

        return bool(self.window.model_page._show_avatars) and not is_privacy_mode()

    def _send_faces(self):
        """The creators' pictures (Show Avatars), each once, as they arrive."""
        if not self._faces_shown():
            return
        import base64

        cache = self.window.model_page._avatar_cache
        faces = []
        for name in [n for n in cache if n not in self._faces_sent][:FACES_AT_ONCE]:
            self._faces_sent.add(name)
            width, height, data = cache[name]
            faces.append([name, width, height, base64.b64encode(data).decode("ascii")])
        if faces:
            self.link.send({"e": "faces", "faces": faces})

    def _badges(self):
        """[name as shown, state, the error] of each creator in the run."""
        from ofscraper.gui.widgets.model_badge_bar import ModelBadgeBar, _display_name

        bar = self.window.table_page.findChild(ModelBadgeBar)
        if bar is None:
            return []
        return [[_display_name(n), bar._status.get(n, ""), _private(bar._errors.get(n, ""))] for n in bar._order]

    def _page(self):
        w = self.window
        view = w.current_view()
        if view is None:
            return self.describe.widget(w.stack.currentWidget())
        if view is not w.scraper_stack:
            return self.plain.widget(view)
        page = w.scraper_stack.currentWidget()
        if page is w.table_page:
            d = self.plain
            buttons = [
                page.start_scraping_btn, page.cancel_scrape_btn, page.stop_daemon_btn,
                page.new_scrape_btn, page.open_folder_btn, page.history_btn, page.export_csv_btn,
            ]
            more = [page.cart_label, *[b for b in page._cart_widgets if b is not page.cart_label]]
            return {
                "t": "run",
                "buttons": [n for n in map(d.widget, buttons) if n],
                "cart": [n for n in map(d.widget, more) if n],
                "filters": d.widget(page.sidebar),
                "apply": [n for n in map(d.widget, (page.filter_btn, page.reset_btn)) if n],
                "media": self._media_node(page.data_table, d.ident(page.data_table)),
                "daemon": page.daemon_status_label.text() if not page.daemon_status_label.isHidden() else "",
                "count": page.row_count_label.text(),
                "badges": self._badges(),
                "log": self._log_height,
                "active": bool(page._scrape_active),
                "cancelling": bool(page._cancelling),
            }
        if page is w.model_page:
            self.plain.custom["QListWidget"] = lambda lw, n: self._creators_node()
            try:
                return self.plain.widget(page)
            finally:
                self.plain.custom.pop("QListWidget", None)
        return self.plain.widget(page)

    def _dialogs(self):
        found = []
        for top in self.app.topLevelWidgets():
            if top is self.window or not top.isVisible() or not _alive(top):
                continue
            kind = top.windowType()
            if isinstance(top, QMenu):
                found.append({"t": "menu", "id": self.describe.ident(top), "items": _menu_items(top)})
                continue
            if kind in (Qt.WindowType.ToolTip, Qt.WindowType.Popup, Qt.WindowType.SplashScreen):
                continue
            if top.parent() is not None and not top.isWindow():
                continue
            found.append(self.describe.dialog(top))
        modal = self.app.activeModalWidget()
        if modal is not None and _alive(modal):
            # the one that takes input goes on top
            number = modal.property("_rust_id")
            found.sort(key=lambda n: (n["t"] == "menu", n["id"] == number))
        return found + [
            {"t": "menu", "id": self.plain.ident(d), "items": _menu_items(d)} if isinstance(d, widgets.QMenu)
            else self.plain.dialog(d) for d in widgets.open_dialogs
        ]

    def _frame(self):
        w = self.window
        page = next((k for k, p in w._pages.items() if p is w.stack.currentWidget()), "")
        step = ""
        if page == "scraper":
            current = w.scraper_stack.currentWidget()
            step = next((n for n in ("action", "area", "model", "url_input", "table")
                         if getattr(w, f"{n}_page") is current), "")
        d = self.describe
        return {
            "page": page, "step": step, "dark": bool(w._is_dark),
            "nav": [[k, _plain(b.text())] for k, b in w._nav_buttons.items()],
            "tools": [n for n in map(d.widget, (w._theme_btn, w._verbose_btn, w._privacy_btn, w._ver_label)) if n],
            "status": _private(w.status_bar.currentMessage()),
            # testing installs: the Test control button
            "developer": d.widget(w._ofs_devtools_button) if hasattr(w, "_ofs_devtools_button") else None,
        }

    def _tick(self):
        if not _alive(self.window):
            self._timer.stop()
            return
        try:
            self.describe.begin()
            self.plain.begin()
            view = {"frame": self._frame(), "body": self._page(), "dialogs": self._dialogs()}
        except RuntimeError:  # a widget went away while being read
            return
        except Exception as e:
            log.debug(f"[GUI] Rust window: couldn't describe the page: {e}")
            return
        changed = {k: v for k, v in view.items() if self._last.get(k) != v}
        if changed:
            self._last.update(changed)
            self.link.send({"e": "view", **changed})
        self._send_rows()
        self._send_jump()
        self._send_faces()
        self._note_elapsed()
        self._note_speed()
        self._send_events()

    # --- input from the Rust window

    def _on_message(self, message):
        kind = message.get("c")
        if kind == "sync":  # the window (re)loaded: send everything again
            self._last = {}
            self._rows_reset = self._log_all = True
            self._faces_sent.clear()
            self._elapsed = ""
            self._speed_sent = None
            return
        if kind == "nav":
            self._later(lambda: self.window._navigate(str(message.get("page"))))
            return
        if kind == "picked":
            waiting = self._picks.get(message.get("n"))
            if waiting is not None:
                waiting["paths"] = message.get("paths") or []
                waiting["loop"].quit()
            return
        if kind == "picture":
            waiting = self._picks.get(message.get("n"))
            if waiting is not None:
                waiting.update(png=message.get("png"), error=message.get("error"))
                waiting["loop"].quit()
            return
        if kind == "log_height":
            self._later(lambda: self._keep_log_height(message.get("v") or 0))
            return
        if kind == "developer":  # Ctrl+Alt+D
            shortcut = getattr(self.window, "_ofs_devtools_shortcut", None)
            if shortcut is not None and self.app.activeModalWidget() is None:
                self._later(shortcut.activated.emit)
            return
        if kind == "shown":
            from ofscraper.gui.site_host import _remember_site
            from ofscraper.gui import site_context

            _remember_site(site_context.current_site())
            return
        number = message.get("id")
        widget = self.plain.widgets.get(number) or self.describe.widgets.get(number)
        if not _alive(widget):
            return
        if kind == "set":
            self._later(lambda: _alive(widget) and apply_value(widget, message))
        elif kind == "click":
            self._later(lambda: _alive(widget) and widget.isEnabled() and not widget.isHidden() and widget.click())
        elif kind == "face":  # a creator's picture was clicked: their page
            self._later(lambda: _alive(widget) and self._open_creator(widget, message.get("row")))
        elif kind == "help_picture":
            self._later(lambda: _alive(widget) and isinstance(widget, (QTextBrowser, widgets.QTextBrowser))
                        and self._send_picture(widget, str(message.get("src") or ""), message.get("w") or 0))
        elif kind == "table":
            self._later(lambda: _alive(widget) and self._on_table(widget, message))
        elif kind == "close":
            self._later(lambda: _alive(widget) and widget.close())
        elif kind == "link":
            self._later(lambda: _alive(widget) and self._follow(widget, str(message.get("href") or "")))
        elif kind == "menu":
            self._later(lambda: _alive(widget) and self._choose(widget, message.get("i")))

    def _open_creator(self, creators, row):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices

        from ofscraper.gui.site_context import profile_url

        item = creators.item(int(row)) if row is not None else None
        name = item.data(widgets.Qt.ItemDataRole.UserRole) if item is not None else None
        if name and self._faces_shown():
            QDesktopServices.openUrl(QUrl(profile_url(name)))

    def _later(self, action):
        # queued: a click that opens a dialog runs until the dialog closes
        def _run():
            try:
                action()
            except Exception as e:
                log.warning(f"[GUI] Rust window: that action failed: {e}")
            QTimer.singleShot(0, self._tick)

        QTimer.singleShot(0, _run)

    def _follow(self, widget, href):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices

        if isinstance(widget, widgets.QTextBrowser):
            widget.anchorClicked.emit(href)
        elif isinstance(widget, (QLabel, widgets.QLabel)) and not widget.openExternalLinks():
            widget.linkActivated.emit(href)
        elif isinstance(widget, (QTextBrowser, widgets.QTextBrowser)) and not widget.openExternalLinks():
            widget.anchorClicked.emit(QUrl(href))
        elif href.startswith(("http://", "https://")):
            QDesktopServices.openUrl(QUrl(href))

    def _choose(self, menu, number):
        actions = _menu_actions(menu)
        if not isinstance(number, int) or not 0 <= number < len(actions):
            menu.close()
            return
        group, action = actions[number]
        if isinstance(menu, widgets.QMenu):
            menu.choose(action)
            return
        if group:  # in a submenu
            menu.close()
            action.trigger()
            return
        # as pressing Enter on it, so QMenu.exec() returns the action
        menu.setActiveAction(action)
        for kind in (QKeyEvent.Type.KeyPress, QKeyEvent.Type.KeyRelease):
            QApplication.sendEvent(menu, QKeyEvent(kind, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier))

    # --- file choosers and opening files

    def _pick(self, mode, title, start="", filters=""):
        number = len(self._picks) + 1
        loop = QEventLoop()
        self._picks[number] = waiting = {"loop": loop, "paths": []}
        self.link.send({"e": "pick", "n": number, "mode": mode, "title": title or "",
                        "start": str(start or ""), "filters": str(filters or "")})
        loop.exec()
        return waiting["paths"]

    def picture(self, timeout_ms=10000) -> bytes:
        """The Rust window as drawn, as a PNG (test control's screenshot)."""
        import base64

        self._tick()  # the page as it is now goes ahead of the request
        number = len(self._picks) + 1
        loop = QEventLoop()
        self._picks[number] = waiting = {"loop": loop, "paths": [], "png": None,
                                         "error": "the window didn't answer (is it minimised?)"}
        self.link.send({"e": "picture", "n": number})
        QTimer.singleShot(timeout_ms, loop.quit)
        loop.exec()
        png = waiting.pop("png")
        if not png:
            raise RuntimeError(waiting["error"])
        return base64.b64decode(png)

    def _install_clipboard(self):
        """What a Copy button puts on the hidden GUI's clipboard goes to the real
        one. Not through dataChanged: that signal crashes with the hidden platform."""
        from PyQt6.QtGui import QClipboard

        link = self.link

        def set_text(_clipboard, text, *a, **k):
            link.send({"e": "copy", "text": str(text or "")})

        widgets.copy_text = lambda text: set_text(None, text)
        QClipboard.setText = set_text

    def _install_file_dialogs(self):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
        from PyQt6.QtWidgets import QFileDialog

        def folder(parent=None, caption="", directory="", *a, **k):
            return (self._pick("folder", caption, directory) or [""])[0]

        def open_file(parent=None, caption="", directory="", filter="", *a, **k):
            return (self._pick("open", caption, directory, filter) or [""])[0], filter

        def save_file(parent=None, caption="", directory="", filter="", *a, **k):
            return (self._pick("save", caption, directory, filter) or [""])[0], filter

        def open_url(url):
            url = url if isinstance(url, QUrl) else QUrl(str(url))
            self.link.send({"e": "open", "target": url.toLocalFile() if url.isLocalFile() else url.toString()})
            return True

        widgets.pick, widgets.open_url = self._pick, open_url
        widgets.small_picture = _small_picture
        QFileDialog.getExistingDirectory = staticmethod(folder)
        QFileDialog.getOpenFileName = staticmethod(open_file)
        QFileDialog.getSaveFileName = staticmethod(save_file)
        QDesktopServices.openUrl = staticmethod(open_url)


def install(app, window):
    """Connect ``window`` to the Rust window that started this process."""
    bridge = RustBridge(app, window, os.environ[ENV_RUST])
    app._ofs_rust_bridge = bridge  # keep it alive
    log.info("[GUI] connected to the Rust window")
    return bridge
