"""v534: fixes from the v533 screenshot retakes (screenshots-v533/REPORT.md)."""
from __future__ import annotations

import inspect
import json
import logging

import pytest

pytestmark = pytest.mark.unit

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")


@pytest.fixture
def qapp():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


# --- the tab's channel --------------------------------------------------------------

def test_children_get_a_quit_file(monkeypatch):
    from ofscraper.gui import site_context as sc

    env = sc.child_environment(True, "onlyfans")
    assert env[sc.ENV_QUIT_FILE] == str(sc.quit_file_for("onlyfans"))
    assert sc.ENV_QUIT_FILE not in sc.standalone_environment(env)
    assert sc.quit_file_for("onlyfans") != sc.quit_file_for("fansly")


def test_a_lost_channel_watches_the_quit_file():
    from ofscraper.gui import site_context as sc

    src = inspect.getsource(sc)
    i = src.index("quit_file = os.environ.get(ENV_QUIT_FILE)")
    assert "os.path.exists(quit_file)" in src[i:i + 600]


def test_the_window_leaves_the_quit_file():
    import ofscraper.gui.site_host as sh

    src = inspect.getsource(sh)
    i = src.index("def request_quit(self):")
    assert "quit_file_for(self.site).touch()" in src[i:i + 700]


def test_toast_doesnt_inherit_stdin():
    import ofscraper.gui.app as app

    src = inspect.getsource(app)
    i = src.index('"powershell",')
    assert "stdin=subprocess.DEVNULL" in src[i:i + 600]


# --- log panel -----------------------------------------------------------------------

def test_tracebacks_need_verbose_log():
    from ofscraper.gui.utils.workflow import _GUILogHandler
    from ofscraper.gui.widgets import console_log as cl

    seen = []
    from ofscraper.gui.signals import app_signals

    app_signals.log_message.connect(lambda level, msg: seen.append(level))
    h = _GUILogHandler()
    h.setFormatter(logging.Formatter("%(message)s"))
    rec = logging.LogRecord("shared", logging.DEBUG + 1, __file__, 1, "Traceback ...", None, None)
    h.emit(rec)
    assert seen[-1] == "TRACE"
    cl.set_verbose(False)
    assert not cl._show_line("TRACE", "12:00:00 [TRACEBACK_] Traceback ...")


def test_rich_markup_is_stripped():
    from ofscraper.gui.widgets import console_log as cl

    assert cl._strip_markup("Successfully resolved target: [bold]{model}[/bold] (ID: 1)") == \
        "Successfully resolved target: {model} (ID: 1)"
    assert cl._strip_markup("[Timeline,Messages] [downloaded]") == "[Timeline,Messages] [downloaded]"


def test_crash_diag_start_lines_are_debug():
    import ofscraper.gui.utils.crash_diagnostics as cd

    src = inspect.getsource(cd)
    assert 'log.info(f"[GUI crash diag] faulthandler' not in src
    assert 'log.info("[GUI crash diag] Qt message handler installed")' not in src


def test_item_downloaded_isnt_logged_without_plugins(caplog):
    from ofscraper.plugins import manager

    old = manager.plugin_manager.plugins
    manager.plugin_manager.plugins = []
    try:
        with caplog.at_level(logging.DEBUG, logger="shared"):
            manager._on_item_downloaded(path="My caption 123.jpg")
        assert "on_item_downloaded" not in caplog.text
    finally:
        manager.plugin_manager.plugins = old


# --- Privacy ------------------------------------------------------------------------------

def test_privacy_is_shared_through_the_onlyfans_settings(tmp_path, monkeypatch):
    from ofscraper.gui.utils import gui_settings as gs
    from ofscraper.gui.utils import privacy_mode as pm

    fansly = tmp_path / "fansly" / "gui_settings.json"
    shared = tmp_path / "gui_settings.json"
    fansly.parent.mkdir()
    fansly.write_text(json.dumps({"theme": "dark"}))
    shared.write_text(json.dumps({"theme": "dark", "last_site": "fansly"}))
    monkeypatch.setattr(gs, "_settings_path", lambda: fansly)
    monkeypatch.setattr(pm, "_shared_settings_path", lambda: shared)
    pm._persist(True)
    assert json.loads(fansly.read_text())["privacy_mode"] is True
    assert json.loads(shared.read_text()) == {"theme": "dark", "last_site": "fansly", "privacy_mode": True}
    # the Fansly tab's own file says off: the shared value wins
    fansly.write_text(json.dumps({"privacy_mode": False}))
    assert pm.load_privacy_mode_from_settings() is True


def test_an_unreadable_file_isnt_replaced(tmp_path):
    from ofscraper.gui.utils import gui_settings as gs

    p = tmp_path / "gui_settings.json"
    p.write_text("{broken")
    assert gs.save_settings_file(p, {"privacy_mode": True}) is False
    assert p.read_text() == "{broken"


def test_fansly_signed_in_name_is_masked():
    import ofscraper.gui.dialogs.fansly_auth_dialog as fa

    src = inspect.getsource(fa)
    i = src.index('f"Signed in to Fansly as {name}."')
    assert "mask_username(name)" in src[i - 400:i]


# --- About, Response Type, daemon, table ---------------------------------------------------

def test_about_tip_gets_a_spare_line():
    import ofscraper.gui.dialogs.about_dialog as about

    src = inspect.getsource(about)
    assert "hint.heightForWidth(narrow) + hint.fontMetrics().lineSpacing()" in src
    assert "_hint_fitted" in src


def test_old_response_type_boxes_hide_at_once(qapp):
    from ofscraper.gui.widgets.sidebar import FilterSidebar

    bar = FilterSidebar()
    bar.show()
    bar.set_response_types(["Timeline", "Pinned"])
    old = list(bar.resp_checks.values())
    bar.set_response_types([])
    assert all(not cb.isVisible() for cb in old)
    bar.close()


def test_stop_daemon_is_ready_for_the_next_daemon():
    import ofscraper.gui.pages.table_page as tp

    src = inspect.getsource(tp)
    i = src.index("def _on_daemon_stopped(self):")
    body = src[i:i + 800]
    assert 'setText("Stop Daemon")' in body and "setEnabled(True)" in body


def test_db_rows_follow_the_areas():
    from ofscraper.gui.utils.workflow import _api_types_for_areas

    assert _api_types_for_areas(["Timeline"]) == {"timeline"}
    assert "messages" in _api_types_for_areas(["Purchased"])
    assert _api_types_for_areas(["Walls"]) >= {"timeline"}
    assert _api_types_for_areas([]) is None
    assert _api_types_for_areas(["Something new"]) is None


def test_a_failed_run_doesnt_fill_the_table_from_the_db():
    import ofscraper.gui.utils.workflow as wf

    src = inspect.getsource(wf)
    i = src.index("elif self._last_run_failed and not self._live_rows_emitted:")
    assert "stats_only=True" in src[i:i + 900]


def test_saving_credentials_clears_the_login_problem():
    import ofscraper.gui.widgets.status_strip as ss

    src = inspect.getsource(ss)
    assert "app_signals.auth_updated.connect(self._on_auth_updated)" in src
    assert "health_check.clear_login_problem()" in src


def test_import_results_say_to_save():
    import ofscraper.gui.dialogs.auth_dialog as ad

    assert "Click Save to keep them (they aren't saved yet)." in inspect.getsource(ad)
