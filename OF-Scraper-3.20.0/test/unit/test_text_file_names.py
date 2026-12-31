"""Text files named from the post text (GUI option): after the 3.18.2 merge
every one failed with "name 'ext' is not defined" (no test covered it)."""

import asyncio
import pathlib
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

import ofscraper.classes.placeholder as ph


def _textholder(caption):
    obj = ph.Textholders.__new__(ph.Textholders)
    obj._ext = "txt"
    obj._variables = {}
    obj._ele = SimpleNamespace(
        id=123,
        file_sanitized_text=caption,
        text_trunicate=lambda t: t[:30],
        responsetype="timeline",
    )

    async def prepare():
        return "{text}.{ext}"

    obj._prepare_filename_variables = prepare
    return obj


def _undecorated(fn):
    """createfilename without basePlaceholder.async_wrapper (which fills the
    shared variables from a running app)."""
    import inspect

    for cell in fn.__closure__ or ():
        if inspect.iscoroutinefunction(cell.cell_contents):
            return cell.cell_contents
    return fn


@pytest.mark.parametrize(
    "caption,expected",
    [("A long enough caption for the test", "A long enough caption for the .txt"), ("", "123.txt")],
)
def test_text_file_named_from_the_caption(monkeypatch, caption, expected):
    monkeypatch.setattr(ph.settings, "get_settings", lambda: SimpleNamespace(text_filename_from_post=True))
    create = _undecorated(ph.Textholders.createfilename)
    assert asyncio.run(create(_textholder(caption))) == expected


def test_no_undefined_names_in_the_package():
    # the merge left three uses of a removed local; ruff's F821 finds them
    ruff = shutil.which("ruff") or str(pathlib.Path(sys.executable).with_name("ruff"))
    if not pathlib.Path(ruff).exists():
        pytest.skip("ruff isn't installed")
    root = pathlib.Path(__file__).resolve().parents[2]
    done = subprocess.run([ruff, "check", "--no-cache", "--select", "F821,F823", "ofscraper"],
                          cwd=root, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout[-3000:]


def test_text_is_written_when_no_media_is_new():
    # the GUI skipped the download step when no media was new, and with it
    # the text files that ofscraper writes before looking at the media
    import inspect

    import ofscraper.gui.utils.workflow as wf

    src = inspect.getsource(wf)
    i = src.index('f"Skipping download for {username}: no media to download"')
    before = src[i - 900:i]
    assert "await textDownloader(posts, username=username)" in before
    assert 'getattr(_settings.get_settings(), "text", False)' in before
