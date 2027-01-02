"""The controls the GUI's pages are made of, as plain Python objects.

A page under the Rust window isn't drawn here: these only hold what each
control contains, and ``describe`` passes that on. The names and methods are
those of the PyQt6 classes the pages were written with (only the parts they
use), so one copy of a page serves both front ends; see ``gui/toolkit.py``.

Main thread only, as with PyQt6. Private names start with ``_w_``: pages are
subclasses, and a page's own ``_name`` must not meet one of these.
"""

from __future__ import annotations

import atexit
import codecs
import enum
import logging
import re
import subprocess
import sys
import threading

from ofscraper.gui.core import loop as _loop
from ofscraper.gui.core.events import Signal

log = logging.getLogger("shared")


# --- constants -------------------------------------------------------------------------

class Qt:
    class TextFormat(enum.Enum):
        PlainText = 0
        RichText = 1
        AutoText = 2

    class CheckState(enum.Enum):
        Unchecked = 0
        PartiallyChecked = 1
        Checked = 2

    class ItemDataRole(enum.IntEnum):
        DisplayRole = 0
        CheckStateRole = 10
        UserRole = 256

    class ItemFlag(enum.IntFlag):
        NoItemFlags = 0
        ItemIsSelectable = 1
        ItemIsEditable = 2
        ItemIsUserCheckable = 16
        ItemIsEnabled = 32

    class AlignmentFlag(enum.IntFlag):
        AlignLeft = 1
        AlignRight = 2
        AlignHCenter = 4
        AlignTop = 32
        AlignBottom = 64
        AlignVCenter = 128
        AlignCenter = 132

    class Orientation(enum.Enum):
        Horizontal = 1
        Vertical = 2

    class SortOrder(enum.Enum):
        AscendingOrder = 0
        DescendingOrder = 1

    class ConnectionType(enum.Enum):
        AutoConnection = 0
        DirectConnection = 1
        QueuedConnection = 2

    _w_TAG = re.compile(r"<\s*([a-zA-Z][a-zA-Z0-9]*)(?:\s[^<>]*|/)?>")
    _w_KNOWN = frozenset(
        "a b big blockquote body br center code div em font h1 h2 h3 h4 h5 h6 head hr html i img li ol p pre "
        "qt s small span strong style sub sup table tbody td th tr tt u ul".split())

    @staticmethod
    def mightBeRichText(text) -> bool:
        """Its first <…> is an HTML tag, and not, say, "<folder>"."""
        text = str(text or "")
        tag = Qt._w_TAG.match(text, text.find("<")) if "<" in text else None
        return tag is not None and tag[1].lower() in Qt._w_KNOWN


def pyqtSlot(*_types, **_options):
    return lambda fn: fn


class QColor:
    def __init__(self, *_):
        pass


class QFont:
    """Sizes and families are the Rust window's own."""

    class Weight(enum.IntEnum):
        Normal = 400
        Bold = 700

    class StyleHint(enum.Enum):
        Monospace = 0

    def __init__(self, *_):
        pass

    def setStyleHint(self, *_):
        pass

    def pointSize(self) -> int:
        return -1

    pixelSize = pointSize


def _quiet(*names):
    """Methods about looks, which the Rust window decides: they do nothing."""
    def add(cls):
        for name in names:
            setattr(cls, name, lambda self, *a, **k: None)
        return cls
    return add


# --- widgets ---------------------------------------------------------------------------

class QObject:
    def __init__(self, parent=None):
        self._w_parent = parent
        self._w_properties: dict = {}
        self._w_blocked = False
        self._w_deleted = False

    def parent(self):
        return self._w_parent

    def property(self, name):
        return self._w_properties.get(name)

    def setProperty(self, name, value) -> None:
        self._w_properties[name] = value

    def blockSignals(self, on) -> bool:
        before, self._w_blocked = self._w_blocked, bool(on)
        return before

    def _w_say(self, signal: str, *args) -> None:
        if not self._w_blocked:
            getattr(self, signal).emit(*args)

    def deleteLater(self) -> None:
        self._w_deleted = True


@_quiet(
    "setMinimumWidth", "setMinimumHeight", "setMinimumSize", "setMaximumWidth", "setMaximumHeight",
    "setFixedWidth", "setFixedHeight", "setFixedSize", "setSizePolicy", "setContentsMargins", "setFont",
    "setStyleSheet", "setWordWrap", "setAlignment", "setCursor", "setFocus", "setAlternatingRowColors",
    "setAccessibleName", "update", "adjustSize", "resize",
)
class QWidget(QObject):
    def __init__(self, parent=None):
        super().__init__(parent if isinstance(parent, QWidget) else None)
        self._w_children: list = []
        self._w_layout = None
        self._w_hidden = False
        self._w_enabled = True
        self._w_tip = self._w_title = self._w_name = ""
        self._w_on_screen = False  # a page or dialog that is being shown
        if self._w_parent is not None:
            self._w_parent._w_children.append(self)

    # the tree

    def parentWidget(self):
        return self._w_parent

    def setParent(self, parent) -> None:
        if self._w_parent is parent:
            return
        if self._w_parent is not None and self in self._w_parent._w_children:
            self._w_parent._w_children.remove(self)
        self._w_parent = parent
        if parent is not None:
            parent._w_children.append(self)

    def children(self) -> list:
        return list(self._w_children)

    def findChildren(self, kind) -> list:
        found = []
        for child in self._w_children:
            if isinstance(child, kind):
                found.append(child)
            found.extend(child.findChildren(kind))
        return found

    def findChild(self, kind):
        return next(iter(self.findChildren(kind)), None)

    def window(self):
        top = self
        while top._w_parent is not None:
            top = top._w_parent
        return top

    def isWindow(self) -> bool:
        return self._w_parent is None

    def layout(self):
        return self._w_layout

    def setLayout(self, layout) -> None:
        self._w_layout = layout
        layout._w_belongs_to(self)

    def deleteLater(self) -> None:
        super().deleteLater()
        self.setParent(None)
        for child in self.children():
            child.deleteLater()

    # shown or not

    def _w_shows(self, child) -> bool:
        """Whether this widget puts ``child`` on screen (a tab shows one page)."""
        return True

    def isHidden(self) -> bool:
        return self._w_hidden

    def isVisible(self) -> bool:
        w = self
        while not w._w_hidden and not w._w_deleted:
            if w._w_parent is None:
                return w._w_on_screen
            if not w._w_parent._w_shows(w):
                return False
            w = w._w_parent
        return False

    def setVisible(self, on) -> None:
        before, self._w_hidden = self._w_hidden, not on
        if before and on and self.isVisible():
            self._w_tell_shown()

    def show(self) -> None:
        self.setVisible(True)

    def hide(self) -> None:
        self.setVisible(False)

    def setHidden(self, on) -> None:
        self.setVisible(not on)

    def _w_tell_shown(self) -> None:
        self.showEvent(None)
        for child in self.children():
            if not child._w_hidden and self._w_shows(child):
                child._w_tell_shown()

    def set_on_screen(self, on: bool) -> None:
        """The front end opened this page, or left it."""
        if on != self._w_on_screen:
            self._w_on_screen = on
            if on and not self._w_hidden:
                self._w_tell_shown()

    def showEvent(self, event) -> None:
        pass

    def setEnabled(self, on) -> None:
        self._w_enabled = bool(on)

    def setDisabled(self, on) -> None:
        self._w_enabled = not on

    def isEnabled(self) -> bool:
        return self._w_enabled and (self._w_parent is None or self._w_parent.isEnabled())

    # texts about it

    def toolTip(self) -> str:
        return self._w_tip

    def setToolTip(self, text) -> None:
        self._w_tip = str(text or "")

    def windowTitle(self) -> str:
        return self._w_title

    def setWindowTitle(self, text) -> None:
        self._w_title = str(text or "")

    def objectName(self) -> str:
        return self._w_name

    def setObjectName(self, name) -> None:
        self._w_name = str(name)

    def accessibleName(self) -> str:
        return ""

    def font(self) -> QFont:
        return QFont()

    def focusWidget(self):
        return None


# --- layouts ---------------------------------------------------------------------------

class _Item:
    def __init__(self, widget=None, layout=None):
        self._w_widget, self._w_layout = widget, layout

    def widget(self):
        return self._w_widget

    def layout(self):
        return self._w_layout


@_quiet("setContentsMargins", "setSpacing", "setAlignment", "activate")
class _Layout:
    def __init__(self, parent=None):
        self._w_items: list = []
        self._w_owner = None
        if parent is not None:
            parent.setLayout(self)

    def _w_belongs_to(self, owner) -> None:
        self._w_owner = owner
        for item in self._w_all_items():
            self._w_adopt(item)

    def _w_all_items(self) -> list:
        return self._w_items

    def _w_adopt(self, item) -> None:
        if self._w_owner is None or item is None:
            return
        if item.widget() is not None:
            item.widget().setParent(self._w_owner)
        elif item.layout() is not None:
            item.layout()._w_belongs_to(self._w_owner)

    def count(self) -> int:
        return len(self._w_items)

    def itemAt(self, i):
        return self._w_items[i] if 0 <= i < len(self._w_items) else None

    def takeAt(self, i):
        return self._w_items.pop(i)

    def removeWidget(self, w) -> None:
        self._w_items = [i for i in self._w_items if i.widget() is not w]


class QVBoxLayout(_Layout):
    def _w_add(self, item) -> None:
        self._w_items.append(item)
        self._w_adopt(item)

    def addWidget(self, widget, *_, **__) -> None:
        self._w_add(_Item(widget=widget))

    def addLayout(self, layout, *_, **__) -> None:
        self._w_add(_Item(layout=layout))

    def addStretch(self, *_) -> None:
        self._w_add(_Item())

    addSpacing = addStretch


class QHBoxLayout(QVBoxLayout):
    pass


class QGridLayout(_Layout):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_places: list = []

    def _w_put(self, item, row, column, rows=1, columns=1, *_) -> None:
        self._w_items.append(item)
        self._w_places.append((row, column, rows, columns))
        self._w_adopt(item)

    def addWidget(self, widget, *place) -> None:
        self._w_put(_Item(widget=widget), *place)

    def addLayout(self, layout, *place) -> None:
        self._w_put(_Item(layout=layout), *place)

    def getItemPosition(self, i) -> tuple:
        return self._w_places[i]


@_quiet("setLabelAlignment", "setFieldGrowthPolicy", "setRowWrapPolicy", "setHorizontalSpacing", "setVerticalSpacing")
class QFormLayout(_Layout):
    class ItemRole(enum.Enum):
        LabelRole = 0
        FieldRole = 1
        SpanningRole = 2

    def __init__(self, parent=None):
        self._w_rows: list = []  # {role: item}
        super().__init__(parent)

    def _w_all_items(self) -> list:
        return [item for row in self._w_rows for item in row.values()]

    def addRow(self, first, second=None) -> None:
        def item(x):
            return _Item(layout=x) if isinstance(x, _Layout) else _Item(widget=x)

        role = self.ItemRole
        if second is None:
            row = {role.SpanningRole: item(first)}
        else:
            row = {role.LabelRole: item(QLabel(first) if isinstance(first, str) else first),
                   role.FieldRole: item(second)}
        self._w_rows.append(row)
        for added in row.values():
            self._w_adopt(added)

    def rowCount(self) -> int:
        return len(self._w_rows)

    def itemAt(self, row, role=None):
        return self._w_rows[row].get(role)

    def isRowVisible(self, _row) -> bool:
        return True

    def labelForField(self, field):
        for row in self._w_rows:
            item = row.get(self.ItemRole.FieldRole)
            if item is not None and field in (item.widget(), item.layout()):
                return row[self.ItemRole.LabelRole].widget()
        return None


# --- containers ------------------------------------------------------------------------

class QGroupBox(QWidget):
    toggled = Signal(bool)

    def __init__(self, title="", parent=None):
        super().__init__(parent)
        self._w_heading = str(title)
        self._w_checkable = False
        self._w_checked = True

    def title(self) -> str:
        return self._w_heading

    def setTitle(self, title) -> None:
        self._w_heading = str(title)

    def isCheckable(self) -> bool:
        return self._w_checkable

    def setCheckable(self, on) -> None:
        self._w_checkable = bool(on)

    def isChecked(self) -> bool:
        return self._w_checked

    def setChecked(self, on) -> None:
        if self._w_checked != bool(on):
            self._w_checked = bool(on)
            self._w_say("toggled", self._w_checked)


class QFrame(QWidget):
    class Shape(enum.Enum):
        NoFrame = 0
        HLine = 4

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_shape = self.Shape.NoFrame

    def frameShape(self):
        return self._w_shape

    def setFrameShape(self, shape) -> None:
        self._w_shape = shape


@_quiet("setWidgetResizable", "setHorizontalScrollBarPolicy", "setVerticalScrollBarPolicy")
class QScrollArea(QFrame):
    _w_inside = None

    def setWidget(self, widget) -> None:
        self._w_inside = widget
        widget.setParent(self)

    def widget(self):
        return self._w_inside


class _Stack(QWidget):
    currentChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_pages: list = []
        self._w_at = -1

    def _w_shows(self, child) -> bool:
        return child is self.currentWidget()

    def addWidget(self, widget) -> int:
        self._w_pages.append(widget)
        widget.setParent(self)
        if self._w_at < 0:
            self.setCurrentIndex(0)
        return len(self._w_pages) - 1

    def count(self) -> int:
        return len(self._w_pages)

    def widget(self, i):
        return self._w_pages[i] if 0 <= i < len(self._w_pages) else None

    def indexOf(self, widget) -> int:
        return self._w_pages.index(widget) if widget in self._w_pages else -1

    def currentIndex(self) -> int:
        return self._w_at

    def currentWidget(self):
        return self.widget(self._w_at)

    def setCurrentIndex(self, i) -> None:
        if i == self._w_at or self.widget(i) is None:
            return
        self._w_at = i
        if self._w_pages[i].isVisible():
            self._w_pages[i]._w_tell_shown()
        self._w_say("currentChanged", i)

    def setCurrentWidget(self, widget) -> None:
        self.setCurrentIndex(self.indexOf(widget))


class QStackedWidget(_Stack):
    pass


class QTabWidget(_Stack):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_names: list = []

    def addTab(self, widget, name) -> int:
        self._w_names.append(str(name))
        return self.addWidget(widget)

    def tabText(self, i) -> str:
        return self._w_names[i]


@_quiet("setSizes", "setStretchFactor", "setChildrenCollapsible")
class QSplitter(QWidget):
    def __init__(self, orientation=Qt.Orientation.Horizontal, parent=None):
        super().__init__(parent)
        self._w_orientation = orientation

    def orientation(self):
        return self._w_orientation

    def addWidget(self, widget) -> None:
        widget.setParent(self)

    def count(self) -> int:
        return len(self._w_children)

    def widget(self, i):
        return self._w_children[i]


# --- controls --------------------------------------------------------------------------

@_quiet("setTextInteractionFlags", "setPixmap")
class QLabel(QWidget):
    linkActivated = Signal(str)

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._w_text = str(text or "")
        self._w_format = Qt.TextFormat.AutoText
        self._w_opens_links = False

    def text(self) -> str:
        return self._w_text

    def setText(self, text) -> None:
        self._w_text = str(text or "")

    def textFormat(self):
        return self._w_format

    def setTextFormat(self, kind) -> None:
        self._w_format = kind

    def openExternalLinks(self) -> bool:
        return self._w_opens_links

    def setOpenExternalLinks(self, on) -> None:
        self._w_opens_links = bool(on)


class QAbstractButton(QWidget):
    clicked = Signal(bool)
    toggled = Signal(bool)

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._w_text = str(text or "")
        self._w_checkable = self._w_checked = False

    def text(self) -> str:
        return self._w_text

    def setText(self, text) -> None:
        self._w_text = str(text or "")

    def isCheckable(self) -> bool:
        return self._w_checkable

    def setCheckable(self, on) -> None:
        self._w_checkable = bool(on)

    def isChecked(self) -> bool:
        return self._w_checked

    def setChecked(self, on) -> None:
        if self._w_checkable and self._w_checked != bool(on):
            self._w_checked = bool(on)
            self._w_say("toggled", self._w_checked)

    def click(self) -> None:
        if not self.isEnabled():
            return
        if self._w_checkable:
            self.setChecked(not self._w_checked)
        self._w_say("clicked", self._w_checked)


@_quiet("setDefault", "setAutoDefault", "setIcon", "setFlat")
class QPushButton(QAbstractButton):
    pass


class StyledButton(QPushButton):
    def __init__(self, text="", parent=None, primary=False, danger=False):
        super().__init__(text, parent)
        if primary:
            self.setProperty("primary", True)
        if danger:
            self.setProperty("danger", True)


class QCheckBox(QAbstractButton):
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._w_checkable = True


class QRadioButton(QCheckBox):
    def click(self) -> None:
        if self.isEnabled():
            self.setChecked(True)  # clicking the chosen one keeps it
            self._w_say("clicked", True)

    def setChecked(self, on) -> None:
        if on and self._w_parent is not None:
            for other in self._w_parent.children():
                if isinstance(other, QRadioButton) and other is not self:
                    QAbstractButton.setChecked(other, False)
        super().setChecked(on)


class QComboBox(QWidget):
    currentIndexChanged = Signal(int)
    currentTextChanged = Signal(str)
    activated = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_items: list = []  # [text, data]
        self._w_at = -1
        self._w_editable = False
        self._w_typed = ""

    def _w_go(self, i) -> None:
        before, self._w_at = self._w_at, i
        if i >= 0:
            self._w_typed = self._w_items[i][0]
        if before != i:
            self._w_say("currentIndexChanged", i)
            self._w_say("currentTextChanged", self.currentText())

    def addItem(self, text, data=None) -> None:
        self._w_items.append([str(text), data])
        if self._w_at < 0:
            self._w_go(0)

    def addItems(self, texts) -> None:
        for text in texts:
            self.addItem(text)

    def clear(self) -> None:
        self._w_items = []
        self._w_typed = ""
        self._w_go(-1)

    def count(self) -> int:
        return len(self._w_items)

    def itemText(self, i) -> str:
        return self._w_items[i][0] if 0 <= i < len(self._w_items) else ""

    def itemData(self, i):
        return self._w_items[i][1] if 0 <= i < len(self._w_items) else None

    def setItemText(self, i, text) -> None:
        self._w_items[i][0] = str(text)

    def findText(self, text) -> int:
        return next((i for i, item in enumerate(self._w_items) if item[0] == text), -1)

    def findData(self, data) -> int:
        return next((i for i, item in enumerate(self._w_items) if item[1] == data), -1)

    def currentIndex(self) -> int:
        return self._w_at

    def setCurrentIndex(self, i) -> None:
        self._w_go(i if 0 <= i < len(self._w_items) else -1)

    def currentText(self) -> str:
        return self._w_typed if self._w_editable else self.itemText(self._w_at)

    def setCurrentText(self, text) -> None:
        i = self.findText(text)
        if self._w_editable:
            self.setEditText(text)
        elif i >= 0:
            self._w_go(i)

    def currentData(self):
        return self.itemData(self._w_at)

    def isEditable(self) -> bool:
        return self._w_editable

    def setEditable(self, on) -> None:
        self._w_editable = bool(on)

    def setEditText(self, text) -> None:
        if self._w_typed != str(text):
            self._w_typed = str(text)
            self._w_say("currentTextChanged", self._w_typed)


class QAbstractSpinBox(QWidget):
    valueChanged = Signal(object)
    editingFinished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_value = self._w_low = 0
        self._w_high, self._w_step = 99, 1
        self._w_prefix = self._w_suffix = self._w_special = ""

    def value(self):
        return self._w_value

    def setValue(self, value) -> None:
        value = min(max(value, self._w_low), self._w_high)
        if value != self._w_value:
            self._w_value = value
            self._w_say("valueChanged", value)

    def setRange(self, low, high) -> None:
        self._w_low, self._w_high = low, high
        self.setValue(self._w_value)

    def minimum(self):
        return self._w_low

    def maximum(self):
        return self._w_high

    def singleStep(self):
        return self._w_step

    def setSingleStep(self, step) -> None:
        self._w_step = step

    def prefix(self) -> str:
        return self._w_prefix

    def suffix(self) -> str:
        return self._w_suffix

    def setSuffix(self, text) -> None:
        self._w_suffix = str(text)

    def specialValueText(self) -> str:
        return self._w_special

    def setSpecialValueText(self, text) -> None:
        self._w_special = str(text)

    def text(self) -> str:
        return f"{self._w_prefix}{self._w_value}{self._w_suffix}"


class QSpinBox(QAbstractSpinBox):
    pass


class QDoubleSpinBox(QAbstractSpinBox):
    def decimals(self) -> int:
        return 2


class _TextBox(QWidget):
    textChanged = Signal(str)

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._w_text = str(text or "")
        self._w_hint = ""
        self._w_read_only = False

    def _w_set(self, text) -> None:
        if self._w_text != text:
            self._w_text = text
            self._w_say("textChanged", text)

    def clear(self) -> None:
        self._w_set("")

    def placeholderText(self) -> str:
        return self._w_hint

    def setPlaceholderText(self, text) -> None:
        self._w_hint = str(text or "")

    def isReadOnly(self) -> bool:
        return self._w_read_only

    def setReadOnly(self, on) -> None:
        self._w_read_only = bool(on)


@_quiet("setClearButtonEnabled", "selectAll", "setMaxLength")
class QLineEdit(_TextBox):
    textEdited = Signal(str)
    editingFinished = Signal()
    returnPressed = Signal()

    class EchoMode(enum.Enum):
        Normal = 0
        Password = 2

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._w_echo = self.EchoMode.Normal

    def text(self) -> str:
        return self._w_text

    def setText(self, text) -> None:
        self._w_set(str(text or ""))

    def echoMode(self):
        return self._w_echo

    def setEchoMode(self, mode) -> None:
        self._w_echo = mode

    def press_enter(self, shift=False) -> None:
        self.setProperty("shift_enter", shift)
        self._w_say("returnPressed")
        self._w_say("editingFinished")
        top = self.window()
        if isinstance(top, QDialog):
            top.press_default()


@_quiet("setLineWrapMode", "setTabChangesFocus")
class QPlainTextEdit(_TextBox):
    _w_most = 0  # lines kept; 0 = all

    def toPlainText(self) -> str:
        return self._w_text

    def setPlainText(self, text) -> None:
        self._w_set(str(text or ""))

    def appendPlainText(self, text) -> None:
        whole = f"{self._w_text}\n{text}" if self._w_text else str(text)
        if self._w_most:
            whole = "\n".join(whole.split("\n")[-self._w_most:])
        self._w_set(whole)

    def setMaximumBlockCount(self, most) -> None:
        self._w_most = int(most)


class QTextEdit(QPlainTextEdit):
    pass


@_quiet("setOpenLinks", "setTextInteractionFlags")
class QTextBrowser(QTextEdit):
    anchorClicked = Signal(str)
    _w_opens_links = False

    def toHtml(self) -> str:
        return self._w_text

    def setHtml(self, html) -> None:
        self._w_set(str(html or ""))

    def openExternalLinks(self) -> bool:
        return self._w_opens_links

    def setOpenExternalLinks(self, on) -> None:
        self._w_opens_links = bool(on)


class QDateTimeEdit(QWidget):
    pass


class _Measure(QWidget):
    valueChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_value, self._w_low, self._w_high = 0, 0, 100

    def value(self) -> int:
        return self._w_value

    def setValue(self, value) -> None:
        value = min(max(int(value), self._w_low), self._w_high)
        if value != self._w_value:
            self._w_value = value
            self._w_say("valueChanged", value)

    def setRange(self, low, high) -> None:
        self._w_low, self._w_high = int(low), int(high)

    def minimum(self) -> int:
        return self._w_low

    def maximum(self) -> int:
        return self._w_high


class QProgressBar(_Measure):
    pass


class QSlider(_Measure):
    pass


# --- lists and tables ------------------------------------------------------------------

@_quiet("setFont", "setForeground", "setBackground", "setTextAlignment", "setToolTip")
class _Cell:
    def __init__(self, text=""):
        self._w_text = str(text)
        self._w_data: dict = {}
        flag = Qt.ItemFlag
        self._w_flags = flag.ItemIsSelectable | flag.ItemIsEnabled | flag.ItemIsUserCheckable

    def text(self) -> str:
        return self._w_text

    def setText(self, text) -> None:
        self._w_text = str(text)

    def data(self, role):
        return self._w_text if role == Qt.ItemDataRole.DisplayRole else self._w_data.get(int(role))

    def setData(self, role, value) -> None:
        self._w_data[int(role)] = value

    def flags(self):
        return self._w_flags

    def setFlags(self, flags) -> None:
        self._w_flags = flags

    def checkState(self):
        return self.data(Qt.ItemDataRole.CheckStateRole) or Qt.CheckState.Unchecked

    def setCheckState(self, state) -> None:
        changed = self.data(Qt.ItemDataRole.CheckStateRole) != state
        self.setData(Qt.ItemDataRole.CheckStateRole, state)
        owner = getattr(self, "_w_list", None)
        if changed and owner is not None:
            owner._w_say("itemChanged", self)


class QListWidgetItem(_Cell):
    def __init__(self, text=""):
        super().__init__(text)
        self._w_list = None
        self._w_hidden = self._w_selected = False

    def isHidden(self) -> bool:
        return self._w_hidden

    def setHidden(self, on) -> None:
        self._w_hidden = bool(on)

    def isSelected(self) -> bool:
        return self._w_selected

    def setSelected(self, on) -> None:
        self._w_selected = bool(on)


class QAbstractItemView(QWidget):
    class SelectionMode(enum.Enum):
        NoSelection = 0
        SingleSelection = 1
        MultiSelection = 2
        ExtendedSelection = 3

    class SelectionBehavior(enum.Enum):
        SelectItems = 0
        SelectRows = 1

    class EditTrigger(enum.IntFlag):
        NoEditTriggers = 0
        DoubleClicked = 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_mode = self.SelectionMode.SingleSelection
        self._w_edits = self.EditTrigger.DoubleClicked

    def selectionMode(self):
        return self._w_mode

    def setSelectionMode(self, mode) -> None:
        self._w_mode = mode

    def setSelectionBehavior(self, _behavior) -> None:
        pass

    def editTriggers(self):
        return self._w_edits

    def setEditTriggers(self, triggers) -> None:
        self._w_edits = triggers


class QListWidget(QAbstractItemView):
    currentItemChanged = Signal(object, object)
    itemChanged = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_items: list = []
        self._w_current = None

    def addItem(self, item) -> None:
        item = item if isinstance(item, QListWidgetItem) else QListWidgetItem(item)
        item._w_list = self
        self._w_items.append(item)

    def addItems(self, texts) -> None:
        for text in texts:
            self.addItem(text)

    def clear(self) -> None:
        self._w_items = []
        self.setCurrentItem(None)

    def count(self) -> int:
        return len(self._w_items)

    def item(self, i):
        return self._w_items[i] if 0 <= i < len(self._w_items) else None

    def currentItem(self):
        return self._w_current

    def currentRow(self) -> int:
        return self._w_items.index(self._w_current) if self._w_current in self._w_items else -1

    def setCurrentItem(self, item) -> None:
        before, self._w_current = self._w_current, item
        if self._w_mode == self.SelectionMode.SingleSelection:
            for other in self._w_items:
                other._w_selected = other is item
        if before is not item:
            self._w_say("currentItemChanged", item, before)

    def setCurrentRow(self, row) -> None:
        self.setCurrentItem(self.item(row))


class QTableWidgetItem(_Cell):
    def __init__(self, text=""):
        super().__init__(text)
        self._w_flags |= Qt.ItemFlag.ItemIsEditable

    def __lt__(self, other):
        return self._w_text < other._w_text


@_quiet("setSectionResizeMode", "setStretchLastSection", "setVisible", "resizeSection", "setDefaultSectionSize")
class QHeaderView(QWidget):
    class ResizeMode(enum.Enum):
        Interactive = 0
        Stretch = 1
        Fixed = 2
        ResizeToContents = 3


class _Row:
    def __init__(self, row):
        self._w_row = row

    def row(self) -> int:
        return self._w_row


class QTableWidget(QAbstractItemView):
    itemSelectionChanged = Signal()
    itemChanged = Signal(object)

    def __init__(self, rows=0, columns=0, parent=None):
        super().__init__(parent)
        self._w_columns = columns
        self._w_rows: list = [{} for _ in range(rows)]
        self._w_heads: dict = {}
        self._w_hidden_rows: set = set()
        self._w_selected: set = set()
        self._w_at = -1
        self._w_header = QHeaderView()

    def rowCount(self) -> int:
        return len(self._w_rows)

    def columnCount(self) -> int:
        return self._w_columns

    def setRowCount(self, count) -> None:
        self._w_rows = self._w_rows[:count] + [{} for _ in range(count - len(self._w_rows))]
        self._w_hidden_rows = {r for r in self._w_hidden_rows if r < count}
        if any(r >= count for r in self._w_selected):
            self._w_select({r for r in self._w_selected if r < count})
        if self._w_at >= count:
            self._w_at = -1

    def insertRow(self, row) -> None:
        self._w_rows.insert(row, {})

    def item(self, row, column):
        return self._w_rows[row].get(column) if 0 <= row < len(self._w_rows) else None

    def setItem(self, row, column, item) -> None:
        self._w_rows[row][column] = item

    def cellWidget(self, _row, _column):
        return None

    def setHorizontalHeaderLabels(self, texts) -> None:
        self._w_heads = {i: QTableWidgetItem(t) for i, t in enumerate(texts)}

    def horizontalHeaderItem(self, column):
        return self._w_heads.get(column)

    def horizontalHeader(self) -> QHeaderView:
        return self._w_header

    verticalHeader = horizontalHeader

    def isColumnHidden(self, _column) -> bool:
        return False

    def isRowHidden(self, row) -> bool:
        return row in self._w_hidden_rows

    def setRowHidden(self, row, on) -> None:
        (self._w_hidden_rows.add if on else self._w_hidden_rows.discard)(row)

    def itemDelegateForColumn(self, _column):
        return None

    def setSortingEnabled(self, on) -> None:
        """Turning it on sorts by the first column, last name first, as Qt does."""
        if on:
            blank = QTableWidgetItem()
            self._w_rows.sort(key=lambda row: row.get(0, blank), reverse=True)

    # the chosen rows

    def _w_select(self, rows) -> None:
        if rows != self._w_selected:
            self._w_selected = rows
            self._w_say("itemSelectionChanged")

    def currentRow(self) -> int:
        return self._w_at

    def setCurrentCell(self, row, _column=0) -> None:
        self._w_at = row
        self._w_select({row})

    def selectRow(self, row) -> None:
        self.setCurrentCell(row)

    def selectionModel(self):
        return self

    def selectedRows(self) -> list:
        return [_Row(r) for r in sorted(self._w_selected)]


# --- dialogs ---------------------------------------------------------------------------

open_dialogs: list = []  # the last one is on top and takes the input


class QDialog(QWidget):
    def __init__(self, parent=None):
        super().__init__()
        self._w_waiting = None
        self._w_result = 0

    def isModal(self) -> bool:
        return True

    def exec(self):
        """Show it and wait; the rest of the GUI keeps running meanwhile."""
        self._w_waiting = _loop.nested()
        open_dialogs.append(self)
        self.set_on_screen(True)
        try:
            self._w_waiting.exec()
        finally:
            self.set_on_screen(False)
            if self in open_dialogs:
                open_dialogs.remove(self)
        return self._w_result

    def done(self, result) -> None:
        self._w_result = result
        if self._w_waiting is not None:
            self._w_waiting.quit()

    def accept(self) -> None:
        self.done(1)

    def reject(self) -> None:
        self.done(0)

    close = reject

    def press_default(self) -> None:
        pass


class QMessageBox(QDialog):
    class Icon(enum.Enum):
        NoIcon = 0
        Information = 1
        Warning = 2
        Critical = 3
        Question = 4

    class StandardButton(enum.IntFlag):
        NoButton = 0
        Ok = 0x400
        Yes = 0x4000
        No = 0x10000
        Cancel = 0x400000

    _w_WORDS = {StandardButton.Ok: "OK", StandardButton.Yes: "Yes", StandardButton.No: "No",
              StandardButton.Cancel: "Cancel"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_icon = self.Icon.NoIcon
        self._w_text = self._w_info = self._w_details = ""
        self._w_format = Qt.TextFormat.AutoText
        self._w_buttons: dict = {}
        self._w_default = self._w_checkbox = None
        self.setStandardButtons(self.StandardButton.Ok)

    def icon(self):
        return self._w_icon

    def setIcon(self, icon) -> None:
        self._w_icon = icon

    def text(self) -> str:
        return self._w_text

    def setText(self, text) -> None:
        self._w_text = str(text or "")

    def informativeText(self) -> str:
        return self._w_info

    def setInformativeText(self, text) -> None:
        self._w_info = str(text or "")

    def detailedText(self) -> str:
        return self._w_details

    def setDetailedText(self, text) -> None:
        self._w_details = str(text or "")

    def textFormat(self):
        return self._w_format

    def setTextFormat(self, kind) -> None:
        self._w_format = kind

    def setStandardButtons(self, wanted) -> None:
        for old in self._w_buttons.values():
            old.setParent(None)
        self._w_buttons = {}
        for which, words in self._w_WORDS.items():
            if wanted & which:
                button = QPushButton(words, self)
                button.clicked.connect(lambda _on, w=which: self.done(w))
                self._w_buttons[which] = button

    def button(self, which):
        return self._w_buttons.get(which)

    def buttons(self) -> list:
        return list(self._w_buttons.values())

    def defaultButton(self):
        return self._w_default

    def setDefaultButton(self, button) -> None:
        self._w_default = self._w_buttons.get(button, button) if not isinstance(button, QWidget) else button

    def checkBox(self):
        return self._w_checkbox

    def setCheckBox(self, box) -> None:
        self._w_checkbox = box
        box.setParent(self)

    def close(self) -> None:
        """Without an answer: the careful one."""
        b = self.StandardButton
        self.done(next((w for w in (b.Cancel, b.No, b.Ok) if w in self._w_buttons), b.NoButton))

    reject = close

    def press_default(self) -> None:
        if self._w_default is not None:
            self._w_default.click()

    @classmethod
    def _w_ask(cls, icon, title, text, buttons, default):
        box = cls()
        box.setIcon(icon)
        box.setWindowTitle(title)
        box.setText(text)
        box.setStandardButtons(buttons)
        if default:
            box.setDefaultButton(default)
        return box.exec()

    @classmethod
    def question(cls, _parent, title, text, buttons=StandardButton.Yes | StandardButton.No,
                 default=StandardButton.NoButton):
        return cls._w_ask(cls.Icon.Question, title, text, buttons, default)

    @classmethod
    def information(cls, _parent, title, text, buttons=StandardButton.Ok, default=StandardButton.NoButton):
        return cls._w_ask(cls.Icon.Information, title, text, buttons, default)

    @classmethod
    def warning(cls, _parent, title, text, buttons=StandardButton.Ok, default=StandardButton.NoButton):
        return cls._w_ask(cls.Icon.Warning, title, text, buttons, default)

    @classmethod
    def critical(cls, _parent, title, text, buttons=StandardButton.Ok, default=StandardButton.NoButton):
        return cls._w_ask(cls.Icon.Critical, title, text, buttons, default)


class QInputDialog(QDialog):
    """One line of text, with OK and Cancel."""

    def __init__(self, title, label, text=""):
        super().__init__()
        self.setWindowTitle(title)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(label))
        self.box = QLineEdit(text)
        layout.addWidget(self.box)
        row = QHBoxLayout()
        ok, cancel = StyledButton("OK", primary=True), StyledButton("Cancel")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        row.addStretch()
        row.addWidget(ok)
        row.addWidget(cancel)
        layout.addLayout(row)

    def focusWidget(self):
        return self.box

    def press_default(self) -> None:
        self.accept()

    @classmethod
    def getText(cls, _parent, title, label, text="") -> tuple:
        dialog = cls(title, label, text)
        return (dialog.box.text(), True) if dialog.exec() else ("", False)


open_url = None  # set by the front end: open an address in the browser
pick = None  # set by the front end: (mode, title, start, filters) -> [paths]


class QFileDialog:
    @staticmethod
    def _w_first(mode, title, start, filters="") -> str:
        return ((pick(mode, title, start, filters) if pick else None) or [""])[0]

    @classmethod
    def getExistingDirectory(cls, _parent=None, caption="", directory="") -> str:
        return cls._w_first("folder", caption, directory)

    @classmethod
    def getOpenFileName(cls, _parent=None, caption="", directory="", filter="") -> tuple:
        return cls._w_first("open", caption, directory, filter), filter

    @classmethod
    def getSaveFileName(cls, _parent=None, caption="", directory="", filter="") -> tuple:
        return cls._w_first("save", caption, directory, filter), filter


# --- work in the background ------------------------------------------------------------

class _WorkerSignals:
    started = Signal()
    finished = Signal(object)
    error = Signal(str)


class Worker:
    """Runs ``fn`` on a thread; the result arrives on the main thread."""

    def __init__(self, fn, *args, **kwargs):
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.signals = _WorkerSignals()

    def _w_work(self):
        return self.fn(*self.args, **self.kwargs)

    def run(self) -> None:
        self.signals.started.emit()
        try:
            result = self._w_work()
        except Exception as e:
            log.debug("[GUI] background work failed", exc_info=True)
            self.signals.error.emit(str(e))
        except BaseException as e:  # a sys.exit() inside must not go unnoticed
            log.debug("[GUI] background work ended", exc_info=True)
            self.signals.error.emit(f"{type(e).__name__}: {e}")
        else:
            self.signals.finished.emit(result)


class AsyncWorker(Worker):
    def _w_work(self):
        import asyncio

        return asyncio.run(self.fn(*self.args, **self.kwargs))


class QThreadPool:
    _w_one = None

    @classmethod
    def globalInstance(cls):
        cls._w_one = cls._w_one or cls()
        return cls._w_one

    def start(self, worker) -> None:
        threading.Thread(target=worker.run, name="gui-worker", daemon=True).start()


class QProcessEnvironment:
    def __init__(self):
        self.values: dict = {}

    def insert(self, name, value) -> None:
        self.values[str(name)] = str(value)


_running: set = set()


class QProcess(QObject):
    """A program with its output, as it arrives."""

    readyReadStandardOutput = Signal()
    finished = Signal(int, object)
    errorOccurred = Signal(object)

    class ProcessError(enum.Enum):
        FailedToStart = 0

    class ProcessChannelMode(enum.Enum):
        MergedChannels = 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_environment = self._w_folder = self._w_program = None
        self._w_lock = threading.Lock()
        self._w_output = b""

    def setWorkingDirectory(self, folder) -> None:
        self._w_folder = folder

    def setProcessEnvironment(self, environment) -> None:
        self._w_environment = environment

    def setProcessChannelMode(self, _mode) -> None:
        pass  # errors always arrive with the output

    def start(self, program, arguments=()) -> None:
        try:
            self._w_program = subprocess.Popen(
                [program, *arguments], cwd=self._w_folder, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                env=self._w_environment.values if self._w_environment else None,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0,
            )
        except (OSError, ValueError) as e:
            log.debug(f"[GUI] couldn't start {program}: {e}")
            self.errorOccurred.emit(self.ProcessError.FailedToStart)
            return
        _running.add(self._w_program)
        threading.Thread(target=self._w_read, args=(self._w_program,), name="gui-program", daemon=True).start()

    def _w_read(self, program) -> None:
        whole = codecs.getincrementaldecoder("utf-8")("replace")  # never half a letter
        while data := program.stdout.read1(65536):
            if text := whole.decode(data):
                with self._w_lock:
                    self._w_output += text.encode("utf-8")
                self.readyReadStandardOutput.emit()
        program.stdout.close()
        code = program.wait()
        _running.discard(program)
        self.finished.emit(code, None)

    def readAllStandardOutput(self) -> bytes:
        with self._w_lock:
            data, self._w_output = self._w_output, b""
        return data

    def kill(self) -> None:
        if self._w_program is not None and self._w_program.poll() is None:
            self._w_program.kill()


@atexit.register
def stop_programs() -> None:
    """The GUI is closing: what it started ends with it."""
    for program in list(_running):
        try:
            program.kill()
        except OSError:
            pass


# --- helpers the pages use -------------------------------------------------------------

def apply_font(*_args, **_kwargs) -> None:
    pass


def style_page_title(label, *_args) -> None:
    label.setProperty("heading", True)
