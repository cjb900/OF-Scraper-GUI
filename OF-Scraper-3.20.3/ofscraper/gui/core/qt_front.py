"""The PyQt6 side of ``loop`` and ``ask``. Goes when PyQt6 goes; nothing else
in ``gui/core`` may import PyQt6."""
from __future__ import annotations

from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEventLoop, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication, QCheckBox, QMessageBox

from ofscraper.gui.core.ask import Answer, Question
from ofscraper.gui.core.loop import Handle

_runner = None


class _Runner(QObject):
    """Carries calls to the main thread through Qt's event queue."""

    _posted = pyqtSignal(object, int)

    def __init__(self, app):
        super().__init__()
        if app.thread() == self.thread():
            self.setParent(app)
        else:
            self.moveToThread(app.thread())
        self._posted.connect(self._run, Qt.ConnectionType.QueuedConnection)

    def _run(self, handle, ms):
        if ms > 0:
            # a lambda: Qt doesn't keep a method's object alive
            QTimer.singleShot(ms, lambda: handle.run())
        else:
            handle.run()

    def on_quit(self, fn) -> None:
        QCoreApplication.instance().aboutToQuit.connect(fn)

    def nested(self) -> QEventLoop:
        return QEventLoop()

    def post(self, fn) -> Handle:
        return self.call_later(0, fn)

    def call_later(self, ms: float, fn) -> Handle:
        handle = Handle(fn)
        try:
            self._posted.emit(handle, max(0, int(ms)))
        except RuntimeError:  # the application is closing
            handle.cancel()
        return handle


def loop() -> _Runner:
    global _runner
    if _runner is None or sip.isdeleted(_runner):
        _runner = _Runner(QCoreApplication.instance())
    return _runner


_ICONS = {
    "question": QMessageBox.Icon.Question,
    "warning": QMessageBox.Icon.Warning,
    "critical": QMessageBox.Icon.Critical,
}
_YES, _NO = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No


def ask(question: Question, parent=None) -> Answer:
    parent = parent or QApplication.activeWindow()
    default = _YES if question.default_yes else _NO
    plain = not (question.details or question.rich or question.yes or question.no or question.checkbox)
    if plain and question.icon in ("question", "warning"):
        show = getattr(QMessageBox, question.icon)
        reply = show(parent, question.title, question.text, _YES | _NO, default)
        return Answer(yes=reply == _YES)

    box = QMessageBox(parent)
    box.setIcon(_ICONS.get(question.icon, QMessageBox.Icon.Question))
    box.setWindowTitle(question.title)
    if question.rich:
        box.setTextFormat(Qt.TextFormat.RichText)
    box.setText(question.text)
    if question.details:
        box.setInformativeText(question.details)
    box.setStandardButtons(_YES | _NO)
    box.setDefaultButton(default)
    for button, words in ((_YES, question.yes), (_NO, question.no)):
        if words and box.button(button) is not None:
            box.button(button).setText(words)
    checkbox = None
    if question.checkbox:
        checkbox = QCheckBox(question.checkbox)
        box.setCheckBox(checkbox)
    yes = box.exec() == _YES
    return Answer(yes=yes, checked=checkbox is not None and checkbox.isChecked())


def tell(title: str, text: str, icon: str = "information", parent=None) -> None:
    getattr(QMessageBox, icon)(parent or QApplication.activeWindow(), title, text)
