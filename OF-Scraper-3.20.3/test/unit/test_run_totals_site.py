"""The run totals name the site the run was for.

OnlyFans and Fansly runs can share a log folder and a Discord channel, so
"GLOBAL RUN TOTALS (ALL MODELS)" now ends with the site, both in the
command-line summary (managers/stats.py) and in the GUI's (table_page.py).
"""

import logging

import pytest

import ofscraper.managers.stats as stats
import ofscraper.sites as sites


@pytest.mark.parametrize("site, label", [("onlyfans", "OnlyFans"), ("fansly", "Fansly")])
def test_title_names_the_site(monkeypatch, site, label):
    monkeypatch.setattr(sites, "current_site", lambda: site)
    assert stats.totals_title() == f"📊 GLOBAL RUN TOTALS (ALL MODELS) · {label}"


def test_unknown_site_reads_as_onlyfans(monkeypatch):
    def broken():
        raise RuntimeError("no settings yet")

    monkeypatch.setattr(sites, "current_site", broken)
    assert stats.totals_title().endswith("· OnlyFans")


def test_global_summary_uses_the_title(monkeypatch, caplog):
    monkeypatch.setattr(sites, "current_site", lambda: "fansly")
    manager = stats.StatsManager()
    manager._stats = {"someone": _one_download()}
    with caplog.at_level(logging.WARNING, logger="shared"):
        manager.print_global_summary()
    assert "GLOBAL RUN TOTALS (ALL MODELS) · Fansly" in caplog.text


def test_gui_summary_uses_the_shared_title(monkeypatch):
    pytest.importorskip("PyQt6.QtWidgets")
    from ofscraper.gui.pages.table_page import global_totals_lines

    monkeypatch.setattr(sites, "current_site", lambda: "fansly")
    lines = global_totals_lines(3, "1.2 MB", 1, 0, 2, 0, 0)
    assert "📊 GLOBAL RUN TOTALS (ALL MODELS) · Fansly" in lines
    assert " ➜ TOTAL ITEMS: 3" in lines and " ➜ TOTAL DATA:  1.2 MB" in lines


@pytest.mark.parametrize("skipped, failed", [(1, 0), (0, 1)])
def test_gui_summary_shows_totals_for_a_run_that_only_skipped_or_failed(skipped, failed):
    pytest.importorskip("PyQt6.QtWidgets")
    from ofscraper.gui.pages.table_page import global_totals_lines

    lines = global_totals_lines(0, "0 bytes", 0, 0, 0, skipped, failed)
    assert f" ➜ SKIPPED:     {skipped} overall" in lines
    assert f" ➜ FAILED:      {failed} overall" in lines


def test_gui_summary_of_a_run_with_nothing_new_has_no_empty_box():
    # the repeat run of an up-to-date creator showed the title between its two
    # rules and nothing under it; the command line says it in one line
    pytest.importorskip("PyQt6.QtWidgets")
    from ofscraper.gui.pages.table_page import global_totals_lines

    lines = global_totals_lines(0, "0 bytes", 0, 0, 0, 0, 0)
    assert lines == ["\nRun complete: no new items, updates, or failures."]


def _one_download(name="photos"):
    """A run that downloaded one photo: 3.20 logs no totals for a run that did nothing."""
    s = stats.DownloadStats(name)
    s.photo_count = 1
    return {"download": s}
