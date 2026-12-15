"""Select Action on the Fansly tab: User Lists is offered with Fansly wording,
and the posts check is labelled with Fansly's timeline and walls."""
import pytest

pytestmark = pytest.mark.unit

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

from ofscraper.gui import site_context  # noqa: E402
from ofscraper.gui.pages import action_page  # noqa: E402

POSTS = "Check posts: build table of timeline/pinned/archived media"


@pytest.fixture
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    elif not isinstance(app, QtWidgets.QApplication):
        pytest.skip("a QCoreApplication from another test is already running")
    return app


def _page(monkeypatch, site):
    monkeypatch.setattr(site_context, "current_site", lambda: site)
    return action_page.ActionPage()


def _radio_texts(page):
    return [b.text() for b in page._button_group.buttons()]


def _hint(page):
    labels = page._userlist_widget.findChildren(QtWidgets.QLabel)
    return " ".join(l.text() for l in labels)


def test_check_choice_text():
    assert action_page._check_choice_text(POSTS, False) == (POSTS, action_page._CHECK_TIPS[POSTS])
    shown, tip = action_page._check_choice_text(POSTS, True)
    assert shown == "Check posts: build table of timeline/walls media"
    assert "wall" in tip and "pinned" not in tip
    other = "Check messages: build table of message & paid media"
    assert action_page._check_choice_text(other, True)[0] == other


def test_fansly_offers_user_lists(qapp, monkeypatch):
    page = _page(monkeypatch, site_context.FANSLY)
    assert not page._userlist_widget.isHidden()
    hint = _hint(page)
    assert "My lists" in hint and "OnlyFans" not in hint
    assert "VIP Accounts" in hint and "everyone you follow" in hint
    labels = [l.text() for l in page._userlist_widget.findChildren(QtWidgets.QLabel)]
    assert "My Lists:" in labels and "User Lists:" not in labels
    assert "Fansly" in page._userlist_input.toolTip()
    page._userlist_input.setText("Test, vip")
    assert page.get_userlist() == ["test", "vip"]
    texts = _radio_texts(page)
    assert "Check posts: build table of timeline/walls media" in texts
    assert POSTS not in texts


def test_onlyfans_user_lists(qapp, monkeypatch):
    page = _page(monkeypatch, site_context.ONLYFANS)
    assert not page._userlist_widget.isHidden()
    hint = _hint(page)
    assert "OnlyFans user list" in hint and "VIP" not in hint
    labels = [l.text() for l in page._userlist_widget.findChildren(QtWidgets.QLabel)]
    assert "User Lists:" in labels and "My Lists:" not in labels
    page._userlist_input.setText("VIP, testing")
    assert page.get_userlist() == ["vip", "testing"]
    page._on_action_changed(0)
    assert not page._userlist_widget.isHidden()
    assert POSTS in _radio_texts(page)


MANUAL = "Scrape individual posts by URL or Post ID"


def _manual_radio(page):
    return next(b for b in page._button_group.buttons() if b.property("actions") == {"manual_url"})


@pytest.mark.parametrize("site, name, other", [
    (site_context.FANSLY, "Fansly", "OnlyFans"),
    (site_context.ONLYFANS, "OnlyFans", "Fansly"),
])
def test_individual_posts_offered_with_site_wording(qapp, monkeypatch, site, name, other):
    page = _page(monkeypatch, site)
    radio = _manual_radio(page)
    assert radio.text() == MANUAL and not radio.isHidden()
    assert name in radio.toolTip() and other not in radio.toolTip()


@pytest.mark.parametrize("site, link, other", [
    (site_context.FANSLY, "https://fansly.com/post/", "onlyfans.com"),
    (site_context.ONLYFANS, "https://onlyfans.com/", "fansly.com"),
])
def test_url_page_wording(qapp, monkeypatch, site, link, other):
    from ofscraper.gui.pages.url_input_page import UrlInputPage

    monkeypatch.setattr(site_context, "current_site", lambda: site)
    page = UrlInputPage()
    text = " ".join(l.text() for l in page.findChildren(QtWidgets.QLabel))
    placeholder = page.url_input.placeholderText()
    assert link in text and link in placeholder
    assert other not in text and other not in placeholder


def test_fansly_url_page_names_every_link_ofscraper_takes(qapp, monkeypatch):
    # 3.19.0's Fansly manual also takes conversation and message links
    from ofscraper.gui.pages.url_input_page import UrlInputPage
    from ofscraper.sites.fansly import manual as fansly_manual

    monkeypatch.setattr(site_context, "current_site", lambda: site_context.FANSLY)
    page = UrlInputPage()
    text = " ".join(l.text() for l in page.findChildren(QtWidgets.QLabel))
    links = [w for w in text.split() if w.startswith("https://fansly.com/")]
    assert len(links) == 3
    assert fansly_manual.post_id(links[0])
    assert fansly_manual.message_link(links[1])[1] is None  # a conversation
    assert fansly_manual.message_link(links[2])[1]  # one message
    assert "Message links and profile links aren't accepted" not in text
