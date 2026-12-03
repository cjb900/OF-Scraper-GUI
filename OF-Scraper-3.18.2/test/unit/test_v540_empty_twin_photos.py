"""v540: an empty copy of a photo OnlyFans lists twice in a post counts as
skipped when its twin is downloaded (pevand's imamberhahn report)."""
import asyncio
import inspect
import types

import pytest

from ofscraper.commands.scraper.actions.download.utils import empty_twins as et

pytestmark = pytest.mark.unit

CDN = "https://cdn2.onlyfans.com/files/"
EMPTY = "d/d4/d41/d41d8cd98f00b204e9800998ecf8427e/"


class FakeMedia:
    def __init__(self, mid, post_id, path, succeeded=None, reason=None, post=None):
        self.id = mid
        self.post_id = post_id
        self.url = CDN + path + "?Policy=x&Signature=y"
        self.download_succeeded = succeeded
        self.download_reason = reason
        self.post = post
        self.skipped = False

    def mark_download_skipped(self):
        self.download_succeeded = None
        self.skipped = True


FAIL = "the server sent an empty reply (200), not downloaded"


def test_upload_name_drops_the_number_in_front():
    assert et.upload_name(FakeMedia(1, 9, "r/rc/rcy/rcyy/86721513-IMG-9295.jpg")) == "IMG-9295.jpg"
    assert et.upload_name(FakeMedia(1, 9, EMPTY + "13511959--upload-442464-563DC5D2.jpg")) == (
        "-upload-442464-563DC5D2.jpg"
    )
    m = FakeMedia(1, 9, "x")
    m.url = None
    assert et.upload_name(m) is None


def test_only_empty_replies_count():
    assert et.is_empty_failure(FakeMedia(1, 9, "a/1-x.jpg", False, FAIL))
    assert not et.is_empty_failure(FakeMedia(1, 9, "a/1-x.jpg", False, "403 Forbidden"))
    assert not et.is_empty_failure(FakeMedia(1, 9, "a/1-x.jpg", True, FAIL))


def test_twin_downloaded_in_this_run():
    good = FakeMedia(6292097, 990604, "e/er/err/err60ttx/16923535-IMG-9391.jpg", True)
    bad = FakeMedia(6292099, 990604, "0/09/09l/09lzcl4a/16923535-IMG-9391.jpg", False, FAIL)
    assert et.find_twin(bad, [good, bad], set()) == "6292097"


def test_twin_downloaded_before():
    post = types.SimpleNamespace(all_media=[
        FakeMedia(3257651, 504144, "8/88/886/886d2fb6/13511959--upload-1.jpg"),
    ])
    bad = FakeMedia(3257654, 504144, EMPTY + "13511959--upload-1.jpg", False, FAIL, post=post)
    assert et.find_twin(bad, [bad], {"3257651"}) == "3257651"
    assert et.find_twin(bad, [bad], set()) is None  # twin not downloaded: still a failure


def test_no_twin_or_twin_in_another_post():
    lone = FakeMedia(11686370, 1782227, "c/cm/cmo/cmoq/86721513-IMG-9295.jpg", False, FAIL)
    other_post = FakeMedia(1, 555, "a/aa/aaa/aaaa/86721513-IMG-9295.jpg", True)
    other_name = FakeMedia(11686487, 1782227, "9/91/915/9156/91566128-IMG-9315.jpg", True)
    assert et.find_twin(lone, [lone, other_post, other_name], {"1", "11686487"}) is None


def test_a_failed_twin_is_not_a_twin():
    a = FakeMedia(1, 9, "a/1-x.jpg", False, FAIL)
    b = FakeMedia(2, 9, "b/2-x.jpg", False, FAIL)
    assert et.find_twin(a, [a, b], set()) is None and et.find_twin(b, [a, b], set()) is None


def _run_settle(monkeypatch, medialist, downloaded=()):
    import ofscraper.commands.scraper.actions.utils.globals as cg
    import ofscraper.db.operations_.media as media_ops
    import ofscraper.utils.events as events

    marked, emitted = [], []

    async def mark(ele, **kw):
        marked.append((ele.id, kw.get("downloaded"), kw.get("skip_permanent")))

    async def emit(name, **kw):
        emitted.append((name, kw["ele"].id, kw["result"], kw["reason"]))

    monkeypatch.setattr(media_ops, "mark_media_as_downloaded", mark)
    monkeypatch.setattr(events, "emit", emit)
    monkeypatch.setattr(et, "_downloaded_ids", lambda model_id, username: set(downloaded))
    monkeypatch.setattr(cg, "skipped", sum(1 for m in medialist if m.download_succeeded is False), raising=False)
    monkeypatch.setattr(cg, "forced_skipped", 0, raising=False)
    settled = asyncio.run(et.settle(medialist, "creator", 442464))
    return settled, marked, emitted, cg.skipped, cg.forced_skipped


def test_settle_moves_the_empty_copy_from_failed_to_skipped(monkeypatch):
    good = FakeMedia(10, 7, "a/aa/aaa/a1/111-IMG-1.jpg", True)
    bad = FakeMedia(11, 7, EMPTY + "111-IMG-1.jpg", False, FAIL)
    lone = FakeMedia(12, 7, "c/cc/ccc/c1/333-IMG-3.jpg", False, FAIL)
    settled, marked, emitted, failed, skipped = _run_settle(monkeypatch, [good, bad, lone])
    assert [(e.id, twin) for e, twin in settled] == [(11, "10")]
    assert marked == [(11, True, True)]  # a permanent skip, so later runs leave it out
    assert emitted == [("item_finished", 11, "skipped", et.REASON)]
    assert (failed, skipped) == (1, 1)  # the lone photo is still a failure
    assert bad.skipped and bad.download_reason == et.REASON
    assert lone.download_succeeded is False


def test_settle_does_nothing_without_empty_failures(monkeypatch):
    good = FakeMedia(10, 7, "a/aa/aaa/a1/111-IMG-1.jpg", True)
    other = FakeMedia(11, 7, "b/bb/bbb/b1/222-IMG-2.jpg", False, "403 Forbidden")
    settled, marked, emitted, failed, skipped = _run_settle(monkeypatch, [good, other])
    assert settled == [] and marked == [] and emitted == [] and (failed, skipped) == (1, 0)


def test_process_dicts_settles_after_the_downloads():
    from ofscraper.commands.scraper.actions.download import download

    module = inspect.getsource(download)  # process_dicts is wrapped by @run
    src = module[module.index("async def process_dicts"):module.index("HASH_MEDIA_TYPES")]
    i_gather = src.index("await asyncio.gather(*consumers)")
    i_settle = src.index("await empty_twins.settle(medialist, username, model_id)")
    i_return = src.index("common_globals.video_count,")
    assert i_gather < i_settle < i_return
    assert "if not stop.requested.is_set():" in src[i_gather:i_settle + 80]


def test_the_patch_ships_both_files():
    import ast
    import pathlib
    import re

    text = (pathlib.Path(__file__).resolve().parents[2] / "patch_ofscraper_3.18.2_gui.py").read_text(encoding="utf-8")
    files = ast.literal_eval(re.search(r"^FILES = (\[.*\])$", text, re.M).group(1))
    assert "commands/scraper/actions/download/download.py" in files
    assert "commands/scraper/actions/download/utils/empty_twins.py" in files
