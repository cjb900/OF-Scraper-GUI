"""ofscraper --gui --after 12/1/2026 ...: command-line options set their GUI
controls at launch (over saved settings), and options with no control are
named on the Areas page."""

import sys

sys.argv = sys.argv[:1]

import pytest  # noqa: E402

pytest.importorskip("PyQt6")

import ofscraper.__main__  # noqa: E402,F401
from PyQt6.QtCore import QDate  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ofscraper.gui.utils import cli_prefill  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def launch(monkeypatch):
    """Parse a command line with the program's own parser, make it the run's
    arguments, and capture it as the GUI does at launch."""
    import ofscraper.utils.args.accessors.read as read_args
    import ofscraper.utils.args.main as args_main
    import ofscraper.utils.args.mutators.write as write_args
    import ofscraper.utils.settings as settings

    old = read_args.retriveArgs()

    def _launch(argv):
        monkeypatch.setattr(sys, "argv", ["ofscraper", *argv])
        args = args_main.parse_args()
        settings.update_settings()
        cli_prefill.capture(args)
        return args

    yield _launch
    cli_prefill.clear()
    write_args.setArgs(old)
    settings.update_settings()


@pytest.fixture
def window(qapp, monkeypatch):
    """The three pages, each having restored saved settings that tick every
    area and media type and set other values the command line overrides."""
    from types import SimpleNamespace

    import ofscraper.gui.pages.area_selector_page as area_mod
    from ofscraper.gui.pages.action_page import ActionPage
    from ofscraper.gui.pages.model_selector_page import ModelSelectorPage

    saved = {
        "area_checks": {a: True for a in area_mod.DOWNLOAD_AREAS},
        "media_types": {"Images": True, "Videos": True, "Audios": True},
        "scrape_paid": False,
    }
    monkeypatch.setattr(area_mod, "load_gui_settings", lambda: dict(saved))
    monkeypatch.setattr(area_mod, "save_gui_settings", lambda *a, **k: True)
    return SimpleNamespace(
        action_page=ActionPage(manager=None),
        area_page=area_mod.AreaSelectorPage(manager=None),
        model_page=ModelSelectorPage(manager=None),
    )


def _ticked(checks):
    return {name for name, cb in checks.items() if cb.isChecked()}


def test_after_date_from_the_issue(launch, window):
    launch(["--gui", "--after", "12/1/2026"])
    cli_prefill.apply(window)
    side = window.area_page.filter_sidebar
    assert side.after_enabled.isChecked()
    assert side.min_date.date() == QDate(2026, 12, 1)
    assert side.after_mode_combo.currentText() == "Fixed date"
    assert not side.before_enabled.isChecked()


def test_scrape_options_set_their_controls(launch, window):
    launch(
        [
            "--gui", "-a", "download", "-ul", "vip,close",
            "-o", "timeline,messages", "-mt", "videos",
            "--after", "2026-11-01", "--before", "2026-12-05",
            "-q", "720", "--dry-run", "-sp", "-t", "-ad",
        ]
    )
    cli_prefill.apply(window)
    action, area = window.action_page, window.area_page
    picked = action._button_group.checkedButton()
    assert set(picked.property("actions")) == {"download"}
    # Next uses the chosen action, and the User Lists box shows with it
    assert action._selected_actions == {"download"}
    assert not action._userlist_widget.isHidden()
    assert set(action._userlist_input.text().split(", ")) == {"vip", "close"}
    # saved settings ticked everything: the command line wins
    assert _ticked(area._area_checks) == {"Timeline", "Messages"}
    assert _ticked(area._mediatype_checks) == {"Videos"}
    side = area.filter_sidebar
    assert side.min_date.date() == QDate(2026, 11, 1)
    assert side.before_enabled.isChecked()
    assert side.max_date.date() == QDate(2026, 12, 5)
    assert area.quality_combo.currentText() == "720"
    assert area.dry_run_check.isChecked()
    assert area.scrape_paid_check.isChecked()
    assert area.include_text_check.isChecked()
    assert area.allow_dupes_check.isChecked()


def test_like_only_ticks_the_like_areas(launch, window):
    launch(["--gui", "-a", "like", "-la", "pinned", "-o", "messages"])
    cli_prefill.apply(window)
    picked = window.action_page._button_group.checkedButton()
    assert set(picked.property("actions")) == {"like"}
    assert window.action_page._selected_actions == {"like"}
    assert window.action_page._userlist_widget.isHidden()
    assert _ticked(window.area_page._area_checks) == {"Pinned"}


def test_daemon_options(launch, window):
    launch(["--gui", "-d", "45", "--refresh-users", "-dp"])
    cli_prefill.apply(window)
    area = window.area_page
    assert area.daemon_check.isChecked()
    assert area.daemon_interval.value() == 45
    assert area.daemon_refresh_check.isChecked()
    assert area.daemon_discord_ping_check.isChecked()


def test_select_models_filters(launch, window):
    launch(
        [
            "--gui", "-es", "-rf", "-po", "-fs", "-lo",
            "--current-price-min", "3", "--current-price-max", "10",
            "--sort", "current-price", "--desc",
        ]
    )
    cli_prefill.apply(window)
    page = window.model_page
    assert page.status_combo.currentText() == "Expired Only"
    assert page.renewal_combo.currentText() == "Renewal Off"
    assert page.promo_combo.currentText() == "Has Claimable Promo"
    assert page.free_trial_combo.currentText() == "No Free Trial"
    assert page.last_seen_combo.currentText() == "Visible"
    assert page.price_min.value() == 3
    assert page.price_max.value() == 10
    assert page.sort_combo.currentText() == "Current Price"
    assert page.sort_desc_check.isChecked()


def test_the_loaded_list_uses_the_filters(qapp, launch, window):
    from types import SimpleNamespace

    launch(["--gui", "-ts", "--sort", "current-price", "--desc"])
    cli_prefill.apply(window)
    page = window.model_page

    def creator(name, active, price):
        return SimpleNamespace(name=name, active=active, final_current_price=price)

    loaded = [creator("a", True, 5), creator("b", False, 9), creator("c", True, 8)]
    page.manager = SimpleNamespace(model_manager=SimpleNamespace(all_subs_obj=loaded))
    page.populate_from_manager()
    shown = [page.model_list.item(i).text() for i in range(page.model_list.count())]
    assert [s.split()[0] for s in shown] == ["c", "a"]


def test_no_options_leave_the_saved_settings(launch, window):
    launch(["--gui"])
    assert cli_prefill.apply(window) == []
    from ofscraper.gui.pages.area_selector_page import DOWNLOAD_AREAS

    assert _ticked(window.area_page._area_checks) == set(DOWNLOAD_AREAS)
    assert window.area_page.cli_note_label.isHidden()


def test_options_with_no_control_are_named(launch, window):
    launch(
        ["--gui", "--after", "2026-12-01", "--label", "vip", "-sx", "2GB",
         "--block-ads", "-r", "main_profile"]
    )
    cli_prefill.apply(window)
    note = window.area_page.cli_note_label
    assert not note.isHidden()
    text = note.text()
    assert "--label vip" in text and "-sx 2GB" in text and "--block-ads" in text
    # set on a control, or about starting the program: not in the note
    assert "--after" not in text and "-r" not in text.replace("--", "")
    assert cli_prefill.pass_through_text(privacy=True).endswith(
        "--label, -sx, --block-ads"
    )


def test_3_19_options(launch):
    # --nfo is used for each scrape; --list-paid-creators prints and exits
    # without the GUI, so with it nothing is used and nothing is said
    launch(["--gui", "--nfo", "--list-paid-creators"])
    assert cli_prefill.pass_through() == ["--nfo"]


def test_given_reads_values_as_typed():
    opts = {"-o": ("posts", False), "--dry-run": ("dry_run", True),
            "--after": ("after", False), "-d": ("daemon", False)}
    found = cli_prefill.given(
        ["--gui", "-o", "timeline", "messages", "--dry-run", "--after=2026-12-01", "-d", "-5"],
        opts,
    )
    assert found == [
        ("posts", ["-o", "timeline", "messages"]),
        ("dry_run", ["--dry-run"]),
        ("after", ["--after=2026-12-01"]),
        ("daemon", ["-d", "-5"]),
    ]


@pytest.mark.parametrize("desc, order", [(True, ["d", "b", "a", "e", "c"]), (False, ["c", "e", "a", "b", "d"])])
def test_price_sort_is_numeric_with_free_creators(qapp, window, desc, order):
    """A price of 0 used to turn the sort key into "", and the mix of
    numbers and text fell back to sorting as text (9.99, 9, 50, 19.99, 0)."""
    from types import SimpleNamespace

    from ofscraper.gui.pages.model_selector_page import SORT_OPTIONS

    page = window.model_page
    prices = {"a": 9.99, "b": 19.99, "c": 0, "d": 50, "e": 9}
    loaded = [SimpleNamespace(name=n, active=False, final_current_price=p) for n, p in prices.items()]
    page.manager = SimpleNamespace(model_manager=SimpleNamespace(all_subs_obj=loaded))
    page.populate_from_manager()
    page.sort_combo.setCurrentIndex([k for _, k in SORT_OPTIONS].index("current-price"))
    page.sort_desc_check.setChecked(desc)
    page._apply_filters()
    shown = [page.model_list.item(i).text().split()[0] for i in range(page.model_list.count())]
    assert shown == order


@pytest.mark.parametrize("option, shown", [("only", "Restricted Only"), ("skip", "Not Restricted"), ("any", "All")])
def test_restricted_option_sets_the_filter(launch, window, option, shown):
    # ofscraper 3.20.0's --restricted
    window.model_page.restricted_combo.setCurrentIndex(1)
    launch(["--gui", "--restricted", option])
    assert "restricted" in cli_prefill.apply(window)
    assert window.model_page.restricted_combo.currentText() == shown


@pytest.mark.parametrize("choice, names", [("All", ["a", "b"]), ("Restricted Only", ["b"]), ("Not Restricted", ["a"])])
def test_restricted_filter_uses_the_creators_flag(qapp, window, choice, names):
    from types import SimpleNamespace

    from ofscraper.classes.of.models import Model

    def creator(name, restricted):
        return Model({"id": len(name) + (10 if restricted else 0), "username": name, "isRestricted": restricted})

    page = window.model_page
    page.restricted_combo.setCurrentText(choice)
    loaded = [creator("a", False), creator("b", True)]
    page.manager = SimpleNamespace(model_manager=SimpleNamespace(all_subs_obj=loaded))
    page.populate_from_manager()
    shown = sorted(page.model_list.item(i).text().split()[0] for i in range(page.model_list.count()))
    assert shown == names


@pytest.mark.parametrize("value, index", [("only", 1), ("skip", 2), ("any", 0), ("nonsense", 0)])
def test_restricted_filter_starts_from_the_variable(qapp, monkeypatch, value, index):
    from ofscraper.gui.pages.model_selector_page import ModelSelectorPage

    import ofscraper.utils.of_env.of_env as of_env

    # of_env reads the variables once, at start-up
    real = of_env.getattr
    monkeypatch.setattr(of_env, "getattr", lambda key, *a, **k: value if key == "RESTRICTED_USERS" else real(key, *a, **k))
    page = ModelSelectorPage(manager=None)
    assert page.restricted_combo.currentIndex() == index
