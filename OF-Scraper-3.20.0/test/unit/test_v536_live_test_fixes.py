"""v536: fixes from the live test of v535.

1. Privacy, theme and text size follow between the two running tabs.
2. Add Selected says why nothing was added when only downloaded rows are selected.
3. Test control screenshots show an open non-modal dialog (About), not the main window.
"""
import pytest

pytestmark = pytest.mark.unit


@pytest.fixture
def qapp():
    from PyQt6 import QtWidgets

    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    elif not isinstance(app, QtWidgets.QApplication):
        pytest.skip("a QCoreApplication from another test is already running")
    return app


# --- 1. shared settings ---------------------------------------------------------------------

def test_only_the_shared_keys_are_sent(monkeypatch):
    from ofscraper.gui import site_context

    sent = []
    monkeypatch.setattr(site_context, "send", lambda kind, payload=None: sent.append((kind, payload)))
    site_context.share_setting("privacy_mode", True)
    site_context.share_setting("theme", "light", saved=True)
    site_context.share_setting("verbose_log", True)  # per tab: not shared
    assert sent == [
        ("shared_setting", {"key": "privacy_mode", "value": True}),
        ("shared_setting", {"key": "theme", "value": "light", "saved": True}),
    ]


class _Window:
    """MainWindow's sharing methods on a stand-in (MainWindow needs a whole site)."""

    def __init__(self, privacy=False, dark=True):
        from ofscraper.gui.main_window import MainWindow

        self._privacy_mode = privacy
        self._is_dark = dark
        self.calls = []
        self.shared = []
        self._on_shared_setting = MainWindow._on_shared_setting.__get__(self)
        self._share_setting_real = MainWindow._share_setting.__get__(self)

    def _share_setting(self, key, value, **extra):
        if not getattr(self, "_from_other_tab", False):
            self.shared.append((key, value))

    def _toggle_privacy_mode(self):
        self.calls.append(("privacy", getattr(self, "_from_other_tab", False)))
        self._privacy_mode = not self._privacy_mode
        self._share_setting("privacy_mode", self._privacy_mode)

    def _toggle_theme(self):
        self.calls.append(("theme", self._theme_from_other_tab))

    def _set_gui_font_size(self, size):
        self.calls.append(("font", size))


def test_other_tab_privacy_is_applied_once_and_not_sent_back():
    w = _Window(privacy=False)
    w._on_shared_setting({"key": "privacy_mode", "value": True})
    assert w.calls == [("privacy", True)] and w._privacy_mode is True
    assert w.shared == []  # not echoed to the tab it came from
    w._on_shared_setting({"key": "privacy_mode", "value": True})
    assert len(w.calls) == 1  # same value: nothing to do


def test_other_tab_theme_skips_the_question_and_keeps_saved():
    w = _Window(dark=True)
    w._on_shared_setting({"key": "theme", "value": "light", "saved": True})
    assert w.calls == [("theme", True)]
    w2 = _Window(dark=False)
    w2._on_shared_setting({"key": "theme", "value": "light", "saved": False})
    assert w2.calls == []  # already light


def test_other_tab_text_size(monkeypatch):
    import ofscraper.gui.main_window as mw

    monkeypatch.setattr(mw, "get_gui_font_size", lambda: 13)
    w = _Window()
    w._on_shared_setting({"key": "gui_font_size", "value": 16})
    w._on_shared_setting({"key": "gui_font_size", "value": 13})
    assert w.calls == [("font", 16)]


def test_bad_messages_are_ignored():
    w = _Window()
    w._on_shared_setting(None)
    w._on_shared_setting({"key": "gui_font_size", "value": "x"})
    assert w.calls == [] and not getattr(w, "_from_other_tab", False)


def test_share_setting_stays_quiet_for_a_change_from_the_other_tab(monkeypatch):
    from ofscraper.gui import site_context

    sent = []
    monkeypatch.setattr(site_context, "send", lambda kind, payload=None: sent.append(payload))
    w = _Window()
    w._share_setting_real("gui_font_size", 15)
    w._from_other_tab = True
    w._share_setting_real("gui_font_size", 16)
    assert sent == [{"key": "gui_font_size", "value": 15}]


def test_privacy_from_the_other_tab_is_not_saved_again(monkeypatch):
    from ofscraper.gui.main_window import MainWindow
    from ofscraper.gui.utils import privacy_mode

    seen = []
    monkeypatch.setattr(
        privacy_mode, "set_privacy_mode", lambda on, persist=True, emit=True: seen.append((on, persist))
    )

    class _Btn:
        def setText(self, _t):
            pass

    class W:
        _privacy_mode = False
        _privacy_btn = _Btn()
        _from_other_tab = True
        _share_setting = lambda self, *a, **k: None  # noqa: E731

    w = W()
    MainWindow._toggle_privacy_mode(w)
    assert seen == [(True, False)]
    w._from_other_tab = False
    MainWindow._toggle_privacy_mode(w)
    assert seen[-1] == (False, True)


def test_window_passes_changes_to_the_other_running_tab(qapp):
    from ofscraper.gui import site_context, site_host

    host_cls = site_host._define_classes()[1]

    class Proc:
        def __init__(self):
            self.lines = []

        def write(self, data):
            self.lines.append(data)

    class Tab:
        def __init__(self, label, running=True):
            self.label, self._running, self.process = label, running, Proc()

        def running(self):
            return self._running

        def send(self, data):  # as SiteTab.send (v538)
            self.process.write(data)
            return True

    of, fa, other = Tab("OnlyFans"), Tab("Fansly"), Tab("Stopped", running=False)

    class Host:
        site_tabs = {"onlyfans": of, "fansly": fa, "x": other}

    payload = {"key": "privacy_mode", "value": True}
    host_cls.share_setting(Host(), of, payload)
    assert of.process.lines == [] and other.process.lines == []
    assert fa.process.lines == [site_context.child_message("shared_setting", payload)]


def test_window_restyles_its_tab_bar_for_a_theme_change(qapp):
    from ofscraper.gui import site_host, styles

    host_cls = site_host._define_classes()[1]

    class Host:
        site_tabs = {}

    before = styles.is_dark_theme()
    try:
        host_cls.share_setting(Host(), None, {"key": "theme", "value": "light"})
        assert styles.is_dark_theme() is False
        assert qapp.styleSheet() == styles.get_light_theme_qss()
    finally:
        styles.set_theme(before)
        qapp.setStyleSheet("")


def test_child_listens_for_shared_settings():
    import inspect

    from ofscraper.gui import site_context

    src = inspect.getsource(site_context.install_child_channel)
    assert 'on_message("shared_setting", handler)' in src


# --- 2. Add Selected message ----------------------------------------------------------------

def test_add_selected_explains_downloaded_rows(qapp):
    from ofscraper.gui.pages.table_page import TablePage
    from ofscraper.gui.signals import app_signals

    class Table:
        def __init__(self, selected, added):
            self.selected, self.added = selected, added

        def _selected_row_indexes(self):
            return list(range(self.selected))

        def add_selected_to_cart(self):
            return self.added

    class Page:
        pass

    messages = []
    app_signals.status_message.connect(messages.append)
    try:
        for selected, added in ((2, 0), (0, 0), (3, 1)):
            p = Page()
            p.data_table = Table(selected, added)
            TablePage._on_add_selected_cart(p)
    finally:
        app_signals.status_message.disconnect(messages.append)
    assert messages[0].startswith("Nothing added: the 2 selected row(s) are already downloaded")
    assert messages[1].startswith("Select one or more rows first")
    assert messages[2] == "Added 1 selected row(s) to cart"


# --- 3. test control windows ----------------------------------------------------------------

def test_open_dialog_comes_before_the_main_window(qapp):
    from PyQt6.QtWidgets import QDialog, QMainWindow

    from ofscraper.gui.devtools.tools import GuiTools

    main = QMainWindow()
    main.setWindowTitle("OF-Scraper — test")
    main.show()
    about = QDialog(main)
    about.setWindowTitle("About OF-Scraper")
    about.show()  # not modal, like About
    try:
        qapp.processEvents()
        tools = GuiTools(main, lambda: {})
        wins = tools._windows()
        assert wins.index(about) < wins.index(main)
    finally:
        about.close()
        main.close()
