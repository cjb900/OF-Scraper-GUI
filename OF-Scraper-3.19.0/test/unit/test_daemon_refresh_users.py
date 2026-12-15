"""A GUI daemon scraped the creators chosen at its start on every run, so new
subscriptions were never picked up (3.18.2's --refresh-users didn't reach it).
With the refresh on, the list is read again before each run."""

from types import SimpleNamespace

import pytest

import ofscraper.gui.utils.workflow as workflow_mod
from ofscraper.gui.utils import model_fetch


def M(name):
    return SimpleNamespace(name=name)


@pytest.fixture
def wf(monkeypatch):
    import ofscraper.managers.manager as manager_mod
    import ofscraper.utils.settings as settings_mod

    w = workflow_mod.GUIWorkflow(None)
    state = {"subs": ["a", "b"], "fail": False}

    def fetch(userlist=None, timeout_sec=0):
        if state["fail"]:
            raise RuntimeError("offline")
        return [{"name": n} for n in state["subs"]]

    monkeypatch.setattr(model_fetch, "fetch_subscription_models", fetch)
    monkeypatch.setattr(model_fetch, "dicts_to_models", lambda ds: [M(d["name"]) for d in ds])
    mm = SimpleNamespace(all_subs_dict=None)
    monkeypatch.setattr(manager_mod, "Manager", SimpleNamespace(current_model_manager=mm), raising=False)
    monkeypatch.setattr(settings_mod, "get_settings", lambda: SimpleNamespace(userlist=[]))
    # every subscription passes the filters in these tests
    monkeypatch.setattr(w, "_all_selectable_names", lambda: {n.lower() for n in state["subs"]})
    w._state = state
    return w


def test_all_selected_follows_new_and_ended_subscriptions(wf):
    wf._on_models_select_all(True)
    wf._on_models_selected([M("a"), M("b")])
    assert wf._select_all_models
    wf._state["subs"] = ["b", "c"]  # c is new, a ended
    wf._refresh_daemon_models()
    assert [m.name for m in wf._selected_models] == ["b", "c"]


def test_chosen_creators_stay_minus_ended_ones(wf):
    wf._state["subs"] = ["a", "b", "c"]
    wf._on_models_select_all(False)
    wf._on_models_selected([M("a"), M("b")])
    assert not wf._select_all_models
    wf._state["subs"] = ["b", "c", "d"]
    wf._refresh_daemon_models()
    assert [m.name for m in wf._selected_models] == ["b"]


def test_a_failed_refresh_keeps_the_last_list(wf):
    wf._on_models_selected([M("a"), M("b")])
    wf._state["fail"] = True
    wf._refresh_daemon_models()
    assert [m.name for m in wf._selected_models] == ["a", "b"]


def test_the_daemon_loop_refreshes_only_when_asked():
    import inspect

    src = inspect.getsource(workflow_mod)
    i = src.index("# Re-set args for the next run")
    assert "if self._daemon_refresh_users:\n                    self._refresh_daemon_models()" in src[i - 200:i]


def test_refresh_users_in_the_start_up_arguments_ticks_it():
    import inspect

    import ofscraper.gui.main_window as mw

    src = inspect.getsource(mw)
    assert 'getattr(args, "refresh_users", False)' in src


def test_one_creator_is_not_every_creator(wf):
    # v524: the selection was compared with the model manager, which during
    # a run holds only the creators being scraped, so one creator counted as
    # all of them and the refresh scraped every subscription
    wf._state["subs"] = ["a"]
    wf._on_models_selected([M("a")])  # no "every creator" from the page
    assert not wf._select_all_models
    wf._state["subs"] = ["a", "b", "c"]
    wf._refresh_daemon_models()
    assert [m.name for m in wf._selected_models] == ["a"]


def test_the_pages_say_whether_every_creator_was_chosen():
    import inspect

    import ofscraper.gui.main_window as mw
    import ofscraper.gui.pages.model_selector_page as msp

    assert 'app_signals.models_select_all.emit("all" in usernames)' in inspect.getsource(mw)
    src = inspect.getsource(msp)
    i = src.index("app_signals.models_select_all.emit(")
    assert i < src.index("app_signals.models_selected.emit(selected_models)")
