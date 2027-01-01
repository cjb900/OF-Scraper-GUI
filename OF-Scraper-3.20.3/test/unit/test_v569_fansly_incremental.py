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


# --- v570: the walls ------------------------------------------------------------------

import ofscraper.data.api.labels as labels_api  # noqa: E402
import ofscraper.sites.fansly.api as fansly_api  # noqa: E402
import ofscraper.utils.cache.cache as cache_mod  # noqa: E402

WALLS = [{"id": "11", "name": "a"}, {"id": "12", "name": "b"}]


@pytest.fixture
def store(monkeypatch):
    """incremental's cache, kept in a dict."""
    data = {}
    fake = create_autospec(cache_mod, spec_set=True)
    fake.get.side_effect = lambda key, default=None: data.get(key, default)
    fake.set.side_effect = lambda key, value, *a, **k: data.__setitem__(key, value)
    monkeypatch.setattr(incremental, "cache", fake)
    return data


@pytest.fixture
def walls_api(monkeypatch):
    """The timeline's first page and the walls' scan, counted."""
    calls = {"first_page": 0, "walls": 0}

    async def timeline_pages(c, account_id, wall_id="", after=None, before=None, report=None):
        calls["first_page"] += 1
        yield [{"id": "1000"}, {"id": "999"}]

    async def get_labels_data(model_id, c=None):
        return [dict(w) for w in WALLS]

    async def get_known_label_posts(labels_, model_id, username):
        return {}

    async def get_posts_for_labels(labels_, model_id, c=None, known=None, track=False):
        calls["walls"] += 1
        for w in labels_:
            labels_api.mark_label_finished(model_id, w["id"])
        return [{**w, "posts": []} for w in labels_]

    monkeypatch.setattr(fansly_api, "timeline_pages", timeline_pages)
    monkeypatch.setattr(labels_api, "get_labels_data", get_labels_data)
    monkeypatch.setattr(labels_api, "get_known_label_posts", get_known_label_posts)
    monkeypatch.setattr(labels_api, "get_posts_for_labels", get_posts_for_labels)
    monkeypatch.setattr(labels_api, "update_check", create_autospec(labels_api.update_check, spec_set=True))
    yield calls
    labels_api.discard_finished_labels(MODEL)


def _get_labels():
    # get_labels is wrapped in @run: outside a loop it runs to its result
    return labels_api.get_labels(MODEL, c=object(), username="a_creator")


def test_the_walls_are_left_out_when_the_timeline_has_nothing_newer(fansly, store, walls_api, ele):
    incremental.record_walls(ele, 1000)
    scrape._watches[(MODEL, "Labels")] = scrape.WallsWatch(ele, incremental.EarlyStop(1000, []))
    assert _get_labels() == []
    assert walls_api == {"first_page": 1, "walls": 0}


def test_a_newer_timeline_post_scans_every_wall_and_says_they_were_scanned(fansly, store, walls_api, ele):
    incremental.record_walls(ele, 990)
    watch = scrape._watches[(MODEL, "Labels")] = scrape.WallsWatch(ele, incremental.EarlyStop(1000, []))
    assert len(_get_labels()) == 2
    assert walls_api["walls"] == 1
    assert (watch.scanned, watch.newest) == (True, 1000)


@pytest.mark.parametrize("timeline", [None, incremental.EarlyStop(1000, [995])])
def test_a_full_or_pending_timeline_scans_the_walls(fansly, store, walls_api, ele, timeline):
    # None: the timeline scans in full; pending: it has media left to download
    incremental.record_walls(ele, 1000)
    scrape._watches[(MODEL, "Labels")] = scrape.WallsWatch(ele, timeline)
    assert len(_get_labels()) == 2


def test_changed_access_scans_the_walls(fansly, store, walls_api, ele):
    incremental.record_walls(ele, 1000)
    ele.model = {"fansly": {"subscribed": False, "following": True}}
    scrape._watches[(MODEL, "Labels")] = scrape.WallsWatch(ele, incremental.EarlyStop(1000, []))
    assert len(_get_labels()) == 2


def test_a_wall_that_didn_t_finish_isn_t_counted_as_scanned(fansly, store, walls_api, ele, monkeypatch):
    async def half(labels_, model_id, c=None, known=None, track=False):
        labels_api.mark_label_finished(model_id, labels_[0]["id"])
        return []

    monkeypatch.setattr(labels_api, "get_posts_for_labels", half)
    watch = scrape._watches[(MODEL, "Labels")] = scrape.WallsWatch(ele, None)
    _get_labels()
    assert watch.scanned is False


def test_without_a_watch_the_walls_are_scanned_without_reading_the_timeline(fansly, store, walls_api):
    assert len(_get_labels()) == 2
    assert walls_api == {"first_page": 0, "walls": 1}


def test_the_walls_mark_is_written_after_every_download_ran(fansly, store, monkeypatch, ele):
    monkeypatch.setattr(incremental, "record", create_autospec(incremental.record, spec_set=True))
    w = scrape._watches[(MODEL, "Labels")] = scrape.WallsWatch(ele)
    w.newest, w.scanned = 1000, True
    fansly_incremental.downloaded(ele.id)
    fansly_incremental.finish(ele)
    assert store[incremental.walls_key(ele.id)]["newest"] == 1000
    assert scrape._watches == {}


@pytest.mark.parametrize("scanned, downloaded", [(False, True), (True, False)])
def test_no_walls_mark_unless_scanned_and_downloaded(fansly, store, monkeypatch, ele, scanned, downloaded):
    w = scrape._watches[(MODEL, "Labels")] = scrape.WallsWatch(ele)
    w.newest, w.scanned = 1000, scanned
    if downloaded:
        fansly_incremental.downloaded(ele.id)
    fansly_incremental.finish(ele)
    assert store == {}


@pytest.mark.parametrize("overrides, expected", [
    ({}, True),
    ({"label": ["a"]}, False),
    ({"posts": ["Labels"]}, False),
    ({"posts": ["Timeline", "Messages"]}, False),
])
def test_which_runs_watch_the_walls(fansly, monkeypatch, ele, overrides, expected):
    _early(monkeypatch, incremental.EarlyStop(990, []))
    fansly(**{"posts": ["Timeline", "Messages", "Labels"], **overrides})
    asyncio.run(fansly_incremental.begin(ele))
    assert ((MODEL, "Labels") in scrape._watches) is expected
