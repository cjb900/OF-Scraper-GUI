"""file_options.forbidden_characters: "replace" puts a look-alike in place
of each character a Windows file name can't hold (: ? / and the rest),
instead of removing it. Off ("remove") by default, so names made before stay
as they were. Built from a real config.json, through the real naming code."""

import asyncio
import json
import pathlib

import pytest

import ofscraper.classes.placeholder as placeholder
import ofscraper.utils.config.config as config_
import ofscraper.utils.config.naming_check as naming_check
from ofscraper.classes.of.base import base
from test.test_file_options_values import (  # noqa: F401 (fixtures)
    config_json,
    evening_post,
    names_env,
)

CAPTION = 'Q&A: what? *really* "yes" <3 a|b c\\d e/f;g'


def test_forbidden_characters_are_removed_by_default(config_json):
    assert config_json().forbidden_characters == "remove"
    assert base().file_cleanup(CAPTION) == "Q&A what really yes 3 ab cd efg"


@pytest.mark.parametrize("value", ["replace", "Replace", " REPLACE "])
def test_forbidden_characters_can_be_replaced(config_json, value):
    assert config_json(forbidden_characters=value).forbidden_characters == "replace"
    # look-alikes for < > : " / \ | ? *; ";" (captions only) still goes
    assert base().file_cleanup(CAPTION) == "Q&A： what？ ＊really＊ ＂yes＂ ＜3 a｜b c⧹d e⧸fg"


def test_control_characters_are_still_removed(config_json):
    config_json(forbidden_characters="replace")
    assert base().file_cleanup("a\x00b\x7fc:d") == "abc：d"


@pytest.mark.parametrize("value", ["yes", "", 1, None])
def test_an_unknown_forbidden_characters_value_removes(config_json, value):
    assert config_json(forbidden_characters=value).forbidden_characters == "remove"


@pytest.mark.parametrize(
    "mode,file_name",
    [("remove", "Is it time yes.jpg"), ("replace", "Is it time？ yes：.jpg")],
)
def test_text_in_a_file_name(config_json, names_env, mode, file_name):
    config_json(forbidden_characters=mode, dir_format="x", file_format="{text}.{ext}")
    item = evening_post(text="Is it time? yes:").all_media[0]
    names = placeholder.Placeholders(item, "jpg")
    assert asyncio.run(names.createfilename()) == file_name


def test_date_on_windows_gets_look_alikes(config_json, names_env, monkeypatch):
    monkeypatch.setattr(naming_check, "on_windows", lambda: True)
    config_json(
        forbidden_characters="replace",
        # year and month only: the hour and day depend on the time zone
        date="YYYY/MM [Q:A?]",
        dir_format="{date}",
        file_format="{date}.{ext}",
    )
    names = placeholder.Placeholders(evening_post().all_media[0], "jpg")
    made = pathlib.Path(asyncio.run(names.getmediadir(create=False)))
    # one folder: the "/" is a look-alike, not a separator
    assert made.relative_to(names_env / "data") == pathlib.Path("2024⧸05 Q：A？")
    assert asyncio.run(names.createfilename()) == "2024⧸05 Q：A？.jpg"


def test_date_outside_windows_only_replaces_the_slash(config_json, names_env, monkeypatch):
    monkeypatch.setattr(naming_check, "on_windows", lambda: False)
    config_json(forbidden_characters="replace", date="YYYY/MM [Q:A?]", file_format="{date}.{ext}")
    names = placeholder.Placeholders(evening_post().all_media[0], "jpg")
    # ":" can be in a name there, as before
    assert asyncio.run(names.createfilename()) == "2024⧸05 Q:A?.jpg"


@pytest.mark.parametrize("mode,folder", [("remove", "Q&A 3"), ("replace", "Q&A ＜3")])
def test_label_names(config_json, mode, folder):
    config_json(forbidden_characters=mode)
    assert placeholder.path_safe_label("Q&A <3") == folder


def test_forbidden_characters_is_written_to_the_config(config_json):
    import ofscraper.utils.config.schema as schema

    config_json(forbidden_characters="Replace")
    written = schema.get_current_config_schema(config_.config_file.open_config())
    assert written["file_options"]["forbidden_characters"] == "replace"
    assert schema.get_current_config_schema(False)["file_options"]["forbidden_characters"] == "remove"
