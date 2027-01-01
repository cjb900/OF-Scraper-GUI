"""v531: fixes from the review of the docs screenshots (screenshots-v530).

Response Type filter from the table's rows; cart Add / Remove Selected and
Select All; check-mode Review without the last run's daemon, date and
delete options; local post times; Privacy mode for post text, the Welcome
and Fansly auth paths, the PostgreSQL connection and the Zen profile path;
the Auth chip after a failed login check; DEBUG lines and blank lines in the
log panel; test control's screenshot guard; whole-file gui_settings saves.
"""
from __future__ import annotations

import inspect
import json

import pytest

pytestmark = pytest.mark.unit

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")


@pytest.fixture
def qapp():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def privacy(monkeypatch):
    from ofscraper.gui.utils import privacy_mode

    state = {"on": False}
    monkeypatch.setattr(privacy_mode, "is_privacy_mode", lambda: state["on"])
    return state


# --- Response Type filter ----------------------------------------------------------

def test_response_types_come_from_the_rows_and_hide_only_unticked(qapp):
    from ofscraper.gui.widgets.sidebar import FilterSidebar

    bar = FilterSidebar()
    assert bar.resp_checks == {}
    bar.set_response_types(["Timeline", "Messages", "Profile", "messages"])
    assert list(bar.resp_checks) == ["timeline", "messages", "profile"]
    bar.resp_checks["messages"].setChecked(False)
    state = bar.collect_state()
    assert state.validate("responsetype", "Timeline")
    assert not state.validate("responsetype", "Messages")
    # a type the sidebar doesn't list never hides a row (Messages, Walls,
    # renamed types were hidden by any unticked box before)
    assert state.validate("responsetype", "Walls")
    # new rows bring a new type: the unticked one stays unticked
    bar.set_response_types(["Timeline", "Messages", "Profile", "Walls"])
    assert not bar.resp_checks["messages"].isChecked() and bar.resp_checks["walls"].isChecked()
    bar.reset_all()
    assert all(cb.isChecked() for cb in bar.resp_checks.values())


def test_all_ticked_hides_nothing(qapp):
    from ofscraper.gui.widgets.sidebar import FilterSidebar

    bar = FilterSidebar()
    bar.set_response_types(["Timeline"])
    state = bar.collect_state()
    for t in ("Timeline", "Messages", "Purchased", "Labels", ""):
        assert state.validate("responsetype", t)


def test_areas_page_untick_reaches_the_table_when_its_rows_come(qapp):
    from ofscraper.gui.widgets.sidebar import FilterSidebar

    table_bar = FilterSidebar()
    table_bar._resp_pending_unticked = {"pinned"}
    table_bar.set_response_types(["Timeline", "Pinned"])
    assert not table_bar.resp_checks["pinned"].isChecked()


def test_the_table_reports_its_response_types(qapp):
    from ofscraper.gui.widgets.data_table import MediaDataTable

    table = MediaDataTable()
    seen = []
    table.response_types_changed.connect(seen.append)
    table.load_data([{"media_id": 1, "responsetype": "Timeline"}])
    table.append_data([{"media_id": 2, "post_id": 9, "responsetype": "Messages"}])
    table.clear_all()
    assert seen == [["Timeline"], ["Timeline", "Messages"], []]


# --- cart ------------------------------------------------------------------------------

def _cart_table(qapp):
    from ofscraper.gui.widgets.data_table import MediaDataTable

    table = MediaDataTable()
    rows = [
        {"media_id": 1, "post_id": 1, "downloaded": True, "download_cart": "[downloaded]", "responsetype": "Timeline"},
        {"media_id": 2, "post_id": 2, "downloaded": False, "download_cart": "[]", "responsetype": "Timeline"},
    ]
    table.load_data(rows)
    return table


def _cart(table, row):
    from ofscraper.gui.widgets.data_table import COLUMNS

    return table.item(row, COLUMNS.index("Download_Cart")).text()


def test_add_selected_leaves_downloaded_rows_out(qapp):
    table = _cart_table(qapp)
    table.selectAll()
    assert table.add_selected_to_cart() == 1
    assert _cart(table, 0) == "[downloaded]" and _cart(table, 1) == "[added]"


def test_remove_selected_puts_downloaded_back(qapp):
    table = _cart_table(qapp)
    table._set_cart_value(0, "[added]")  # clicked on purpose
    table._set_cart_value(1, "[added]")
    table.selectAll()
    assert table.remove_selected_from_cart() == 2
    assert _cart(table, 0) == "[downloaded]" and _cart(table, 1) == "[]"


def test_select_all_says_how_many(qapp):
    table = _cart_table(qapp)
    assert table.select_all_cart() == 1
    assert table.select_all_cart() == 0


# --- check-mode Review ------------------------------------------------------------------

class _Workflow:
    _CHECK_MODES = {"post_check", "msg_check"}

    def __init__(self, actions, areas=("Timeline", "Labels")):
        self._selected_actions = set(actions)
        self._selected_models = []
        self._selected_areas = list(areas)
        self._selected_mediatypes = []
        self._advanced = {"delete_model_db": True, "delete_downloads": True,
                          "rescrape_all": True, "allow_dupe_downloads": True}
        self._date_range = {"enabled": True, "from_date": "2026-11-15", "to_date": None}
        self._daemon_enabled = True
        self._daemon_interval = 2


def test_a_checks_review_has_no_daemon_date_or_deletes():
    from ofscraper.gui.utils.scrape_confirm import build_summary_from_workflow

    s = build_summary_from_workflow(_Workflow({"post_check"}))
    assert s.check_mode
    assert not (s.daemon_enabled or s.delete_db or s.delete_downloads or s.rescrape_all)
    assert s.date_from is None and s.date_to is None
    assert s.allow_dupes  # still the check's own option


def test_a_scrapes_review_keeps_them():
    from ofscraper.gui.utils.scrape_confirm import build_summary_from_workflow

    s = build_summary_from_workflow(_Workflow({"download"}))
    assert s.daemon_enabled and s.delete_db and s.date_from == "2026-11-15"


def test_fansly_review_says_walls(monkeypatch):
    from ofscraper.gui import site_context
    from ofscraper.gui.utils.scrape_confirm import build_summary_from_workflow

    monkeypatch.setattr(site_context, "current_site", lambda: site_context.FANSLY)
    s = build_summary_from_workflow(_Workflow({"download"}))
    assert s.areas == ["Timeline", "Walls"]


def test_check_args_drop_the_last_runs_daemon_and_dates():
    import ofscraper.gui.utils.workflow as wf

    src = inspect.getsource(wf)
    body = src[src.index("def _set_check_args"):src.index("def _set_check_args") + 2500]
    for line in ("args.before = None", "args.daemon = None", "args.dry_run = False"):
        assert line in body


def test_post_times_are_local():
    import ofscraper.gui.utils.workflow as wf

    src = inspect.getsource(wf)
    assert '.to("local").format("YYYY-MM-DD HH:mm:ss")' in src
    assert 'get(_post_date_raw).format(' not in src
    assert 'arrow.get(posted_at).format(' not in src


# --- Privacy mode ------------------------------------------------------------------------

def test_post_text_is_hidden_in_privacy_mode(qapp, privacy):
    from ofscraper.gui.widgets.data_table import COLUMNS, MediaDataTable

    table = MediaDataTable()
    row = {"media_id": 1, "text": "Hi from Alice", "responsetype": "Timeline"}
    privacy["on"] = True
    table.load_data([row])
    assert table.item(0, COLUMNS.index("Text")).text() == "[Hidden for Privacy]"
    assert table._cell_value_for_export(row, "Text", 0) == "[Hidden for Privacy]"
    privacy["on"] = False
    assert table._cell_value_for_export(row, "Text", 0) == "Hi from Alice"


def test_paths_and_connection_are_masked_in_privacy_mode():
    import ofscraper.gui.dialogs.auth_dialog as auth
    import ofscraper.gui.dialogs.fansly_auth_dialog as fansly
    import ofscraper.gui.dialogs.postgres_creators_panel as pgc
    import ofscraper.gui.dialogs.postgres_panel as pgp
    import ofscraper.gui.dialogs.welcome_dialog as welcome

    assert "display_or_mask(str(plugins))" in inspect.getsource(welcome)
    f = inspect.getsource(fansly)
    assert "def _apply_privacy" in f and "QLineEdit.EchoMode.Password if on" in f
    p = inspect.getsource(pgp)
    assert "MaskedPathFields(self.host_input, self.database_input, self.user_input)" in p
    assert "_where(active)" in p and "_where(saved)" in p
    assert "display_or_mask(pg.describe(url))" in inspect.getsource(pgc)
    a = inspect.getsource(auth)
    assert "src = display_or_mask(src)" in a
    assert 'kind = f" ({_linux_method_label(method)})" if on_linux else ""' in a


# --- Auth chip ----------------------------------------------------------------------------

def test_auth_chip_warns_after_a_login_problem(monkeypatch):
    from ofscraper.gui.utils import health_check as hc

    monkeypatch.setattr(hc, "_saved_auth_chip", lambda: hc.HealthChip("auth", "Auth ✓", "ok", "", "auth"))
    hc.clear_login_problem()
    assert hc._auth_chip().level == "ok"
    msg = "Couldn't check the auth: Couldn't reach onlyfans.com (connection failed)."
    assert hc.is_login_problem(msg)
    assert not hc.is_login_problem("disk full")
    hc.note_login_problem(msg)
    chip = hc._auth_chip()
    assert chip.level == "warn" and "Couldn't reach" in chip.detail
    hc.clear_login_problem()
    assert hc._auth_chip().level == "ok"


# --- log panel -------------------------------------------------------------------------------

def test_log_panel_leaves_out_debug_and_blank_lines():
    from ofscraper.gui.widgets import console_log as cl

    cl.set_verbose(False)
    assert not cl._show_line("DEBUG", "23:32:11 [DEBUG] SessionSleep: Pacing")
    assert not cl._show_line("WARNING", "23:32:11 [WARNING]")
    assert cl._show_line("INFO", "23:32:11 [INFO] Scrape history recorded")
    cl.set_verbose(True)
    assert cl._show_line("DEBUG", "23:32:11 [DEBUG] SessionSleep: Pacing")
    cl.set_verbose(False)


def test_crash_breadcrumbs_stay_off_the_console():
    import ofscraper.gui.utils.crash_diagnostics as cd

    src = inspect.getsource(cd)
    assert 'log.info(msg)' not in src and "log.debug(msg)" in src


def test_post_scrape_wait_says_nothing_without_plugins():
    import ofscraper.gui.utils.workflow as wf

    src = inspect.getsource(wf)
    i = src.index('"Waiting for post-scrape plugins…"')
    assert 'if getattr(_pm, "plugins", None):' in src[i - 300:i]


def test_generator_exit_after_downloads_isnt_a_download_error():
    import ofscraper.gui.utils.workflow as wf

    src = inspect.getsource(wf)
    i = src.index('isinstance(e, RuntimeError) and "GeneratorExit" in str(e)')
    block = src[i:i + 1600]
    assert "_action_done(action)" in block and "log.info(" in block
    assert block.index("_action_done(action)") < block.index("else:")


# --- test control guard ----------------------------------------------------------------------

def test_privacy_placeholder_and_help_text_dont_block_screenshots(qapp):
    from ofscraper.gui.devtools.tools import _privacy_mask, is_secret

    assert _privacy_mask("[Hidden for Privacy]") and not _privacy_mask("abc")
    w = QtWidgets.QLineEdit("{date} {filename}.{ext}")
    w.setToolTip("Must include a uniqueness token: {filename}")
    assert not is_secret(w)
    hook = QtWidgets.QLineEdit("x")
    hook.setObjectName("webhook_input")
    assert is_secret(hook)


# --- layout -----------------------------------------------------------------------------------

def test_text_size_buttons_are_wide_enough():
    import ofscraper.gui.dialogs.about_dialog as about
    import ofscraper.gui.pages.help_page as help_page

    for mod in (about, help_page):
        src = inspect.getsource(mod)
        assert ".setFixedWidth(36)" not in src and "setMinimumWidth(max(48" in src
    assert "def _fit_height" in inspect.getsource(about)


def test_select_models_list_takes_the_spare_height():
    import ofscraper.gui.pages.model_selector_page as msp

    assert "layout.addWidget(splitter, 1)" in inspect.getsource(msp)


# --- gui_settings ----------------------------------------------------------------------------

def test_settings_are_saved_whole(tmp_path, monkeypatch):
    from ofscraper.gui.utils import gui_settings as gs

    path = tmp_path / "gui_settings.json"
    monkeypatch.setattr(gs, "_settings_path", lambda: path)
    assert gs.save_gui_settings({"privacy_mode": True, "theme": "dark"})
    assert json.loads(path.read_text()) == {"privacy_mode": True, "theme": "dark"}
    assert [p.name for p in tmp_path.iterdir()] == ["gui_settings.json"]
    src = inspect.getsource(gs)
    assert "_replace(tmp, p)" in src and "os.replace(tmp, target)" in src


@pytest.mark.parametrize("dark", [True, False])
def test_key_mode_lists_current_row_is_highlighted(qapp, dark):
    # v531 set palette colours, which the style sheet overrode: the current
    # row (manual) stayed dark text on the dark list. v532 paints it.
    from PyQt6.QtCore import QRect
    from PyQt6.QtGui import QColor, QImage, QPainter
    from PyQt6.QtWidgets import QComboBox, QStyle, QStyleOptionViewItem

    from ofscraper.gui import styles
    from ofscraper.gui.dialogs import config_dialog as cd

    styles.set_theme(dark)
    old = qapp.styleSheet()
    qapp.setStyleSheet(styles.get_dark_theme_qss() if dark else styles.get_light_theme_qss())
    try:
        owner = next(getattr(cd, n) for n in dir(cd) if hasattr(getattr(cd, n), "_label_key_modes"))
        combo = QComboBox()
        combo.addItems(["manual", "cdrm"])
        owner._label_key_modes(combo)
        img = QImage(240, 20, QImage.Format.Format_ARGB32)
        img.fill(QColor("black"))
        painter = QPainter(img)
        opt = QStyleOptionViewItem()
        opt.rect = QRect(0, 0, 240, 20)
        opt.state = QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_Enabled
        opt.widget = combo.view()
        combo.itemDelegate().paint(painter, opt, combo.model().index(0, 0))
        painter.end()
        assert img.pixelColor(235, 10).name() == styles.c("blue").lower()
    finally:
        qapp.setStyleSheet(old)
        styles.set_theme(True)
