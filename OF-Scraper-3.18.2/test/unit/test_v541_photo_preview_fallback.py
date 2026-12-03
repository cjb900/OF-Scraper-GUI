"""v541: "Save Preview When Photo Is Gone": a photo whose full-size file is
empty on OnlyFans, with no downloaded copy in its post, is saved as
OnlyFans' smaller preview (named <full name>_preview), when turned on."""
import sys

sys.argv = sys.argv[:1]
import ofscraper.main.open.load  # noqa: E402,F401  (import order, see test_drm_license_url)

import asyncio  # noqa: E402
import inspect  # noqa: E402

import pytest  # noqa: E402

import ofscraper.classes.of.posts as posts_  # noqa: E402
from ofscraper.classes.of.media import Media  # noqa: E402
from ofscraper.commands.scraper.actions.download.utils import empty_twins as et  # noqa: E402

pytestmark = pytest.mark.unit

FULL = "https://cdn2.onlyfans.com/files/c/cm/cmo/cmoquvbg/86721513-IMG-9295.jpg?Policy=a&Signature=b"
PREVIEW = "https://cdn2.onlyfans.com/files/c/cm/cmo/cmoquvbg/preview.jpg?Policy=c&Signature=d"


def _photo(files=None):
    post = posts_.Post({"id": 1782227, "responseType": "post"}, 442464, "creator")
    files = files if files is not None else {"full": {"url": FULL}, "preview": {"url": PREVIEW}}
    return Media({"id": 11686370, "type": "photo", "canView": True, "files": files}, 0, post)


# --- the setting ------------------------------------------------------------------------------

@pytest.mark.parametrize(
    "config, env, expected",
    [
        ({"download_options": {"photo_preview_fallback": True}}, "", True),
        ({"download_options": {"photo_preview_fallback": False}}, "1", False),  # config wins
        ({"photo_preview_fallback": "true"}, "", True),
        ({}, "", False),  # off unless set
        ({}, "true", True),
    ],
)
def test_setting(monkeypatch, config, env, expected):
    import ofscraper.utils.config.data as data

    monkeypatch.setenv("OFSC_PHOTO_PREVIEW_FALLBACK", env)
    assert data.get_photo_preview_fallback(config=config) is expected


def test_setting_is_saved_and_shown():
    import ofscraper.utils.config.schema as schema
    import ofscraper.utils.settings as settings
    from ofscraper.gui.dialogs import config_dialog

    assert "photo_preview_fallback" in inspect.getsource(schema)
    assert "merged.photo_preview_fallback" in inspect.getsource(settings)
    src = inspect.getsource(config_dialog)
    assert '"photo_preview_fallback", "Save Preview When Photo Is Gone", False' in src
    assert 'set_nested(config, "download_options", "photo_preview_fallback", w.isChecked())' in src


# --- naming -----------------------------------------------------------------------------------

def test_preview_keeps_the_full_files_name():
    m = _photo()
    full_name = m.filename
    assert m.url == FULL and m.preview_url == PREVIEW
    assert m.use_preview() is True
    assert m.url == PREVIEW  # what's downloaded
    assert m.filename == full_name + "_preview"  # not "preview"
    async def name():
        return await m.final_filename

    assert asyncio.run(name()).endswith("_preview")


def test_no_preview_no_switch():
    m = _photo({"full": {"url": FULL}})
    assert m.use_preview() is False and m.url == FULL and not m.filename.endswith("_preview")


# --- the pass after the downloads -------------------------------------------------------------

class FakeEle:
    def __init__(self, mid, has_preview=True, mediatype="Images"):
        self.id = mid
        self.post_id = 1782227
        self.mediatype = mediatype
        self.download_succeeded = False
        self.download_reason = "the server sent an empty reply (200), not downloaded"
        self._has_preview = has_preview
        self.switched = False

    def use_preview(self):
        self.switched = self._has_preview
        return self._has_preview

    def mark_download_succeeded(self):
        self.download_succeeded = True

    @property
    def final_filename(self):
        async def name():
            return "IMG_9295_preview"
        return name()


def _run(monkeypatch, eles, on=True, result=("images", 284009)):
    import ofscraper.commands.scraper.actions.download.run as run_mod
    import ofscraper.commands.scraper.actions.utils.globals as cg
    import ofscraper.utils.events as events

    emitted, tried = [], []

    async def fake_download(c, ele, model_id, username):
        tried.append(ele.id)
        return result

    async def emit(name, **kw):
        emitted.append((kw["ele"].id, kw["result"]))

    monkeypatch.setattr(et, "_preview_fallback_on", lambda: on)
    monkeypatch.setattr(run_mod, "download", fake_download)
    monkeypatch.setattr(events, "emit", emit)
    for name, val in (("skipped", len(eles)), ("photo_count", 0), ("total_bytes_downloaded", 0)):
        monkeypatch.setattr(cg, name, val, raising=False)
    saved = asyncio.run(et.save_previews(None, eles, "creator", 442464))
    return saved, tried, emitted, cg.skipped, cg.photo_count, cg.total_bytes_downloaded


def test_off_by_default_does_nothing(monkeypatch):
    e = FakeEle(1)
    saved, tried, emitted, failed, photos, _ = _run(monkeypatch, [e], on=False)
    assert saved == [] and tried == [] and failed == 1 and photos == 0 and not e.switched


def test_saved_preview_counts_as_downloaded(monkeypatch):
    e = FakeEle(11686370)
    saved, tried, emitted, failed, photos, size = _run(monkeypatch, [e])
    assert saved == [e] and tried == [11686370] and e.switched
    assert (failed, photos, size) == (0, 1, 284009)
    assert emitted == [(11686370, "downloaded")] and e.download_succeeded is True


def test_no_preview_or_failed_preview_stays_failed(monkeypatch):
    no_prev = FakeEle(1, has_preview=False)
    saved, tried, emitted, failed, photos, _ = _run(monkeypatch, [no_prev])
    assert saved == [] and tried == [] and failed == 1
    bad = FakeEle(2)
    saved, tried, emitted, failed, photos, _ = _run(monkeypatch, [bad], result=("skipped", 0))
    assert saved == [] and tried == [2] and failed == 1 and photos == 0 and emitted == []


def test_only_photos_get_a_preview(monkeypatch):
    v = FakeEle(3, mediatype="Videos")
    saved, tried, *_ = _run(monkeypatch, [v])
    assert saved == [] and tried == []


def test_previews_come_after_the_twin_check():
    from ofscraper.commands.scraper.actions.download import download

    module = inspect.getsource(download)
    i_settle = module.index("await empty_twins.settle(medialist, username, model_id)")
    i_prev = module.index("await empty_twins.save_previews(c, medialist, username, model_id)")
    assert i_settle < i_prev
