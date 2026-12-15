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
    assert cmd == PY + ["-m", "ofscraper", "doctor", "--site", "fansly",
                        "--config", "/c/fansly/config.json", "--profile", "main_profile", "--online"]


def test_a_creator_tool_takes_the_database_or_postgres():
    alice = tr.Creator("alice", "/d/111/user_data.db")
    assert tr.build_command("verify", python=PY, site="onlyfans", creator=alice) == \
        PY + ["-m", "ofscraper", "verify", "/d/111/user_data.db"]
    assert tr.build_command("verify", python=PY, site="onlyfans", creator=tr.Creator("alice"),
                            postgres=True, apply=True, options=["--hash"]) == \
        PY + ["-m", "ofscraper", "verify", "--postgres", "--creator", "alice",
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
        PY + ["-m", "ofscraper", "creator_names", "--all", "--data-dir", "/d"]


def test_every_tool_is_one_of_ofscrapers():
    import ofscraper.commands.tools as tools
    import ofscraper.utils.args.main  # noqa: F401  (registers the commands)
    from ofscraper.utils.args.parse.commands.main import program

    options = {o for p in program.params for o in p.opts}
    for tool in tr.TOOLS:
        if tool.flag:
            # a main-program option, such as --list-paid-creators
            assert tool.flag in options
        else:
            assert tool.id in tools.TOOLS


def test_list_paid_creators_runs_the_main_program():
    cmd = tr.build_command(
        "list_paid_creators", python=PY, site="onlyfans", config="/c/config.json", profile="main"
    )
    assert cmd == PY + [
        "-m", "ofscraper", "--list-paid-creators", "--site", "onlyfans", "--no-rich",
        "--config", "/c/config.json", "--profile", "main",
    ]
    with pytest.raises(ValueError):
        tr.build_command("list_paid_creators", python=PY, site="onlyfans", apply=True)


def test_list_paid_creators_is_for_onlyfans_only():
    assert "list_paid_creators" in [t.id for t in tr.tools_for_site("onlyfans")]
    fansly = [t.id for t in tr.tools_for_site("fansly")]
    assert "list_paid_creators" not in fansly and "doctor" in fansly
    with pytest.raises(ValueError):
        tr.build_command("list_paid_creators", python=PY, site="fansly")


def test_a_tool_runs_the_way_the_page_starts_it(tmp_path):
    # "python -m ofscraper.commands.doctor" stopped on a circular import;
    # the page now runs "python -m ofscraper doctor", which works
    import os
    import pathlib
    import subprocess
    import sys

    root = pathlib.Path(__file__).resolve().parents[2]
    cmd = tr.build_command("doctor", python=[sys.executable, "-u"], site="onlyfans")
    env = dict(os.environ, HOME=str(tmp_path), USERPROFILE=str(tmp_path), PYTHONPATH=str(root))
    done = subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=180)
    assert "circular import" not in done.stderr + done.stdout
    assert done.returncode == 0, done.stderr[-2000:]
    assert "PASS" in done.stdout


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


def test_a_dry_runs_copies_are_removed_at_the_end_of_the_run():
    # the table/History reads after dry_run.finish() made a new copy that
    # stayed until the GUI closed
    import inspect

    import ofscraper.gui.utils.workflow as wf

    src = inspect.getsource(wf)
    i = src.index("app_signals.scraping_finished.emit()\n\n                if not self._daemon_enabled:")
    assert "_dr_end.cleanup()" in src[i - 600:i]


@pytest.mark.parametrize("site, shown", [("onlyfans", True), ("fansly", False)])
def test_the_page_lists_the_sites_tools(qapp, monkeypatch, site, shown):
    from ofscraper.gui.pages import tools_page

    monkeypatch.setattr(tools_page, "_site", lambda: site)
    monkeypatch.setattr(tools_page.ToolsPage, "_postgres", lambda self: False)
    monkeypatch.setattr(tr, "local_creators", lambda folder: [])
    page = tools_page.ToolsPage()
    assert (page.tool_combo.findData("list_paid_creators") >= 0) is shown
    if shown:
        page.tool_combo.setCurrentIndex(page.tool_combo.findData("list_paid_creators"))
        # needs no creator and changes nothing: one Run button
        assert page.creator_combo.isHidden() and page.apply_btn.isHidden()
        assert page.preview_btn.text() == "Run" and page.preview_btn.isEnabled()


@pytest.fixture
def area_page(qapp, monkeypatch):
    from ofscraper.gui.pages.area_selector_page import AreaSelectorPage

    return AreaSelectorPage()


def test_dry_run_and_daemon_exclude_each_other(area_page):
    # a daemon of dry runs opened a report window every run
    area_page.daemon_check.setChecked(True)
    area_page.dry_run_check.setChecked(True)
    assert not area_page.daemon_check.isChecked()
    area_page.daemon_check.setChecked(True)
    assert not area_page.dry_run_check.isChecked()


def test_new_scrape_unticks_dry_run(area_page):
    # it stayed ticked after "reset all scrape options", so the next run
    # was a dry run too
    area_page.dry_run_check.setChecked(True)
    area_page.reset_to_defaults()
    assert not area_page.dry_run_check.isChecked()


def test_a_daemon_run_is_never_a_dry_run():
    import inspect

    import ofscraper.gui.utils.workflow as wf

    src = inspect.getsource(wf)
    i = src.index("args.dry_run = (")
    assert "and not self._daemon_enabled" in src[i:i + 200]
