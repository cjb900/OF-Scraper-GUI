"""v566: the Type Folders tab (type_options), and the folder checks shared
with Creator Folders."""

import json

import pytest

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

import ofscraper.main.open.load  # noqa: E402,F401
import ofscraper.utils.config.data as config_data  # noqa: E402
import ofscraper.utils.config.file as config_file  # noqa: E402
from ofscraper.gui.utils import privacy_mode  # noqa: E402
from ofscraper.gui.utils.config_validation import validate_config  # noqa: E402
from ofscraper.gui.widgets.creator_folders import (  # noqa: E402
    CreatorFoldersEditor,
    TypeFoldersEditor,
    type_suggestions,
)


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

def test_two_spellings_of_one_type_are_found(qapp, privacy):
    editor = TypeFoldersEditor()
    editor.set_entries({"post": {"dir_format": "a"}})
    editor.add_row()
    _set(editor, 1, 0, "Timeline")
    assert editor.duplicate_names() == ["timeline"]


def test_types_stay_shown_in_privacy_mode_and_paths_don_t(qapp, privacy):
    privacy(True)
    editor = TypeFoldersEditor()
    entries = {"videos": {"save_location": "/media/videos"}}
    editor.set_entries(entries, privacy=True)
    assert editor.table.item(0, 0).text() == "videos"
    assert editor.table.item(0, 1).text() != "/media/videos"
    assert editor.entries() == entries


def test_the_suggestions_are_names_upstream_uses():
    from ofscraper.utils.config import naming_check as nc

    known = nc.known_type_names(config={})
    assert set(type_suggestions()) <= known
    assert "livestreams" in type_suggestions() and "videos" in type_suggestions()


def test_the_creator_editor_still_masks_names(qapp, privacy):
    privacy(True)
    editor = CreatorFoldersEditor()
    editor.set_entries({"a_creator": {"dir_format": "x"}}, privacy=True)
    assert editor.table.item(0, 0).text() != "a_creator"


# --- validation ----------------------------------------------------------------------

def _base(types=None, creators=None):
    return {
        "file_options": {"save_location": "/tmp/dl", "dir_format": "{model_username}", "file_format": "{filename}.{ext}"},
        "type_options": types or {},
        "creator_options": creators or {},
    }


def _errors(cfg, tab):
    return [f"{i.field}: {i.message}" for i in validate_config(cfg).errors if i.field.startswith(tab)]


@pytest.mark.parametrize("name", ["videos", "Posts", "post", "messages", "stories", "livestreams", "text"])
def test_names_upstream_uses_pass(privacy, name):
    assert _errors(_base(types={name: {"dir_format": "{model_username}/x"}}), "Type Folders") == []


def test_a_type_upstream_never_uses_is_refused(privacy):
    errors = _errors(_base(types={"videoz": {"save_location": "/tmp/v"}}), "Type Folders")
    assert errors and "never be used" in errors[0]


def test_a_type_s_file_format_needs_a_unique_name(privacy):
    assert _errors(_base(types={"images": {"file_format": "{date}.{ext}"}}), "Type Folders")


def test_a_livestream_entry_uses_the_livestream_placeholders(privacy):
    ok = {"livestreams": {"dir_format": "{model_username}/live", "file_format": "{timestamp}.{ext}"}}
    assert _errors(_base(types=ok), "Type Folders") == []
    bad = {"livestreams": {"file_format": "{media_id}.{ext}"}}
    errors = _errors(_base(types=bad), "Type Folders")
    assert errors and "{media_id}" in errors[0]


def test_an_unknown_placeholder_is_refused_for_both(privacy):
    assert _errors(_base(types={"videos": {"dir_format": "{yaer}"}}), "Type Folders")
    errors = _errors(_base(creators={"a_creator": {"dir_format": "{yaer}"}}), "Creator Folders")
    assert errors and "{yaer}" in errors[0]


@pytest.mark.parametrize("name", ["{date}.{ext}", "a creator", "a/creator"])
def test_a_creator_name_that_can_t_be_a_username_is_refused(privacy, name):
    errors = _errors(_base(creators={name: {"dir_format": "{model_username}"}}), "Creator Folders")
    assert errors and "username or account ID" in errors[0]


def test_usernames_and_ids_pass(privacy):
    creators = {"a_creator": {"dir_format": "{model_username}/{year}"}, "123456": {"save_location": "/tmp/x"}}
    assert _errors(_base(creators=creators), "Creator Folders") == []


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


def test_the_page_saves_type_options_upstream_reads(page):
    page.load({"type_options": {"videos": {"save_location": "/media/videos"}}})
    editor = page.type_folders
    assert editor.table.item(0, 0).text() == "videos"
    editor.add_row()
    _set(editor, 1, 0, "stories")
    _set(editor, 1, 2, "{model_username}/stories")
    page._save_config()
    assert page.saved, page.messages
    assert config_data.get_type_options(config=page.saved[-1]) == {
        "videos": {"save_location": "/media/videos"},
        "stories": {"dir_format": "{model_username}/stories"},
    }


def test_both_tabs_save_together(page):
    page.load({
        "type_options": {"videos": {"dir_format": "v"}},
        "creator_options": {"a_creator": {"dir_format": "c"}},
    })
    page._save_config()
    out = page.saved[-1]
    assert out["type_options"] == {"videos": {"dir_format": "v"}}
    assert out["creator_options"] == {"a_creator": {"dir_format": "c"}}


def test_two_spellings_of_one_type_aren_t_saved(page):
    page.load({"type_options": {"post": {"dir_format": "a"}}})
    editor = page.type_folders
    editor.add_row()
    _set(editor, 1, 0, "timeline")
    _set(editor, 1, 2, "b")
    page._save_config()
    assert page.saved == []
    assert page.messages[-1][1] == "Type Folders" and "more than once" in page.messages[-1][2]


# --- the messages ----------------------------------------------------------------------

def test_the_invalid_message_names_the_tabs_to_fix(privacy):
    from ofscraper.gui.utils.config_validation import where_to_fix

    cfg = _base(types={"videoz": {"dir_format": "x"}})
    assert where_to_fix(validate_config(cfg).errors) == "Open Configuration and fix them on the Type Folders tab."
    cfg["file_options"]["file_format"] = "{date}.{ext}"
    cfg["creator_options"] = {"a_creator": {"dir_format": "{yaer}"}}
    assert where_to_fix(validate_config(cfg).errors) == (
        "Open Configuration and fix them on these tabs: File Options, Creator Folders and Type Folders."
    )


def test_a_duplicate_is_named_by_every_spelling(qapp, privacy):
    editor = TypeFoldersEditor()
    editor.set_entries({"post": {"dir_format": "a"}, "timeline": {"dir_format": "b"}, "videos": {"dir_format": "c"}})
    assert editor.duplicate_spellings() == ["post and timeline"]
