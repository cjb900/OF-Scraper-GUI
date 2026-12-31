"""v556: Configuration -> Download -> "Download Media in Messages I Sent".

ofscraper skips the media in messages the account sent unless the
environment variable OFSC_FILTER_SELF_MEDIA is False. The patch adds
download_options.filter_self_media to config.json (true unless saved) and a
checkbox for it. The checkbox says what it does, so it is the opposite of
the key: ticked means filter_self_media is false.

The variable still decides while it is set, as environment variables do for
ofscraper's other settings. It is read when the run asks, not copied into
config.json, so a config written while it was set doesn't keep it after.
"""

import copy

import pytest

pytestmark = pytest.mark.unit

import ofscraper.filters.media.filters as filters  # noqa: E402
import ofscraper.utils.config.data as config_data  # noqa: E402
import ofscraper.utils.config.file as config_file  # noqa: E402
import ofscraper.utils.config.schema as schema  # noqa: E402
import ofscraper.utils.me as me_util  # noqa: E402
import ofscraper.utils.separate as separate  # noqa: E402
from ofscraper.classes.of.posts import Post  # noqa: E402

MODEL_ID = 1001
MY_ID = 2002


def message(post_id, sender, media_ids):
    item = {
        "id": post_id,
        "text": f"message {post_id}",
        "price": 0,
        "createdAt": "2024-08-01T10:00:00+00:00",
        "fromUser": {"id": sender},
        "media": [
            {
                "id": media_id,
                "type": "photo",
                "canView": True,
                "files": {"full": {"url": f"https://cdn.example/{media_id}.jpg"}},
            }
            for media_id in media_ids
        ],
    }
    return Post(item, MODEL_ID, "a creator", "Messages")


@pytest.fixture
def config(monkeypatch):
    """config.json as the run reads it: a dict the test fills in."""
    stored = {}
    monkeypatch.delenv("FILTER_SELF_MEDIA", raising=False)
    monkeypatch.delenv("OFSC_FILTER_SELF_MEDIA", raising=False)
    monkeypatch.setattr(config_file, "open_config", lambda: stored)
    monkeypatch.setattr(me_util, "get_id", lambda: MY_ID)
    return stored


def sent_off(config):
    config["download_options"] = {"filter_self_media": False}


# --- the setting ----------------------------------------------------------


def test_the_key_defaults_to_skipping(config):
    assert config_data.get_filter_self_media() is True


def test_the_run_follows_the_saved_key(config):
    assert separate.skip_self_media() is True
    sent_off(config)
    assert separate.skip_self_media() is False


@pytest.mark.parametrize("name", ["OFSC_FILTER_SELF_MEDIA", "FILTER_SELF_MEDIA"])
def test_the_environment_variable_decides_while_it_is_set(config, monkeypatch, name):
    monkeypatch.setenv(name, "False")
    assert separate.skip_self_media() is False
    config["download_options"] = {"filter_self_media": True}
    assert separate.skip_self_media() is False
    sent_off(config)
    monkeypatch.setenv(name, "True")
    assert separate.skip_self_media() is True


def test_config_json_gets_the_key_but_not_the_environment(config, monkeypatch):
    assert schema.get_current_config_schema({})["download_options"]["filter_self_media"] is True
    monkeypatch.setenv("OFSC_FILTER_SELF_MEDIA", "False")
    assert schema.get_current_config_schema({})["download_options"]["filter_self_media"] is True
    sent_off(config)
    assert schema.get_current_config_schema(config)["download_options"]["filter_self_media"] is False


# --- what the run downloads ------------------------------------------------


def test_sent_media_is_skipped_by_default(config):
    sent = message(2, MY_ID, [201])
    assert sent.media == []
    mine = message(2, MY_ID, [201]).all_media
    assert filters.seperate_self(mine) == []
    assert separate.seperate_by_self(mine) == []


def test_with_the_key_off_sent_media_is_downloaded(config):
    sent_off(config)
    theirs, sent = message(1, MODEL_ID, [101]), message(2, MY_ID, [201])
    assert [m.id for m in sent.media] == [201]
    media = theirs.media + sent.media
    assert sorted(m.id for m in filters.seperate_self(media)) == [101, 201]
    assert sorted(m.id for m in separate.seperate_by_self(media)) == [101, 201]


def test_the_creators_media_is_kept_either_way(config):
    assert [m.id for m in message(1, MODEL_ID, [101]).media] == [101]
    sent_off(config)
    assert [m.id for m in message(1, MODEL_ID, [101]).media] == [101]


# --- the checkbox -----------------------------------------------------------

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

import ofscraper.gui.utils.config_validation as config_validation  # noqa: E402
import ofscraper.utils.config.config as config_mod  # noqa: E402
import ofscraper.utils.settings as run_settings  # noqa: E402
from ofscraper.gui.dialogs import config_dialog  # noqa: E402

LABEL = "Download Media in Messages I Sent"


@pytest.fixture
def qapp():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def make_page(qapp, monkeypatch):
    pages = []
    monkeypatch.delenv("FILTER_SELF_MEDIA", raising=False)
    monkeypatch.delenv("OFSC_FILTER_SELF_MEDIA", raising=False)

    def make(stored):
        saved = []
        monkeypatch.setattr(config_file, "write_config", lambda c: saved.append(c))
        monkeypatch.setattr(config_validation, "show_config_validation_dialog", lambda *a, **k: True)
        monkeypatch.setattr(run_settings, "update_settings", lambda: None)
        monkeypatch.setattr(config_dialog.QMessageBox, "information", staticmethod(lambda *a, **k: None))
        monkeypatch.setattr(config_dialog.QMessageBox, "warning", staticmethod(lambda *a, **k: None))
        stored = copy.deepcopy(stored)
        monkeypatch.setattr(config_mod, "read_config", lambda update=False: stored)
        page = config_dialog.ConfigPage()
        page._config = stored
        page._load_config()
        page.saved = saved
        pages.append(page)
        return page

    yield make
    for page in pages:
        page.deleteLater()


def box(page):
    return page._widgets["download_sent_media"]


def saved_key(page):
    page._save_config()
    return page.saved[-1]["download_options"]["filter_self_media"]


def test_the_box_is_on_the_download_tab_and_off_by_default(make_page, monkeypatch):
    page = make_page({})
    form_labels = [w.text() for w in page.findChildren(QtWidgets.QLabel)]
    assert LABEL + ":" in form_labels
    assert box(page).isChecked() is False
    assert "messages you sent" in box(page).toolTip()
    assert box(page).isEnabled() is True
    assert saved_key(page) is True


def test_ticking_the_box_saves_the_key_off(make_page, monkeypatch):
    page = make_page({})
    box(page).setChecked(True)
    assert saved_key(page) is False
    box(page).setChecked(False)
    assert saved_key(page) is True


def test_a_saved_choice_shows_on_the_page(make_page, monkeypatch):
    assert box(make_page({"download_options": {"filter_self_media": False}})).isChecked() is True
    assert box(make_page({"download_options": {"filter_self_media": True}})).isChecked() is False


def test_while_the_variable_is_set_the_box_says_so_and_keeps_the_saved_choice(make_page, monkeypatch):
    # the box can't change what the run does then, so it isn't offered
    monkeypatch.setenv("OFSC_FILTER_SELF_MEDIA", "False")
    page = make_page({"download_options": {"filter_self_media": True}})
    assert box(page).isEnabled() is False
    assert box(page).isChecked() is False
    assert "OFSC_FILTER_SELF_MEDIA is set" in box(page).toolTip()
    assert saved_key(page) is True
