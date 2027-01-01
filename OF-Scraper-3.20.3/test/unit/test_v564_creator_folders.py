"""v564: the Creator Folders tab, config.json's creator_options."""

import json

import pytest

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

import ofscraper.main.open.load  # noqa: E402,F401
import ofscraper.utils.config.data as config_data  # noqa: E402
import ofscraper.utils.config.file as config_file  # noqa: E402
from ofscraper.gui.utils import privacy_mode  # noqa: E402
from ofscraper.gui.utils.config_validation import validate_config  # noqa: E402
from ofscraper.gui.widgets.creator_folders import CreatorFoldersEditor  # noqa: E402

ENTRIES = {
    "a_creator": {"dir_format": "{model_username}/{year}", "note": "kept"},
    "123456": {"save_location": "/media/other"},
    "broken": "not an object",
}


@pytest.fixture
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    elif not isinstance(app, QtWidgets.QApplication):
        pytest.skip("a QCoreApplication from another test is already running")
    return app


@pytest.fixture
def privacy(monkeypatch):
    def set_to(on):
        monkeypatch.setattr(privacy_mode, "_enabled", bool(on))

    set_to(False)
    return set_to


def _set(editor, row, column, text):
    editor.table.item(row, column).setText(text)


# --- the editor ------------------------------------------------------------------------

def test_the_entries_come_back_as_they_were(qapp, privacy):
    editor = CreatorFoldersEditor()
    editor.set_entries(ENTRIES)
    assert editor.table.rowCount() == 2  # "broken" isn't shown...
    assert editor.entries() == ENTRIES  # ...but kept, as is the field the GUI doesn't edit


def test_edits_are_saved_and_empty_ones_left_out(qapp, privacy):
    editor = CreatorFoldersEditor()
    editor.set_entries({"123456": {"save_location": "/media/other"}})
    _set(editor, 0, 1, "")  # nothing left for 123456
    editor.add_row()
    _set(editor, 1, 0, "@Another_One")
    _set(editor, 1, 3, "{date}_{media_id}.{ext}")
    editor.add_row()  # a row without a creator
    _set(editor, 2, 2, "{model_username}")
    assert editor.entries() == {"Another_One": {"file_format": "{date}_{media_id}.{ext}"}}


def test_a_creator_listed_twice_is_found(qapp, privacy):
    editor = CreatorFoldersEditor()
    editor.set_entries({"a_creator": {"dir_format": "x"}})
    editor.add_row()
    _set(editor, 1, 0, "A_Creator")
    assert editor.duplicate_names() == ["a_creator"]


def test_privacy_mode_hides_names_and_paths_and_changes_nothing(qapp, privacy):
    privacy(True)
    editor = CreatorFoldersEditor()
    editor.set_entries(ENTRIES, privacy=True)
    shown = [editor.table.item(r, c).text() for r in range(2) for c in (0, 1)]
    assert "a_creator" not in shown and "/media/other" not in shown
    assert not editor.add_btn.isEnabled()
    assert editor.duplicate_names() == []
    assert editor.entries() == ENTRIES


# --- validation ----------------------------------------------------------------------

def _base(**creators):
    return {
        "file_options": {"save_location": "/tmp/dl", "dir_format": "{model_username}", "file_format": "{filename}.{ext}"},
        "creator_options": creators,
    }


def test_a_creator_s_file_format_needs_a_unique_name(privacy):
    result = validate_config(_base(a_creator={"file_format": "{date}.{ext}"}))
    assert any("Creator Folders (a_creator)" in issue.field for issue in result.errors)


def test_a_creator_s_folder_can_t_leave_its_save_location(privacy):
    result = validate_config(_base(a_creator={"save_location": "/tmp/other", "dir_format": "../../etc"}))
    assert any("Directory Format" in issue.message for issue in result.errors)


def test_good_creator_entries_pass(privacy):
    result = validate_config(_base(a_creator={"save_location": "/tmp/other", "dir_format": "{model_username}/{year}"}))
    assert not [i for i in result.errors if "Creator" in i.field]


# --- the Configuration page ----------------------------------------------------------

@pytest.fixture
def page(qapp, privacy, tmp_path, monkeypatch):
    import ofscraper.gui.utils.config_validation as config_validation
    import ofscraper.utils.config.config as config_mod
    from ofscraper.gui.dialogs import config_dialog
    from ofscraper.gui.utils import scan_env

    monkeypatch.setattr(scan_env, "env_file_path", lambda: tmp_path / "gui_options.env")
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

    p.load, p.saved, p.messages = load, saved, messages
    yield p
    p.deleteLater()


def test_the_page_saves_what_upstream_reads(page):
    page.load({"creator_options": {"a_creator": {"dir_format": "{model_username}/{year}"}}})
    editor = page.creator_folders
    assert editor.table.item(0, 0).text() == "a_creator"
    editor.add_row()
    _set(editor, 1, 0, "123456")
    _set(editor, 1, 1, "/media/other")
    page._save_config()
    assert page.saved, page.messages
    written = page.saved[-1]
    assert config_data.get_creator_options(config=written) == {
        "a_creator": {"dir_format": "{model_username}/{year}"},
        "123456": {"save_location": "/media/other"},
    }


def test_no_entries_add_no_key(page):
    page.load({})
    page._save_config()
    assert "creator_options" not in page.saved[-1]


def test_removing_the_last_entry_empties_the_key(page):
    page.load({"creator_options": {"a_creator": {"dir_format": "x"}}})
    page.creator_folders.table.selectRow(0)
    page.creator_folders._remove_selected()
    page._save_config()
    assert page.saved[-1]["creator_options"] == {}


def test_a_creator_listed_twice_isn_t_saved(page):
    page.load({"creator_options": {"a_creator": {"dir_format": "x"}}})
    editor = page.creator_folders
    editor.add_row()
    _set(editor, 1, 0, "A_CREATOR")
    _set(editor, 1, 2, "y")
    page._save_config()
    assert page.saved == []
    assert "more than once" in page.messages[-1][2]


def test_turning_privacy_on_keeps_edits_not_saved_yet(page, privacy):
    page.load({})
    editor = page.creator_folders
    editor.add_row()
    _set(editor, 0, 0, "a_creator")
    _set(editor, 0, 2, "{model_username}/x")
    privacy(True)
    page._on_privacy_mode_changed(True)
    assert editor.table.item(0, 0).text() != "a_creator"
    privacy(False)
    page._on_privacy_mode_changed(False)
    assert editor.entries() == {"a_creator": {"dir_format": "{model_username}/x"}}
