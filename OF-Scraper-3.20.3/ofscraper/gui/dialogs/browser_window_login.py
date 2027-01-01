"""Log in through a window of an installed browser: OF-Scraper's own browser
login (ofscraper/utils/auth/utils/browser_login.py), as the command line's
auth menu does it ("Log In With <browser>").

The browser gets a profile of its own that is deleted afterwards. The login is
read when the user closes the window (an age or ID check can follow the
login). On OnlyFans the site's signing rule is saved along the way: OF-Scraper
falls back on it when no published rule works, and only a browser gets it.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import tempfile
import threading

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout

from ofscraper.gui.widgets.styled_button import StyledButton

log = logging.getLogger("shared")

SUPPORTED = "Chrome, Edge, Brave, Vivaldi, Chromium, Firefox or LibreWolf (or Safari on a Mac)"


def _module():
    from ofscraper.utils.auth.utils import browser_login

    return browser_login


def browsers() -> dict:
    """{name: program} of the browsers the login can use; empty without a screen."""
    try:
        return _module().installed()
    except Exception as e:  # a broken registry or PATH entry: no browsers to offer
        log.debug(f"[GUI auth] browsers for the browser login: {e}")
        return {}


def site(name: str):
    """browser_login's Site for "onlyfans" or "fansly"."""
    module = _module()
    return module.FANSLY if name == "fansly" else module.ONLYFANS


def _end_login_browsers():
    """End the browsers of a login in progress: they run with a temporary
    profile whose folder name starts with browser_login.PROFILE."""
    module = _module()
    module._end(os.path.join(os.path.realpath(tempfile.gettempdir()), module.PROFILE))


class _Signals(QObject):
    done = pyqtSignal(object, str)  # the auth values (or None), the error


class BrowserWindowLoginDialog(QDialog):
    """Opens the browser, waits for the window to close, and keeps the login
    in ``auth``. Cancel ends that browser."""

    def __init__(self, browser: str, site_name: str = "onlyfans", parent=None, *,
                 log_in=None, end_browsers=None):
        super().__init__(parent)
        self.browser = browser
        self.site_name = site_name
        self.auth = None
        self.error = ""
        self._cancelled = False
        self._log_in = log_in or self._default_log_in
        self._end_browsers = end_browsers or _end_login_browsers
        self._signals = _Signals(self)
        self._signals.done.connect(self._on_done)
        label = "Fansly" if site_name == "fansly" else "OnlyFans"
        self.setWindowTitle(f"Log in with {browser}")
        self.setModal(True)
        layout = QVBoxLayout(self)
        steps = (
            f"1. Log in to {label} in the {browser} window that opens.\n"
            "2. Finish any age or ID check it asks for.\n"
            "3. Once you see your feed, close that window. Then wait here: it can take "
            "up to 10 seconds."
        )
        if browser == "Safari":
            steps += "\n\nIf an age or ID check asks to upload a file or use your camera, use Chrome or Firefox instead."
        text = QLabel(steps)
        text.setWordWrap(True)
        layout.addWidget(text)
        note = QLabel(
            f"{browser} opens with an empty profile of its own, deleted afterwards: your "
            "usual one isn't touched."
        )
        note.setWordWrap(True)
        note.setProperty("hint", True)
        layout.addWidget(note)
        self.status = QLabel("Waiting for the window to close…")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        row.addStretch()
        self.cancel_btn = StyledButton("Cancel")
        self.cancel_btn.setToolTip(f"Close the {browser} window of this login without using it")
        self.cancel_btn.clicked.connect(self.reject)
        row.addWidget(self.cancel_btn)
        layout.addLayout(row)
        self.setMinimumWidth(460)
        self._thread = threading.Thread(target=self._run, name="browser-window-login", daemon=True)
        self._thread.start()

    def _default_log_in(self):
        module = _module()
        path = module.installed().get(self.browser)
        if not path:
            raise module.LoginError(f"{self.browser} wasn't found on this computer.")
        return module.log_in(self.browser, path, site(self.site_name))

    def _run(self):
        try:
            auth, error = self._log_in(), ""
        except Exception as e:
            module = _module()
            from ofscraper.vendor import browser_cookie3

            expected = (module.LoginError, browser_cookie3.BrowserCookieError, sqlite3.Error,
                        OSError, ValueError, KeyError)
            if not isinstance(e, expected):
                log.warning(f"[GUI auth] the browser login failed: {type(e).__name__}: {e}")
            elif not isinstance(e, (module.LoginError, OSError)):
                log.debug("[GUI auth] browser login", exc_info=True)
            auth = None
            error = str(e) if isinstance(e, (module.LoginError, OSError)) else (
                f"The login couldn't be read from {self.browser}."
            )
        self._signals.done.emit(auth, error)

    def _on_done(self, auth, error):
        if self._cancelled:
            return
        self.auth, self.error = auth, error
        if auth:
            self.accept()
        else:
            self.status.setText(error or "You're not logged in yet.")
            self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.cancel_btn.setText("Close")

    def reject(self):
        if self._thread.is_alive() and not self._cancelled:
            self._cancelled = True
            self.status.setText(f"Closing {self.browser}…")
            # it waits for the browser to end: not on the GUI's thread
            threading.Thread(target=self._end_browsers, name="browser-login-cancel", daemon=True).start()
        super().reject()
