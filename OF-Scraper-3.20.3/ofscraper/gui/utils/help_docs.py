"""The GitHub docs (README + docs/*.md), rendered for the Help / README page.

The patch ships copies of the repository's README.md and docs/*.md in
``ofscraper/gui/help/docs/`` (rebuild_patch_zip.py refreshes them), so the
GUI shows the same text as GitHub. This module turns that Markdown into the
HTML subset QTextBrowser understands:

- headings get GitHub's anchor ids (``#about--text-size``), and an
  ``<a id="x"></a>`` line just above a heading becomes another name for it
  (the ? buttons use those names);
- ``<details><summary>`` blocks become a clickable "▸ summary" line
  (QTextBrowser has no <details>); the page keeps which ones are open;
- ``> [!WARNING]`` style alerts become a coloured box;
- pictures load from GitHub (relative paths from the repository's raw files)
  into a cache, and show their description text until loaded or when offline.

Nothing here needs a running QApplication except ``HelpImageCache``.
"""

from __future__ import annotations

import hashlib
import html
import logging
import posixpath
import re
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import quote, unquote, urlsplit

log = logging.getLogger("shared")

GITHUB_REPO = "cjb900/OF-Scraper-GUI"
DOCS_REF = "main"
# Pictures added after the last release are only on the testing branch.
FALLBACK_REFS = ("testing",)
RAW_BASE = "https://raw.githubusercontent.com/" + GITHUB_REPO + "/{ref}/{path}"
BLOB_BASE = "https://github.com/" + GITHUB_REPO + "/blob/{ref}/{path}"
MAX_IMAGE_BYTES = 15 * 1024 * 1024

DOCS_DIR = Path(__file__).resolve().parents[1] / "help" / "docs"

# (repository path, title in the page list). The bundled copy of each is
# DOCS_DIR / basename.
DOC_PAGES: list[tuple[str, str]] = [
    ("README.md", "README"),
    ("docs/install.md", "Install"),
    ("docs/gui-guide.md", "GUI guide"),
    ("docs/gui-reference.md", "GUI reference"),
    ("docs/command-line.md", "Command line"),
    ("docs/docker.md", "Docker"),
    ("docs/postgresql.md", "PostgreSQL"),
    ("docs/plugins.md", "Plugins"),
    ("docs/versions.md", "Versions"),
    ("docs/troubleshooting.md", "Troubleshooting"),
    ("docs/testing-tools.md", "Testing tools"),
]
DOC_PATHS = {p for p, _ in DOC_PAGES}
REFERENCE_PAGE = "docs/gui-reference.md"


def bundled_path(repo_path: str) -> Path:
    return DOCS_DIR / posixpath.basename(repo_path)


def read_doc(repo_path: str) -> str | None:
    try:
        return bundled_path(repo_path).read_text(encoding="utf-8")
    except Exception:
        return None


def github_url(repo_path: str, fragment: str = "") -> str:
    url = BLOB_BASE.format(ref=DOCS_REF, path=quote(repo_path))
    return url + ("#" + fragment if fragment else "")


def raw_urls(repo_path: str) -> list[str]:
    return [RAW_BASE.format(ref=r, path=quote(repo_path)) for r in (DOCS_REF, *FALLBACK_REFS)]


# --- links ----------------------------------------------------------------------------------

def _repo_join(base_repo_path: str, href_path: str) -> str:
    return posixpath.normpath(posixpath.join(posixpath.dirname(base_repo_path), unquote(href_path)))


def resolve_link(href: str, current: str) -> tuple[str, str, str]:
    """Where a link in ``current`` (a repo path) goes.

    Returns (kind, target, fragment): ("anchor", current, frag) for an anchor
    on this page, ("doc", repo_path, frag) for another bundled page,
    ("toggle", n, "") for a details line, ("external", url, "") otherwise.
    """
    href = (href or "").strip()
    if href.startswith("toggle:"):
        return "toggle", href[len("toggle:"):], ""
    if href.startswith("#"):
        return "anchor", current, href[1:]
    parts = urlsplit(href)
    if parts.scheme or href.startswith("//"):
        return "external", href, ""
    path, frag = parts.path, parts.fragment
    if not path:
        return "anchor", current, frag
    target = _repo_join(current, path)
    if target in DOC_PATHS:
        return "doc", target, frag
    return "external", github_url(target, frag), ""


def image_source(src: str, current: str) -> str:
    """Absolute URL for a picture (relative paths point at the repo's raw files)."""
    src = html.unescape((src or "").strip())
    parts = urlsplit(src)
    if parts.scheme in ("http", "https"):
        return src
    return raw_urls(_repo_join(current, parts.path))[0]


# --- slugs ----------------------------------------------------------------------------------

_TAG = re.compile(r"<[^>]+>")


def github_slug(text: str, seen: dict[str, int] | None = None) -> str:
    """GitHub's heading id: lower case, punctuation dropped, spaces to hyphens."""
    t = html.unescape(_TAG.sub("", text or "")).strip().lower()
    t = re.sub(r"[^\w\- ]", "", t)
    t = t.replace(" ", "-")
    if seen is not None:
        n = seen.get(t, 0)
        seen[t] = n + 1
        if n:
            t = f"{t}-{n}"
    return t


# --- rendering ------------------------------------------------------------------------------

@dataclass
class Heading:
    level: int
    text: str
    slug: str


@dataclass
class RenderedPage:
    html: str
    headings: list[Heading] = field(default_factory=list)
    anchors: dict[str, str] = field(default_factory=dict)  # name -> anchor name in the HTML
    details_count: int = 0
    images: list[str] = field(default_factory=list)  # URLs this render asked for


# state(url) -> ("ready", local path, (w, h)) | ("failed", "", None) | ("pending", "", None)
ImageState = Callable[[str], tuple]

_ANCHOR_LINE = re.compile(r'^\s*<a\s+(?:id|name)="([^"]+)"\s*>\s*</a>\s*$')
_HEADING_LINE = re.compile(r"^#{1,6}\s")
_DETAILS = re.compile(
    r"<details>\s*<summary>(.*?)</summary>(.*?)</details>", re.DOTALL | re.IGNORECASE
)
_ALERT = re.compile(r"^>\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$", re.IGNORECASE)
_FENCE = re.compile(r"^\s*(```|~~~)")
# not indented: an indented one sits inside a <p align="center"> or a <td>
_LOOSE_IMG = re.compile(r"^<img\b[^>]*>\s*$", re.IGNORECASE)
# GitHub Actions status badges use SVG that Qt draws as an empty red box:
# their description is shown instead
_ACTIONS_BADGE = re.compile(r"/actions/workflows/[^\s\"']+/badge\.svg", re.IGNORECASE)

ALERT_LOOK = {
    "NOTE": ("ℹ️ Note", "blue"),
    "TIP": ("💡 Tip", "green"),
    "IMPORTANT": ("❗ Important", "mauve"),
    "WARNING": ("⚠️ Warning", "yellow"),
    "CAUTION": ("⛔ Caution", "red"),
}


def _preprocess(md: str, expanded: set[int]) -> tuple[str, int]:
    """Anchor lines, alerts and details blocks, before Markdown."""
    lines = md.splitlines()
    out: list[str] = []
    in_fence = False
    i = 0
    while i < len(lines):
        line = lines[i]
        if _FENCE.match(line):
            in_fence = not in_fence
            out.append(line)
            i += 1
            continue
        if in_fence:
            out.append(line)
            i += 1
            continue
        m = _ANCHOR_LINE.match(line)
        if m:
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and _HEADING_LINE.match(lines[j]):
                # another name for that heading
                lines[j] = lines[j].rstrip() + f" <!--alias:{m.group(1)}-->"
            else:
                out.append(f'<p><a name="{html.escape(m.group(1))}">&#8203;</a></p>')
                out.append("")
            i += 1
            continue
        if _LOOSE_IMG.match(line):
            # a picture on a line of its own: Qt's renderer joins a loose one
            # to the paragraph before it, which put an opened Screenshot's
            # picture above its "▾ Screenshot" line
            out.append(f"<p>{line.strip()}</p>")
            i += 1
            continue
        am = _ALERT.match(line)
        if am:
            kind = am.group(1).upper()
            body = []
            i += 1
            while i < len(lines) and lines[i].startswith(">"):
                body.append(lines[i][1:].lstrip() if lines[i].startswith("> ") or lines[i] == ">" else lines[i][1:])
                i += 1
            out.append(f"<!--alert:{kind}-->")
            out.append("")
            out.extend(body)
            out.append("")
            out.append("<!--/alert-->")
            out.append("")
            continue
        out.append(line)
        i += 1
    text = "\n".join(out)

    count = 0

    def _details(m: re.Match) -> str:
        nonlocal count
        n = count
        count += 1
        summary = _TAG.sub("", m.group(1)).strip() or "Details"
        is_open = n in expanded
        arrow = "▾" if is_open else "▸"
        line = f'\n<p class="summary"><a href="toggle:{n}">{arrow} {html.escape(summary, quote=False)}</a></p>\n\n'
        return line + (m.group(2) + "\n\n" if is_open else "")

    text = _DETAILS.sub(_details, text)
    return text, count


def _markdown_to_html(text: str) -> str:
    try:
        from markdown_it import MarkdownIt

        md = MarkdownIt("commonmark", {"html": True, "typographer": False})
        md.enable("table")
        try:
            md.enable("strikethrough")
        except Exception:
            pass
        return md.render(text)
    except ImportError:
        from PyQt6.QtGui import QTextDocument

        doc = QTextDocument()
        doc.setMarkdown(text)
        return doc.toHtml()


_IMG = re.compile(r"<img\b([^>]*)>", re.IGNORECASE)
_ATTR = re.compile(r'([a-zA-Z_:-]+)\s*=\s*("([^"]*)"|\'([^\']*)\'|([^\s>]+))')
_HEADING_HTML = re.compile(r"<h([1-6])([^>]*)>(.*?)</h\1>", re.DOTALL | re.IGNORECASE)
_ALIAS = re.compile(r"\s*<!--alias:([^>]+?)-->")
_TABLE = re.compile(r"<table\b([^>]*)>(.*?)</table>", re.DOTALL | re.IGNORECASE)


def _attrs(s: str) -> dict[str, str]:
    out = {}
    for m in _ATTR.finditer(s or ""):
        val = m.group(3) if m.group(3) is not None else (m.group(4) if m.group(4) is not None else m.group(5))
        out[m.group(1).lower()] = val
    return out


def _image_html(attr_text: str, current: str, base_width: int, state: ImageState, wanted: list[str]) -> str:
    a = _attrs(attr_text)
    if "data-done" in a:
        return f"<img{attr_text}>"
    alt = a.get("alt", "") or "picture"
    url = image_source(a.get("src", ""), current)
    if _ACTIONS_BADGE.search(url or ""):
        # plain text, so the link around it shows it in link colour (the grey
        # italic note read like a picture that didn't load)
        return html.escape(html.unescape(alt), quote=False)

    st = state(url) if url else ("failed", "", None)
    if st[0] != "ready":
        if st[0] == "pending":
            wanted.append(url)
            return f'<span class="imgnote">🖼 Loading picture… ({html.escape(html.unescape(alt), quote=False)})</span>'
        return (
            f'<span class="imgnote">🖼 {html.escape(html.unescape(alt), quote=False)}</span> '
            f'<a href="{html.escape(url)}">(open picture)</a>'
        )
    path, size = st[1], st[2]
    natural_w = size[0] if size else 0
    w_attr = (a.get("width") or "").strip()
    width = 0
    if w_attr.endswith("%"):
        try:
            width = int(base_width * float(w_attr[:-1]) / 100)
        except ValueError:
            width = 0
    elif w_attr.isdigit():
        width = int(w_attr)
    if not width:
        width = natural_w or base_width
    width = max(16, min(width, base_width))
    from PyQt6.QtCore import QUrl

    src = QUrl.fromLocalFile(path).toString()
    return f'<img data-done="1" src="{html.escape(src)}" width="{width}" alt="{html.escape(html.unescape(alt))}">'


def render_markdown(
    md: str,
    *,
    current: str,
    expanded: set[int] | None = None,
    image_state: ImageState | None = None,
    width: int = 900,
    font_px: int = 13,
    colors: Callable[[str], str] | None = None,
) -> RenderedPage:
    """Render one doc page (``current`` is its repository path)."""
    expanded = expanded or set()
    colors = colors or (lambda _n: "#888888")
    image_state = image_state or (lambda _u: ("failed", "", None))
    text, details_count = _preprocess(md or "", expanded)
    body = _markdown_to_html(text)

    page = RenderedPage(html="", details_count=details_count)

    # headings: GitHub ids + aliases
    seen: dict[str, int] = {}

    def _heading(m: re.Match) -> str:
        level, attrs, inner = int(m.group(1)), m.group(2), m.group(3)
        aliases = _ALIAS.findall(inner)
        inner = _ALIAS.sub("", inner)
        slug = github_slug(inner, seen)
        page.headings.append(Heading(level, html.unescape(_TAG.sub("", inner)).strip(), slug))
        page.anchors[slug] = slug
        for al in aliases:
            page.anchors[al.strip()] = slug
        return f'<h{level}{attrs}><a name="{slug}" style="color:{colors("text")}">{inner}</a></h{level}>'

    body = _HEADING_HTML.sub(_heading, body)
    for name in re.findall(r'<a name="([^"]+)">&#8203;</a>', body):
        page.anchors.setdefault(html.unescape(name), html.unescape(name))

    # alerts
    def _alert_open(m: re.Match) -> str:
        label, color = ALERT_LOOK.get(m.group(1).upper(), ("Note", "blue"))
        c = colors(color)
        return (
            f'<table class="alert" width="100%" cellspacing="0" cellpadding="8"><tr>'
            f'<td width="4" bgcolor="{c}"></td><td>'
            f'<p><b><span style="color:{c}">{label}</span></b></p>'
        )

    body = re.sub(r"<!--alert:(\w+)-->", _alert_open, body)
    body = body.replace("<!--/alert-->", "</td></tr></table>")

    # tables: markdown tables get borders; picture tables share the width
    wanted: list[str] = []
    avail = max(200, int(width) - 24)

    def _table(m: re.Match) -> str:
        attrs, inner = m.group(1), m.group(2)
        is_md = "<thead" in inner.lower()
        rows = re.findall(r"<tr\b.*?</tr>", inner, re.DOTALL | re.IGNORECASE)
        cols = max([len(re.findall(r"<t[dh]\b", r, re.IGNORECASE)) for r in rows] or [1]) or 1
        cell_w = max(80, avail // cols - 16)
        inner = _IMG.sub(lambda im: _image_html(im.group(1), current, cell_w, image_state, wanted), inner)
        if is_md:
            return (
                f'<table class="md" border="1" cellspacing="0" cellpadding="6" '
                f'style="border-collapse:collapse; border-style:solid; border-width:1px; '
                f'border-color:{colors("surface1")}">{inner}</table>'
            )
        if 'class="alert"' in attrs:
            return f"<table{attrs}>{inner}</table>"
        return f'<table width="100%" cellspacing="0" cellpadding="6"{attrs}>{inner}</table>'

    body = _TABLE.sub(_table, body)
    body = _IMG.sub(lambda im: _image_html(im.group(1), current, avail, image_state, wanted), body)
    page.images = list(dict.fromkeys(wanted))

    fp = max(10, min(24, int(font_px)))
    css = f"""
      body {{ font-family: 'Segoe UI', 'Noto Sans', Ubuntu, Helvetica, Arial, sans-serif;
              font-size: {fp}px; color: {colors('text')}; }}
      a {{ color: {colors('blue')}; text-decoration: none; }}
      h1 {{ font-size: {fp + 13}px; margin: 18px 0 8px 0; }}
      h2 {{ font-size: {fp + 8}px; margin: 22px 0 8px 0; }}
      h3 {{ font-size: {fp + 4}px; margin: 18px 0 6px 0; }}
      h4 {{ font-size: {fp + 2}px; margin: 14px 0 6px 0; }}
      h5, h6 {{ font-size: {fp + 1}px; margin: 12px 0 4px 0; }}
      p {{ margin: 6px 0 10px 0; }}
      code {{ font-family: Consolas, 'DejaVu Sans Mono', monospace; background-color: {colors('surface0')}; }}
      pre {{ font-family: Consolas, 'DejaVu Sans Mono', monospace; background-color: {colors('mantle')};
             padding: 8px; margin: 6px 0 12px 0; }}
      blockquote {{ color: {colors('subtext')}; margin-left: 16px; }}
      hr {{ border: 0; border-top: 1px solid {colors('sep')}; }}
      th {{ background-color: {colors('mantle')}; font-weight: 600; }}
      .summary {{ font-weight: 600; margin: 4px 0 8px 0; }}
      .imgnote {{ color: {colors('muted')}; font-style: italic; }}
      .alert {{ background-color: {colors('mantle')}; margin: 8px 0 12px 0; }}
    """
    page.html = f"<html><head><style>{css}</style></head><body>{body}{'<br/>' * 6}</body></html>"
    return page


# --- picture cache --------------------------------------------------------------------------

def _patch_id() -> str:
    try:
        from ofscraper.gui.patch_version import PATCH_ID

        return re.sub(r"[^\w.-]", "_", str(PATCH_ID))
    except Exception:
        return "unknown"


def default_cache_dir() -> Path:
    try:
        import ofscraper.utils.paths.common as common_paths

        root = Path(common_paths.get_config_home())
    except Exception:
        root = Path.home() / ".config" / "ofscraper"
    return root / "gui_help_cache"


def _fetch(url: str, timeout: float = 20.0) -> bytes:
    import httpx

    candidates = [url]
    raw_main = RAW_BASE.format(ref=DOCS_REF, path="")
    if url.startswith(raw_main):
        rest = url[len(raw_main):]
        candidates += [RAW_BASE.format(ref=r, path="") + rest for r in FALLBACK_REFS]
    last: Exception | None = None
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        for u in candidates:
            try:
                with client.stream("GET", u) as r:
                    if r.status_code == 404:
                        last = RuntimeError(f"404 for {u}")
                        continue
                    r.raise_for_status()
                    data = bytearray()
                    for chunk in r.iter_bytes():
                        data.extend(chunk)
                        if len(data) > MAX_IMAGE_BYTES:
                            raise RuntimeError("picture too large")
                    return bytes(data)
            except Exception as e:  # try the next ref only on 404
                last = e
                if "404" not in str(e):
                    break
    raise last or RuntimeError("download failed")


def _image_size(path: Path) -> tuple[int, int] | None:
    try:
        from PyQt6.QtGui import QImageReader

        reader = QImageReader(str(path))
        s = reader.size()
        if s.isValid() and s.width() > 0:
            return s.width(), s.height()
        img = reader.read()
        if not img.isNull():
            return img.width(), img.height()
    except Exception:
        pass
    return None


try:
    from PyQt6.QtCore import QObject, pyqtSignal

    class HelpImageCache(QObject):
        """Downloads doc pictures in the background and keeps them on disk.

        Files live in ``<config>/gui_help_cache/<patch id>/``; a new patch
        starts a fresh folder (pictures may have been retaken) and removes
        the old ones. ``changed`` fires (in the GUI thread) when a picture
        arrives or fails.
        """

        changed = pyqtSignal()
        _done = pyqtSignal(str, str)  # url, local path ("" = failed)

        def __init__(self, cache_dir: Path | None = None, fetch=None, parent=None):
            super().__init__(parent)
            base = Path(cache_dir) if cache_dir else default_cache_dir()
            self._dir = base / _patch_id()
            self._fetch = fetch or _fetch
            self._ready: dict[str, tuple[str, tuple[int, int] | None]] = {}
            self._failed: set[str] = set()
            self._pending: set[str] = set()
            self._lock = threading.Lock()
            self._pool: ThreadPoolExecutor | None = None
            self._done.connect(self._on_done)
            try:
                if base.is_dir():
                    for old in base.iterdir():
                        if old.is_dir() and old.name != self._dir.name:
                            shutil.rmtree(old, ignore_errors=True)
            except Exception:
                pass

        def _file_for(self, url: str) -> Path:
            ext = posixpath.splitext(urlsplit(url).path)[1].lower()
            if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"):
                ext = ".img"
            return self._dir / (hashlib.sha1(url.encode("utf-8")).hexdigest() + ext)

        def state(self, url: str) -> tuple:
            if url in self._ready:
                path, size = self._ready[url]
                return "ready", path, size
            if url in self._failed:
                return "failed", "", None
            f = self._file_for(url)
            if f.is_file() and f.stat().st_size > 0:
                size = _image_size(f)
                if size:
                    self._ready[url] = (str(f), size)
                    return "ready", str(f), size
            return "pending", "", None

        def request(self, urls) -> None:
            for url in urls:
                with self._lock:
                    if url in self._pending or url in self._ready or url in self._failed:
                        continue
                    self._pending.add(url)
                if self._pool is None:
                    self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="help-img")
                self._pool.submit(self._work, url)

        def retry_failed(self) -> None:
            self._failed.clear()

        def _work(self, url: str) -> None:
            path = ""
            try:
                data = self._fetch(url)
                f = self._file_for(url)
                f.parent.mkdir(parents=True, exist_ok=True)
                tmp = f.with_suffix(f.suffix + ".part")
                tmp.write_bytes(data)
                tmp.replace(f)
                path = str(f)
            except Exception as e:
                log.debug(f"[GUI] Help picture not loaded ({url}): {e}")
            try:
                self._done.emit(url, path)
            except RuntimeError:
                pass  # cache object already gone

        def _on_done(self, url: str, path: str) -> None:
            with self._lock:
                self._pending.discard(url)
            size = _image_size(Path(path)) if path else None
            if path and size:
                self._ready[url] = (path, size)
            else:
                self._failed.add(url)
            self.changed.emit()

        def shutdown(self) -> None:
            if self._pool is not None:
                self._pool.shutdown(wait=False, cancel_futures=True)
                self._pool = None

except ImportError:  # pragma: no cover - PyQt6 is always there in the GUI
    HelpImageCache = None  # type: ignore
