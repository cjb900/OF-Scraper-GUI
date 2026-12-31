"""v556: Configuration -> Download -> "Download Media in Messages I Sent",
a choice since v557 (only the creator's, the creator's and mine, only mine).

ofscraper skips the media in messages the account sent unless the
environment variable OFSC_FILTER_SELF_MEDIA is False. The patch adds
download_options.filter_self_media to config.json (true unless saved) and a
checkbox for it. The checkbox says what it does, so it is the opposite of
the key: ticked means filter_self_media is false. v557 made it a choice:
"Only mine" is 3.20.0's --self-media-only on every run, saved as the patch's
download_options.self_media_only.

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


# --- only mine (v557): download_options.self_media_only --------------------


def test_only_mine_is_off_unless_saved(config):
    assert config_data.get_self_media_only() is False
    config["download_options"] = {"self_media_only": True}
    assert config_data.get_self_media_only() is True


def test_config_json_gets_the_only_mine_key(config):
    assert schema.get_current_config_schema(config)["download_options"]["self_media_only"] is False
    config["download_options"] = {"self_media_only": True}
    assert schema.get_current_config_schema(config)["download_options"]["self_media_only"] is True


@pytest.mark.parametrize("saved, flag, want", [
    (None, False, False), (True, False, True), (False, True, True), (None, True, True),
])
def test_the_run_takes_only_mine_from_the_config_or_the_option(config, monkeypatch, saved, flag, want):
    import ofscraper.utils.settings as run_settings
    from ofscraper.utils.args.main import AutoDotDict
    from ofscraper.utils.args.parse.commands.main import program

    if saved is not None:
        config["download_options"] = {"self_media_only": saved}
    params, _ = program.main(args=["--self-media-only"] if flag else [],
                             standalone_mode=False, prog_name="OF-Scraper")
    args = AutoDotDict(params)
    args.command = "OF-Scraper"
    monkeypatch.setattr(run_settings.read_args, "retriveArgs", lambda *a, **k: args)
    assert run_settings.merged_settings().self_media_only is want


# --- the choice -------------------------------------------------------------

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

import ofscraper.gui.utils.config_validation as config_validation  # noqa: E402
import ofscraper.utils.config.config as config_mod  # noqa: E402
import ofscraper.utils.settings as run_settings  # noqa: E402
from ofscraper.gui.dialogs import config_dialog  # noqa: E402

LABEL = "Download Media in Messages"
THEIRS, BOTH, MINE = 0, 1, 2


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
    return page._widgets["sent_media"]


def saved_keys(page):
    page._save_config()
    options = page.saved[-1]["download_options"]
    return options["filter_self_media"], options["self_media_only"]


def test_the_choice_is_on_the_download_tab_and_only_theirs_by_default(make_page, monkeypatch):
    page = make_page({})
    form_labels = [w.text() for w in page.findChildren(QtWidgets.QLabel)]
    assert LABEL + ":" in form_labels
    assert box(page).count() == 3
    assert box(page).currentIndex() == THEIRS
    assert "messages you sent" in box(page).toolTip()
    assert box(page).isEnabled() is True
    assert saved_keys(page) == (True, False)


@pytest.mark.parametrize("choice, keys", [(THEIRS, (True, False)), (BOTH, (False, False)), (MINE, (False, True))])
def test_each_choice_saves_both_keys(make_page, monkeypatch, choice, keys):
    page = make_page({})
    box(page).setCurrentIndex(choice)
    assert saved_keys(page) == keys


@pytest.mark.parametrize("stored, choice", [
    ({"filter_self_media": True}, THEIRS),
    ({"filter_self_media": False}, BOTH),
    ({"filter_self_media": False, "self_media_only": True}, MINE),
    # only mine wins: the run downloads only what was sent either way
    ({"filter_self_media": True, "self_media_only": True}, MINE),
])
def test_a_saved_choice_shows_on_the_page(make_page, monkeypatch, stored, choice):
    assert box(make_page({"download_options": stored})).currentIndex() == choice


def test_while_the_variable_is_set_the_choice_says_so_and_keeps_the_saved_one(make_page, monkeypatch):
    # the choice can't change what the run does then, so it isn't offered
    monkeypatch.setenv("OFSC_FILTER_SELF_MEDIA", "False")
    page = make_page({"download_options": {"filter_self_media": True}})
    assert box(page).isEnabled() is False
    assert box(page).currentIndex() == THEIRS
    assert "OFSC_FILTER_SELF_MEDIA is set" in box(page).toolTip()
    assert saved_keys(page) == (True, False)
