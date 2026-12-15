"""n6: after a scrape the run's settings keep the creators it was given, and
the OnlyFans subscription fetch then loaded only those (Select Models listed
1 creator instead of 63)."""

from types import SimpleNamespace

import pytest

from ofscraper.gui.utils import model_fetch


@pytest.fixture
def run_args(monkeypatch):
    import ofscraper.utils.args.accessors.read as read_args
    import ofscraper.utils.args.mutators.write as write_args
    import ofscraper.utils.settings as settings_mod

    state = {"args": SimpleNamespace(usernames=[]), "updates": 0}
    monkeypatch.setattr(read_args, "retriveArgs", lambda: state["args"])
    monkeypatch.setattr(write_args, "setArgs", lambda a: state.__setitem__("args", a))

    def update():
        state["updates"] += 1

    monkeypatch.setattr(settings_mod, "update_settings", update)
    return state


def test_named_creators_are_left_out_during_the_fetch_and_put_back(run_args):
    run_args["args"].usernames = ["melodymarksx"]
    with model_fetch._without_named_creators():
        assert run_args["args"].usernames == []
    assert run_args["args"].usernames == ["melodymarksx"]
    assert run_args["updates"] == 2


def test_names_come_back_when_the_fetch_fails(run_args):
    run_args["args"].usernames = ["a", "b"]
    with pytest.raises(RuntimeError):
        with model_fetch._without_named_creators():
            raise RuntimeError("network")
    assert run_args["args"].usernames == ["a", "b"]


@pytest.mark.parametrize("names", [[], ["ALL"], ["all"]])
def test_no_names_or_all_is_left_as_it_is(run_args, names):
    run_args["args"].usernames = list(names)
    with model_fetch._without_named_creators():
        assert run_args["args"].usernames == names
    assert run_args["updates"] == 0
