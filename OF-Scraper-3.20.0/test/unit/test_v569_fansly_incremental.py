"""v569: GUI Fansly repeat runs stop where the last finished scan began.

The scan-first path (which the GUI uses) gets upstream's Fansly scan marks:
a ScanWatch in sites/fansly/scrape stops paging, and gui/utils/fansly_incremental
writes the marks after every download ran."""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import create_autospec

import pytest

import ofscraper.main.open.load  # noqa: F401
import ofscraper.sites.fansly.incremental as incremental
import ofscraper.sites.fansly.scrape as scrape
import ofscraper.utils.settings as settings
from ofscraper.commands.scraper.actions.download import stop
from ofscraper.gui.utils import fansly_incremental

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from settings_helpers import build_settings  # noqa: E402

MODEL = "100000000000000555"
# five pages, newest first; Fansly ids grow with time
PAGES = [[{"id": str(1000 - 10 * p - i)} for i in range(10)] for p in range(5)]


def _pages(seen):
    async def pages(model_id, username, c=None, post_id=None):
        for page in PAGES:
            seen.append(page)
            yield page

    return pages


@pytest.fixture
def fansly(monkeypatch):
    def use(**overrides):
        s = build_settings(**{"site": "fansly", "actions": ["download"], **overrides})
        monkeypatch.setattr(settings, "get_settings", lambda: s)
        return s

    use()
    yield use
    scrape._watches.clear()
    fansly_incremental._downloaded.clear()


@pytest.fixture
def ele():
    return SimpleNamespace(id=int(MODEL), name="a_creator", model={"fansly": {"subscribed": True}})


# --- the page loop -------------------------------------------------------------------

def test_a_watch_stops_on_the_first_page_an_earlier_run_covered(fansly, monkeypatch):
    seen = []
    monkeypatch.setattr(scrape, "timeline_pages", _pages(seen))
    # the last run's newest post is on page 2: page 2 is all at or below it
    watch = scrape._watches[(MODEL, "Timeline")] = scrape.ScanWatch(incremental.EarlyStop(990, []))
    posts = asyncio.run(scrape.get_timeline_posts(MODEL, "a_creator"))
    assert len(seen) == 2 and len(posts) == 20
    assert (watch.full, watch.finished, watch.newest, watch.oldest) == (False, True, 1000, 981)


def test_media_left_to_download_keeps_the_scan_going(fansly, monkeypatch):
    seen = []
    monkeypatch.setattr(scrape, "timeline_pages", _pages(seen))
    # a post on page 4 still has media to download: the scan goes on to its
    # page, not just to page 2
    scrape._watches[(MODEL, "Timeline")] = scrape.ScanWatch(incremental.EarlyStop(990, [965]))
    asyncio.run(scrape.get_timeline_posts(MODEL, "a_creator"))
    assert len(seen) == 4


def test_without_a_watch_everything_is_scanned(fansly, monkeypatch):
    seen = []
    monkeypatch.setattr(scrape, "timeline_pages", _pages(seen))
    assert len(asyncio.run(scrape.get_timeline_posts(MODEL, "a_creator"))) == 50
    assert len(seen) == 5


def test_a_full_scan_watch_reads_every_page_and_says_so(fansly, monkeypatch):
    seen = []
    monkeypatch.setattr(scrape, "message_pages", _pages(seen))
    watch = scrape._watches[(MODEL, "Messages")] = scrape.ScanWatch(None)
    asyncio.run(scrape.get_messages(MODEL, "a_creator"))
    assert len(seen) == 5
    assert (watch.full, watch.finished, watch.newest, watch.oldest) == (True, True, 1000, 951)


# --- begin and finish ----------------------------------------------------------------

def _early(monkeypatch, value):
    async def early_stop_for(ele, area, now=None):
        return value

    monkeypatch.setattr(incremental, "early_stop_for", early_stop_for)


def test_begin_watches_both_areas_on_fansly(fansly, monkeypatch, ele):
    _early(monkeypatch, incremental.EarlyStop(990, []))
    asyncio.run(fansly_incremental.begin(ele))
    assert set(scrape._watches) == {(MODEL, "Timeline"), (MODEL, "Messages")}


@pytest.mark.parametrize("overrides", [
    {"site": "onlyfans"},
    {"max_post_count": 5},
    {"mediasort": "date"},
    {"post_id": ["1"]},
    {"actions": ["like"]},
])
def test_runs_that_need_everything_get_no_watch(fansly, monkeypatch, ele, overrides):
    _early(monkeypatch, incremental.EarlyStop(990, []))
    fansly(**overrides)
    asyncio.run(fansly_incremental.begin(ele))
    assert scrape._watches == {}


def _watched(ele, full=False):
    for area in fansly_incremental.AREAS:
        w = scrape._watches[(MODEL, area)] = scrape.ScanWatch()
        w.newest, w.oldest, w.full, w.finished = 1000, 981, full, True


def test_marks_are_written_after_every_download_ran(fansly, monkeypatch, ele):
    record = create_autospec(incremental.record, spec_set=True)
    monkeypatch.setattr(incremental, "record", record)
    _watched(ele)
    fansly_incremental.downloaded(ele.id)
    fansly_incremental.finish(ele)
    assert sorted(c.args[1] for c in record.call_args_list) == ["Messages", "Timeline"]
    assert record.call_args_list[0].args[2:] == (1000, False) and record.call_args_list[0].kwargs == {"oldest": 981}
    assert scrape._watches == {}


def test_no_mark_when_the_downloads_didn_t_all_run(fansly, monkeypatch, ele):
    record = create_autospec(incremental.record, spec_set=True)
    monkeypatch.setattr(incremental, "record", record)
    _watched(ele)
    fansly_incremental.finish(ele)
    assert not record.called and scrape._watches == {}


def test_no_mark_when_the_run_was_stopped(fansly, monkeypatch, ele):
    record = create_autospec(incremental.record, spec_set=True)
    monkeypatch.setattr(incremental, "record", record)
    _watched(ele)
    fansly_incremental.downloaded(ele.id)
    stop.requested.set()
    try:
        fansly_incremental.finish(ele)
    finally:
        stop.requested.clear()
    assert not record.called


def test_no_mark_for_a_scan_that_didn_t_finish(fansly, monkeypatch, ele):
    record = create_autospec(incremental.record, spec_set=True)
    monkeypatch.setattr(incremental, "record", record)
    _watched(ele)
    scrape._watches[(MODEL, "Messages")].finished = False
    fansly_incremental.downloaded(ele.id)
    fansly_incremental.finish(ele)
    assert [c.args[1] for c in record.call_args_list] == ["Timeline"]
