"""h12: Back to the first page and Next again left the Areas page on
"Waiting to load models" with Next off, because the models were loaded."""

import pytest

pytest.importorskip("PyQt6.QtWidgets")

from ofscraper.gui.pages.area_selector_page import AreaSelectorPage  # noqa: E402


class _Label:
    def __init__(self):
        self.text = "Waiting to load models..."

    def setText(self, text):
        self.text = text


class _Button:
    def __init__(self):
        self.enabled = False

    def setEnabled(self, on):
        self.enabled = on


class _Page:
    start_pending_model_load = AreaSelectorPage.start_pending_model_load
    _models_loaded_text = AreaSelectorPage._models_loaded_text

    def __init__(self, loaded_for, now):
        self._current_actions = {"download"}
        self._pending_model_load = True
        self._models_loading = False
        self._models_loaded = True
        self._models_loaded_for = loaded_for
        self._loaded_model_count = 3
        self._now = now
        self.model_loading_label = _Label()
        self.next_btn = _Button()
        self.loads = 0

    def _get_active_userlist(self):
        return list(self._now)

    def _start_model_load(self):
        self.loads += 1


def test_same_list_keeps_the_models_and_turns_next_back_on():
    page = _Page(["test"], ["test"])
    page.start_pending_model_load()
    assert page.loads == 0
    assert page.next_btn.enabled
    assert page.model_loading_label.text == "Models loaded: 3"


@pytest.mark.parametrize("now", [[], ["other"]])
def test_another_list_loads_its_creators(now):
    page = _Page(["test"], now)
    page.start_pending_model_load()
    assert page.loads == 1
    assert page._models_loaded is False


def test_a_load_already_running_is_left_alone():
    page = _Page(["test"], [])
    page._models_loading = True
    page.start_pending_model_load()
    assert page.loads == 0


def test_select_models_shows_the_creators_loaded_since():
    # the Select Models list kept the first creators it showed
    from types import SimpleNamespace

    from ofscraper.gui.pages.model_selector_page import ModelSelectorPage

    class _Selector:
        _manager_names = ModelSelectorPage._manager_names

        def __init__(self, shown, loaded):
            self._all_models = {n: object() for n in shown}
            models = [SimpleNamespace(name=n) for n in loaded]
            self.manager = SimpleNamespace(model_manager=SimpleNamespace(all_subs_obj=models))

    page = _Selector(["a", "b", "c"], ["a", "b", "c", "d"])
    assert page._manager_names() != set(page._all_models)
    page = _Selector(["a", "b"], ["b", "a"])
    assert page._manager_names() == set(page._all_models)
    src = __import__("inspect").getsource(ModelSelectorPage.showEvent)
    assert "self._manager_names() != set(self._all_models)" in src


def test_creators_named_with_u_say_so(monkeypatch):
    from types import SimpleNamespace

    from ofscraper.gui.utils import startup_creators

    startup_creators.capture(SimpleNamespace(usernames=["creator_a", "creator_b"]))
    startup_creators.set_unmatched(["creator_b"])
    monkeypatch.setattr(
        "ofscraper.gui.utils.privacy_mode.mask_username", lambda name: name
    )
    try:
        page = _Page(["test"], ["test"])
        page.start_pending_model_load()
        assert page.model_loading_label.text == (
            "Models loaded: 3 (named with -u); not found: creator_b"
        )
    finally:
        startup_creators.clear()
