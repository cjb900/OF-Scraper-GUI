"""v562: log in through a window of an installed browser (OF-Scraper's own
browser login), on the OnlyFans and Fansly Authentication pages."""

import json
import threading
import time

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

import ofscraper.main.open.load  # noqa: E402,F401
from ofscraper.gui.dialogs import browser_window_login as bwl  # noqa: E402
from ofscraper.utils.auth.utils import browser_login  # noqa: E402

TOKEN = "T" * 80
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"
OF_LOGIN = {
    "sess": "a-session-value", "auth_id": "42", "auth_uid": "", "user_agent": UA,
    "x-bc": "an-x-bc-value", "cookies": {"fp": "abc", "st": "def"},
}


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _wait(qapp, condition, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.005)
    return condition()


# --- the login window ----------------------------------------------------------------

def test_a_login_read_from_the_browser_closes_the_window(qapp):
    dialog = bwl.BrowserWindowLoginDialog("Firefox", "onlyfans", log_in=lambda: dict(OF_LOGIN))
    assert _wait(qapp, lambda: dialog.result() == QDialog.DialogCode.Accepted)
    assert dialog.auth == OF_LOGIN


def test_a_window_closed_before_logging_in_says_why_and_stays(qapp):
    def log_in():
        raise browser_login.LoginError("The window was closed before you logged in.")

    dialog = bwl.BrowserWindowLoginDialog("Chrome", "onlyfans", log_in=log_in)
    assert _wait(qapp, lambda: dialog.cancel_btn.text() == "Close")
    assert dialog.auth is None
    assert "closed before you logged in" in dialog.status.text()
    assert dialog.result() != QDialog.DialogCode.Accepted


def test_an_unexpected_error_gets_a_plain_message(qapp):
    def log_in():
        raise KeyError("token")

    dialog = bwl.BrowserWindowLoginDialog("Brave", "fansly", log_in=log_in)
    assert _wait(qapp, lambda: dialog.cancel_btn.text() == "Close")
    assert dialog.status.text() == "The login couldn't be read from Brave."


def test_cancel_ends_the_browser_and_drops_the_login(qapp):
    release = threading.Event()
    ended = threading.Event()

    def log_in():
        release.wait(5)
        return dict(OF_LOGIN)

    def end_browsers():
        ended.set()
        release.set()  # the browser ended: log_in returns

    dialog = bwl.BrowserWindowLoginDialog("Chrome", "onlyfans", log_in=log_in, end_browsers=end_browsers)
    dialog.reject()
    assert ended.wait(3)
    _wait(qapp, lambda: not dialog._thread.is_alive())
    qapp.processEvents()
    assert dialog.auth is None
    assert dialog.result() == QDialog.DialogCode.Rejected


def test_cancel_only_ends_browsers_of_a_login(monkeypatch):
    # the login's browsers run with a temporary profile named browser_login.PROFILE...
    seen = []
    monkeypatch.setattr(browser_login, "_end", seen.append)
    bwl._end_login_browsers()
    assert len(seen) == 1 and seen[0].endswith(browser_login.PROFILE)


def test_the_sites_are_upstream_s():
    assert bwl.site("onlyfans") is browser_login.ONLYFANS
    assert bwl.site("fansly") is browser_login.FANSLY


# --- the OnlyFans page -----------------------------------------------------------------

@pytest.fixture
def of_page(qapp, tmp_path, monkeypatch):
    import ofscraper.gui.dialogs.auth_dialog as page_mod
    import ofscraper.utils.paths.common as common_paths

    auth_file = tmp_path / "auth.json"
    auth_file.write_text(json.dumps({**OF_LOGIN, "sess": "old-session-value"}), encoding="utf-8")
    monkeypatch.setattr(common_paths, "get_auth_file", lambda *a, **k: auth_file)
    monkeypatch.setattr(bwl, "browsers", lambda: {"Firefox": "/usr/bin/firefox"})
    tested = []
    monkeypatch.setattr(page_mod.AuthPage, "_test_credentials", lambda self: tested.append(True))
    monkeypatch.setattr(page_mod.QMessageBox, "information", lambda *a, **k: QMessageBox.StandardButton.Ok)
    page = page_mod.AuthPage()
    page.auth_file, page.tested = auth_file, tested
    return page


def _saved(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_onlyfans_login_is_saved_with_its_cookies_and_tested(of_page):
    assert of_page.window_browser_combo.currentText() == "Firefox"
    of_page._apply_window_login({**OF_LOGIN, "cookies": {"fp": "new"}}, "Firefox")
    saved = _saved(of_page.auth_file)
    assert saved["sess"] == "a-session-value" and saved["x-bc"] == "an-x-bc-value"
    assert saved["cookies"] == {"fp": "new"}
    assert of_page.tested == [True]


def test_saving_the_page_keeps_auth_json_s_other_cookies(of_page):
    of_page._inputs["user_agent"].setText(UA + " edited")
    assert of_page._save_auth(quiet=True)
    saved = _saved(of_page.auth_file)
    assert saved["user_agent"].endswith("edited")
    assert saved["cookies"] == {"fp": "abc", "st": "def"}


def test_another_login_method_doesn_t_keep_the_old_session_s_cookies(of_page):
    of_page._apply_browser_credentials({**OF_LOGIN, "sess": "another-session"})
    assert of_page._save_auth(quiet=True)
    assert "cookies" not in _saved(of_page.auth_file)


def test_without_a_browser_the_button_is_off(qapp, tmp_path, monkeypatch):
    import ofscraper.gui.dialogs.auth_dialog as page_mod
    import ofscraper.utils.paths.common as common_paths

    monkeypatch.setattr(common_paths, "get_auth_file", lambda *a, **k: tmp_path / "auth.json")
    monkeypatch.setattr(bwl, "browsers", dict)
    page = page_mod.AuthPage()
    assert not page.window_login_btn.isEnabled()
    assert "No browser" in page.window_login_btn.toolTip()


# --- the Fansly page -------------------------------------------------------------------

def test_the_fansly_login_fills_in_and_saves(qapp, tmp_path, monkeypatch):
    import ofscraper.gui.dialogs.fansly_auth_dialog as page_mod
    import ofscraper.sites.fansly.auth as fansly_auth

    auth_file = tmp_path / "fansly_auth.json"
    auth_file.write_text(json.dumps({"authorization_token": "", "user_agent": ""}))
    monkeypatch.setattr(fansly_auth, "auth_path", lambda: auth_file)
    monkeypatch.setattr(fansly_auth, "_cache", {"path": None, "mtime": None, "auth": None})
    monkeypatch.setattr(bwl, "browsers", lambda: {"Chrome": "/usr/bin/google-chrome"})

    class Done:
        def __init__(self, browser, site_name, parent):
            assert (browser, site_name) == ("Chrome", "fansly")
            self.auth = {"authorization_token": TOKEN, "user_agent": UA}

        def exec(self):
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr(bwl, "BrowserWindowLoginDialog", Done)
    page = page_mod.FanslyAuthPage()
    tested = []
    monkeypatch.setattr(page, "_save_and_test", lambda: tested.append((page.token_input.text(), page.ua_input.text())))
    page._window_login()
    assert tested == [(TOKEN, UA)]
    assert page.browser_btn.text() == "Log in with the built-in browser"
