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


# --- Sync to Stash (3.19.0's stash_sync) -------------------------------------------

STASH = {"url": "http://stash:9999/graphql", "api_key": "secret-key", "path_map": "D:\\OnlyFans=/data\n\n /mnt/a=/b \n"}


def test_stash_sync_for_everyone_reads_the_tabs_data_folder():
    cmd = tr.build_command(
        "stash_sync", python=PY, site="onlyfans", creator=tr.ALL_CREATORS,
        data_dir="/p/.data", fields=STASH, options=["--organized", "--bogus"],
    )
    assert cmd == PY + [
        "-m", "ofscraper", "stash_sync", "/p/.data",
        "--path-map", "D:\\OnlyFans=/data", "--path-map", "/mnt/a=/b", "--organized",
    ]
    # the key and the address go in the environment, never on the command line
    assert "secret-key" not in " ".join(cmd)
    assert tr.tool_environment("stash_sync", STASH) == {
        "STASH_URL": "http://stash:9999/graphql", "STASH_API_KEY": "secret-key",
    }
    assert tr.tool_environment("stash_sync", {"url": " ", "api_key": ""}) == {}


def test_stash_sync_for_one_creator_and_with_postgres():
    alice = tr.Creator("alice", "/p/.data/1/user_data.db")
    assert tr.build_command("stash_sync", python=PY, site="fansly", creator=alice, apply=True) == \
        PY + ["-m", "ofscraper", "stash_sync", "/p/.data/1/user_data.db", "--apply"]
    assert tr.build_command(
        "stash_sync", python=PY, site="fansly", creator=tr.Creator("alice"), postgres=True
    ) == PY + ["-m", "ofscraper", "stash_sync", "--postgres", "--site", "fansly", "--creator", "alice"]
    assert tr.build_command(
        "stash_sync", python=PY, site="onlyfans", creator=tr.ALL_CREATORS, postgres=True
    ) == PY + ["-m", "ofscraper", "stash_sync", "--postgres", "--site", "onlyfans"]
    with pytest.raises(ValueError):
        tr.build_command("stash_sync", python=PY, site="onlyfans", creator=tr.ALL_CREATORS)
    with pytest.raises(ValueError, match="LOCAL=STASH"):
        tr.build_command(
            "stash_sync", python=PY, site="onlyfans", creator=alice, fields={"path_map": "/no/equals"}
        )


def test_stash_sync_commands_parse(tmp_path):
    # every flag the page builds is one stash_sync takes
    import ofscraper.commands.stash_sync as stash_sync

    seen = {}
    real_sync = stash_sync.sync

    def fake_sync(paths, client, **kw):
        seen.update(kw, paths=paths, url=client.url if hasattr(client, "url") else None)
        return {}

    cmd = tr.build_command(
        "stash_sync", python=PY, site="onlyfans", creator=tr.ALL_CREATORS, data_dir=str(tmp_path),
        fields=STASH, options=["--scan", "--organized", "--no-tags"], apply=True,
    )
    stash_sync.sync = fake_sync
    try:
        assert stash_sync.main(cmd[cmd.index("stash_sync") + 1:]) == 0
    finally:
        stash_sync.sync = real_sync
    assert seen["paths"] == [str(tmp_path)] and seen["apply"] and seen["do_scan"]
    assert seen["organized"] and seen["tags"] is False
    assert seen["mappings"] == [("D:\\OnlyFans", "/data"), ("/mnt/a", "/b")]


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


@pytest.fixture
def stash_page(qapp, monkeypatch, tmp_path):
    from ofscraper.gui.pages import tools_page
    from ofscraper.gui.utils import gui_settings

    store = {}
    monkeypatch.setattr(gui_settings, "load_gui_settings", lambda: dict(store))
    monkeypatch.setattr(gui_settings, "save_gui_settings", lambda d, **k: store.update(d) or True)
    monkeypatch.setattr(tools_page.ToolsPage, "_postgres", lambda self: False)
    monkeypatch.setattr(tr, "local_creators", lambda folder: [tr.Creator("alice", "/d/1/user_data.db")])
    page = tools_page.ToolsPage()
    page.refresh_creators()
    page.tool_combo.setCurrentIndex(page.tool_combo.findData("stash_sync"))
    page.store = store
    return page


def test_stash_sync_page_offers_everyone_and_keeps_the_settings(stash_page, monkeypatch):
    page = stash_page
    combo = page.creator_combo
    assert [combo.itemText(i) for i in range(combo.count())] == ["All creators", "alice"]
    # the creator chosen for the last tool stays chosen
    assert page._creator().name == "alice"
    combo.setCurrentIndex(0)
    assert page._creator().everyone
    key = page._field_widgets["api_key"]
    assert key.echoMode() == QtWidgets.QLineEdit.EchoMode.Password
    page._field_widgets["url"].setText("http://stash:9999/graphql")
    key.setText("secret-key")
    page._field_widgets["path_map"].setPlainText("/a=/b")
    page._save_fields()
    assert page.store["tool_fields"]["stash_sync"] == {
        "url": "http://stash:9999/graphql", "api_key": "secret-key", "path_map": "/a=/b",
    }
    # another tool has no creator choice for everyone
    page.tool_combo.setCurrentIndex(page.tool_combo.findData("verify"))
    assert [combo.itemText(i) for i in range(combo.count())] == ["alice"]
    assert not page._field_widgets
    # back again: the saved values are shown
    page.tool_combo.setCurrentIndex(page.tool_combo.findData("stash_sync"))
    assert page._field_widgets["url"].text() == "http://stash:9999/graphql"
    assert page._field_widgets["path_map"].toPlainText() == "/a=/b"


def test_check_my_setup_gets_the_stash_settings(stash_page):
    page = stash_page
    page.store["tool_fields"] = {"stash_sync": {"url": "http://s/graphql", "api_key": "k"}}
    page.tool_combo.setCurrentIndex(page.tool_combo.findData("doctor"))
    assert page._extra_environment() == {"STASH_URL": "http://s/graphql", "STASH_API_KEY": "k"}


@pytest.mark.parametrize(
    "typed, used",
    [
        ("http://localhost:9999", "http://localhost:9999/graphql"),  # as the browser shows it
        ("http://localhost:9999/", "http://localhost:9999/graphql"),
        ("localhost:9999", "http://localhost:9999/graphql"),
        ("http://localhost:9999/graphql", "http://localhost:9999/graphql"),
        ("http://localhost:9999/graphql/", "http://localhost:9999/graphql/"),
        ("https://example.com/stash", "https://example.com/stash/graphql"),  # behind a proxy
        ("https://example.com/stash/graphql", "https://example.com/stash/graphql"),
    ],
)
def test_the_stash_address_gets_its_graphql_path(typed, used):
    # Stash answers its plain address with its web page, which the tool
    # can't read: a traceback from stash_sync, "Expecting value" from doctor
    assert tr.tool_environment("stash_sync", {"url": typed})["STASH_URL"] == used


def test_check_my_setup_reaches_stash_at_the_address_the_browser_shows(monkeypatch):
    import http.server
    import json
    import threading

    from ofscraper.commands import doctor

    class FakeStash(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/graphql":
                body, kind = json.dumps({"data": {"version": {"version": "v0.32.1"}}}), "application/json"
            else:
                body, kind = "<!doctype html><title>Stash</title>", "text/html"
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *a):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeStash)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        typed = f"http://127.0.0.1:{server.server_port}"
        monkeypatch.delenv("STASH_API_KEY", raising=False)
        for key, value in tr.tool_environment("stash_sync", {"url": typed}).items():
            monkeypatch.setenv(key, value)
        report = doctor.Report()
        doctor.check_stash(report)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    assert [(r["status"], r["check"]) for r in report.results] == [(doctor.PASS, "Stash")]
    assert "v0.32.1" in report.results[0]["detail"]


def test_cancel_says_cancelled_not_an_exit_code(stash_page, monkeypatch):
    import sys

    from PyQt6.QtCore import QEventLoop, QTimer

    page = stash_page
    monkeypatch.setattr(page, "_command", lambda apply: [sys.executable, "-c", "import time; time.sleep(30)"])
    page._run(False)
    assert page._process is not None
    page._on_cancel()
    loop = QEventLoop()
    poll = QTimer()
    poll.timeout.connect(lambda: page._process is None and loop.quit())
    poll.start(50)
    QTimer.singleShot(10000, loop.quit)
    loop.exec()
    poll.stop()
    out = page.output.toPlainText()
    assert page._process is None
    assert out.rstrip().endswith("Cancelled.")
    assert "exit code" not in out
    assert not page.apply_btn.isEnabled()  # a cancelled preview isn't one
    # the next run that ends by itself reports as before
    monkeypatch.setattr(page, "_command", lambda apply: [sys.executable, "-c", "raise SystemExit(3)"])
    page._run(False)
    loop = QEventLoop()
    poll = QTimer()
    poll.timeout.connect(lambda: page._process is None and loop.quit())
    poll.start(50)
    QTimer.singleShot(10000, loop.quit)
    loop.exec()
    poll.stop()
    assert page.output.toPlainText().rstrip().endswith("(exit code 3)")
