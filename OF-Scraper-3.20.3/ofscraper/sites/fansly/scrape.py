"""Fansly versions of the area fetchers OF-Scraper's post pipeline calls.

Each returns OnlyFans-shaped dicts (see ``normalize``), so the caller wraps
them in ``Post`` and writes them to the database exactly as it does for
OnlyFans.
"""

import contextlib
import logging
import time

import ofscraper.utils.settings as settings
from ofscraper.sites.fansly import api, normalize

log = logging.getLogger("shared")

# the post areas Fansly supports; others are skipped for Fansly profiles
AREAS = ("Profile", "Timeline", "Messages", "Purchased", "Labels")


@contextlib.asynccontextmanager
async def _session(c):
    if c is not None:
        yield c
        return
    import ofscraper.managers.manager as manager

    async with manager.Manager.session.aget_ofsession() as session:
        yield session


def _after():
    """``--after`` as epoch seconds, or None for a full scan."""
    after = getattr(settings.get_settings(), "after", None)
    if not after:
        return None
    return getattr(after, "float_timestamp", None)


def start_before():
    """``--before`` as epoch seconds when the scan can start there, or None
    for a scan from the newest item: the option wasn't given (the setting
    then holds a date a few days ahead), or its date isn't in the past."""
    s = settings.get_settings()
    before = getattr(s, "before", None)
    if not before or not getattr(s, "before_original", None):
        return None
    seconds = getattr(before, "float_timestamp", None)
    if seconds is None or seconds + api.BEFORE_SLACK >= time.time():
        return None
    return seconds


def _only(items, post_id):
    """With ``--post-id``, only those posts or messages."""
    if not post_id:
        return items
    wanted = {str(x) for x in post_id}
    return [item for item in items if str(item["id"]) in wanted]


# GUI patch: scan-first runs that stop where an earlier run's scan began.
# The GUI (gui/utils/fansly_incremental.py) puts a ScanWatch here for a
# creator's timeline and messages before it scans them, as the page-by-page
# path (pipeline) uses incremental's marks; nothing else sets one.
_watches = {}


class ScanWatch:
    """What a scan-first scan of one area saw, and where it may stop."""

    def __init__(self, early_stop=None):
        self.early_stop = early_stop  # incremental.EarlyStop, or None: scan fully
        self.newest = None
        self.oldest = None
        self.full = True
        self.finished = False  # the scan went to its end or stopped early


class WallsWatch:
    """Whether a scan-first run may leave the walls out, as the page-by-page
    path decides it (incremental.walls_unchanged): every wall post is on the
    timeline too, so with nothing newer on its first page than when all the
    walls were last scanned they hold nothing new."""

    def __init__(self, ele, timeline=None):
        self.ele = ele
        self.timeline = timeline  # the timeline's EarlyStop, or None: scan the walls
        self.newest = None  # the newest timeline post when the walls' scan began
        self.scanned = False  # every wall was scanned to its end

    async def left_out(self, c, username):
        import ofscraper.sites.fansly.incremental as incremental

        try:
            async with _session(c) as c:
                async with contextlib.aclosing(api.timeline_pages(c, self.ele.id)) as pages:
                    page = await anext(pages, [])
        except Exception as e:  # the walls' own scan goes ahead and reports it
            log.debug(f"[{username}] the timeline can't say whether the walls changed: {e}")
            return False
        ids = [x.get("id") for x in page if isinstance(x, dict)]
        self.newest = incremental.newest_id(ids)
        if incremental.walls_unchanged(self.ele, self.timeline, ids):
            log.info(
                f"[{username}] Labels: nothing new on the timeline since every wall "
                "was last scanned, leaving the walls out. They are scanned again on a "
                f"full scan, at least every {incremental.full_scan_days()} days "
                "(FANSLY_FULL_SCAN_DAYS)"
            )
            return True
        return False


def watch_for(model_id, area):
    return _watches.get((str(model_id), area))


async def _collect(pages, model_id=None, area=None, username=None):
    watch = watch_for(model_id, area) if model_id is not None else None
    found = []
    number = 0
    async with contextlib.aclosing(pages) as pages:
        async for page in pages:
            number += 1
            found.extend(page)
            if watch is None:
                continue
            ids = [x.get("id") for x in page if isinstance(x, dict)]
            import ofscraper.sites.fansly.incremental as incremental

            newest, oldest = incremental.newest_id(ids), incremental.oldest_id(ids)
            if newest is not None:
                watch.newest = newest if watch.newest is None else max(watch.newest, newest)
            if oldest is not None:
                watch.oldest = oldest if watch.oldest is None else min(watch.oldest, oldest)
            if watch.early_stop is not None and watch.early_stop.after_page(ids):
                watch.full = False
                log.info(
                    f"[{username}] {area}: page {number} and older were scanned "
                    "by an earlier run, stopping the scan. A post that appears "
                    "later with an older date is found by the next full scan, at "
                    f"least every {incremental.full_scan_days()} days "
                    "(FANSLY_FULL_SCAN_DAYS)"
                )
                break
    if watch is not None:
        watch.finished = True
    return found


async def timeline_pages(model_id, username, c=None, post_id=None):
    """The creator's timeline posts one page at a time, newest first, with
    the same ``--after`` stop and ``--post-id`` filter as the full list.
    With ``--before`` the first page asked for is the one at that date."""
    async with _session(c) as c:
        if post_id:
            posts = await api.posts_by_id(c, post_id, model_id=model_id)
            yield _only(posts, post_id)
            return
        before = start_before()
        if before is not None:
            log.debug(f"Fansly timeline: starting at --before for {username}")
        # a check against the profile's counts, for a scan from the newest post
        report = normalize.ScanReport() if before is None else None
        async with contextlib.aclosing(
            api.timeline_pages(c, model_id, after=_after(), before=before, report=report)
        ) as pages:
            async for page in pages:
                yield page
        # not reached when the caller stops early: the counts would be partial
        if report is not None:
            await _log_report(c, report, model_id, username)


async def _log_report(c, report, model_id, username):
    try:
        stats = await api.timeline_stats(c, model_id)
    except Exception as e:  # the check is only a report
        log.debug(f"Fansly media counts not read: {e}")
        stats = None
    log.info(report.summary(username, stats, after=_after()))


async def get_timeline_posts(model_id, username, c=None, post_id=None):
    posts = await _collect(
        timeline_pages(model_id, username, c=c, post_id=post_id),
        model_id=None if post_id else model_id, area="Timeline", username=username,
    )
    if not post_id:
        log.debug(f"Fansly timeline: {len(posts)} posts for {username}")
    return posts


async def message_pages(model_id, username, c=None, post_id=None):
    """The messages with the creator one page at a time, newest first. With
    ``--before`` the first page asked for is the one at that date."""
    async with _session(c) as c:
        group_id = api.group_id_for(await api.all_groups(c), model_id)
        if not group_id:
            log.info(f"No Fansly conversation with {username}")
            return
        before = start_before()
        if before is not None:
            log.debug(f"Fansly messages: starting at --before for {username}")
        async with contextlib.aclosing(
            api.messages_pages(c, group_id, after=_after(), before=before)
        ) as pages:
            async for page in pages:
                yield _only(page, post_id)


async def last_message(model_id, c=None):
    """(id, epoch seconds) of the newest message with the creator, or None."""
    async with _session(c) as c:
        return api.last_message(await api.all_groups(c), model_id)


async def get_messages(model_id, username, c=None, post_id=None):
    found = await _collect(
        message_pages(model_id, username, c=c, post_id=post_id),
        model_id=None if post_id else model_id, area="Messages", username=username,
    )
    log.debug(f"Fansly messages: {len(found)} for {username}")
    return found


async def label_names(c, model_id):
    """The creator's walls as labels, in one batch (``labels.scrape_labels``'s form)."""
    async with _session(c) as c:
        walls, has_main_wall = await api.walls(c, model_id)
        found = normalize.labels(walls, has_main_wall=has_main_wall)
    log.debug(f"Fansly walls as labels: {[x['id'] for x in found]}")
    yield found


async def label_pages(c, label, model_id):
    """One wall's posts, a timeline page at a time, newest first."""
    async with _session(c) as c:
        async with contextlib.aclosing(
            api.timeline_pages(c, model_id, wall_id=label["id"])
        ) as pages:
            async for page in pages:
                yield page


async def get_profile(model_id, username, c=None):
    """The creator's avatar and banner as "Profile" items (read fresh, as
    their links are signed and expire)."""
    async with _session(c) as c:
        accounts = await api.accounts_by_id(c, [model_id])
    account = next(
        (a for a in accounts or [] if str(a.get("id")) == str(model_id)), None
    )
    if not account:
        log.info(f"No Fansly account for {username}: no avatar or banner to download")
        return []
    found = normalize.profile_items(account)
    log.debug(f"Fansly profile: {len(found)} pictures for {username}")
    return found


async def get_paid_posts(model_id, username, c=None):
    async with _session(c) as c:
        found = await api.purchases(c, model_id)
    log.debug(f"Fansly purchases: {len(found)} for {username}")
    return found


async def paid_pages(model_id, username, c=None):
    """The creator's purchases in chunks, each chunk's links fetched just
    before it is given (see ``api.purchase_pages``)."""
    async with _session(c) as c:
        async with contextlib.aclosing(api.purchase_pages(c, model_id)) as pages:
            async for page in pages:
                yield page


async def get_models_by_id(ids, c=None):
    """The accounts with these ids (``account?ids=``, in batches), as
    OnlyFans-shaped model dicts. Ids never go to ``account?usernames=``,
    whose single request grows with every id."""
    async with _session(c) as c:
        accounts = await api.accounts_by_id(c, ids)
    return [normalize.model(a) for a in accounts if a.get("id") and a.get("username")]


def _list_names(userlists=None, blacklists=None):
    """``--user-list`` names other than the built-in ones, and ``--black-list`` names, lowercase.
    Names given here are used instead of the run's (the GUI passes the ones on its page)."""
    from ofscraper.managers.model import ModelManager

    s = settings.get_settings() if userlists is None or blacklists is None else None
    built_in = ModelManager.built_in_lists("RESERVED", "ACTIVE", "EXPIRED")
    if userlists is None:
        chosen = ModelManager.user_lists(s)
    else:
        chosen = {str(x).strip().lower() for x in userlists if str(x).strip()}
    if blacklists is None:
        blacklists = getattr(s, "blacklist", None) or []
    black = {str(x).strip().lower() for x in blacklists if str(x).strip()}
    # a built-in name beside a Fansly list means every followed creator, so the list adds nothing
    custom = set() if chosen & built_in else chosen
    return custom, black


async def list_scope(c=None, userlists=None, blacklists=None):
    """The creators ``--user-list`` and ``--black-list`` choose on Fansly: (ids to keep, or None for
    every followed creator; ids to leave out). Lists are matched by name, case ignored, or by id."""
    custom, black = _list_names(userlists, blacklists)
    if not custom and not black:
        return None, set()
    async with _session(c) as c:
        found = {}
        for lst in await api.lists(c):
            for key in (str(lst.get("label") or "").lower(), str(lst.get("id"))):
                found[key] = lst.get("id")
        missing = sorted((custom | black) - set(found))
        if missing:
            log.warning(f"Fansly has no list called {', '.join(missing)}; check the names on Fansly's Lists page")

        async def members(names):
            ids = set()
            for list_id in {found[n] for n in names if n in found}:
                ids.update(await api.list_member_ids(c, list_id))
            return ids

        keep = await members(custom) if custom else None
        return keep, await members(black)


async def get_models(usernames=None, c=None, lists=False, userlists=None, blacklists=None):
    """Creators to scrape, as OnlyFans-shaped model dicts.

    With usernames: every value goes to ``account?usernames=``, and the
    all-digit ones (which may be account ids, or all-digit usernames) to
    ``account?ids=`` as well. Otherwise every followed account
    (``account/<me>/following``, then ``account?ids=``).

    With ``lists``, ``--user-list`` and ``--black-list`` apply: a Fansly list
    named there chooses its members instead of every followed account, and
    the members of a black list are left out.
    ``userlists`` / ``blacklists`` give the list names instead of the run's
    settings, and imply ``lists``: the GUI passes the names on its page. An
    empty ``userlists`` means every followed creator.
    """
    import ofscraper.utils.me as me_util

    usernames = [str(u) for u in (usernames or []) if u and u != "ALL"]
    ids = [u for u in usernames if u.isdigit()]
    if userlists is not None or blacklists is not None:
        lists = True
    async with _session(c) as c:
        keep, skip = await list_scope(c, userlists, blacklists) if lists else (None, set())
        if usernames:
            accounts = list(await api.accounts_by_username(c, usernames))
            if ids:
                accounts.extend(await api.accounts_by_id(c, ids))
            # a name and the id of the same creator return it twice
            seen = set()
            accounts = [
                a for a in accounts
                if str(a.get("id")) not in seen and not seen.add(str(a.get("id")))
            ]
        else:
            if keep is not None:
                ids = sorted(keep)
            else:
                # followed and subscribed creators: subscribing doesn't follow
                # on Fansly, so a subscription can be missing from following
                ids = list(await api.following_ids(c, me_util.get_id()))
                for account_id in await api.subscribed_ids(c):
                    if account_id not in ids:
                        ids.append(account_id)
            accounts = await api.accounts_by_id(c, ids) if ids else []
    if skip:
        log.info(f"Leaving out {sum(str(a.get('id')) in skip for a in accounts)} creators on a --black-list list")
    return [
        normalize.model(a) for a in accounts
        if a.get("id") and a.get("username") and str(a.get("id")) not in skip
    ]
