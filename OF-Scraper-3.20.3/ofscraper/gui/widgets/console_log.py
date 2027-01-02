import re

from ofscraper.gui.signals import app_signals
from ofscraper.gui.styles import c
from ofscraper.gui import toolkit as tk
from ofscraper.gui.toolkit import (
    apply_font,
    PLAIN,
    pyqtSlot,
    QColor,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

# Keep enough history to recolor when the theme toggles (matches QPlainTextEdit cap).
_MAX_LINES = 10000


def _level_color(level: str) -> str:
    """Foreground color for a log level using the active theme palette."""
    key = (level or "").upper()
    return {
        "DEBUG": c("subtext"),
        "INFO": c("green"),
        "WARNING": c("yellow"),
        "ERROR": c("red"),
        "CRITICAL": c("red"),
    }.get(key, c("text"))



# Verbose Log (main_window._apply_verbose_log sets it): without it the panel
# leaves out DEBUG / TRACE lines, which some code sends straight to the panel
# (tracebacks of an expected error, session pacing) rather than through the
# log handler's level
_verbose = False
_EMPTY_LINE = re.compile(r"^\s*(\d\d:\d\d:\d\d\s*)?\[[A-Z_]+\]\s*$")


def set_verbose(on: bool) -> None:
    global _verbose
    _verbose = bool(on)


# Rich markup some lines still carry on their way to the panel, e.g.
# "Successfully resolved target: [bold]{model}[/bold]"
_RICH_TAG = re.compile(
    r"\[/?(?:bold|italic|underline|strike|dim|reverse|blink|red|green|blue|yellow|"
    r"magenta|cyan|white|black|bright_\w+|deep_sky_blue\d*|bold \w+|italic \w+)\]"
)


def _strip_markup(message) -> str:
    # and Rich's escaped brackets: "\\[name]" printed with its backslash
    return _RICH_TAG.sub("", str(message or "")).replace("\\[", "[")


def _show_line(level, message) -> bool:
    if not _verbose and str(level).upper() in ("DEBUG", "TRACE", "TRACEBACK_"):
        return False
    # "12:00:01 [WARNING]" with nothing after it (a blank line ofscraper logs)
    return not _EMPTY_LINE.match(str(message or ""))

class ConsoleLogWidget(QWidget):
    """Log viewer widget that displays application logs with color-coded levels.

    The Rust window draws its own (rust_bridge sends it the lines); then this
    one only keeps them."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lines: list[tuple[str, str]] = []
        self.text_edit = None
        if not PLAIN:
            self._setup_ui()
        self._connect_signals()

    def log_text(self) -> str:
        return "\n".join(message for _level, message in self._lines)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setReadOnly(True)
        self.text_edit.setMaximumBlockCount(_MAX_LINES)
        apply_font(self.text_edit, "Consolas", 11)
        self.text_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        layout.addWidget(self.text_edit)

    def _connect_signals(self):
        app_signals.log_message.connect(self._append_log)
        app_signals.theme_changed.connect(self._on_theme_changed)

    def _insert_line(self, level: str, message: str):
        fmt = tk.QTextCharFormat()
        fmt.setForeground(QColor(_level_color(level)))
        cursor = self.text_edit.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(message + "\n", fmt)

    def _scroll_to_bottom(self):
        scrollbar = self.text_edit.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    @pyqtSlot(str, str)
    def _append_log(self, level, message):
        if not _show_line(level, message):
            return
        message = _strip_markup(message)
        try:
            from ofscraper.gui.utils.privacy_mode import redact_log_message

            message = redact_log_message(message)
        except Exception:
            pass
        self._lines.append((level, message))
        if len(self._lines) > _MAX_LINES:
            self._lines = self._lines[-_MAX_LINES:]
        if self.text_edit is not None:
            self._insert_line(level, message)
            self._scroll_to_bottom()

    @pyqtSlot(bool)
    def _on_theme_changed(self, _is_dark: bool):
        """Re-render stored lines so baked-in light/dark colors don't stick."""
        if not self._lines or self.text_edit is None:
            return
        at_bottom = True
        try:
            sb = self.text_edit.verticalScrollBar()
            at_bottom = sb.value() >= sb.maximum() - 4
        except Exception:
            pass
        self.text_edit.clear()
        for level, message in self._lines:
            self._insert_line(level, message)
        if at_bottom:
            self._scroll_to_bottom()

    def clear_log(self):
        self._lines.clear()
        if self.text_edit is not None:
            self.text_edit.clear()
