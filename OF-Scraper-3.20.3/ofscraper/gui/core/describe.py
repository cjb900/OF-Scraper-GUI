"""What a page's controls contain, as plain data for the Rust window, and the
user's clicks and typing put back into them.

The controls are PyQt6's or ``core.widgets``'s: ``q`` is the module (or
namespace) their classes come from.
"""

from __future__ import annotations

import sys

MAX_TABLE_ROWS = 500
MAX_HTML = 2_000_000


def pictures_of(html: str) -> dict:
    """{address: [width, height]} of a help page's pictures."""
    bridge = sys.modules.get("ofscraper.gui.rust_bridge")
    return bridge._pictures(html) if bridge is not None else {}


def _alive(w) -> bool:
    """Not deleted: by Qt, or from a page that was rebuilt."""
    if w is None or getattr(w, "_w_deleted", False):
        return False
    sip = sys.modules.get("PyQt6.sip")
    try:
        return sip is None or not isinstance(w, sip.simplewrapper) or not sip.isdeleted(w)
    except Exception:
        return False


def _plain(text) -> str:
    """Button and label text without Qt's & shortcuts."""
    return str(text or "").replace("&&", "\0").replace("&", "").replace("\0", "&")


class Describer:
    """Turns widgets into nodes, and remembers which widget each id is."""

    def __init__(self, q, custom=None, first=1):
        self.q = q  # the classes: PyQt6's or core.widgets
        self.widgets: dict = {}
        self.custom = custom or {}  # {class name: function(widget, id) -> node or None}
        self.skip: list = []  # left out: the Rust window draws its own
        self._next = first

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
        if isinstance(layout, self.q.QFormLayout):
            rows = []
            for r in range(layout.rowCount()):
                label = self.item(layout.itemAt(r, self.q.QFormLayout.ItemRole.LabelRole))
                field = self.item(layout.itemAt(r, self.q.QFormLayout.ItemRole.FieldRole))
                whole = self.item(layout.itemAt(r, self.q.QFormLayout.ItemRole.SpanningRole))
                if field is None and label is None:
                    if whole is not None:
                        rows.append([None, whole])
                elif not layout.isRowVisible(r):
                    continue
                else:
                    rows.append([label, field])
            return {"t": "form", "rows": rows} if rows else None
        if isinstance(layout, self.q.QGridLayout):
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
        if isinstance(layout, self.q.QHBoxLayout):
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

    def dialog(self, top) -> dict:
        number = self.ident(top)
        q = self.q
        if isinstance(top, q.QMessageBox):
            default = top.defaultButton()
            node = {
                "t": "message", "text": top.text(), "info": top.informativeText(),
                "details": top.detailedText(), "icon": top.icon().name,
                "html": top.textFormat() == q.Qt.TextFormat.RichText or (
                    top.textFormat() == q.Qt.TextFormat.AutoText and q.Qt.mightBeRichText(top.text())),
                "buttons": [
                    {"id": self.ident(b), "text": _plain(b.text()), "main": b is default,
                     "off": not b.isEnabled()}
                    for b in top.buttons() if "Details" not in b.text()
                ],
            }
            if top.checkBox() is not None:
                node["check"] = self.widget(top.checkBox())
        else:
            node = {"t": "window", "body": self._container(top, number)}
            typing = top.focusWidget()
            if isinstance(typing, q.QLineEdit) and not typing.isReadOnly():
                node["focus"] = self.ident(typing)
        node.update(id=number, title=top.windowTitle(), modal=top.isModal())
        return node

    def _container(self, w, number) -> dict | None:
        if isinstance(w, self.q.QGroupBox):
            inner = self.layout(w.layout()) if w.layout() else None
            node = {"t": "group", "id": number, "title": _plain(w.title()), "c": [inner] if inner else []}
            if w.isCheckable():
                node["on"] = w.isChecked()
            return node
        if isinstance(w, self.q.QScrollArea):
            return self.widget(w.widget()) if w.widget() is not None else None
        if isinstance(w, self.q.QStackedWidget):
            return self.widget(w.currentWidget()) if w.currentWidget() is not None else None
        if isinstance(w, self.q.QTabWidget):
            current = self.widget(w.currentWidget()) if w.currentWidget() is not None else None
            return {
                "t": "tabs", "id": number, "at": w.currentIndex(),
                "names": [_plain(w.tabText(i)) for i in range(w.count())],
                "c": [current] if current else [],
            }
        if isinstance(w, self.q.QSplitter):
            parts = [self.widget(w.widget(i)) for i in range(w.count())]
            parts = [p for p in parts if p is not None]
            kind = "row" if w.orientation() == self.q.Qt.Orientation.Horizontal else "col"
            return {"t": kind, "c": parts} if parts else None
        if w.layout() is not None:
            return self.layout(w.layout())
        if isinstance(w, self.q.QFrame) and w.frameShape() == self.q.QFrame.Shape.HLine:
            return {"t": "rule"}
        if type(w).__name__ in ("QWebEngineView",):
            return {"t": "missing", "what": "This web page isn't shown in the Rust trial yet."}
        children = [
            self.widget(c) for c in w.children()
            if isinstance(c, self.q.QWidget) and not c.isWindow()
        ]
        children = [c for c in children if c is not None]
        return {"t": "col", "c": children} if children else None

    def _control(self, w, number) -> dict | None:
        if isinstance(w, (self.q.QCheckBox, self.q.QRadioButton)):
            kind = "radio" if isinstance(w, self.q.QRadioButton) else "check"
            return {"t": kind, "id": number, "text": _plain(w.text()), "on": w.isChecked()}
        if isinstance(w, self.q.QAbstractButton):
            text = _plain(w.text())
            node = {"t": "button", "id": number, "text": text}
            if type(w).__name__ == "StyledButton" and w.property("primary"):
                node["main"] = 1
            if w.isCheckable():
                node["on"] = w.isChecked()
            return node if text else None
        if isinstance(w, self.q.QComboBox):
            return {
                "t": "combo", "id": number, "at": w.currentIndex(),
                "items": [w.itemText(i) for i in range(w.count())],
                "value": w.currentText(), "edit": w.isEditable(),
            }
        if isinstance(w, (self.q.QSpinBox, self.q.QDoubleSpinBox)):
            node = {
                "t": "spin", "id": number, "value": w.value(), "min": w.minimum(),
                "max": w.maximum(), "step": w.singleStep(),
                "unit": (w.prefix() + w.suffix()).strip(),
            }
            if isinstance(w, self.q.QDoubleSpinBox):
                node["places"] = w.decimals()
            if w.specialValueText():
                node["special"] = w.specialValueText()
            return node
        if isinstance(w, self.q.QDateTimeEdit):
            if type(w).__name__ == "QTimeEdit":
                return {"t": "date", "id": number, "kind": "time", "value": w.time().toString("HH:mm")}
            if type(w).__name__ == "QDateEdit":
                return {"t": "date", "id": number, "kind": "date", "value": w.date().toString("yyyy-MM-dd")}
            return {"t": "date", "id": number, "kind": "datetime-local",
                    "value": w.dateTime().toString("yyyy-MM-ddTHH:mm")}
        if isinstance(w, self.q.QLineEdit):
            node = {"t": "line", "id": number, "value": w.text(), "hint": w.placeholderText()}
            if w.echoMode() != self.q.QLineEdit.EchoMode.Normal:
                node["secret"] = 1
            if w.isReadOnly():
                node["fixed"] = 1
            if w.property("keeps_focus"):
                node["stay"] = 1
            return node
        if isinstance(w, self.q.QTextBrowser):
            html = w.toHtml()
            node = {"t": "html", "id": number, "html": html[:MAX_HTML], "cut": len(html) > MAX_HTML,
                    "doc": str(w.property("doc") or "")}
            pictures = pictures_of(node["html"])
            if pictures:
                node["pics"] = pictures
            return node
        if isinstance(w, (self.q.QPlainTextEdit, self.q.QTextEdit)):
            node = {"t": "text", "id": number, "value": w.toPlainText()[-200_000:],
                    "hint": w.placeholderText()}
            if w.isReadOnly():
                node["fixed"] = 1
            return node
        if isinstance(w, self.q.QLabel):
            text = w.text()
            if not text:
                return None
            node = {"t": "label", "id": number, "text": text}
            if w.textFormat() == self.q.Qt.TextFormat.RichText or (
                w.textFormat() == self.q.Qt.TextFormat.AutoText and self.q.Qt.mightBeRichText(text)
            ):
                node["html"] = 1
            for name in ("heading", "subheading", "muted"):
                if w.property(name):
                    node["look"] = name
            if w.font().pointSize() >= 15 or w.font().pixelSize() >= 20:
                node["look"] = "heading"
            return node
        if isinstance(w, self.q.QProgressBar):
            return {"t": "progress", "value": w.value(), "min": w.minimum(), "max": w.maximum()}
        if isinstance(w, self.q.QSlider):
            return {"t": "slider", "id": number, "value": w.value(), "min": w.minimum(), "max": w.maximum()}
        if isinstance(w, self.q.QListWidget):
            items = []
            for i in range(w.count()):
                it = w.item(i)
                row = {"i": i, "text": it.text()}
                if it.isHidden():
                    continue
                if _has_box(self.q, it):
                    row["on"] = it.checkState() == self.q.Qt.CheckState.Checked
                if it.isSelected():
                    row["sel"] = 1
                items.append(row)
            return {"t": "list", "id": number, "items": items}
        if isinstance(w, self.q.QTableWidget):
            return self._table(w, number)
        if isinstance(w, self.q.QHeaderView):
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
        if w.editTriggers() != self.q.QTableWidget.EditTrigger.NoEditTriggers:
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


def _has_box(q, item) -> bool:
    """Shown with a tick box. Every item may have one (Qt's default flags), but
    it has none before it is given a state."""
    return bool(item.flags() & q.Qt.ItemFlag.ItemIsUserCheckable) and (
        item.data(q.Qt.ItemDataRole.CheckStateRole) is not None
    )


def _press_enter(q, w, shift: bool) -> None:
    """The key itself: in a dialog it also presses the default button (OK)."""
    if hasattr(w, "press_enter"):
        w.press_enter(shift)
        return
    w.setProperty("shift_enter", shift)  # Qt doesn't know which keys are held
    held = q.Qt.KeyboardModifier.ShiftModifier if shift else q.Qt.KeyboardModifier.NoModifier
    for kind in (q.QEvent.Type.KeyPress, q.QEvent.Type.KeyRelease):
        if _alive(w):
            q.QApplication.sendEvent(w, q.QKeyEvent(kind, q.Qt.Key.Key_Return, held, "\r"))


def apply_value(q, w, message: dict) -> None:
    """Set a control as typing or clicking in the Qt window would."""
    value = message.get("v")
    if not w.isEnabled():
        return
    if isinstance(w, (q.QCheckBox, q.QRadioButton)):
        if w.isChecked() != bool(value):
            w.click()
    elif isinstance(w, q.QGroupBox):
        w.setChecked(bool(value))
    elif isinstance(w, q.QComboBox):
        if isinstance(value, int) and 0 <= value < w.count():
            w.setCurrentIndex(value)
            w.activated.emit(value)
        elif w.isEditable():
            w.setEditText(str(value))
    elif isinstance(w, q.QSpinBox):
        w.setValue(int(float(value)))
        w.editingFinished.emit()
    elif isinstance(w, q.QDoubleSpinBox):
        w.setValue(float(value))
        w.editingFinished.emit()
    elif isinstance(w, q.QDateTimeEdit):
        text = str(value)
        if type(w).__name__ == "QTimeEdit":
            w.setTime(q.QTime.fromString(text, "HH:mm"))
        elif type(w).__name__ == "QDateEdit":
            w.setDate(q.QDate.fromString(text, "yyyy-MM-dd"))
        else:
            w.setDateTime(q.QDateTime.fromString(text, "yyyy-MM-ddTHH:mm"))
    elif isinstance(w, q.QLineEdit):
        if not w.isReadOnly():
            if w.text() != str(value):
                w.setText(str(value))
                w.textEdited.emit(str(value))
            if message.get("enter"):
                _press_enter(q, w, bool(message.get("shift")))
            elif message.get("done"):
                w.editingFinished.emit()
    elif isinstance(w, (q.QPlainTextEdit, q.QTextEdit)):
        if not w.isReadOnly():
            w.setPlainText(str(value))
    elif isinstance(w, q.QTabWidget):
        w.setCurrentIndex(int(value))
    elif isinstance(w, q.QSlider):
        w.setValue(int(value))
    elif isinstance(w, q.QListWidget):
        state = q.Qt.CheckState.Checked if value else q.Qt.CheckState.Unchecked
        for i in message.get("rows") or []:
            it = w.item(int(i))
            if it is None:
                continue
            if _has_box(q, it):
                it.setCheckState(state)
            elif w.selectionMode() == q.QListWidget.SelectionMode.SingleSelection:
                w.setCurrentItem(it)  # a click on the chosen row keeps it
            else:
                it.setSelected(bool(value))
    elif isinstance(w, q.QTableWidget):
        row = int(message.get("row", -1))
        if not 0 <= row < w.rowCount():
            return
        w.setCurrentCell(row, max(0, int(message.get("col", 0))))
        if "col" in message and value is not None:
            it = w.item(row, int(message["col"]))
            if it is None:
                it = q.QTableWidgetItem()
                w.setItem(row, int(message["col"]), it)
            if it.flags() & q.Qt.ItemFlag.ItemIsEditable:
                it.setText(str(value))
