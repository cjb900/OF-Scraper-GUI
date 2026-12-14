"""Fansly posts by link or post id, for ``manual`` (the GUI's "Scrape
individual posts by URL or Post ID").

A post link is ``https://fansly.com/post/<id>``; a bare number is taken as a
post id. The posts are read with ``post?ids=`` and grouped by the creator
that made them, so no creator has to be named.
"""

import logging
import re

from ofscraper.sites.fansly import api, normalize

log = logging.getLogger("shared")

POST_LINK = re.compile(r"fansly\.com/post/(\d+)", re.IGNORECASE)
POST_ID = re.compile(r"^\d+$")
# post ids asked for in one call
IDS_PER_CALL = 50


def post_id(text):
    """The post id in a Fansly post link, or the text itself when it is a
    number; None for anything else."""
    text = str(text or "").strip()
    found = POST_LINK.search(text)
    if found:
        return found.group(1)
    if POST_ID.match(text):
        return text
    return None


async def posts_by_creator(c, post_ids):
    """{creator id: (username, [post dicts])} for the posts Fansly returns.

    Posts that Fansly doesn't return (deleted, or an id that isn't a post)
    are logged and left out.
    """
    ids = list(dict.fromkeys(str(i) for i in post_ids))
    owners = {}
    items = []
    for start in range(0, len(ids), IDS_PER_CALL):
        batch = ids[start : start + IDS_PER_CALL]
        response = await api.get_json(c, f"post?ids={api._ids(batch)}") or {}
        for post in response.get("posts") or []:
            owners[str(post.get("id"))] = post.get("accountId")
        items.extend(normalize.posts(response, await api.missing_media(c, response)))
    found = {str(item["id"]) for item in items}
    not_found = [i for i in ids if i not in found]
    if not_found:
        log.info(f"Fansly returned no post for: {', '.join(not_found)}")

    by_creator = {}
    for item in items:
        owner = owners.get(str(item["id"]))
        if not owner:
            log.info(f"Fansly post {item['id']} has no creator; skipped")
            continue
        by_creator.setdefault(int(owner), []).append(item)
    if not by_creator:
        return {}
    accounts = await api.accounts_by_id(c, list(by_creator))
    names = {int(a["id"]): a.get("username") for a in accounts or [] if a.get("id")}
    out = {}
    for creator_id, posts in by_creator.items():
        username = names.get(creator_id)
        if not username:
            log.info(f"No Fansly account for creator {creator_id}; its posts are skipped")
            continue
        out[creator_id] = (username, posts)
    return out
