"""A long subscription list under rate limits (429s, about one page every
2 s) took longer than the model-list timeout. The fetch was still getting
pages when the GUI stopped it, and Select Models showed Unable to Load
Models. The timeout should only end a fetch that has stopped getting pages."""

import asyncio
import contextlib

import pytest

import ofscraper.data.api.subscriptions.subscriptions as subscriptions
from ofscraper.gui.utils import model_fetch


class _Resp:
    status = 200

    def __init__(self, data):
        self._data = data

    async def json_(self):
        return self._data


class _SlowPages:
    """Pages of 10 creators, each one *delay* seconds after the last."""

    def __init__(self, pages, delay):
        self.pages = pages
        self.delay = delay

    @contextlib.asynccontextmanager
    async def requests_async(self, url):
        offset = int(url.rsplit("=", 1)[1])
        await asyncio.sleep(self.delay)
        page = offset // 10
        users = [{"id": offset + i, "username": f"u{offset + i}"} for i in range(10)]
        yield _Resp({"list": users, "hasMore": page + 1 < self.pages})


@pytest.fixture
def fetch(monkeypatch):
    import ofscraper.data.models.utils.retriver as retriver
    import ofscraper.utils.of_env.of_env as of_env
    from ofscraper.gui import site_context

    real_getattr = of_env.getattr

    def fake_getattr(key, *a, **k):
        if key == "subscriptionsActiveEP":
            return "https://example.invalid/subscribes?limit=10&offset={}"
        return real_getattr(key, *a, **k)

    monkeypatch.setattr(of_env, "getattr", fake_getattr)
    monkeypatch.setattr(site_context, "is_fansly", lambda: False)
    monkeypatch.setattr(model_fetch, "_check_onlyfans_auth", lambda *a: None)
    monkeypatch.setattr(model_fetch, "_without_named_creators", contextlib.nullcontext)
    monkeypatch.setattr(model_fetch, "_to_plain_dicts", lambda data: list(data))

    def run(session, timeout):
        async def get_models():
            return await subscriptions.process_task(
                [subscriptions.scrape_subscriptions_active(session)], "active"
            )

        monkeypatch.setattr(retriver, "get_models", get_models)
        return model_fetch.fetch_subscription_models(timeout_sec=timeout)

    return run


def test_a_slow_list_that_keeps_getting_pages_loads(fetch, monkeypatch):
    monkeypatch.setattr(model_fetch, "_STALL_SEC", 0.5)
    # 8 pages, 0.1 s apart: 0.8 s in all, past the 0.3 s timeout
    out = fetch(_SlowPages(pages=8, delay=0.1), timeout=0.3)
    assert len(out) == 80


def test_a_fetch_that_stops_getting_pages_still_times_out(fetch, monkeypatch):
    monkeypatch.setattr(model_fetch, "_STALL_SEC", 0.3)
    # the second page never comes in time
    with pytest.raises(Exception, match="timed out"):
        fetch(_SlowPages(pages=3, delay=2.0), timeout=0.3)


def test_the_overall_limit_ends_a_fetch_that_never_finishes(fetch, monkeypatch):
    monkeypatch.setattr(model_fetch, "_STALL_SEC", 0.5)
    monkeypatch.setattr(model_fetch, "_MAX_TOTAL_SEC", 0.6)
    with pytest.raises(Exception, match="timed out"):
        fetch(_SlowPages(pages=1000, delay=0.05), timeout=0.3)
