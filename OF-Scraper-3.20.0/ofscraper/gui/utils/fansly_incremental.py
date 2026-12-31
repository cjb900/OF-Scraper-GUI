"""Fansly repeat runs from the GUI: stop scanning where the last finished scan began.

The GUI scans Fansly creators the scan-first way (``workflow``'s
``_process_user``), which upstream doesn't give incremental marks: only its
page-by-page download (``sites/fansly/pipeline``) reads and writes them. So
every GUI Fansly run scanned the whole timeline and messages.

This uses upstream's own rules (``sites/fansly/incremental``):

- before the creator's scan, ``early_stop_for`` says for the timeline and the
  messages whether the scan may stop early (no mark, changed access, the
  ``FANSLY_FULL_SCAN_DAYS`` interval, a reset database or media left to
  download all mean a full scan) and puts a ``ScanWatch`` for each in
  ``sites/fansly/scrape``, whose page loop stops on the first page an earlier
  run covered;
- after the creator's downloads all ran in a run that wasn't stopped, the
  marks are written with ``record``, as the pipeline writes them.

Runs that need the whole list (``needs_whole_list``: the post count limit and
the media sorts), single posts, text-only, dry runs and runs without the
download action scan fully and write nothing, as upstream's scan-first runs do.
"""

from __future__ import annotations

import logging

log = logging.getLogger("shared")

AREAS = ("Timeline", "Messages")

# model_id -> True once the creator's download action ended without an error
_downloaded: dict[str, bool] = {}


def applies() -> bool:
    import ofscraper.sites as sites
    import ofscraper.utils.settings as settings
    from ofscraper.sites.fansly.pipeline import needs_whole_list

    if not sites.is_fansly():
        return False
    s = settings.get_settings()
    return (
        "download" in list(getattr(s, "actions", None) or [])
        and getattr(s, "command", None) != "metadata"
        and not getattr(s, "post_id", None)
        and not getattr(s, "text_only", False)
        and not getattr(s, "dry_run", False)
        and needs_whole_list(s) is None
    )


async def begin(ele) -> None:
    """Before the creator's scan: a watch for each area, with its early stop."""
    import ofscraper.sites.fansly.incremental as incremental
    import ofscraper.sites.fansly.scrape as scrape

    discard(ele)
    if not applies():
        return
    model_id = str(ele.id)
    for area in AREAS:
        try:
            early = await incremental.early_stop_for(ele, area)
        except Exception as e:
            log.debug(f"{area}: could not read what is recorded, scanning fully: {e}")
            early = None
        scrape._watches[(model_id, area)] = scrape.ScanWatch(early)


def downloaded(model_id) -> None:
    """The creator's download action ended without an error."""
    _downloaded[str(model_id)] = True


def finish(ele) -> None:
    """After the creator: write the marks when every download ran and the
    run wasn't stopped; drop the watches either way."""
    import ofscraper.sites.fansly.incremental as incremental
    import ofscraper.sites.fansly.scrape as scrape
    from ofscraper.commands.scraper.actions.download import stop

    model_id = str(ele.id)
    watches = {area: scrape._watches.pop((model_id, area), None) for area in AREAS}
    done = _downloaded.pop(model_id, False)
    if not done or stop.requested.is_set():
        return
    for area, watch in watches.items():
        if watch is None or not watch.finished or watch.newest is None:
            continue
        try:
            incremental.record(ele, area, watch.newest, watch.full, oldest=watch.oldest)
        except Exception as e:
            log.debug(f"{area}: the scan mark wasn't written: {e}")


def discard(ele) -> None:
    import ofscraper.sites.fansly.scrape as scrape

    model_id = str(ele.id)
    for area in AREAS:
        scrape._watches.pop((model_id, area), None)
    _downloaded.pop(model_id, None)
