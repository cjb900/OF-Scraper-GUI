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


def test_a_cancelled_run_keeps_its_time_and_count(qapp, monkeypatch):
    from ofscraper.gui.utils import progress_bridge
    from ofscraper.gui.widgets.status_strip import StatusStrip

    strip = StatusStrip()
    strip._on_scrape_started()
    strip._scrape_t0 -= 65
    strip.set_phase("cancelling")
    strip._on_scraping_finished()
    assert strip.phase_badge.text() == "Ready"
    assert strip.elapsed_label.text() == "1:05" and not strip.elapsed_label.isHidden()

    # the unfinished count doesn't look like a run that is still going
    strip._on_progress_updated(17, 30)
    assert strip.phase_badge.text() == "Ready" and not strip._elapsed_timer.isActive()

    strip._on_scrape_started()
    assert strip.elapsed_label.text() == "0:00" and strip._elapsed_timer.isActive()
    strip._on_scraping_finished()
    assert strip.phase_badge.text() == "Complete"

    monkeypatch.setattr(progress_bridge, "_last_total", 30)
    assert progress_bridge.final_progress(17, True) == (17, 30)
    assert progress_bridge.final_progress(17, False) == (17, 17)
    monkeypatch.setattr(progress_bridge, "_last_total", -1)
    assert progress_bridge.final_progress(17, True) == (17, 17)
