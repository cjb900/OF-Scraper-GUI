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

The walls (labels) are left out the same way when the timeline's first page
has nothing newer than when every wall was last scanned (``walls_unchanged``,
read by ``labels.get_labels`` through a ``WallsWatch``); after a run that
scanned every wall to its end, ``record_walls`` notes that page's newest post.

Runs that need the whole list (``needs_whole_list``: the post count limit and
the media sorts), single posts, text-only, dry runs and runs without the
download action scan fully and write nothing, as upstream's scan-first runs do.
"""

from __future__ import annotations

import logging

log = logging.getLogger("shared")

AREAS = ("Timeline", "Messages")
WALLS = "Labels"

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
    if _walls_apply():
        timeline = scrape._watches[(model_id, "Timeline")].early_stop
        scrape._watches[(model_id, WALLS)] = scrape.WallsWatch(ele, timeline)


def _walls_apply() -> bool:
    """As the page-by-page path: the walls are downloaded, the timeline is
    scanned, and every wall is asked for with no date limit."""
    import ofscraper.utils.settings as settings
    from ofscraper.data.posts.post import site_post_areas
    from ofscraper.utils.args.accessors.areas import get_download_area

    s = settings.get_settings()
    if getattr(s, "label", None) or getattr(s, "after", None) is not None or getattr(s, "text", False):
        return False
    return "Timeline" in site_post_areas() and WALLS in get_download_area()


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
    walls = scrape._watches.pop((model_id, WALLS), None)
    done = _downloaded.pop(model_id, False)
    if not done or stop.requested.is_set():
        return
    if walls is not None and walls.scanned and walls.newest is not None:
        try:
            incremental.record_walls(ele, walls.newest)
        except Exception as e:
            log.debug(f"Labels: the walls mark wasn't written: {e}")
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
    for area in (*AREAS, WALLS):
        scrape._watches.pop((model_id, area), None)
    _downloaded.pop(model_id, None)
