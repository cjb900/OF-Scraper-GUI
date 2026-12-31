import pytest

from ofscraper.managers.stats import DownloadStats

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("size, shown", [(1009594, "1.01 MB"), (2_500_000_000, "2.5 GB"), (0, "0 bytes")])
def test_creator_size_uses_the_global_totals_units(size, shown):
    # the per-creator line and GLOBAL RUN TOTALS both use humanfriendly
    # (1 MB = 1000 KB), so the same download shows the same number
    stats = DownloadStats("alice")
    stats.total_bytes = size
    assert f"({shown})" in str(stats).replace("[bold]", "").replace("[/bold]", "")


def _total_data(size):
    """GLOBAL RUN TOTALS' TOTAL DATA line for one creator who downloaded size bytes."""
    import logging

    import ofscraper.managers.stats as stats_mod

    records = []

    class Catch(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage())

    stats = DownloadStats("alice")
    stats.photo_count = 1
    stats.total_bytes = size
    manager = stats_mod.StatsManager()
    manager._stats = {"alice": {"download": stats}}
    catcher = Catch()
    logging.getLogger("shared").addHandler(catcher)
    try:
        manager.print_global_summary()
    finally:
        logging.getLogger("shared").removeHandler(catcher)
    return next(line for r in records for line in r.splitlines() if "TOTAL DATA" in line)


@pytest.mark.parametrize("size, shown", [(4_730_000_000, "4.73 GB"), (1009594, "1.01 MB")])
def test_global_totals_show_the_creators_size(size, shown):
    # 3.20.0's totals used binary units under the name GB: 4.73 GB of
    # downloads showed as 4.40 GB in the totals and 4.73 GB on the creator's line
    assert _total_data(size).endswith(shown)


def test_the_end_of_run_creator_line_uses_the_same_units():
    import ofscraper.managers.stats as stats_mod

    stats = DownloadStats("alice")
    stats.photo_count = 1
    stats.total_bytes = 4_730_000_000
    assert "(4.73 GB)" in stats_mod._compact_stat_str(stats).replace("[bold]", "").replace("[/bold]", "")
