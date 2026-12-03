"""Empty copies of a photo that OnlyFans lists twice in one post.

Some old OnlyFans posts list a photo twice: two media ids with the same
uploaded file name, one pointing at the real file and one at an empty one
(its storage key is often the MD5 of nothing, d41d8cd98f00b204e9800998ecf8427e).
The site shows the empty copy as "The image could not be loaded"; the CDN
answers it with 200 and no body, so the download fails with "the server sent
an empty reply". The photo itself downloads through its twin.

After a creator's downloads, such a failure whose twin in the same post is
downloaded (in this run or before) counts as skipped, not failed, and is
saved as a permanent skip, so later runs leave it out (--retry-permanent-skips
offers it again). A failure without a downloaded twin stays a failure: then
the photo really is missing, unless "Save Preview When Photo Is Gone"
(download_options.photo_preview_fallback) is on: then OnlyFans' smaller
preview of it is downloaded instead, named as the full file plus "_preview".
"""

from __future__ import annotations

import asyncio
import logging
import posixpath
from urllib.parse import urlsplit

log = logging.getLogger("shared")

EMPTY_REPLY = "empty reply"
# what the run summary, the failure list and the logs say
REASON = "empty copy; the same photo in this post is downloaded"


def upload_name(ele) -> str | None:
    """The uploaded file's name from the media's link, without the number
    OnlyFans puts in front of it: "86721513-IMG-9295.jpg" -> "IMG-9295.jpg".
    None without a link."""
    url = getattr(ele, "url", None) or getattr(ele, "link", None)
    if not url:
        return None
    try:
        name = posixpath.basename(urlsplit(str(url)).path)
    except ValueError:
        return None
    if not name:
        return None
    return name.split("-", 1)[1] if "-" in name else name


def is_empty_failure(ele) -> bool:
    return getattr(ele, "download_succeeded", None) is False and EMPTY_REPLY in str(
        getattr(ele, "download_reason", None) or ""
    )


def _post_id(ele):
    return getattr(ele, "post_id", None)


def find_twin(ele, run_media, downloaded_ids):
    """The media id of a downloaded twin of ``ele`` in the same post, or None.

    ``run_media`` are this run's media (their download_succeeded says how
    they went), ``downloaded_ids`` the creator's media ids the database has
    as downloaded (strings), for twins downloaded by an earlier run."""
    name = upload_name(ele)
    if not name:
        return None
    post_id = _post_id(ele)
    mine = str(getattr(ele, "id", ""))
    by_id = {str(getattr(m, "id", "")): m for m in run_media if _post_id(m) == post_id}
    candidates = dict(by_id)
    try:
        for m in getattr(getattr(ele, "post", None), "all_media", None) or []:
            candidates.setdefault(str(getattr(m, "id", "")), m)
    except Exception:
        pass
    for mid, m in candidates.items():
        if mid == mine or upload_name(m) != name:
            continue
        this_run = by_id.get(mid)
        if this_run is not None and getattr(this_run, "download_succeeded", None) is True:
            return mid
        if mid in downloaded_ids:
            return mid
    return None


def _downloaded_ids(model_id, username) -> set:
    from ofscraper.db.operations_.media import get_media_ids_downloaded_model_sync

    try:
        found = get_media_ids_downloaded_model_sync(model_id=model_id, username=username)
    except Exception as e:
        log.debug(f"empty copies: couldn't read the downloaded media: {e}")
        return set()
    return {str(i) for i in found or ()}


def _preview_fallback_on() -> bool:
    try:
        import ofscraper.utils.settings as settings

        return bool(getattr(settings.get_settings(), "photo_preview_fallback", False))
    except Exception:
        return False


async def save_previews(session, medialist, username, model_id) -> list:
    """For each photo still failed with an empty reply (no downloaded twin),
    download OnlyFans' preview in its place when the setting is on. Returns
    the media saved this way."""
    if not _preview_fallback_on():
        return []
    left = [
        e for e in medialist or ()
        if is_empty_failure(e) and str(getattr(e, "mediatype", "")).lower() == "images"
    ]
    if not left:
        return []
    import ofscraper.commands.scraper.actions.utils.globals as common_globals
    import ofscraper.utils.events as events
    from ofscraper.commands.scraper.actions.download.run import download

    saved = []
    for ele in left:
        if not ele.use_preview():
            log.info(
                f"Media {getattr(ele, 'id', '?')} in post {_post_id(ele)}: OnlyFans has no "
                "full-size file and no preview for this photo; it stays failed"
            )
            continue
        try:
            media_type, size = await download(session, ele, model_id, username)
        except Exception as e:
            media_type, size = "skipped", 0
            log.debug(f"preview of media {getattr(ele, 'id', '?')} failed: {e}")
        if str(media_type).lower() != "images":
            log.info(
                f"Media {getattr(ele, 'id', '?')} in post {_post_id(ele)}: the preview "
                "didn't download either; it stays failed"
            )
            continue
        # the empty full-size try was counted as a failure
        common_globals.skipped = max(0, common_globals.skipped - 1)
        common_globals.photo_count += 1
        common_globals.total_bytes_downloaded += size or 0
        ele.mark_download_succeeded()
        log.info(
            f"Media {getattr(ele, 'id', '?')} in post {_post_id(ele)}: OnlyFans has no "
            "full-size file for this photo; saved its preview instead "
            f"({await ele.final_filename})"
        )
        try:
            # off the failure list (the GUI's post-run summary)
            await events.emit("item_finished", ele=ele, username=username, result="downloaded", reason=None)
        except Exception:
            pass
        saved.append(ele)
    if saved:
        log.info(
            f"{len(saved)} photo{'' if len(saved) == 1 else 's'} saved as OnlyFans' "
            "preview: their full-size files are empty"
        )
    return saved


async def settle(medialist, username, model_id) -> list:
    """Count the empty-copy failures of this run as skipped (see the module
    docstring). Returns the (media, twin id) pairs it changed."""
    empties = [e for e in medialist or () if is_empty_failure(e)]
    if not empties:
        return []
    import ofscraper.commands.scraper.actions.utils.globals as common_globals
    import ofscraper.utils.events as events
    from ofscraper.db.operations_.media import mark_media_as_downloaded

    downloaded = await asyncio.to_thread(_downloaded_ids, model_id, username)
    settled = []
    for ele in empties:
        twin = find_twin(ele, medialist, downloaded)
        if twin is None:
            continue
        try:
            await mark_media_as_downloaded(
                ele,
                model_id=model_id,
                username=username,
                downloaded=True,
                skip_permanent=True,
            )
        except Exception as e:
            log.debug(f"empty copies: couldn't save media {getattr(ele, 'id', '?')}: {e}")
            continue
        common_globals.skipped = max(0, common_globals.skipped - 1)
        common_globals.forced_skipped += 1
        ele.download_reason = REASON
        ele.mark_download_skipped()
        log.info(
            f"Media {getattr(ele, 'id', '?')} in post {_post_id(ele)} ({upload_name(ele)}): "
            f"OnlyFans lists this photo twice and this copy is empty; media {twin} "
            "in the same post is downloaded, so it counts as skipped"
        )
        try:
            # takes it off the failure list (the GUI's post-run summary)
            await events.emit(
                "item_finished", ele=ele, username=username, result="skipped", reason=REASON
            )
        except Exception:
            pass
        settled.append((ele, twin))
    if settled:
        log.info(
            f"{len(settled)} empty duplicate cop{'y' if len(settled) == 1 else 'ies'} of photos "
            "already downloaded counted as skipped, not failed"
        )
    return settled
