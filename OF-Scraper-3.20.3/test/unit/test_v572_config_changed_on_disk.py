"""Save on the Configuration page used to undo changes made to config.json
after the page loaded it; now it compares and asks. The run summary's
"duplicates" counted a post once more for each area it was found in."""

import copy
import json

import pytest

pytestmark = pytest.mark.unit

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

import ofscraper.gui.utils.config_validation as config_validation  # noqa: E402
import ofscraper.utils.config.config as config_mod  # noqa: E402
import ofscraper.utils.config.file as config_file  # noqa: E402
import ofscraper.utils.settings as run_settings  # noqa: E402
from ofscraper.gui.dialogs import config_dialog  # noqa: E402
from ofscraper.gui.utils import config_merge  # noqa: E402
from ofscraper.gui.utils.workflow import count_reposted_media  # noqa: E402

LOADED = {
    "main_profile": "main_profile",
    "discord_avatars": False,
    "file_options": {"dir_format": "{model_username}", "file_format": "{filename}.{ext}", "textlength": 0},
    "advanced_options": {"temp_dir": None},
    "creator_options": {},
    "type_options": {},
}
IMAGES = {"save_location": "/tmp/x", "dir_format": "{model_username}/images"}


def _now(**changes):
    return {**copy.deepcopy(LOADED), **changes}


# --- comparing -------------------------------------------------------------------

def test_nothing_changed_in_the_file():
    page = _now(main_profile="other")
    assert config_merge.compare(LOADED, _now(), page) == ([], [], [])


def test_an_entry_added_to_the_file_is_asked_about_and_kept():
    now = _now(type_options={"images": IMAGES})
    kept, asked, both = config_merge.compare(LOADED, now, _now())
    assert (kept, asked, both) == ([], [("type_options", "images")], [])
    assert config_merge.take(_now(), now, asked)["type_options"] == {"images": IMAGES}


def test_an_entry_removed_from_the_file_stays_removed():
    loaded = _now(type_options={"images": IMAGES})
    _kept, asked, _both = config_merge.compare(loaded, _now(), copy.deepcopy(loaded))
    assert config_merge.take(loaded, _now(), asked)["type_options"] == {}
    assert loaded["type_options"] == {"images": IMAGES}


def test_a_setting_the_page_does_not_show_is_kept_without_asking():
    kept, asked, _both = config_merge.compare(LOADED, _now(discord_avatars=True), _now())
    assert (kept, asked) == ([("discord_avatars",)], [])


def test_a_setting_changed_in_both_places():
    page = _now(main_profile="from_page")
    _kept, asked, both = config_merge.compare(LOADED, _now(main_profile="from_file"), page)
    assert asked == both == [("main_profile",)]
    # the same change in both places is no question
    assert config_merge.compare(LOADED, page, page) == ([], [], [])


def test_an_empty_box_is_not_a_change_on_the_page():
    page = _now(advanced_options={"temp_dir": ""})
    now = _now(advanced_options={"temp_dir": "/fast"})
    _kept, asked, both = config_merge.compare(LOADED, now, page)
    assert (asked, both) == ([("advanced_options", "temp_dir")], [])


def test_names_hide_creators():
    paths = [("creator_options", "someone"), ("creator_options", "other"), ("type_options", "images")]
    assert config_merge.names(paths) == ["type_options.images", "Creator Folders (2 entries)"]


# --- the page --------------------------------------------------------------------

@pytest.fixture
def page(monkeypatch, tmp_path):
    qapp = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import ofscraper.utils.paths.common as common

    path = tmp_path / "config.json"
    path.write_text(json.dumps(LOADED))
    monkeypatch.setattr(common, "get_config_path", lambda: path)
    monkeypatch.setattr(config_mod, "read_config", lambda update=False: json.loads(path.read_text()))
    monkeypatch.setattr(config_file, "write_config", lambda config: path.write_text(json.dumps(config)))
    monkeypatch.setattr(config_validation, "show_config_validation_dialog", lambda *a, **k: True)
    monkeypatch.setattr(run_settings, "update_settings", lambda: None)
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(config_dialog.QMessageBox, name, staticmethod(lambda *a, **k: None))
    p = config_dialog.ConfigPage()
    p._load_config()
    p.path, p.asked, p.answer = path, [], "keep"

    def ask(asked, both):
        p.asked.append((asked, both))
        return p.answer

    monkeypatch.setattr(p, "_ask_file_changes", ask)
    yield p
    p.deleteLater()
    assert qapp


def _saved(page):
    return json.loads(page.path.read_text())


def test_save_without_changes_to_the_file_does_not_ask(page):
    page._widgets["textlength"].setValue(7)
    page._save_config()
    page._save_config()
    assert page.asked == []
    assert _saved(page)["file_options"]["textlength"] == 7


def test_keep_both_saves_the_page_and_keeps_the_entry(page):
    page.path.write_text(json.dumps(_now(type_options={"images": IMAGES})))
    page._widgets["textlength"].setValue(7)
    page._save_config()
    assert page.asked == [([("type_options", "images")], [])]
    out = _saved(page)
    assert out["type_options"] == {"images": IMAGES}
    assert out["file_options"]["textlength"] == 7
    # the page shows the file's entry after the save, so the next one doesn't ask
    page._save_config()
    assert len(page.asked) == 1
    assert _saved(page)["type_options"] == {"images": IMAGES}


def test_use_this_pages_values(page):
    page.answer = "page"
    page.path.write_text(json.dumps(_now(type_options={"images": IMAGES}, discord_avatars=True)))
    page._save_config()
    out = _saved(page)
    assert out["type_options"] == {}
    assert out["discord_avatars"] is True  # not on the page: never undone


def test_cancel_writes_nothing(page):
    page.answer = "cancel"
    text = json.dumps(_now(type_options={"images": IMAGES}))
    page.path.write_text(text)
    page._save_config()
    assert page.path.read_text() == text


@pytest.mark.parametrize("replace", [True, False])
def test_a_file_that_is_not_json_is_replaced_only_when_told(page, monkeypatch, replace):
    monkeypatch.setattr(page, "_ask_replace_unreadable", lambda: replace)
    page.path.write_text('{"main_profile": ')
    page._save_config()
    if replace:
        assert _saved(page)["main_profile"] == "main_profile"
    else:
        assert page.path.read_text() == '{"main_profile": '


@pytest.mark.parametrize(("press", "expected"), [
    ("Keep both", "keep"), ("Use this page's values", "page"), ("Cancel", "cancel"),
])
def test_the_question(page, monkeypatch, press, expected):
    shown = []

    def fake_exec(box):
        shown.append(box.text())
        button = next(b for b in box.buttons() if b.text().replace("&", "") == press)
        button.click()

    monkeypatch.setattr(config_dialog.QMessageBox, "exec", fake_exec)
    ask = config_dialog.ConfigPage._ask_file_changes
    paths = [("type_options", "images"), ("main_profile",)]
    assert ask(page, paths, paths[1:]) == expected
    assert "type_options.images" in shown[0] and "Changed on this page too" in shown[0]


# --- duplicates ------------------------------------------------------------------

def test_a_post_found_in_two_areas_is_not_a_duplicate():
    rows = [{"media_id": 1, "post_id": 10}, {"media_id": 1, "post_id": "10"}]
    assert count_reposted_media(rows) == 0


def test_media_in_another_post_is():
    # the run that said 79: 345 media, 20 of them in a second post, 59 rows repeated
    rows = [{"media_id": n, "post_id": n} for n in range(345)]
    rows += [{"media_id": n, "post_id": 1000 + n} for n in range(20)]
    rows += rows[:59]
    assert len(rows) == 424
    assert count_reposted_media(rows) == 20
    assert count_reposted_media([{"media_id": None, "post_id": 1}] * 3) == 0
