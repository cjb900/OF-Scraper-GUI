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
import datetime
import enum
import logging
import re
import subprocess
import sys
import threading
from collections import deque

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

    class CursorShape(enum.Enum):
        PointingHandCursor = 13

    class ScrollBarPolicy(enum.Enum):
        ScrollBarAsNeeded = 0
        ScrollBarAlwaysOff = 1

    class ContextMenuPolicy(enum.Enum):
        CustomContextMenu = 3

    class WidgetAttribute(enum.Enum):
        WA_TransparentForMouseEvents = 51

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


class QSize:
    def __init__(self, *_):
        pass


class QIcon(QSize):
    pass


class QSizePolicy:
    class Policy(enum.Enum):
        Fixed = 0
        Minimum = 1
        Maximum = 4
        Preferred = 5
        Expanding = 7


# --- dates and times -------------------------------------------------------------------

class _Moment:
    """What QDate and QTime share; an impossible one isn't valid."""

    _w_CODES = {"yyyy": "%Y", "MM": "%m", "dd": "%d", "HH": "%H", "mm": "%M", "ss": "%S"}
    _w_kind = _w_start = None

    def __init__(self, *parts):
        try:
            self._w_at = self._w_kind(*parts)
        except (TypeError, ValueError):
            self._w_at = None

    @classmethod
    def _w_format(cls, form) -> str:
        return re.sub("|".join(cls._w_CODES), lambda m: cls._w_CODES[m[0]], form)

    @classmethod
    def fromString(cls, text, form):
        made = cls()
        made._w_at = None
        if len(text) == len(form):  # every part has its zeros
            try:
                made._w_at = cls._w_start(datetime.datetime.strptime(text, cls._w_format(form)))
            except ValueError:
                pass
        return made

    def isValid(self) -> bool:
        return self._w_at is not None

    def toString(self, form) -> str:
        if self._w_at is None:
            return ""
        # not %Y: some systems write the year 999 without its zero
        form = form.replace("yyyy", f"{getattr(self._w_at, 'year', 0):04d}")
        return self._w_at.strftime(self._w_format(form))

    def __eq__(self, other):
        return type(other) is type(self) and other._w_at == self._w_at

    def __hash__(self):
        return hash(self._w_at)

    def __repr__(self):
        return f"{type(self).__name__}({self._w_at})"


class QDate(_Moment):
    _w_kind = datetime.date
    _w_start = datetime.datetime.date

    @classmethod
    def currentDate(cls):
        today = datetime.date.today()
        return cls(today.year, today.month, today.day)

    def year(self) -> int:
        return self._w_at.year if self._w_at else 0

    def month(self) -> int:
        return self._w_at.month if self._w_at else 0

    def day(self) -> int:
        return self._w_at.day if self._w_at else 0


class QTime(_Moment):
    _w_kind = datetime.time
    _w_start = datetime.datetime.time

    def hour(self) -> int:
        return self._w_at.hour if self._w_at else -1

    def minute(self) -> int:
        return self._w_at.minute if self._w_at else -1

    def second(self) -> int:
        return self._w_at.second if self._w_at else -1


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
    "setAccessibleName", "update", "adjustSize", "resize", "setAttribute", "setUpdatesEnabled", "updateGeometry",
    "raise_", "activateWindow", "setContextMenuPolicy", "setFocusPolicy",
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
        return getattr(top, "main_window", None) or top  # a page is part of the main window

    def width(self) -> int:
        return 0  # only the Rust window knows

    height = width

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

    def hideEvent(self, event) -> None:
        pass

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

    def insertWidget(self, i, widget, *_, **__) -> None:
        self.addWidget(widget)
        self._w_items.insert(i if i >= 0 else len(self._w_items), self._w_items.pop())

    def addLayout(self, layout, *_, **__) -> None:
        self._w_add(_Item(layout=layout))

    def addStretch(self, *_) -> None:
        self._w_add(_Item())

    addSpacing = addStretch


class QHBoxLayout(QVBoxLayout):
    pass


class FlowLayout(QVBoxLayout):
    """A row that wraps."""

    def __init__(self, parent=None, **_spacing):
        super().__init__(parent)

    def heightForWidth(self, _width) -> int:
        return 0


@_quiet("setHorizontalSpacing", "setVerticalSpacing", "setColumnStretch", "setColumnMinimumWidth", "setRowStretch")
class QGridLayout(_Layout):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_places: list = []

    def _w_put(self, item, row, column, rows=1, columns=1, *_) -> None:
        self._w_items.append(item)
        self._w_places.append((row, column, rows, columns))
        self._w_adopt(item)

    def addWidget(self, widget, *place, **_) -> None:
        self._w_put(_Item(widget=widget), *place)

    def addLayout(self, layout, *place, **_) -> None:
        self._w_put(_Item(layout=layout), *place)

    def takeAt(self, i):
        del self._w_places[i]
        return super().takeAt(i)

    def removeWidget(self, w) -> None:
        for i in reversed(range(len(self._w_items))):
            if self._w_items[i].widget() is w:
                self.takeAt(i)

    def getItemPosition(self, i) -> tuple:
        return self._w_places[i]


@_quiet("setLabelAlignment", "setFormAlignment", "setFieldGrowthPolicy", "setRowWrapPolicy", "setHorizontalSpacing", "setVerticalSpacing")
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


@_quiet("setFrameShadow")
class QFrame(QWidget):
    class Shape(enum.Enum):
        NoFrame = 0
        HLine = 4

    class Shadow(enum.Enum):
        Sunken = 48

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


@_quiet("setSizes", "setStretchFactor", "setChildrenCollapsible", "setHandleWidth")
class QSplitter(QWidget):
    splitterMoved = Signal(int, int)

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

    def sizes(self) -> list:
        return []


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

    def clear(self) -> None:
        self._w_text = ""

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


@_quiet("setAutoRaise")
class QToolButton(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__("", parent)


class QCheckBox(QAbstractButton):
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._w_checkable = True


class QRadioButton(QCheckBox):
    def click(self) -> None:
        if self.isEnabled():
            self.setChecked(True)  # clicking the chosen one keeps it
            self._w_say("clicked", True)

    _w_group = None

    def setChecked(self, on) -> None:
        if self._w_group is not None:
            others = self._w_group._w_buttons.values() if self._w_group._w_one_only else ()
        else:
            others = self._w_parent.children() if self._w_parent is not None else ()
        for other in others if on else ():
            if isinstance(other, QRadioButton) and other is not self and other._w_group is self._w_group:
                QAbstractButton.setChecked(other, False)
        super().setChecked(on)


class QButtonGroup(QObject):
    """Radio buttons that are one choice, each with a number."""

    idClicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_buttons: dict = {}
        self._w_one_only = True

    def setExclusive(self, on) -> None:
        self._w_one_only = bool(on)

    def addButton(self, button, number) -> None:
        self._w_buttons[number] = button
        button._w_group = self
        button.clicked.connect(lambda _on: self._w_say("idClicked", number))

    def button(self, number):
        return self._w_buttons.get(number)

    def checkedButton(self):
        return next((b for b in self._w_buttons.values() if b.isChecked()), None)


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
    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_places = 2
        self._w_value = self._w_low = 0.0
        self._w_high, self._w_step = 99.99, 1.0

    def setValue(self, value) -> None:
        super().setValue(round(float(value), self._w_places))

    def decimals(self) -> int:
        return self._w_places

    def setDecimals(self, places) -> None:
        self._w_places = int(places)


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


@_quiet("setDisplayFormat", "setCalendarPopup", "setSpecialValueText")
class QDateTimeEdit(QWidget):
    _w_changed = ""  # the signal

    def _w_set(self, value) -> None:
        if value.isValid() and value != self._w_value:
            self._w_value = value
            self._w_say(self._w_changed, value)


class QDateEdit(QDateTimeEdit):
    dateChanged = Signal(object)
    _w_changed = "dateChanged"
    _w_value = QDate(2000, 1, 1)

    def date(self) -> QDate:
        return self._w_value

    def setDate(self, date) -> None:
        self._w_set(date)


class QTimeEdit(QDateTimeEdit):
    timeChanged = Signal(object)
    _w_changed = "timeChanged"
    _w_value = QTime(0, 0, 0)

    def time(self) -> QTime:
        return self._w_value

    def setTime(self, time) -> None:
        self._w_set(time)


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


@_quiet("setTextVisible")
class QProgressBar(_Measure):
    pass


class QSlider(_Measure):
    pass


# --- lists and tables ------------------------------------------------------------------

@_quiet("setFont", "setForeground", "setBackground", "setTextAlignment", "setToolTip", "setIcon")
class _Cell:
    """Kept small: the results table has 17 for each row."""

    __slots__ = ("_w_text", "_w_data", "_w_flags", "_w_list")
    _w_USUAL = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable

    def __init__(self, text=""):
        self._w_text = str(text)
        self._w_data = None
        self._w_flags = self._w_USUAL
        self._w_list = None  # the list or table it is in

    def _w_changed(self) -> None:
        if self._w_list is not None:
            self._w_list._w_say("itemChanged", self)

    def text(self) -> str:
        return self._w_text

    def setText(self, text) -> None:
        text = str(text)
        if text != self._w_text:
            self._w_text = text
            self._w_changed()

    def data(self, role):
        if role == Qt.ItemDataRole.DisplayRole:
            return self._w_text
        return self._w_data.get(int(role)) if self._w_data else None

    def setData(self, role, value) -> None:
        if self._w_data is None:
            self._w_data = {}
        self._w_data[int(role)] = value

    def flags(self):
        return self._w_flags

    def setFlags(self, flags) -> None:
        self._w_flags = flags

    def checkState(self):
        return self.data(Qt.ItemDataRole.CheckStateRole) or Qt.CheckState.Unchecked

    def setCheckState(self, state) -> None:
        if self.data(Qt.ItemDataRole.CheckStateRole) != state:
            self.setData(Qt.ItemDataRole.CheckStateRole, state)
            self._w_changed()


class QListWidgetItem(_Cell):
    __slots__ = ("_w_hidden", "_w_selected")

    def __init__(self, text=""):
        super().__init__(text)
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


@_quiet("setIconSize")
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
    __slots__ = ("_w_row", "_w_column")
    _w_USUAL = _Cell._w_USUAL | Qt.ItemFlag.ItemIsEditable

    def __init__(self, text=""):
        super().__init__(text)
        self._w_row = self._w_column = -1

    def __lt__(self, other):
        return self._w_text < other._w_text

    def row(self) -> int:
        return self._w_row

    def column(self) -> int:
        return self._w_column


@_quiet("setSectionResizeMode", "setStretchLastSection", "setVisible", "resizeSection", "setDefaultSectionSize",
        "setSectionsMovable")
class QHeaderView(QWidget):
    """A table's headings; "visual" is where a column was moved to."""

    sectionClicked = Signal(int)
    sectionResized = Signal(int, int, int)
    sectionMoved = Signal(int, int, int)
    customContextMenuRequested = Signal(object)

    class ResizeMode(enum.Enum):
        Interactive = 0
        Stretch = 1
        Fixed = 2
        ResizeToContents = 3

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_order: list = []

    def _w_resize(self, count) -> None:
        kept = [c for c in self._w_order if c < count]
        self._w_order = kept + [c for c in range(count) if c not in kept]

    def count(self) -> int:
        return len(self._w_order)

    def stretchLastSection(self) -> bool:
        return True

    def logicalIndex(self, visual) -> int:
        return self._w_order[visual] if 0 <= visual < len(self._w_order) else -1

    def visualIndex(self, logical) -> int:
        return self._w_order.index(logical) if logical in self._w_order else -1

    def moveSection(self, visual, to) -> None:
        logical = self._w_order.pop(visual)
        self._w_order.insert(to, logical)
        self._w_say("sectionMoved", logical, visual, to)


class _Row:
    def __init__(self, row):
        self._w_row = row

    def row(self) -> int:
        return self._w_row


@_quiet("resizeColumnsToContents")
class QTableWidget(QAbstractItemView):
    itemSelectionChanged = Signal()
    itemChanged = Signal(object)
    cellClicked = Signal(int, int)
    doubleClicked = Signal(object)
    customContextMenuRequested = Signal(object)

    def __init__(self, rows=0, columns=0, parent=None):
        if rows is None or isinstance(rows, QWidget):  # QTableWidget(parent)
            rows, parent = 0, rows
        super().__init__(parent)
        self._w_rows: list = [{} for _ in range(rows)]
        self._w_heads: dict = {}
        self._w_widths: dict = {}
        self._w_hidden_rows: set = set()
        self._w_hidden_columns: set = set()
        self._w_selected: set = set()
        self._w_at = -1
        self._w_header, self._w_side = QHeaderView(), QHeaderView()
        self.setColumnCount(columns)

    def rowCount(self) -> int:
        return len(self._w_rows)

    def columnCount(self) -> int:
        return self._w_columns

    def setColumnCount(self, count) -> None:
        self._w_columns = count
        self._w_header._w_resize(count)

    def columnWidth(self, column) -> int:
        return self._w_widths.get(column, 100)

    def setColumnWidth(self, column, width) -> None:
        before, self._w_widths[column] = self.columnWidth(column), int(width)
        if before != width:
            self._w_header._w_say("sectionResized", column, before, width)

    def isColumnHidden(self, column) -> bool:
        return column in self._w_hidden_columns

    def setColumnHidden(self, column, on) -> None:
        (self._w_hidden_columns.add if on else self._w_hidden_columns.discard)(column)

    def setRowCount(self, count) -> None:
        del self._w_rows[count:]
        self._w_rows.extend({} for _ in range(count - len(self._w_rows)))
        self._w_hidden_rows = {r for r in self._w_hidden_rows if r < count}
        if any(r >= count for r in self._w_selected):
            self._w_select({r for r in self._w_selected if r < count})
        if self._w_at >= count:
            self._w_at = -1

    def _w_number(self) -> None:
        """The cells know their row; after rows moved."""
        for r, row in enumerate(self._w_rows):
            for item in row.values():
                item._w_row = r

    def insertRow(self, row) -> None:
        self._w_rows.insert(row, {})
        if row < len(self._w_rows) - 1:
            self._w_number()

    def item(self, row, column):
        return self._w_rows[row].get(column) if 0 <= row < len(self._w_rows) else None

    def setItem(self, row, column, item) -> None:
        item._w_list, item._w_row, item._w_column = self, row, column
        self._w_rows[row][column] = item

    def cellWidget(self, _row, _column):
        return None

    def setHorizontalHeaderLabels(self, texts) -> None:
        self._w_heads = {i: QTableWidgetItem(t) for i, t in enumerate(texts)}

    def horizontalHeaderItem(self, column):
        return self._w_heads.get(column)

    def horizontalHeader(self) -> QHeaderView:
        return self._w_header

    def verticalHeader(self) -> QHeaderView:
        return self._w_side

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
            self._w_number()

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

    def select_rows(self, rows) -> None:
        """The user's choice in the window."""
        self._w_select(set(rows))

    def clearSelection(self) -> None:
        self._w_select(set())

    def selectionModel(self):
        return self

    def selectedRows(self) -> list:
        return [_Row(r) for r in sorted(self._w_selected)]


# --- dialogs ---------------------------------------------------------------------------

open_dialogs: list = []  # the last one is on top and takes the input


@_quiet("setModal")
class QDialog(QWidget):
    class DialogCode(enum.IntEnum):
        Rejected = 0
        Accepted = 1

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


class QAction(QObject):
    triggered = Signal(bool)

    def __init__(self, text="", parent=None, menu=None, line=False):
        super().__init__(parent)
        self._w_text = str(text)
        self._w_menu, self._w_line = menu, line
        self._w_enabled = True
        self._w_checkable = self._w_checked = False

    def text(self) -> str:
        return self._w_text

    def menu(self):
        return self._w_menu

    def isSeparator(self) -> bool:
        return self._w_line

    def isVisible(self) -> bool:
        return True

    def isEnabled(self) -> bool:
        return self._w_menu.isEnabled() if self._w_menu is not None else self._w_enabled

    def setEnabled(self, on) -> None:
        self._w_enabled = bool(on)

    def isCheckable(self) -> bool:
        return self._w_checkable

    def setCheckable(self, on) -> None:
        self._w_checkable = bool(on)

    def isChecked(self) -> bool:
        return self._w_checked

    def setChecked(self, on) -> None:
        self._w_checked = bool(on)

    def trigger(self) -> None:
        if self.isEnabled():
            self._w_checked = self._w_checkable and not self._w_checked
            self.triggered.emit(self._w_checked)


class QMenu(QDialog):
    """Open until something is chosen or it is closed."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_actions: list = []

    def actions(self) -> list:
        return list(self._w_actions)

    def addAction(self, action) -> QAction:
        self._w_actions.append(action)
        return action

    def addSeparator(self) -> None:
        self._w_actions.append(QAction(line=True))

    def addMenu(self, title):
        inner = QMenu()
        self._w_actions.append(QAction(title, menu=inner))
        return inner

    def exec(self, _at=None):
        return super().exec()

    def choose(self, action) -> None:
        self.close()
        action.trigger()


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
        Close = 0x200000
        Cancel = 0x400000

    class ButtonRole(enum.Enum):
        AcceptRole = 0
        RejectRole = 1
        DestructiveRole = 2
        ActionRole = 3
        YesRole = 5
        NoRole = 6

    _w_WORDS = {StandardButton.Ok: "OK", StandardButton.Yes: "Yes", StandardButton.No: "No",
                StandardButton.Close: "Close", StandardButton.Cancel: "Cancel"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self._w_icon = self.Icon.NoIcon
        self._w_text = self._w_info = self._w_details = ""
        self._w_format = Qt.TextFormat.AutoText
        self._w_buttons: dict = {}
        self._w_default = self._w_checkbox = None
        self._w_own: list = []  # [button, role] with words of their own
        self._w_clicked = None
        self.setStandardButtons(self.StandardButton.Ok)
        self._w_untouched = True  # OK is only there while no button was added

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
        self._w_untouched = False
        for which in self._w_WORDS:
            if wanted & which:
                self._w_add_standard(which)

    def _w_add_standard(self, which) -> QPushButton:
        button = self._w_buttons[which] = QPushButton(self._w_WORDS[which], self)
        button.clicked.connect(lambda _on: self._w_pressed(button, which))
        return button

    def _w_pressed(self, button, result) -> None:
        self._w_clicked = button
        self.done(result)

    def addButton(self, what, role=None) -> QPushButton:
        """One of the standard buttons, or (words, role)."""
        if self._w_untouched:
            self.setStandardButtons(self.StandardButton.NoButton)
        if isinstance(what, self.StandardButton):
            return self._w_add_standard(what)
        button = QPushButton(what, self)
        self._w_own.append((button, role))
        button.clicked.connect(lambda _on: self._w_pressed(button, 0))
        return button

    def clickedButton(self):
        return self._w_clicked

    def button(self, which):
        return self._w_buttons.get(which)

    def buttons(self) -> list:
        return [b for b, _role in self._w_own] + list(self._w_buttons.values())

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
        b, r = self.StandardButton, self.ButtonRole
        which = next((w for w in (b.Cancel, b.No, b.Close, b.Ok) if w in self._w_buttons), b.NoButton)
        own = [button for role in (r.RejectRole, r.NoRole) for button, its in self._w_own if its is role]
        self._w_pressed(self._w_buttons.get(which) or next(iter(own), None), which)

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


class QDialogButtonBox(QWidget):
    """OK and Cancel at the bottom of a dialog."""

    StandardButton = QMessageBox.StandardButton
    accepted = Signal()
    rejected = Signal()

    def __init__(self, wanted, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.addStretch()
        for which, said in ((self.StandardButton.Ok, self.accepted), (self.StandardButton.Cancel, self.rejected)):
            if wanted & which:
                button = QPushButton(QMessageBox._w_WORDS[which])
                button.clicked.connect(lambda _on, said=said: said.emit())
                row.addWidget(button)


copy_text = None  # set by the front end: put a text on the clipboard
small_picture = None  # set by the front end: (data, size) -> (width, height, RGBA) or None; any thread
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
    """Runs ``fn`` on a thread; the result arrives on the main thread, or with
    ``emit_signals=False`` is left in ``result`` / ``error_msg`` once ``done``."""

    def __init__(self, fn, *args, emit_result=True, emit_signals=True, **kwargs):
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.emit_result, self.emit_signals = emit_result, emit_signals
        self.result = self.error_msg = None
        self.done = False
        self.signals = _WorkerSignals()

    def _w_work(self):
        return self.fn(*self.args, **self.kwargs)

    def run(self) -> None:
        if self.emit_signals:
            self.signals.started.emit()
        try:
            self.result = self._w_work()
        except Exception as e:
            log.debug("[GUI] background work failed", exc_info=True)
            self.error_msg = str(e)
        except BaseException as e:  # a sys.exit() inside must not go unnoticed
            log.debug("[GUI] background work ended", exc_info=True)
            self.error_msg = f"{type(e).__name__}: {e}"
        self.done = True
        if not self.emit_signals:
            return
        if self.error_msg is not None:
            self.signals.error.emit(self.error_msg)
        else:
            self.signals.finished.emit(self.result if self.emit_result else True)


class AsyncWorker(Worker):
    def _w_work(self):
        import asyncio

        return asyncio.run(self.fn(*self.args, **self.kwargs))


class QRunnable:
    def setAutoDelete(self, _on) -> None:
        pass


class QThreadPool:
    _w_one = None

    def __init__(self):
        self._w_lock = threading.Lock()
        self._w_most = 0  # threads at once; 0 = one for each job
        self._w_busy = 0
        self._w_jobs: deque = deque()

    @classmethod
    def globalInstance(cls):
        cls._w_one = cls._w_one or cls()
        return cls._w_one

    def setMaxThreadCount(self, most) -> None:
        self._w_most = int(most)

    def start(self, worker) -> None:
        with self._w_lock:
            self._w_jobs.append(worker)
            if self._w_most and self._w_busy >= self._w_most:
                return  # a running thread takes it
            self._w_busy += 1
        threading.Thread(target=self._w_work, name="gui-worker", daemon=True).start()

    def _w_work(self) -> None:
        while True:
            with self._w_lock:
                if not self._w_jobs:
                    self._w_busy -= 1
                    return
                worker = self._w_jobs.popleft()
            try:
                worker.run()
            except Exception:
                log.debug("[GUI] background work failed", exc_info=True)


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

def apply_font(w, _family="", size=0, *_args, **_kwargs) -> None:
    """Only whether it is a heading matters to the Rust window."""
    if size >= 15 and isinstance(w, QLabel):
        w.setProperty("heading", True)


def style_page_title(label, *_args) -> None:
    label.setProperty("heading", True)
