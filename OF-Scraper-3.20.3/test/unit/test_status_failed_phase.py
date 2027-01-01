"""n13: a single run that ended in an error left the status bar on
"Complete" / "Scraping complete"; it now says Failed."""

import inspect

import pytest

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")


@pytest.fixture(scope="module")
def qapp():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_the_strip_shows_failed(qapp):
    from ofscraper.gui.widgets.status_strip import StatusStrip

    strip = StatusStrip()
    strip.set_phase("running")
    strip.set_phase("failed")
    assert strip.phase_badge.text() == "Failed"
    strip.set_phase("complete")
    assert strip.phase_badge.text() == "Complete"


def test_a_failed_run_ends_on_failed():
    from ofscraper.gui.utils import workflow

    src = inspect.getsource(workflow)
    i = src.index('get_host().on_phase("failed")')
    block = src[i - 300:i + 400]
    assert "if self._last_run_failed:" in block
    assert "Scrape failed" in block
