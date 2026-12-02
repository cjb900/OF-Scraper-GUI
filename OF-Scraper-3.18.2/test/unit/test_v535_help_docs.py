"""v535: the Help / README page shows the GitHub docs (README + docs/*.md)."""
import ast
import pathlib
import re

import pytest

from ofscraper.gui.utils import help_docs as h

pytestmark = pytest.mark.unit

ROOT = pathlib.Path(__file__).resolve().parents[2]  # OF-Scraper-3.18.2
GUI_DIR = ROOT / "ofscraper" / "gui"
REPO = ROOT.parent  # the OF-Scraper-GUI repository (docs/, README.md)


@pytest.fixture
def qapp():
    from PyQt6 import QtWidgets

    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    elif not isinstance(app, QtWidgets.QApplication):
        pytest.skip("a QCoreApplication from another test is already running")
    return app


def _all_pages():
    return {p: h.render_markdown(h.read_doc(p), current=p) for p, _t in h.DOC_PAGES}


# --- the bundled docs -----------------------------------------------------------------------

def test_every_page_is_bundled():
    for repo_path, _title in h.DOC_PAGES:
        assert h.read_doc(repo_path), repo_path


@pytest.mark.skipif(not (REPO / "docs" / "gui-guide.md").is_file(), reason="repository docs not here")
def test_bundled_docs_match_the_repository():
    # rebuild_patch_zip.py copies them; an edited doc without a rebuild shows here
    for repo_path, _title in h.DOC_PAGES:
        assert h.read_doc(repo_path) == (REPO / repo_path).read_text(encoding="utf-8"), repo_path


def test_patch_ships_the_docs_and_the_renderer():
    text = (ROOT / "patch_ofscraper_3.18.2_gui.py").read_text(encoding="utf-8")
    files = ast.literal_eval(re.search(r"^FILES\s*=\s*(\[.*?\])", text, re.M | re.S).group(1))
    assert "gui/utils/help_docs.py" in files
    assert "gui/help/GUI_HELP.md" not in files
    for repo_path, _title in h.DOC_PAGES:
        assert "gui/help/docs/" + pathlib.PurePosixPath(repo_path).name in files
    rebuild = (ROOT / "rebuild_patch_zip.py").read_text(encoding="utf-8")
    for repo_path, _title in h.DOC_PAGES:
        assert f'"{repo_path}"' in rebuild


# --- anchors --------------------------------------------------------------------------------

def _gui_anchors():
    names = set()
    for f in GUI_DIR.rglob("*.py"):
        src = f.read_text(encoding="utf-8", errors="ignore")
        names |= set(re.findall(r'_help_btn\(\s*"([^"]+)"', src))
        names |= set(re.findall(r'help_anchor_requested\.emit\(\s*"([^"]+)"', src))
        names |= set(re.findall(r'scroll_to_anchor\(\s*"([^"]+)"', src))
    cfg = (GUI_DIR / "dialogs" / "config_dialog.py").read_text(encoding="utf-8")
    block = re.search(r"tab_help = \{(.*?)\}", cfg, re.S).group(1)
    names |= set(re.findall(r':\s*"([^"]+)"', block))
    return names


def test_every_question_mark_button_has_a_target():
    names = _gui_anchors()
    assert len(names) > 40, "anchor scan found too few: has the code changed?"
    ref = h.render_markdown(h.read_doc(h.REFERENCE_PAGE), current=h.REFERENCE_PAGE)
    assert sorted(n for n in names if n not in ref.anchors) == []


def test_every_link_in_the_docs_has_a_target():
    pages = _all_pages()
    broken = []
    for repo_path, _t in h.DOC_PAGES:
        md = re.sub(r"```.*?```", "", h.read_doc(repo_path), flags=re.S)
        for href in re.findall(r"\]\(([^)\s]+)\)", md) + re.findall(r'href="([^"]+)"', md):
            kind, target, frag = h.resolve_link(href, repo_path)
            if kind in ("anchor", "doc") and frag and frag not in pages[target].anchors:
                broken.append((repo_path, href))
    assert broken == []


@pytest.mark.parametrize(
    "text, slug",
    [
        ("About & text size", "about--text-size"),
        ("PostgreSQL (optional, 3.18.0)", "postgresql-optional-3180"),
        ("Repairing a broken install (`--force`)", "repairing-a-broken-install---force"),
        ("1) Volumes required", "1-volumes-required"),
    ],
)
def test_github_slugs(text, slug):
    assert h.github_slug(text) == slug


def test_repeated_headings_are_numbered_like_github():
    page = h.render_markdown("## Notes\n\n## Notes\n", current="docs/x.md")
    assert [x.slug for x in page.headings] == ["notes", "notes-1"]


def test_anchor_line_names_the_next_heading():
    page = h.render_markdown('<a id="sca-x"></a>\n### Some option\n\ntext\n', current="docs/x.md")
    assert page.anchors["sca-x"] == "some-option"
    assert "alias" not in page.html  # the marker never shows


# --- links ----------------------------------------------------------------------------------

@pytest.mark.parametrize(
    "href, current, expected",
    [
        ("#quick-start", "README.md", ("anchor", "README.md", "quick-start")),
        ("docs/install.md", "README.md", ("doc", "docs/install.md", "")),
        ("../README.md", "docs/gui-guide.md", ("doc", "README.md", "")),
        ("postgresql.md#backups", "docs/docker.md", ("doc", "docs/postgresql.md", "backups")),
        ("toggle:3", "docs/gui-guide.md", ("toggle", "3", "")),
        ("https://example.com/a", "README.md", ("external", "https://example.com/a", "")),
    ],
)
def test_links_resolve(href, current, expected):
    assert h.resolve_link(href, current) == expected


def test_files_outside_the_docs_open_on_github():
    kind, url, _ = h.resolve_link("../Available%20Plugins", "docs/plugins.md")
    assert kind == "external"
    assert url == f"https://github.com/{h.GITHUB_REPO}/blob/{h.DOCS_REF}/Available%20Plugins"


def test_relative_pictures_come_from_the_repository():
    assert h.image_source("images/CDM.png", "docs/gui-guide.md") == (
        f"https://raw.githubusercontent.com/{h.GITHUB_REPO}/{h.DOCS_REF}/docs/images/CDM.png"
    )
    assert h.image_source("docs/images/logo.png", "README.md").endswith("/docs/images/logo.png")
    assert h.image_source("https://x.test/a.png", "README.md") == "https://x.test/a.png"


# --- rendering ------------------------------------------------------------------------------

DETAILS = "<details><summary>Screenshot</summary>\n\nInside **text**\n\n</details>\n\nAfter\n"


def test_details_are_closed_until_clicked():
    closed = h.render_markdown(DETAILS, current="docs/x.md")
    assert closed.details_count == 1
    assert 'href="toggle:0"' in closed.html and "▸ Screenshot" in closed.html
    assert "Inside" not in closed.html and "After" in closed.html
    opened = h.render_markdown(DETAILS, current="docs/x.md", expanded={0})
    assert "▾ Screenshot" in opened.html and "<strong>text</strong>" in opened.html


def test_alerts_get_a_box():
    page = h.render_markdown("> [!WARNING]\n> Be careful **now**.\n", current="README.md")
    assert "Warning" in page.html and "<strong>now</strong>" in page.html
    assert "[!WARNING]" not in page.html and "<blockquote>" not in page.html


def test_markdown_tables_get_borders():
    page = h.render_markdown("| a | b |\n|---|---|\n| 1 | 2 |\n", current="docs/x.md")
    assert 'border="1"' in page.html


def test_pictures_wait_load_and_fall_back(tmp_path):
    md = '<img src="images/A.png" width="50%" alt="The A page">\n'
    pending = h.render_markdown(md, current="docs/x.md", image_state=lambda u: ("pending", "", None))
    assert "Loading picture" in pending.html and "<img" not in pending.html
    assert pending.images == [h.image_source("images/A.png", "docs/x.md")]

    failed = h.render_markdown(md, current="docs/x.md", image_state=lambda u: ("failed", "", None))
    assert "The A page" in failed.html and "(open picture)" in failed.html and failed.images == []

    f = tmp_path / "a.png"
    f.write_bytes(b"x")
    ready = h.render_markdown(
        md, current="docs/x.md", width=1000, image_state=lambda u: ("ready", str(f), (2000, 1000))
    )
    w = int(re.search(r'<img[^>]*width="(\d+)"', ready.html).group(1))
    assert 400 <= w <= 500  # half of the width, not the picture's 2000 px


def test_pictures_in_a_table_share_its_width(tmp_path):
    f = tmp_path / "a.png"
    f.write_bytes(b"x")
    md = (
        '<table><tr><td><img src="images/A.png" width="100%" alt="a"></td>'
        '<td><img src="images/B.png" width="100%" alt="b"></td></tr></table>\n'
    )
    page = h.render_markdown(
        md, current="docs/x.md", width=1000, image_state=lambda u: ("ready", str(f), (3000, 1500))
    )
    widths = [int(x) for x in re.findall(r'<img[^>]*width="(\d+)"', page.html)]
    assert len(widths) == 2 and all(w <= 500 for w in widths)


def test_code_blocks_are_left_alone():
    page = h.render_markdown('```\n<a id="x"></a>\n## not a heading\n```\n', current="docs/x.md")
    assert page.headings == [] and "x" not in page.anchors


# --- picture cache --------------------------------------------------------------------------

def test_cache_downloads_once_and_keeps_files(qapp, tmp_path):
    from PyQt6.QtCore import QEventLoop
    from PyQt6.QtGui import QImage

    img = QImage(4, 2, QImage.Format.Format_RGB32)
    png = tmp_path / "src.png"
    img.save(str(png))
    calls = []

    def fetch(url):
        calls.append(url)
        if "bad" in url:
            raise RuntimeError("offline")
        return png.read_bytes()

    cache = h.HelpImageCache(cache_dir=tmp_path / "cache", fetch=fetch)
    cache.request(["https://x.test/good.png", "https://x.test/bad.png", "https://x.test/good.png"])
    loop = QEventLoop()
    got = []
    cache.changed.connect(lambda: (got.append(1), len(got) >= 2 and loop.quit()))
    from PyQt6.QtCore import QTimer

    QTimer.singleShot(5000, loop.quit)
    loop.exec()
    assert sorted(calls) == ["https://x.test/bad.png", "https://x.test/good.png"]
    state = cache.state("https://x.test/good.png")
    assert state[0] == "ready" and state[2] == (4, 2)
    assert cache.state("https://x.test/bad.png")[0] == "failed"
    cache.shutdown()

    # a new cache object (next start) finds the file without downloading
    again = h.HelpImageCache(cache_dir=tmp_path / "cache", fetch=fetch)
    assert again.state("https://x.test/good.png")[0] == "ready"
    assert len(calls) == 2


def test_new_patch_starts_a_fresh_cache(qapp, tmp_path, monkeypatch):
    old = tmp_path / "cache" / "old_patch"
    old.mkdir(parents=True)
    (old / "x.png").write_bytes(b"x")
    monkeypatch.setattr(h, "_patch_id", lambda: "new_patch")
    h.HelpImageCache(cache_dir=tmp_path / "cache", fetch=lambda u: b"")
    assert not old.exists()


# --- the page -------------------------------------------------------------------------------

@pytest.fixture
def help_page(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(h, "default_cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(h, "_fetch", lambda url, timeout=20.0: (_ for _ in ()).throw(RuntimeError("no network in tests")))
    from ofscraper.gui.pages.help_page import HelpPage

    page = HelpPage()
    yield page
    page._images.shutdown()
    page.close()
    page.deleteLater()


def test_page_lists_every_doc_and_waits_until_shown(help_page):
    titles = [help_page.page_list.item(i).text() for i in range(help_page.page_list.count())]
    assert titles == [t for _p, t in h.DOC_PAGES]
    assert help_page._rendered is None  # nothing fetched before Help is opened


def test_question_mark_opens_the_reference(help_page):
    help_page.scroll_to_anchor("sca-dry-run")
    assert help_page._current == h.REFERENCE_PAGE
    assert help_page._rendered.anchors["sca-dry-run"] == "dry-run"


def test_links_switch_pages_and_back_returns(help_page):
    help_page._show_page("README.md")
    help_page._handle_href("docs/install.md")
    assert help_page._current == "docs/install.md"
    assert help_page.back_btn.isEnabled()
    help_page._go_back()
    assert help_page._current == "README.md"
    assert help_page.forward_btn.isEnabled()
    help_page._go_forward()
    assert help_page._current == "docs/install.md"


def test_screenshot_lines_open_and_close(help_page):
    help_page._show_page("docs/gui-guide.md")
    n = help_page._rendered.details_count
    assert n > 10
    help_page._handle_href("toggle:0")
    assert help_page._expanded["docs/gui-guide.md"] == {0}
    help_page._toggle_all_details()
    assert help_page._expanded["docs/gui-guide.md"] == set(range(n))
    assert help_page.expand_btn.text() == "Hide all pictures"
    help_page._toggle_all_details()
    assert help_page._expanded["docs/gui-guide.md"] == set()


def test_jump_list_follows_the_page(help_page):
    help_page._show_page("docs/docker.md")
    items = [help_page.jump_combo.itemData(i) for i in range(help_page.jump_combo.count())]
    assert items[0] == "" and len(items) > 5
    page_slugs = {x.slug for x in help_page._rendered.headings}
    assert set(items[1:]) <= page_slugs
