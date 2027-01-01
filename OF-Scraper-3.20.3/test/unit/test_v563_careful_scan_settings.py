"""v563: Careful mode, the full scan interval, Same File Name
(filename_collision), Alert Script, One Log File per Run (rotate_logs) and
Delete Logs After (logs_expire_time) on the Configuration page."""

import json

import pytest

import ofscraper.main.open.load  # noqa: F401
import ofscraper.utils.config.file as config_file
from ofscraper.gui.utils import postgres_setup, scan_env


@pytest.fixture
def env_home(tmp_path, monkeypatch):
    """The GUI's env file and both sites' config.json in a temp folder."""
    for key in scan_env.DEFAULTS:
        monkeypatch.delenv(key, raising=False)
    env_file = tmp_path / "gui_options.env"
    monkeypatch.setattr(scan_env, "env_file_path", lambda: env_file)
    configs = []
    for label in ("OnlyFans", "Fansly"):
        path = tmp_path / label / "config.json"
        path.parent.mkdir()
        path.write_text(json.dumps({"advanced_options": {"env_files": ["/elsewhere/mine.env"]}}))
        configs.append((label, path))
    monkeypatch.setattr(postgres_setup, "config_files", lambda: configs)
    monkeypatch.setattr(config_file, "_cached_config", None, raising=False)
    return env_file, [path for _, path in configs]


def _listed(path):
    return json.loads(path.read_text())["advanced_options"]["env_files"]


# --- the env file --------------------------------------------------------------------

def test_a_changed_value_is_saved_and_listed_for_both_sites(env_home):
    env_file, configs = env_home
    scan_env.save({scan_env.CAREFUL: True, scan_env.FULL_SCAN_DAYS: 7})
    from dotenv import dotenv_values

    found = dotenv_values(env_file)
    # upstream reads it as on (of_env/values/req/api.py), and leaves out the default
    assert found[scan_env.CAREFUL].lower() in ("true", "1")
    assert scan_env.FULL_SCAN_DAYS not in found
    for path in configs:
        assert _listed(path) == ["/elsewhere/mine.env", str(env_file)]
    assert scan_env.current()[scan_env.CAREFUL] is True


def test_the_other_site_s_value_is_kept(env_home):
    env_file, _ = env_home
    scan_env.save({scan_env.FULL_SCAN_DAYS: 3})
    scan_env.save({scan_env.FANSLY_FULL_SCAN_DAYS: 1})
    assert scan_env.saved() == {scan_env.FULL_SCAN_DAYS: 3, scan_env.FANSLY_FULL_SCAN_DAYS: 1}


def test_back_to_the_defaults_deletes_the_file_and_stops_listing_it(env_home):
    env_file, configs = env_home
    scan_env.save({scan_env.CAREFUL: True})
    scan_env.save({scan_env.CAREFUL: False})
    assert not env_file.exists()
    for path in configs:
        assert _listed(path) == ["/elsewhere/mine.env"]
    # saving the defaults again changes nothing
    before = [p.read_text() for p in configs]
    assert scan_env.save({scan_env.CAREFUL: False}) == []
    assert [p.read_text() for p in configs] == before


def test_a_default_is_written_to_outvote_your_own_variable(env_home, monkeypatch):
    env_file, _ = env_home
    monkeypatch.setenv(scan_env.CAREFUL, "1")
    assert scan_env.current()[scan_env.CAREFUL] is True
    scan_env.save({scan_env.CAREFUL: False})
    assert scan_env.saved() == {scan_env.CAREFUL: False}


@pytest.mark.parametrize("raw, days", [("3", 3), ("-4", 0), ("9999", 365), ("soon", 7)])
def test_days_from_the_environment_stay_in_range(env_home, monkeypatch, raw, days):
    monkeypatch.setenv(scan_env.FULL_SCAN_DAYS, raw)
    assert scan_env.current()[scan_env.FULL_SCAN_DAYS] == days


# --- the Configuration page ----------------------------------------------------------

@pytest.fixture
def page(env_home, monkeypatch):
    QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
    import ofscraper.gui.utils.config_validation as config_validation
    import ofscraper.utils.config.config as config_mod
    from ofscraper.gui.dialogs import config_dialog

    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    elif not isinstance(app, QtWidgets.QApplication):
        pytest.skip("a QCoreApplication from another test is already running")
    saved = []
    monkeypatch.setattr(config_file, "write_config", lambda c: saved.append(json.loads(json.dumps(c))))
    monkeypatch.setattr(config_validation, "show_config_validation_dialog", lambda *a, **k: True)
    messages = []

    class Boxes:
        StandardButton = QtWidgets.QMessageBox.StandardButton

        @staticmethod
        def _record(kind):
            def box(parent, title, text, *a, **k):
                messages.append((kind, title, text))
                return QtWidgets.QMessageBox.StandardButton.Ok

            return box

    for kind in ("information", "warning", "critical", "question"):
        setattr(Boxes, kind, staticmethod(Boxes._record(kind)))
    monkeypatch.setattr(config_dialog, "QMessageBox", Boxes)
    p = config_dialog.ConfigPage()

    def load(cfg):
        monkeypatch.setattr(config_mod, "read_config", lambda update=False: cfg)
        monkeypatch.setattr(config_mod, "reset_config_cache", lambda: None)
        p._load_config()

    p.load, p.saved, p.messages, p.env_file = load, saved, messages, env_home[0]
    yield p
    p.deleteLater()


def test_the_four_config_settings_load_and_save(page):
    page.load({
        "file_options": {"filename_collision": "overwrite"},
        "script_options": {"alert_script": "/x/alert.sh"},
        "advanced_options": {"rotate_logs": False, "logs_expire_time": 48},
    })
    w = page._widgets
    assert w["filename_collision"].currentText() == "overwrite"
    assert w["alert_script"].text() == "/x/alert.sh"
    assert not w["rotate_logs"].isChecked()
    assert w["logs_expire_time"].value() == 48
    w["logs_expire_time"].setValue(72)
    page._save_config()
    assert page.saved, page.messages
    out = page.saved[-1]
    assert out["file_options"]["filename_collision"] == "overwrite"
    assert out["script_options"]["alert_script"] == "/x/alert.sh"
    assert out["advanced_options"]["rotate_logs"] is False
    assert out["advanced_options"]["logs_expire_time"] == 72


def test_without_the_keys_the_page_shows_upstream_s_defaults(page):
    page.load({})
    w = page._widgets
    assert w["filename_collision"].currentText() == "media_id"
    assert w["rotate_logs"].isChecked()
    assert w["logs_expire_time"].value() == 0
    page._save_config()
    out = page.saved[-1]
    assert out["script_options"]["alert_script"] is None
    assert out["advanced_options"]["rotate_logs"] is True


def test_careful_mode_is_saved_and_said_to_apply_at_the_next_start(page):
    page.load({})
    assert not page.careful_check.isChecked() and page.full_scan_spin.value() == 7
    page.careful_check.setChecked(True)
    page.full_scan_spin.setValue(2)
    page._save_config()
    assert scan_env.saved()[scan_env.CAREFUL] is True
    assert scan_env.saved()[page._full_scan_key] == 2
    assert "started again" in page.messages[-1][2]


def test_unchanged_careful_settings_write_nothing(page):
    page.load({})
    page._save_config()
    assert not page.env_file.exists()
    assert "started again" not in page.messages[-1][2]


def test_listed_env_files_save_back_as_they_were(page, tmp_path):
    files = [str(tmp_path / "a.env"), str(tmp_path / "b.env")]
    page.load({"advanced_options": {"env_files": files}})
    page._save_config()
    assert page.saved, page.messages
    assert page.saved[-1]["advanced_options"]["env_files"] == files
    page.load(page.saved[-1])
    page._save_config()
    assert page.saved[-1]["advanced_options"]["env_files"] == files


def test_an_env_file_list_saved_as_text_is_repaired(page, tmp_path):
    # v563 and v564 wrote ["['/x/a.env']"] on Save
    good = str(tmp_path / "a.env")
    page.load({"advanced_options": {"env_files": [str([str([good])])]}})
    page._save_config()
    assert page.saved[-1]["advanced_options"]["env_files"] == [good]
