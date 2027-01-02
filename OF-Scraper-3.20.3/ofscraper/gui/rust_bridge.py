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
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QWidget,
)

log = logging.getLogger("shared")

ENV_RUST = "OFSC_GUI_RUST"
TICK_MS = 120
MAX_TABLE_ROWS = 500
FACES_AT_ONCE = 60  # creators' pictures sent per tick
MAX_HTML = 2_000_000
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


def _alive(w) -> bool:
    try:
        return w is not None and not sip.isdeleted(w)
    except Exception:
        return False


def _plain(text) -> str:
    """Button and label text without Qt's & shortcuts."""
    return str(text or "").replace("&&", "\0").replace("&", "").replace("\0", "&")


class Describer:
    """Turns widgets into nodes, and remembers which widget each id is."""

    def __init__(self, custom=None):
        self.widgets: dict = {}
        self.custom = custom or {}  # {class name: function(widget, id) -> node or None}
        self.skip: list = []  # left out: the Rust window draws its own
        self._next = 1

    def begin(self) -> None:
        self.widgets = {}

    def ident(self, w) -> int:
        number = w.property("_rust_id")
        if not number:
            number = self._next
            self._next += 1
            w.setProperty("_rust_id", number)
        self.widgets[number] = w
        return int(number)

    # --- layouts

    def layout(self, layout) -> dict | None:
        if isinstance(layout, QFormLayout):
            rows = []
            for r in range(layout.rowCount()):
                label = self.item(layout.itemAt(r, QFormLayout.ItemRole.LabelRole))
                field = self.item(layout.itemAt(r, QFormLayout.ItemRole.FieldRole))
                whole = self.item(layout.itemAt(r, QFormLayout.ItemRole.SpanningRole))
                if field is None and label is None:
                    if whole is not None:
                        rows.append([None, whole])
                elif not layout.isRowVisible(r):
                    continue
                else:
                    rows.append([label, field])
            return {"t": "form", "rows": rows} if rows else None
        if isinstance(layout, QGridLayout):
            cells = []
            for i in range(layout.count()):
                node = self.item(layout.itemAt(i))
                if node is not None and node.get("t") != "space":
                    cells.append([*layout.getItemPosition(i), node])
            return {"t": "grid", "cells": cells} if cells else None
        nodes = []
        for i in range(layout.count()):
            node = self.item(layout.itemAt(i))
            if node is not None:
                nodes.append(node)
        if isinstance(layout, QHBoxLayout):
            kind = "row"
        elif type(layout).__name__ == "FlowLayout":
            kind = "flow"
        else:
            kind = "col"
            nodes = [n for n in nodes if n.get("t") != "space"]
        if not any(n.get("t") != "space" for n in nodes):
            return None
        return nodes[0] if len(nodes) == 1 else {"t": kind, "c": nodes}

    def item(self, item) -> dict | None:
        if item is None:
            return None
        if item.widget() is not None:
            return self.widget(item.widget())
        if item.layout() is not None:
            return self.layout(item.layout())
        return {"t": "space"}

    # --- widgets

    def widget(self, w) -> dict | None:
        if not _alive(w) or w.isHidden() or w in self.skip:
            return None
        number = self.ident(w)
        custom = self.custom.get(type(w).__name__)
        if custom is not None:
            return custom(w, number)
        node = self._control(w, number)
        if node is not None:
            if not w.isEnabled():
                node["off"] = 1
            tip = w.toolTip()
            if tip:
                node["tip"] = tip
            return node
        return self._container(w, number)

    def _container(self, w, number) -> dict | None:
        if isinstance(w, QGroupBox):
            inner = self.layout(w.layout()) if w.layout() else None
            node = {"t": "group", "id": number, "title": _plain(w.title()), "c": [inner] if inner else []}
            if w.isCheckable():
                node["on"] = w.isChecked()
            return node
        if isinstance(w, QScrollArea):
            return self.widget(w.widget()) if w.widget() is not None else None
        if isinstance(w, QStackedWidget):
            return self.widget(w.currentWidget()) if w.currentWidget() is not None else None
        if isinstance(w, QTabWidget):
            current = self.widget(w.currentWidget()) if w.currentWidget() is not None else None
            return {
                "t": "tabs", "id": number, "at": w.currentIndex(),
                "names": [_plain(w.tabText(i)) for i in range(w.count())],
                "c": [current] if current else [],
            }
        if isinstance(w, QSplitter):
            parts = [self.widget(w.widget(i)) for i in range(w.count())]
            parts = [p for p in parts if p is not None]
            kind = "row" if w.orientation() == Qt.Orientation.Horizontal else "col"
            return {"t": kind, "c": parts} if parts else None
        if w.layout() is not None:
            return self.layout(w.layout())
        if isinstance(w, QFrame) and w.frameShape() == QFrame.Shape.HLine:
            return {"t": "rule"}
        if type(w).__name__ in ("QWebEngineView",):
            return {"t": "missing", "what": "This web page isn't shown in the Rust trial yet."}
        children = [
            self.widget(c) for c in w.children()
            if isinstance(c, QWidget) and not c.isWindow()
        ]
        children = [c for c in children if c is not None]
        return {"t": "col", "c": children} if children else None

    def _control(self, w, number) -> dict | None:
        if isinstance(w, (QCheckBox, QRadioButton)):
            kind = "check" if isinstance(w, QCheckBox) else "radio"
            return {"t": kind, "id": number, "text": _plain(w.text()), "on": w.isChecked()}
        if isinstance(w, QAbstractButton):
            text = _plain(w.text())
            node = {"t": "button", "id": number, "text": text}
            if type(w).__name__ == "StyledButton" and w.property("primary"):
                node["main"] = 1
            if w.isCheckable():
                node["on"] = w.isChecked()
            return node if text else None
        if isinstance(w, QComboBox):
            return {
                "t": "combo", "id": number, "at": w.currentIndex(),
                "items": [w.itemText(i) for i in range(w.count())],
                "value": w.currentText(), "edit": w.isEditable(),
            }
        if isinstance(w, (QSpinBox, QDoubleSpinBox)):
            node = {
                "t": "spin", "id": number, "value": w.value(), "min": w.minimum(),
                "max": w.maximum(), "step": w.singleStep(),
                "unit": (w.prefix() + w.suffix()).strip(),
            }
            if isinstance(w, QDoubleSpinBox):
                node["places"] = w.decimals()
            if w.specialValueText():
                node["special"] = w.specialValueText()
            return node
        if isinstance(w, QDateTimeEdit):
            if type(w).__name__ == "QTimeEdit":
                return {"t": "date", "id": number, "kind": "time", "value": w.time().toString("HH:mm")}
            if type(w).__name__ == "QDateEdit":
                return {"t": "date", "id": number, "kind": "date", "value": w.date().toString("yyyy-MM-dd")}
            return {"t": "date", "id": number, "kind": "datetime-local",
                    "value": w.dateTime().toString("yyyy-MM-ddTHH:mm")}
        if isinstance(w, QLineEdit):
            node = {"t": "line", "id": number, "value": w.text(), "hint": w.placeholderText()}
            if w.echoMode() != QLineEdit.EchoMode.Normal:
                node["secret"] = 1
            if w.isReadOnly():
                node["fixed"] = 1
            if w.property("keeps_focus"):
                node["stay"] = 1
            return node
        if isinstance(w, QTextBrowser):
            html = w.toHtml()
            node = {"t": "html", "id": number, "html": html[:MAX_HTML], "cut": len(html) > MAX_HTML,
                    "doc": str(w.property("doc") or "")}
            pictures = _pictures(node["html"])
            if pictures:
                node["pics"] = pictures
            return node
        if isinstance(w, (QPlainTextEdit, QTextEdit)):
            node = {"t": "text", "id": number, "value": w.toPlainText()[-200_000:],
                    "hint": w.placeholderText()}
            if w.isReadOnly():
                node["fixed"] = 1
            return node
        if isinstance(w, QLabel):
            text = w.text()
            if not text:
                return None
            node = {"t": "label", "id": number, "text": text}
            if w.textFormat() == Qt.TextFormat.RichText or (
                w.textFormat() == Qt.TextFormat.AutoText and Qt.mightBeRichText(text)
            ):
                node["html"] = 1
            for name in ("heading", "subheading", "muted"):
                if w.property(name):
                    node["look"] = name
            if w.font().pointSize() >= 15 or w.font().pixelSize() >= 20:
                node["look"] = "heading"
            return node
        if isinstance(w, QProgressBar):
            return {"t": "progress", "value": w.value(), "min": w.minimum(), "max": w.maximum()}
        if isinstance(w, QSlider):
            return {"t": "slider", "id": number, "value": w.value(), "min": w.minimum(), "max": w.maximum()}
        if isinstance(w, QListWidget):
            items = []
            for i in range(w.count()):
                it = w.item(i)
                row = {"i": i, "text": it.text()}
                if it.isHidden():
                    continue
                if _has_box(it):
                    row["on"] = it.checkState() == Qt.CheckState.Checked
                if it.isSelected():
                    row["sel"] = 1
                items.append(row)
            return {"t": "list", "id": number, "items": items}
        if isinstance(w, QTableWidget):
            return self._table(w, number)
        if isinstance(w, QHeaderView):
            return None
        return None

    def _table(self, w, number) -> dict:
        columns = [c for c in range(w.columnCount()) if not w.isColumnHidden(c)]
        heads = [w.horizontalHeaderItem(c) for c in columns]
        rows = []
        for r in range(min(w.rowCount(), MAX_TABLE_ROWS)):
            if w.isRowHidden(r):
                continue
            cells = []
            for c in columns:
                inner = w.cellWidget(r, c)
                if inner is not None:
                    cells.append(self.widget(inner) or "")
                    continue
                it = w.item(r, c)
                cells.append(it.text() if it is not None else "")
            rows.append({"i": r, "cells": cells})
        node = {
            "t": "table", "id": number, "cols": columns,
            "heads": [h.text() if h is not None else "" for h in heads],
            "rows": rows, "at": w.currentRow(),
        }
        if w.rowCount() > MAX_TABLE_ROWS:
            node["more"] = w.rowCount() - MAX_TABLE_ROWS
        if w.editTriggers() != QTableWidget.EditTrigger.NoEditTriggers:
            node["edit"] = 1
            choices = {}
            for k, c in enumerate(columns):
                delegate = w.itemDelegateForColumn(c)
                if getattr(delegate, "_choices", None):
                    choices[k] = [str(x) for x in delegate._choices]
            if choices:
                node["choices"] = choices
        return node


# --- applying the user's input ---------------------------------------------------------


def _has_box(item) -> bool:
    """Shown with a tick box. Every item may have one (Qt's default flags), but
    it has none before it is given a state."""
    return bool(item.flags() & Qt.ItemFlag.ItemIsUserCheckable) and (
        item.data(Qt.ItemDataRole.CheckStateRole) is not None
    )


def _press_enter(w, shift: bool) -> None:
    """The key itself: in a dialog it also presses the default button (OK)."""
    w.setProperty("shift_enter", shift)  # Qt doesn't know which keys are held
    held = Qt.KeyboardModifier.ShiftModifier if shift else Qt.KeyboardModifier.NoModifier
    for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
        if _alive(w):
            QApplication.sendEvent(w, QKeyEvent(kind, Qt.Key.Key_Return, held, "\r"))


def apply_value(w, message: dict) -> None:
    """Set a control as typing or clicking in the Qt window would."""
    value = message.get("v")
    if not w.isEnabled():
        return
    if isinstance(w, (QCheckBox, QRadioButton)):
        if w.isChecked() != bool(value):
            w.click()
    elif isinstance(w, QGroupBox):
        w.setChecked(bool(value))
    elif isinstance(w, QComboBox):
        if isinstance(value, int) and 0 <= value < w.count():
            w.setCurrentIndex(value)
            w.activated.emit(value)
        elif w.isEditable():
            w.setEditText(str(value))
    elif isinstance(w, QSpinBox):
        w.setValue(int(float(value)))
        w.editingFinished.emit()
    elif isinstance(w, QDoubleSpinBox):
        w.setValue(float(value))
        w.editingFinished.emit()
    elif isinstance(w, QDateTimeEdit):
        text = str(value)
        if type(w).__name__ == "QTimeEdit":
            w.setTime(QTime.fromString(text, "HH:mm"))
        elif type(w).__name__ == "QDateEdit":
            w.setDate(QDate.fromString(text, "yyyy-MM-dd"))
        else:
            w.setDateTime(QDateTime.fromString(text, "yyyy-MM-ddTHH:mm"))
    elif isinstance(w, QLineEdit):
        if not w.isReadOnly():
            if w.text() != str(value):
                w.setText(str(value))
                w.textEdited.emit(str(value))
            if message.get("enter"):
                _press_enter(w, bool(message.get("shift")))
            elif message.get("done"):
                w.editingFinished.emit()
    elif isinstance(w, (QPlainTextEdit, QTextEdit)):
        if not w.isReadOnly():
            w.setPlainText(str(value))
    elif isinstance(w, QTabWidget):
        w.setCurrentIndex(int(value))
    elif isinstance(w, QSlider):
        w.setValue(int(value))
    elif isinstance(w, QListWidget):
        state = Qt.CheckState.Checked if value else Qt.CheckState.Unchecked
        for i in message.get("rows") or []:
            it = w.item(int(i))
            if it is None:
                continue
            if _has_box(it):
                it.setCheckState(state)
            elif w.selectionMode() == QListWidget.SelectionMode.SingleSelection:
                w.setCurrentItem(it)  # a click on the chosen row keeps it
            else:
                it.setSelected(bool(value))
    elif isinstance(w, QTableWidget):
        row = int(message.get("row", -1))
        if not 0 <= row < w.rowCount():
            return
        w.setCurrentCell(row, max(0, int(message.get("col", 0))))
        if "col" in message and value is not None:
            from PyQt6.QtWidgets import QTableWidgetItem

            it = w.item(row, int(message["col"]))
            if it is None:
                it = QTableWidgetItem()
                w.setItem(row, int(message["col"]), it)
            if it.flags() & Qt.ItemFlag.ItemIsEditable:
                it.setText(str(value))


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
        self.describe = Describer({
            "MediaDataTable": self._media_node,
            "ConsoleLogWidget": lambda w, n: {"t": "console"},
            "StatusStrip": lambda w, n: {"t": "strip"},
            "ModelBadgeBar": lambda w, n: {"t": "badges"},
        })
        self.describe.skip.append(window.model_page._model_list_header)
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
        self._help_jump = None
        self._install_help_hooks()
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

    def _install_help_hooks(self):
        """Help scrolls its own, hidden page: tell the window where to go too."""
        from ofscraper.gui.pages import help_page

        scroll, find = help_page.HelpPage._scroll_to_name, help_page.HelpBrowser.find

        def _scroll(page, anchor, offset=None):
            # with an offset it only keeps its place after drawing again
            if offset is None:
                name = page._rendered.anchors.get(anchor, anchor) if page._rendered else anchor
                self._help_jump = (page.viewer, {"name": name})
            return scroll(page, anchor, offset or 0)

        def _find(viewer, *args):
            found = find(viewer, *args)
            # nothing found: no paragraph is marked
            to = {"text": "", "nth": 0}
            if found:
                block = viewer.textCursor().block()
                to["text"] = text = " ".join(block.text().split())
                while (block := block.previous()).isValid():
                    to["nth"] += " ".join(block.text().split()) == text
            self._help_jump = (viewer, to)
            return found

        help_page.HelpPage._scroll_to_name, help_page.HelpBrowser.find = _scroll, _find

    def _send_jump(self):
        if self._help_jump is None:
            return
        (viewer, to), self._help_jump = self._help_jump, None
        if _alive(viewer):
            self.link.send({"e": "jump", "id": self.describe.ident(viewer), **to})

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
        """The user's clicks in the native table, done by the Qt one."""
        from PyQt6.QtCore import QItemSelection, QItemSelectionModel
        from PyQt6.QtGui import QCursor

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
            table.open_header_menu(column, QCursor.pos())
            return
        row = int(message.get("row", -1))
        media = table.item(row, COLUMNS.index("Media_ID"))
        if media is None or media.text() != message.get("media"):
            return  # the rows changed while the click was on its way
        picked, last = QItemSelection(), table.rowCount() - 1
        for first, end in message.get("rows") or [[row, row]]:
            if 0 <= first <= end <= last:
                picked.select(table.model().index(first, 0), table.model().index(end, 0))
        flags = QItemSelectionModel.SelectionFlag
        table.selectionModel().select(picked, flags.ClearAndSelect | flags.Rows)
        if kind == "click":
            table._on_cell_clicked(row, column)
        elif kind == "toggle":
            table.toggle_selected_cart()
        elif kind == "menu":
            table.open_cell_menu(table.item(row, column) or media, QCursor.pos())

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
            node["sort"] = [w._sort_column, w._sort_order == Qt.SortOrder.DescendingOrder]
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
            name = it.data(Qt.ItemDataRole.UserRole)
            model = page._all_models.get(name)
            items.append([
                i, mask_username(str(name)) or str(name),
                str(getattr(model, "subscribed_string", "") or ""),
                str(getattr(model, "final_current_price", 0) or 0),
                it.checkState() == Qt.CheckState.Checked,
            ])
        node = {"t": "creators", "id": self.describe.ident(page.model_list), "items": items}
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

        from PyQt6.QtGui import QImage

        cache = self.window.model_page._avatar_cache
        faces = []
        for name in [n for n in cache if n not in self._faces_sent][:FACES_AT_ONCE]:
            self._faces_sent.add(name)
            image = cache[name].pixmap(40, 40).toImage().convertToFormat(QImage.Format.Format_RGBA8888)
            if image.isNull():
                continue
            data = image.constBits().asstring(image.sizeInBytes())
            faces.append([name, image.width(), image.height(), base64.b64encode(data).decode("ascii")])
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
        if w.stack.currentWidget() is not w.scraper_stack:
            return self.describe.widget(w.stack.currentWidget())
        page = w.scraper_stack.currentWidget()
        if page is w.table_page:
            d = self.describe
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
            self.describe.custom["QListWidget"] = lambda lw, n: self._creators_node()
            try:
                return self.describe.widget(page)
            finally:
                self.describe.custom.pop("QListWidget", None)
        return self.describe.widget(page)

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
            number = self.describe.ident(top)
            if isinstance(top, QMessageBox):
                default = top.defaultButton()
                node = {
                    "t": "message", "text": top.text(), "info": top.informativeText(),
                    "details": top.detailedText(), "icon": top.icon().name,
                    "html": top.textFormat() == Qt.TextFormat.RichText or (
                        top.textFormat() == Qt.TextFormat.AutoText and Qt.mightBeRichText(top.text())),
                    "buttons": [
                        {"id": self.describe.ident(b), "text": _plain(b.text()), "main": b is default,
                         "off": not b.isEnabled()}
                        for b in top.buttons() if "Details" not in b.text()
                    ],
                }
                if top.checkBox() is not None:
                    node["check"] = self.describe.widget(top.checkBox())
            else:
                node = {"t": "window", "body": self.describe._container(top, number)}
                typing = top.focusWidget()
                if isinstance(typing, QLineEdit) and not typing.isReadOnly():
                    node["focus"] = self.describe.ident(typing)
            node.update(id=number, title=top.windowTitle(), modal=top.isModal())
            found.append(node)
        modal = self.app.activeModalWidget()
        if modal is not None and _alive(modal):
            # the one that takes input goes on top
            number = modal.property("_rust_id")
            found.sort(key=lambda n: (n["t"] == "menu", n["id"] == number))
        return found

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
        widget = self.describe.widgets.get(message.get("id"))
        if not _alive(widget):
            return
        if kind == "set":
            self._later(lambda: _alive(widget) and apply_value(widget, message))
        elif kind == "click":
            self._later(lambda: _alive(widget) and widget.isEnabled() and not widget.isHidden() and widget.click())
        elif kind == "face":  # a creator's picture was clicked: their page
            self._later(lambda: _alive(widget) and self._open_creator(widget, message.get("row")))
        elif kind == "help_picture":
            self._later(lambda: _alive(widget) and isinstance(widget, QTextBrowser)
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
        name = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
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

        if isinstance(widget, QLabel) and not widget.openExternalLinks():
            widget.linkActivated.emit(href)
        elif isinstance(widget, QTextBrowser) and not widget.openExternalLinks():
            widget.anchorClicked.emit(QUrl(href))
        elif href.startswith(("http://", "https://")):
            QDesktopServices.openUrl(QUrl(href))

    def _choose(self, menu, number):
        actions = _menu_actions(menu)
        if not isinstance(number, int) or not 0 <= number < len(actions):
            menu.close()
            return
        group, action = actions[number]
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
