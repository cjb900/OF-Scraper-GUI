"""A creator's username typed in User Lists (it takes list names) loaded no
creators, and the dialog said "check your auth". It should say no list has
that name, and name the lists there are."""

import contextlib
from types import SimpleNamespace

import pytest

import ofscraper.data.api.subscriptions.lists as lists
from ofscraper.gui.utils import model_fetch
from ofscraper.gui.utils.auth_errors import model_load_failure_dialog_text


@pytest.fixture
def account(monkeypatch):
    """An account with the lists Priority (2 creators) and Purchased (none)."""
    from ofscraper.gui import site_context

    members = {
        "Priority": [{"id": 1, "username": "creator_a"}, {"id": 2, "username": "creator_b"}],
        "Purchased": [],
    }
    state = {"userlist": []}

    async def get_lists(*, strict=False):
        return [{"id": i, "name": n} for i, n in enumerate(members)]

    async def get_list_users(found, *, strict=False):
        return [u for item in found for u in members[item["name"]]]

    monkeypatch.setattr(lists, "get_lists", get_lists)
    monkeypatch.setattr(lists, "get_list_users", get_list_users)
    monkeypatch.setattr(lists.progress_utils, "setup_live", lambda *a, **k: contextlib.nullcontext())
    monkeypatch.setattr(
        lists.settings, "get_settings", lambda: SimpleNamespace(userlist=state["userlist"])
    )
    monkeypatch.setattr(site_context, "is_fansly", lambda: False)
    monkeypatch.setattr(model_fetch, "_check_onlyfans_auth", lambda *a: None)

    def fetch(names):
        state["userlist"] = list(names)
        return model_fetch.fetch_subscription_models(userlist=names)

    return fetch


def _dialog(account, names):
    with pytest.raises(Exception) as e:
        account(names)
    main, _detail = model_load_failure_dialog_text(str(e.value))
    return main


def test_a_list_that_exists_loads_its_creators(account):
    out = account(["priority"])
    assert sorted(d["username"] for d in out) == ["creator_a", "creator_b"]


def test_a_name_that_is_no_list_says_so_and_names_the_lists(account):
    main = _dialog(account, ["some_creator"])
    assert "some_creator" in main
    assert "Priority" in main and "Purchased" in main
    assert "-u" in main
    assert "check your auth" not in main.lower()


def test_only_the_names_that_are_no_list_are_named(account):
    main = _dialog(account, ["purchased", "some_creator"])
    assert "some_creator" in main
    # Purchased is a list (an empty one); it's named only among the lists
    assert main.count("Purchased") == 1


def test_an_empty_list_says_its_empty(account):
    main = _dialog(account, ["purchased"])
    assert "purchased" in main.lower()
    assert "no creators" in main.lower()
    assert "check your auth" not in main.lower()
