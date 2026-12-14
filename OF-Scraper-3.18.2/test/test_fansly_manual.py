"""Scrape individual posts on Fansly: ``manual`` takes Fansly post links and
post ids, reads the posts with ``post?ids=`` and groups them by creator.

No request is sent anywhere: a fake session answers from the anonymised
fixtures in ``test/fixtures/fansly``.
"""

import asyncio
import contextlib
from types import SimpleNamespace

import pytest

import ofscraper.commands.manual as manual
import ofscraper.managers.manager as manager
import ofscraper.sites as sites
from ofscraper.sites.fansly import manual as fansly_manual
from test.test_fansly_api import (
    BUNDLE_IDS,
    BUNDLE_POST,
    CREATOR,
    CREATOR_ID,
    LOCKED_POST,
    FakeSession,
    envelope,
    fansly,  # noqa: F401  (fixture)
    load,
)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("https://fansly.com/post/100000000000000004", "100000000000000004"),
        ("fansly.com/post/100000000000000004?ref=x", "100000000000000004"),
        ("https://FANSLY.com/post/100000000000000004/", "100000000000000004"),
        ("  100000000000000004  ", "100000000000000004"),
        ("https://onlyfans.com/123456789/a_creator", None),
        ("https://fansly.com/a_creator/posts", None),
        ("", None),
    ],
)
def test_post_id(text, expected):
    assert fansly_manual.post_id(text) == expected


def post_route(asked):
    def route(path, query):
        if path == "post":
            asked.append(query["ids"].split(","))
            timeline = load("timeline.json")["response"]
            wanted = set(query["ids"].split(","))
            timeline["posts"] = [p for p in timeline["posts"] if p["id"] in wanted]
            return envelope(timeline)
        if path == "account/media":
            wanted = query["ids"].split(",")
            media = load("timeline_missing_media.json")["response"]
            return envelope([m for m in media if m["id"] in wanted])
        if path == "account":
            assert query["ids"] == str(CREATOR_ID)
            return load("account.json")
        raise AssertionError(f"unexpected Fansly call {path}")

    return route


def test_posts_grouped_by_creator(fansly):
    asked = []
    c = FakeSession(post_route(asked))
    found = asyncio.run(
        fansly_manual.posts_by_creator(c, [str(BUNDLE_POST), str(LOCKED_POST), "999"])
    )
    assert list(found) == [CREATOR_ID]
    username, items = found[CREATOR_ID]
    assert username == CREATOR
    assert sorted(p["id"] for p in items) == [BUNDLE_POST, LOCKED_POST]
    bundle = next(p for p in items if p["id"] == BUNDLE_POST)
    # the media the post response leaves out are fetched too
    assert [m["fansly"]["accountMediaId"] for m in bundle["media"]] == BUNDLE_IDS
    assert asked == [[str(BUNDLE_POST), str(LOCKED_POST), "999"]]


def test_manual_reads_fansly_links(fansly, monkeypatch):
    """``ofscraper manual -u <fansly link>`` on a Fansly profile."""
    monkeypatch.setattr(sites, "is_fansly", lambda: True)
    asked = []
    c = FakeSession(post_route(asked))

    @contextlib.asynccontextmanager
    async def session(**kwargs):
        yield c

    monkeypatch.setattr(
        manager, "Manager", SimpleNamespace(session=SimpleNamespace(aget_ofsession=session))
    )
    monkeypatch.setattr(manual, "url_helper", lambda urls: map(str.strip, urls))
    out = manual.process_urls(
        [
            f"https://fansly.com/post/{BUNDLE_POST}",
            f"{LOCKED_POST}",
            "https://onlyfans.com/123/a_creator",
        ]
    )
    assert list(out) == [CREATOR_ID]
    collection = out[CREATOR_ID]["collection"]
    assert collection.username == CREATOR and collection.model_id == CREATOR_ID
    assert sorted(p.id for p in collection.posts) == [BUNDLE_POST, LOCKED_POST]
    assert asked == [[str(BUNDLE_POST), str(LOCKED_POST)]]
