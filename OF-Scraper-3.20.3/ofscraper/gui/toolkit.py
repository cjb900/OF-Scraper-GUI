"""Where the pages that no longer need PyQt6 get their controls.

Under the Rust window (``PLAIN``) they are ``core.widgets``'s plain objects,
which the window draws; otherwise PyQt6's. The names are the same, so a page
is written once. A page that uses this must not import PyQt6 itself.
"""

from __future__ import annotations

import os

PLAIN = bool(os.environ.get("OFSC_GUI_RUST"))

if PLAIN:
    from ofscraper.gui.core.widgets import *  # noqa: F401,F403
    from ofscraper.gui.core.widgets import AsyncWorker, StyledButton, Worker, apply_font, style_page_title

    def open_url(url) -> None:
        """In the browser (the Rust window does it)."""
        from ofscraper.gui.core import widgets

        if widgets.open_url is not None:
            widgets.open_url(str(url))

else:
    from PyQt6.QtCore import QObject, QProcess, QProcessEnvironment, Qt, QThreadPool, pyqtSlot  # noqa: F401
    from PyQt6.QtGui import QColor, QFont  # noqa: F401
    from PyQt6.QtWidgets import (  # noqa: F401
        QAbstractItemView,
        QCheckBox,
        QComboBox,
        QFileDialog,
        QFormLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QInputDialog,
        QLabel,
        QLineEdit,
        QListWidget,
        QListWidgetItem,
        QMessageBox,
        QPlainTextEdit,
        QPushButton,
        QScrollArea,
        QSpinBox,
        QSplitter,
        QTableWidget,
        QTableWidgetItem,
        QTabWidget,
        QVBoxLayout,
        QWidget,
    )

    from ofscraper.gui.utils.thread_worker import AsyncWorker, Worker  # noqa: F401
    from ofscraper.gui.utils.ui_scale import apply_font, style_page_title  # noqa: F401
    from ofscraper.gui.widgets.styled_button import StyledButton  # noqa: F401

    def open_url(url) -> None:
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl(str(url)))
