"""The Help page's text in the PyQt6 window."""

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut, QTextCursor, QTextDocument
from PyQt6.QtWidgets import QApplication, QTextBrowser


class HelpBrowser(QTextBrowser):
    """QTextBrowser that reliably detects link clicks.

    QTextBrowser's anchorClicked can be inconsistent with markdown-rendered links.
    This uses anchorAt() on mouse release to detect the href directly.
    """

    href_clicked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)

    def mouseReleaseEvent(self, event):
        try:
            if event.button() == Qt.MouseButton.LeftButton:
                href = self.anchorAt(event.pos())
                if href:
                    self.href_clicked.emit(str(href))
                    event.accept()
                    return
        except Exception:
            pass
        super().mouseReleaseEvent(event)

    @staticmethod
    def add_shortcuts(page, keys: dict) -> None:
        """Only while the Help page has the focus (it shares the window with other pages)."""
        for key, slot in keys.items():
            sc = QShortcut(QKeySequence(key), page)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(slot)

    @staticmethod
    def shift_held() -> bool:
        return bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)

    # --- where the reader is

    def page_width(self) -> int:
        return max(300, self.viewport().width() - 16)

    def place(self) -> int:
        return self.verticalScrollBar().value()

    def set_place(self, value: int) -> None:
        self.verticalScrollBar().setValue(value)

    @staticmethod
    def _anchors(block):
        it = block.begin()
        while not it.atEnd():
            fragment = it.fragment()
            if fragment.isValid():
                yield from fragment.charFormat().anchorNames() or []
            it += 1

    def top_place(self) -> tuple[str, int] | None:
        """The anchor at or above the top of the view, and how far below it we are."""
        block = self.cursorForPosition(QPoint(4, 4)).block()
        layout = self.document().documentLayout()
        while block.isValid():
            for name in self._anchors(block):
                return name, self.place() - (int(layout.blockBoundingRect(block).y()) - 8)
            block = block.previous()
        return None

    def go_to(self, name: str, offset: int | None = None) -> bool:
        layout = self.document().documentLayout()
        layout.documentSize()  # force full layout pass before reading positions
        block = self.document().begin()
        while block.isValid():
            if name in self._anchors(block):
                y = max(0, int(layout.blockBoundingRect(block).y()) - 8 + int(offset or 0))
                # Find goes on from here (this scrolls too)
                self.setTextCursor(QTextCursor(block))
                self.set_place(y)
                return True
            block = block.next()
        self.scrollToAnchor(name)
        return False

    def find_next(self, text: str, backward: bool = False) -> bool:
        """Select the next (or previous) match, round the end if need be."""
        flags = QTextDocument.FindFlag.FindBackward if backward else QTextDocument.FindFlag(0)
        if self.find(text, flags):
            return True
        before, cursor = self.textCursor(), self.textCursor()
        cursor.movePosition(cursor.MoveOperation.End if backward else cursor.MoveOperation.Start)
        self.setTextCursor(cursor)
        if self.find(text, flags):
            return True
        before.clearSelection()  # the last match isn't one of this
        self.setTextCursor(before)
        return False
