"""The Tools page: ofscraper's offline tools (3.18.1+) from the GUI."""

import sqlite3

import pytest

from ofscraper.gui.utils import tools_runner as tr

PY = ["python", "-u"]


def _db(folder, name):
    folder.mkdir(parents=True)
    con = sqlite3.connect(folder / "user_data.db")
    con.execute("CREATE TABLE profiles (id INTEGER, user_id INTEGER, username TEXT, first_seen_at TEXT, last_seen_at TEXT)")
    con.execute("INSERT INTO profiles VALUES (1, 1, ?, '2026-01-01', '2026-11-01')", (name,))
    con.commit()
    con.close()
    return folder / "user_data.db"


def test_local_creators_are_named_from_their_database(tmp_path):
    _db(tmp_path / "222", "zoe")
    _db(tmp_path / "111", "Alice")
    (tmp_path / "333").mkdir()
    (tmp_path / "333" / "user_data.db").write_bytes(b"not a database")
    names = [c.name for c in tr.local_creators(tmp_path)]
    assert names == ["333", "Alice", "zoe"]  # the broken file by its folder


def test_doctor_uses_the_tabs_site_config_and_profile():
    cmd = tr.build_command("doctor", python=PY, site="fansly", config="/c/fansly/config.json",
                           profile="main_profile", options=["--online", "--bogus"])
    assert cmd == PY + ["-m", "ofscraper.commands.doctor", "--site", "fansly",
                        "--config", "/c/fansly/config.json", "--profile", "main_profile", "--online"]


def test_a_creator_tool_takes_the_database_or_postgres():
    alice = tr.Creator("alice", "/d/111/user_data.db")
    assert tr.build_command("verify", python=PY, site="onlyfans", creator=alice) == \
        PY + ["-m", "ofscraper.commands.verify", "/d/111/user_data.db"]
    assert tr.build_command("verify", python=PY, site="onlyfans", creator=tr.Creator("alice"),
                            postgres=True, apply=True, options=["--hash"]) == \
        PY + ["-m", "ofscraper.commands.verify", "--postgres", "--creator", "alice",
              "--site", "onlyfans", "--hash", "--apply"]


def test_rename_to_format_reads_the_tabs_config_and_not_postgres():
    alice = tr.Creator("alice", "/d/111/user_data.db")
    cmd = tr.build_command("rename_to_format", python=PY, site="fansly", config="/c/f.json",
                           profile="p", creator=alice)
    assert cmd[-6:] == ["--config", "/c/f.json", "--profile", "p", "--username", "alice"]
    with pytest.raises(ValueError, match="user_data.db files only"):
        tr.build_command("rename_to_format", python=PY, site="fansly", creator=tr.Creator("alice"), postgres=True)


def test_read_only_tools_have_no_apply():
    with pytest.raises(ValueError):
        tr.build_command("doctor", python=PY, site="onlyfans", apply=True)
    assert tr.build_command("creator_names", python=PY, site="onlyfans", data_dir="/d") == \
        PY + ["-m", "ofscraper.commands.creator_names", "--all", "--data-dir", "/d"]


def test_every_tool_is_one_of_ofscrapers():
    import importlib

    for tool in tr.TOOLS:
        assert hasattr(importlib.import_module(f"ofscraper.commands.{tool.id}"), "main")


QtWidgets = pytest.importorskip("PyQt6.QtWidgets")


@pytest.fixture(scope="module")
def qapp():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_apply_waits_for_a_preview(qapp, monkeypatch):
    from ofscraper.gui.pages import tools_page

    monkeypatch.setattr(tools_page.ToolsPage, "_postgres", lambda self: False)
    monkeypatch.setattr(tr, "local_creators", lambda folder: [tr.Creator("alice", "/d/1/user_data.db")])
    page = tools_page.ToolsPage()
    page.refresh_creators()
    page.tool_combo.setCurrentIndex(page.tool_combo.findData("verify"))
    assert page.preview_btn.isEnabled() and not page.apply_btn.isEnabled()
    page._previewed = ("verify", "alice")
    page._update_buttons()
    assert page.apply_btn.isEnabled()
    page._set_scraping(True)
    assert not page.apply_btn.isEnabled()
    page.tool_combo.setCurrentIndex(page.tool_combo.findData("doctor"))
    assert page.apply_btn.isHidden() and page.preview_btn.text() == "Run"
