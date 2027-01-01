"""v537: fixes from the v536 test round.

1. A daemon round's table (filled from the database, posts since the last
   run) also lists what the round downloaded from older posts.
2. Export CSV's done message hides the folder in Privacy mode.
3. The Review dialog says when Dry run is on.
4. Import Results names the Zen / Firefox install the profile came from.
"""
import inspect

import arrow
import pytest

pytestmark = pytest.mark.unit


# --- 1. daemon table --------------------------------------------------------------------------

ROWS = [
    {"media_id": 1, "posted_at": "2025-11-21T10:23:46+00:00", "downloaded": 1},  # old, had it
    {"media_id": 2, "posted_at": "2025-12-09T18:46:20+00:00", "downloaded": 1},  # old, got it now
    {"media_id": 3, "posted_at": "2025-12-05T23:51:19+00:00", "downloaded": 0},  # old, locked
    {"media_id": 4, "posted_at": "2026-11-30T12:00:00+00:00", "downloaded": 1},  # new post
    {"media_id": 5, "posted_at": None, "downloaded": 0},  # no date
]


def test_downloaded_since_the_run_started():
    from ofscraper.gui.utils.workflow import _downloaded_since

    assert _downloaded_since(ROWS, {"1"}) == {"2", "4"}
    assert _downloaded_since(ROWS, None) == set()  # unknown before: nothing extra


def test_rows_downloaded_this_run_stay_in_the_table():
    from ofscraper.gui.utils.workflow import _filter_rows_by_date

    since = arrow.get("2026-11-28T15:55:28+00:00")
    kept, skipped = _filter_rows_by_date(ROWS, since, None, keep_ids={"2", "4"})
    assert [r["media_id"] for r in kept] == [2, 4, 5]
    assert skipped == 2
    # without the ids it is the old behaviour: the old post's download is hidden
    kept, _ = _filter_rows_by_date(ROWS, since, None)
    assert [r["media_id"] for r in kept] == [4, 5]


def test_user_date_range_still_applies():
    from ofscraper.gui.utils.workflow import _filter_rows_by_date

    kept, skipped = _filter_rows_by_date(
        ROWS, arrow.get("2025-12-01"), arrow.get("2025-12-31")
    )
    assert [r["media_id"] for r in kept] == [2, 3, 5] and skipped == 2


def test_prerun_snapshot_and_db_load_are_wired():
    from ofscraper.gui.utils import workflow

    src = inspect.getsource(workflow)
    assert 'SELECT media_id FROM medias WHERE downloaded' in src  # SQLite
    assert "self._db_prerun_downloaded[_m_mtime.id] = {" in src  # both stores
    assert src.count("self._db_prerun_downloaded = {}") == 3  # reset with the dates
    sig = inspect.signature(workflow._load_models_from_db)
    assert "per_model_prerun_downloaded" in sig.parameters
    assert 'getattr(self, "_db_prerun_downloaded", {})' in src


# --- 2. Export CSV path -----------------------------------------------------------------------

def test_export_message_hides_the_folder(monkeypatch):
    from ofscraper.gui.pages import table_page
    from ofscraper.gui.utils import privacy_mode

    path = "/home/someone/Downloads/ofscraper_table_1.csv"
    monkeypatch.setattr(privacy_mode, "is_privacy_mode", lambda: False)
    assert table_page._shown_export_path(path) == path
    monkeypatch.setattr(privacy_mode, "is_privacy_mode", lambda: True)
    shown = table_page._shown_export_path(path)
    assert "someone" not in shown and shown.endswith("ofscraper_table_1.csv")
    assert shown.startswith(privacy_mode.PRIVACY_PLACEHOLDER)
    assert "_shown_export_path(path)" in inspect.getsource(table_page.TablePage)


# --- 3. Review dialog -------------------------------------------------------------------------

def test_review_lists_dry_run():
    from ofscraper.gui.utils.scrape_confirm import ScrapeJobSummary, format_summary_html

    html = format_summary_html(ScrapeJobSummary(actions=["download"], dry_run=True))
    assert "Dry run" in html and "nothing is downloaded" in html
    assert "No high-impact" not in html
    assert "Dry run" not in format_summary_html(ScrapeJobSummary(actions=["download"]))


def test_review_dry_run_from_workflow_not_for_checks():
    from ofscraper.gui.utils.scrape_confirm import build_summary_from_workflow

    class W:
        _CHECK_MODES = {"post_check"}
        _advanced = {"dry_run": True}
        _selected_models = []
        _selected_areas = []

    w = W()
    w._selected_actions = {"download"}
    assert build_summary_from_workflow(w).dry_run is True
    w._selected_actions = {"post_check"}
    assert build_summary_from_workflow(w).dry_run is False


def test_review_dry_run_from_the_areas_page():
    from ofscraper.gui.utils import scrape_confirm

    src = inspect.getsource(scrape_confirm.build_summary_from_table_start)
    assert "dry_run_check" in src and "summary.dry_run" in src


# --- 4. install type in Import Results --------------------------------------------------------

@pytest.mark.parametrize(
    "cookies, path, resolved, expected",
    [
        ({"_firefox_install": "snap"}, "/x/.var/app/a/p", "flatpak", "snap"),
        ({"_firefox_flatpak": True}, "", "apt", "flatpak"),
        ({}, "/home/u/.var/app/app.zen_browser.zen/.zen/abc.default", None, "flatpak"),
        ({}, "/home/u/snap/firefox/common/.mozilla/firefox/x", None, "snap"),
        ({}, "/home/u/.zen/abc", "flatpak", "flatpak"),  # what the import found
        ({}, "/home/u/.zen/abc", None, "apt"),
    ],
)
def test_import_results_install_type(cookies, path, resolved, expected):
    from ofscraper.gui.dialogs.auth_dialog import _profile_install_method

    assert _profile_install_method(cookies, path, resolved) == expected


def test_install_type_is_worked_out_before_the_path_is_hidden():
    from ofscraper.gui.dialogs import auth_dialog

    src = inspect.getsource(auth_dialog)
    i_method = src.index("method = _profile_install_method(")
    i_mask = src.index("src = display_or_mask(src)")
    assert i_method < i_mask
    assert '"flatpak" if cookies.get("_firefox_flatpak") else "apt"' not in src
