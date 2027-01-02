"""The Help page's text for the Rust window, which draws and scrolls it: this
only passes on the HTML and says where to go (``jump``)."""

from __future__ import annotations

import html as _html
import re
from html.parser import HTMLParser

from ofscraper.gui.core.events import Signal
from ofscraper.gui.core.widgets import QTextBrowser

_HEAD = re.compile(r"<head>.*?</head>", re.DOTALL)
_PRE = re.compile(r"<pre\b[^>]*>(.*?)</pre>", re.DOTALL)
_HEADING = re.compile(r"(<h[1-6]\b[^>]*>)(.*?)(</h[1-6]>)", re.DOTALL)
_SUMMARY = re.compile(r'<p class="summary">(.*?)</p>', re.DOTALL)


def for_the_window(page: str) -> str:
    """The styles it goes by, written on the text; code keeps its lines."""

    def code(m):
        text = re.sub(r"</?code\b[^>]*>", "", m[1])
        lines = (line.replace("\t", "    ").replace(" ", "&nbsp;") for line in text.split("\n"))
        return "".join(f"<pre><code>{line}</code></pre>" for line in lines if line)

    page = _PRE.sub(code, _HEAD.sub("", page))
    page = _SUMMARY.sub(r"<p><b>\1</b></p>", page)
    page = _HEADING.sub(r"\1<b>\2</b>\3", page)
    page = page.replace('<span class="imgnote">', '<span style="font-style:italic">')
    return page.replace('<img data-done="1" ', "<img ")


class _Paragraphs(HTMLParser):
    """The text as the window splits it up, and where the anchors are."""

    BREAKS = frozenset("p div ul ol table tr td th pre blockquote li h1 h2 h3 h4 h5 hr".split())

    def __init__(self, page: str):
        super().__init__()
        self.texts = [""]
        self.anchors: dict = {}
        self.feed(page)
        self.close()
        self.texts = [" ".join(t.split()) for t in self.texts]

    def _fresh(self, tag):
        if tag in self.BREAKS and self.texts[-1].strip():
            self.texts.append("")

    def handle_starttag(self, tag, attrs):
        self._fresh(tag)
        if tag == "br":
            self.texts[-1] += " "
        name = dict(attrs).get("name") if tag == "a" else None
        if name:
            self.anchors.setdefault(name, len(self.texts) - 1)

    def handle_endtag(self, tag):
        self._fresh(tag)

    def handle_data(self, data):
        self.texts[-1] += data


class HelpBrowser(QTextBrowser):
    href_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.jump = None  # for the window: {"name"} or {"text", "nth"}
        self._w_read = None
        self._w_found = (0, 0, 0)  # paragraph, start and end of the last match

    def setHtml(self, page) -> None:
        if page is not None and self.property("doc") != self.property("_found_in"):
            self._w_found = (0, 0, 0)
            self.setProperty("_found_in", self.property("doc"))
        self._w_read = None
        super().setHtml(for_the_window(page or ""))

    def setMarkdown(self, text) -> None:
        self.setHtml(f"<p>{_html.escape(text)}</p>")

    def _w_paragraphs(self) -> _Paragraphs:
        if self._w_read is None:
            self._w_read = _Paragraphs(self.toHtml())
        return self._w_read

    @staticmethod
    def shift_held() -> bool:
        return False  # the window says so with the key

    # where the reader is: the window keeps that itself

    def page_width(self) -> int:
        return 900

    def top_place(self):
        return None

    def place(self) -> int:
        return 0

    def set_place(self, _place) -> None:
        pass

    def go_to(self, name: str, offset=None) -> bool:
        if offset is None:  # with one it only keeps its place
            self.jump = {"name": name}
            self._w_found = (self._w_paragraphs().anchors.get(name, 0), 0, 0)
        return True

    def find_next(self, text: str, backward: bool = False) -> bool:
        """Go to the next (or previous) match, round the end if need be."""
        texts = self._w_paragraphs().texts
        wanted = " ".join(text.split()).lower()
        at, start, end = self._w_found
        at = min(at, len(texts) - 1)
        step = -1 if backward else 1
        for k in range(len(texts) + 1 if wanted else 0):
            i = (at + step * k) % len(texts)
            there = texts[i].lower()
            if k:
                found = there.rfind(wanted) if backward else there.find(wanted)
            else:
                found = there.rfind(wanted, 0, start) if backward else there.find(wanted, end)
            if found >= 0:
                self._w_found = (i, found, found + len(wanted))
                self.jump = {"text": texts[i], "nth": texts[:i].count(texts[i])}
                return True
        self.jump = {"text": "", "nth": 0}  # nothing is marked
        return False
