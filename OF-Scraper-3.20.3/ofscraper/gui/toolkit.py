"""Where the pages that no longer need PyQt6 get their controls.

Under the Rust window (``PLAIN``) they are ``core.widgets``'s plain objects,
which the window draws; otherwise PyQt6's. The names are the same, so a page
is written once. A page that uses this must not import PyQt6 itself.
"""

from __future__ import annotations

import os

from ofscraper.gui.core.events import Signal  # noqa: F401

PLAIN = bool(os.environ.get("OFSC_GUI_RUST"))

if PLAIN:
    from ofscraper.gui.core.widgets import *  # noqa: F401,F403
    from ofscraper.gui.core.widgets import AsyncWorker, StyledButton, Worker, apply_font, style_page_title

    def open_url(url) -> None:
        """In the browser (the Rust window does it)."""
        from ofscraper.gui.core import widgets

        if widgets.open_url is not None:
            widgets.open_url(str(url))

    def copy_text(text) -> None:
        """To the clipboard (the Rust window does it)."""
        from ofscraper.gui.core import widgets

        if widgets.copy_text is not None:
            widgets.copy_text(str(text))

    def small_picture(data, size):
        """A downloaded picture, made to fit ``size``; None if it isn't one."""
        from ofscraper.gui.core import widgets

        return widgets.small_picture(data, size) if widgets.small_picture is not None else None

else:
    from PyQt6.QtCore import (  # noqa: F401
        QDate,
        QEvent,
        QObject,
        QProcess,
        QProcessEnvironment,
        QRunnable,
        QSize,
        Qt,
        QThreadPool,
        QTime,
        pyqtSlot,
    )
    from PyQt6.QtGui import QAction, QColor, QFont, QIcon, QPixmap, QTextCharFormat  # noqa: F401
    from PyQt6.QtWidgets import (  # noqa: F401
        QAbstractItemView,
        QButtonGroup,
        QCheckBox,
        QComboBox,
        QDateEdit,
        QDialog,
        QDialogButtonBox,
        QDoubleSpinBox,
        QFileDialog,
        QFormLayout,
        QFrame,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QInputDialog,
        QLabel,
        QLineEdit,
        QListWidget,
        QListWidgetItem,
        QMenu,
        QMessageBox,
        QPlainTextEdit,
        QProgressBar,
        QPushButton,
        QRadioButton,
        QScrollArea,
        QSizePolicy,
        QSpinBox,
        QSplitter,
        QStackedWidget,
        QStyle,
        QStyleOptionViewItem,
        QTableView,
        QTableWidget,
        QTableWidgetItem,
        QTabWidget,
        QTimeEdit,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )

    from ofscraper.gui.utils.thread_worker import AsyncWorker, Worker  # noqa: F401
    from ofscraper.gui.utils.ui_scale import apply_font, style_page_title  # noqa: F401
    from ofscraper.gui.widgets.flow_layout import FlowLayout  # noqa: F401
    from ofscraper.gui.widgets.styled_button import StyledButton  # noqa: F401

    def open_url(url) -> None:
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl(str(url)))

    def copy_text(text) -> None:
        from PyQt6.QtWidgets import QApplication

        QApplication.clipboard().setText(str(text))

    def small_picture(data, size):
        """A QImage; fine on any thread, unlike a QPixmap."""
        from PyQt6.QtGui import QImage

        image = QImage()
        image.loadFromData(data)
        if image.isNull():
            return None
        return image.scaled(
            size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
