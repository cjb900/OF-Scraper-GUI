"""The GUI's own per-creator action loop skipped what ofscraper's does after
each action: mark the creator processed and run the after action script.
The --discord SUMMARY message then said "1 creator not finished" for a
creator that finished, and after_action_script never ran from the GUI."""

import inspect

import ofscraper.gui.utils.workflow as wf


def _src():
    return inspect.getsource(wf)


def test_each_finished_action_is_marked_and_its_script_run():
    src = _src()
    i = src.index("def _action_done(action):")
    body = src[i:i + 1600]
    assert ".mark_as_processed(" in body and "username, activity=action" in body
    assert "ACTION_SCRIPTS.get(action)" in body


def test_every_action_path_calls_it():
    src = _src()
    start = src.index("def _action_done(action):")
    end = src.index("return GUIScraperManager")
    loop = src[start:end]
    # no new media, a download, a like, an unlike
    assert loop.count("_action_done(action)") >= 4
