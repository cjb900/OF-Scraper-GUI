"""ofscraper --gui -u name1,name2: the GUI loads only those creators,
looked up one by one, and not the whole subscription list."""

import contextlib
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import ofscraper.data.api.subscriptions.individual as individual
from ofscraper.gui.utils import model_fetch, startup_creators
from ofscraper.gui.utils.auth_errors import model_load_failure_dialog_text


@pytest.fixture(autouse=True)
def _no_names():
    startup_creators.clear()
    yield
    startup_creators.clear()


@pytest.mark.parametrize(
    "raw, names",
    [
        (None, []),
        ([], []),
        (["creator_a"], ["creator_a"]),
        # -u a,b arrives split; -u "a, b" -u A may not
        (["creator_a", "creator_b"], ["creator_a", "creator_b"]),
        (["creator_a, Creator_B", "creator_a"], ["creator_a", "creator_b"]),
        (["ALL"], []),
        (["creator_a", "ALL"], []),
    ],
)
def test_names_from_the_command_line(raw, names):
    assert startup_creators.capture(SimpleNamespace(usernames=raw)) == names
    assert startup_creators.active() is bool(names)


@pytest.fixture
def onlyfans(monkeypatch):
    """OnlyFans with 3 creators; a fetch of the whole list fails the test."""
    import ofscraper.data.models.utils.retriver as retriver
    from ofscraper.gui import site_context

    creators = {
        "creator_a": {"id": 1, "username": "creator_a"},
        "creator_b": {"id": 2, "username": "creator_b"},
        # renamed: OnlyFans answers the old name with the new one
        "old_name": {"id": 3, "username": "new_name"},
    }
    looked_up = []

    async def profile(c, account):
        looked_up.append(account)
        return creators.get(account)

    async def whole_list():
        raise AssertionError("the whole subscription list was fetched")

    monkeypatch.setattr(individual.profile, "scrape_profile_helper_async", profile)
    session = SimpleNamespace(aget_subscription_session=lambda **k: contextlib.nullcontext())
    monkeypatch.setattr(individual.manager, "Manager", SimpleNamespace(session=session))
    monkeypatch.setattr(individual.progress_utils, "userlist", MagicMock())
    monkeypatch.setattr(retriver, "get_models", whole_list)
    monkeypatch.setattr(site_context, "is_fansly", lambda: False)
    monkeypatch.setattr(model_fetch, "_check_onlyfans_auth", lambda *a: None)
    return looked_up


def _names(dicts):
    return sorted(d["username"] for d in dicts)


def test_only_the_named_creators_load(onlyfans):
    startup_creators.capture(SimpleNamespace(usernames=["creator_a", "creator_b"]))
    out = model_fetch.fetch_subscription_models()
    assert _names(out) == ["creator_a", "creator_b"]
    assert sorted(onlyfans) == ["creator_a", "creator_b"]
    assert startup_creators.unmatched() == []


def test_a_user_list_from_the_areas_page_doesnt_load_the_whole_list(onlyfans):
    startup_creators.capture(SimpleNamespace(usernames=["creator_a"]))
    out = model_fetch.fetch_subscription_models(userlist=["some list"])
    assert _names(out) == ["creator_a"]


def test_a_renamed_creator_loads_under_the_new_name(onlyfans):
    startup_creators.capture(SimpleNamespace(usernames=["old_name"]))
    out = model_fetch.fetch_subscription_models()
    assert _names(out) == ["new_name"]
    assert startup_creators.unmatched() == []


def test_names_not_found_are_reported(onlyfans):
    startup_creators.capture(SimpleNamespace(usernames=["creator_a", "no_such_creator"]))
    out = model_fetch.fetch_subscription_models()
    assert _names(out) == ["creator_a"]
    assert startup_creators.unmatched() == ["no_such_creator"]


def test_none_found_says_so_and_not_check_your_auth(onlyfans):
    startup_creators.capture(SimpleNamespace(usernames=["no_such_creator"]))
    with pytest.raises(Exception) as e:
        model_fetch.fetch_subscription_models()
    main, _detail = model_load_failure_dialog_text(str(e.value))
    assert "no_such_creator" in main
    assert "check your auth" not in main.lower()


def test_after_clear_the_whole_list_loads(onlyfans, monkeypatch):
    import ofscraper.data.models.utils.retriver as retriver

    async def whole_list():
        return [{"id": 9, "username": "creator_z"}]

    monkeypatch.setattr(retriver, "get_models", whole_list)
    startup_creators.capture(SimpleNamespace(usernames=["creator_a"]))
    startup_creators.clear()
    out = model_fetch.fetch_subscription_models()
    assert _names(out) == ["creator_z"]
    assert onlyfans == []


def test_fansly_looks_up_the_named_creators(monkeypatch):
    from ofscraper.gui import site_context
    import ofscraper.sites.fansly.auth as fansly_auth
    from ofscraper.sites.fansly import scrape as fansly_scrape

    asked = {}

    async def get_models(usernames=None, userlists=None, **k):
        asked["usernames"] = usernames
        return [{"id": 5, "username": "SomeCreator"}]

    monkeypatch.setattr(site_context, "is_fansly", lambda: True)
    monkeypatch.setattr(fansly_auth, "problems", lambda *a: [])
    monkeypatch.setattr(fansly_auth, "read_auth", lambda: {})
    monkeypatch.setattr(fansly_auth, "auth_path", lambda: "fansly_auth.json")
    monkeypatch.setattr(fansly_scrape, "get_models", get_models)
    startup_creators.capture(SimpleNamespace(usernames=["somecreator"]))
    out = model_fetch.fetch_subscription_models()
    assert asked["usernames"] == ["somecreator"]
    assert _names(out) == ["SomeCreator"]
    assert startup_creators.unmatched() == []


def test_areas_page_offers_the_whole_list_only_with_named_creators():
    QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from ofscraper.gui.pages.area_selector_page import AreaSelectorPage

    page = AreaSelectorPage(manager=None)
    page._sync_load_all_button()
    assert page.load_all_btn.isHidden()

    startup_creators.capture(SimpleNamespace(usernames=["creator_a"]))
    page._sync_load_all_button()
    assert not page.load_all_btn.isHidden()

    reloads = []
    page._on_reload_models = lambda: reloads.append(True)
    page.load_all_btn.click()
    assert not startup_creators.active()
    assert page.load_all_btn.isHidden()
    assert reloads == [True]
    page.deleteLater()
    app.processEvents()


def test_select_models_ticks_every_named_creator():
    QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from PyQt6.QtCore import Qt

    from ofscraper.classes.of.models import Model
    from ofscraper.gui.pages.area_selector_page import AreaSelectorPage
    from ofscraper.gui.pages.model_selector_page import ModelSelectorPage

    models = [Model({"id": 1, "username": "creator_a"}), Model({"id": 2, "username": "creator_b"})]
    manager = SimpleNamespace(model_manager=SimpleNamespace(all_subs_obj=models))
    stack = QtWidgets.QStackedWidget()
    area = AreaSelectorPage(manager=None)
    pick = ModelSelectorPage(manager=manager)
    stack.addWidget(area)
    stack.addWidget(pick)
    stack.show()
    app.processEvents()

    startup_creators.capture(SimpleNamespace(usernames=["creator_a", "creator_b"]))
    next(iter(area._area_checks.values())).setChecked(True)
    area._on_next()
    assert stack.currentWidget() is pick
    ticked = [
        pick.model_list.item(i).data(Qt.ItemDataRole.UserRole)
        for i in range(pick.model_list.count())
        if pick.model_list.item(i).checkState() == Qt.CheckState.Checked
    ]
    assert sorted(ticked) == ["creator_a", "creator_b"]
    stack.deleteLater()
    app.processEvents()
