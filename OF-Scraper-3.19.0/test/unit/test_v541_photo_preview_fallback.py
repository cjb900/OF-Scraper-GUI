"""v541: "Save Preview When Photo Is Gone": the GUI's Configuration control for
download_options.photo_preview_fallback, and the _preview file name. The
download flow is ofscraper's since 3.19.0 (test/test_empty_photo_twins.py)."""
import sys

sys.argv = sys.argv[:1]
import ofscraper.main.open.load  # noqa: E402,F401  (import order, see test_drm_license_url)

import asyncio  # noqa: E402
import inspect  # noqa: E402

import pytest  # noqa: E402

import ofscraper.classes.of.posts as posts_  # noqa: E402
from ofscraper.classes.of.media import Media  # noqa: E402

pytestmark = pytest.mark.unit

FULL = "https://cdn2.onlyfans.com/files/c/cm/cmo/cmoquvbg/86721513-IMG-9295.jpg?Policy=a&Signature=b"
PREVIEW = "https://cdn2.onlyfans.com/files/c/cm/cmo/cmoquvbg/preview.jpg?Policy=c&Signature=d"


def _photo(files=None):
    post = posts_.Post({"id": 1782227, "responseType": "post"}, 442464, "creator")
    files = files if files is not None else {"full": {"url": FULL}, "preview": {"url": PREVIEW}}
    return Media({"id": 11686370, "type": "photo", "canView": True, "files": files}, 0, post)


# --- the setting (in ofscraper since 3.19.0, on by default) -----------------------------------

def test_setting_is_saved_and_shown():
    import ofscraper.utils.config.schema as schema
    import ofscraper.utils.settings as settings
    from ofscraper.gui.dialogs import config_dialog

    assert "photo_preview_fallback" in inspect.getsource(schema)
    assert "merged.photo_preview_fallback" in inspect.getsource(settings)
    src = inspect.getsource(config_dialog)
    # the checkbox starts on, as ofscraper's default is
    assert '"photo_preview_fallback", "Save Preview When Photo Is Gone", True' in src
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
