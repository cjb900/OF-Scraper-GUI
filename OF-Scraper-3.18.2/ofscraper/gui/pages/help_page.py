import logging
import html
import re
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QDesktopServices, QTextDocument
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)
from PyQt6.QtCore import QUrl

from ofscraper.gui.signals import app_signals
from ofscraper.gui.utils.ui_scale import apply_font, style_page_title
from ofscraper.gui.styles import c

log = logging.getLogger("shared")

DISCORD_HELP_URL = "https://discord.gg/wN7uxEVHRK"

_RE_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_RE_BOLD = re.compile(r"\*\*(.+?)\*\*")
_RE_CODE = re.compile(r"`([^`]+)`")


def _inline_to_html(text: str) -> str:
    """Convert a small subset of inline markdown to HTML safely."""
    if text is None:
        return ""
    t = html.escape(str(text), quote=False)
    # links first so link text can contain bold/code after escaping
    t = _RE_LINK.sub(r'<a href="\2">\1</a>', t)
    t = _RE_BOLD.sub(r"<b>\1</b>", t)
    t = _RE_CODE.sub(r"<code>\1</code>", t)
    return t


def _help_md_to_html(md: str, font_size_px: int = 13) -> str:
    """Convert our help markdown into HTML with reliable anchors.

    Qt's setMarkdown/scrollToAnchor behavior can be inconsistent, especially with
    embedded HTML anchors. By rendering our own HTML we ensure:
    - TOC links are clickable
    - scrollToAnchor() works with <a id="..."></a>
    """
    try:
        font_size_px = int(font_size_px)
    except Exception:
        font_size_px = 13
    font_size_px = max(11, min(22, font_size_px))
    h2 = font_size_px + 5
    h3 = font_size_px + 3
    h4 = font_size_px + 1

    lines = (md or "").splitlines()
    out = []
    ul_stack = []  # indent levels
    in_para = False

    def close_paragraph():
        nonlocal in_para
        if in_para:
            out.append("</p>")
            in_para = False

    def close_lists(to_level: int = 0):
        nonlocal ul_stack
        while len(ul_stack) > to_level:
            out.append("</ul>")
            ul_stack.pop()

    pending_anchor_id: str | None = None  # buffered from <a id="..."> line

    for raw in lines:
        line = raw.rstrip("\n")

        # Buffer <a id="..."></a> anchor lines rather than emitting them
        # immediately.  Qt's scrollToAnchor() can only find anchors that wrap
        # actual text content, so we defer and attach the id to the next
        # heading.  If something other than a heading follows we fall back to
        # emitting a named span so the anchor is at least present in the DOM.
        if line.strip().startswith("<a ") and line.strip().endswith("</a>"):
            close_paragraph()
            close_lists(0)
            id_match = re.search(r'id=[\"\'\u201c\u201d]([^\"\'\u201c\u201d]+)[\"\'\u201c\u201d]', line.strip())
            if id_match:
                pending_anchor_id = id_match.group(1)
            else:
                out.append(line.strip())
            continue

        # Horizontal rules
        if line.strip() == "---":
            close_paragraph()
            close_lists(0)
            if pending_anchor_id:
                out.append(f'<span id="{pending_anchor_id}" style="display:block;"></span>')
                pending_anchor_id = None
            out.append("<hr/>")
            continue

        # Headings — attach any buffered anchor directly to the heading text
        # so scrollToAnchor() can locate it reliably.
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            close_paragraph()
            close_lists(0)
            level = len(m.group(1))
            text = _inline_to_html(m.group(2).strip())
            # Keep headings within h2-h4 visually (h1 is huge)
            h_level = min(max(level + 1, 2), 4)
            if pending_anchor_id:
                out.append(
                    f'<h{h_level}><a name="{pending_anchor_id}" id="{pending_anchor_id}">'
                    f"{text}</a></h{h_level}>"
                )
                pending_anchor_id = None
            else:
                out.append(f"<h{h_level}>{text}</h{h_level}>")
            continue

        # Blank line: end paragraphs/lists cleanly
        if not line.strip():
            close_paragraph()
            close_lists(0)
            continue

        # List items (supports indentation by 2-space steps)
        lm = re.match(r"^(\s*)-\s+(.*)$", line)
        if lm:
            close_paragraph()
            indent = len(lm.group(1).replace("\t", "  "))
            level = indent // 2
            # open/close lists to current level
            if len(ul_stack) < level + 1:
                while len(ul_stack) < level + 1:
                    out.append("<ul>")
                    ul_stack.append(level)
            elif len(ul_stack) > level + 1:
                close_lists(level + 1)
            out.append(f"<li>{_inline_to_html(lm.group(2).strip())}</li>")
            continue

        # Default: paragraph text
        close_lists(0)
        if not in_para:
            out.append("<p>")
            in_para = True
            out.append(_inline_to_html(line.strip()))
        else:
            out.append("<br/>" + _inline_to_html(line.strip()))

    close_paragraph()
    close_lists(0)
    if pending_anchor_id:
        out.append(f'<span id="{pending_anchor_id}" style="display:block;"></span>')

    body = "\n".join(out)
    return f"""
    <html>
      <head>
        <style>
          body {{ font-family: Segoe UI, Consolas, monospace; font-size: {font_size_px}px; color: {c('text')}; }}
          a {{ color: {c('blue')}; text-decoration: none; }}
          a:hover {{ text-decoration: underline; }}
          h2 {{ color: {c('green')}; margin: 14px 0 6px 0; font-size: {h2}px; }}
          h3 {{ color: {c('green')}; margin: 14px 0 6px 0; font-size: {h3}px; }}
          h4 {{ color: {c('green')}; margin: 14px 0 6px 0; font-size: {h4}px; }}
          hr {{ border: 0; border-top: 1px solid {c('sep')}; margin: 14px 0; }}
          code {{ background: {c('mantle')}; color: {c('text')}; padding: 1px 4px; border-radius: 4px; }}
          ul {{ margin-top: 6px; margin-bottom: 6px; }}
        </style>
      </head>
      <body>
        {body}
        {"<br/>" * 8}
      </body>
    </html>
    """


class HelpBrowser(QTextBrowser):
    """QTextBrowser that reliably detects link clicks.

    QTextBrowser's anchorClicked can be inconsistent with markdown-rendered links.
    This uses anchorAt() on mouse release to detect the href directly.
    """

    href_clicked = pyqtSignal(str)

    def mouseReleaseEvent(self, event):
        try:
            if event.button() == Qt.MouseButton.LeftButton:
                href = self.anchorAt(event.pos())
                if href:
                    self.href_clicked.emit(str(href))
                    event.accept()
                    return
        except Exception:
            pass
        super().mouseReleaseEvent(event)


_FALLBACK_HELP_MD = """\
# OF-Scraper GUI Help / README

This page explains what each section of the GUI does and how to use it.

## Left navigation

- **Scraper**: Main workflow for downloading/liking content.
- **Authentication**: Enter your cookies/headers (stored in your profile `auth.json`).
- **Configuration**: Edit `config.json` settings (save location, formats, performance, etc.).
- **Profiles**: Manage profiles (each profile has separate auth + `.data`).
- **Manage DBs**: Merge `user_data.db` files, and use the optional PostgreSQL database.
- **Plugins**: List installed plugins, enable/disable, open folders.

## Scraper workflow (Scraper →)

### 1) Select Action
Choose what you want to do:

- **Download content from a user**: Scrape content and build the table.
- **Like / Unlike**: Perform like/unlike actions on supported areas.
- **Download + Like / Unlike**: Do both.
- **Check modes** (Post Check, Message Check, Paid Check, Story Check): Browse all media for a creator in a table and selectively download.

### 2) Select Content Areas & Filters

#### Content Areas
These are the sources to scan (depending on action):

- **Profile**: Avatar and banner media.
- **Timeline**: Main feed posts.
- **Pinned**: Pinned profile posts.
- **Archived**: Archived/expired posts.
- **Highlights**: Saved story highlights.
- **Stories**: Active/recent stories.
- **Messages**: Direct messages and PPV message media.
- **Purchased**: Explicitly purchased/unlocked PPV content.
- **Streams**: Livestream recordings.
- **Labels**: Content organized under the model's custom labels.

Note: **Like / Unlike** supports only: Timeline, Pinned, Archived, Streams, Labels.

#### Media Types to Download
Control which file types are included in this scrape session (defaults to your config filter settings):
- **Images**, **Videos**, **Audios** — uncheck any to exclude that type for this run only.

#### Additional Options
- **Scrape entire paid page (slower but more comprehensive)**: Tries harder to enumerate paid items (may be slower).
- **Scrape labels**: Pull content via labels when available.
- **Send updates to Discord**: Posts log updates to your configured Discord webhook. Requires a webhook URL in Config → General.
  - **Discord level**: LOW (warnings/errors/completion only) or NORMAL (standard progress). Default: NORMAL.

#### Advanced Scrape Options
- **Allow duplicates (do NOT skip duplicates; treat reposts as new items)**: Disables duplicate-skipping logic.
- **Rescrape everything (ignore cache / scan from the beginning)**: Forces a full history scan.
  - **Delete model DB before scraping (resets downloaded/unlocked history)**: Deletes the model DB folder so the run starts “fresh”.
  - **Also delete existing downloaded files for selected models**: Removes downloaded files under your save location for that model.

#### Daemon Mode (Auto-Repeat Scraping)
- **Enable daemon mode**: Automatically re-runs scraping on an interval.
- **Interval**: Minutes between runs.
- Optional notification/sound toggles.

#### Filters (on this page)
This page contains an embedded version of the same filter panel used on the table page.

### 3) Select Models
Search and select creators to process.

Tips:
- Use the search box (supports comma-separated values).
- Use **Select All / Deselect All / Toggle** to bulk change.

### 4) Scraping / Table page

#### Toolbar buttons
- **Filters**: Show/hide the filter sidebar.
- **Reset**: Reset filters.
- **Apply Filters**: Apply the current filter state.
- **Start Scraping >>**: Begin scraping the selected areas/models.
- **New Scrape**: Return to the first step for a new run.
- **Stop Daemon**: Stops daemon mode if enabled.
- **Select All / Deselect All**: Controls the download cart selection.
- **>> Send Downloads**: Queues selected rows for downloading.

#### Table basics
- Click a cell in **Download Cart** to toggle adding/removing it.
- Right-click any cell to filter by that value.
- Click headers to sort.

#### Progress + logs
- The **overall progress bar** is shown in the footer at the bottom of the table page.
- The console area shows detailed logs and trace output.

#### “Unlocked” column meanings (important)

The **Unlocked** column is not a direct 1:1 match with “purchased”.

- **Locked**: Not viewable (paywalled).
- **Preview**: Viewable teaser/preview media for a priced item.
- **Included**: Viewable media inside a priced message **without purchasing** (e.g., teaser media that OnlyFans still marks as viewable even though the message is priced).
- **True**: Treated as fully unlocked/accessible (typically purchased / opened content).

## Filters panel (Table page)

- **Text Search**: Regex/substring search (toggle **Full string match**).
- **Media Type**: Audios / Images / Videos.
- **Response Type**: Pinned / Archived / Timeline / Stories / Highlights / Streams.
- **Status**
  - **Downloaded**: True / False / No (Paid)
  - **Unlocked**: True / False / Locked
- **Post Date Range**, **Duration (Length)**, **Price Range**, **ID Filters**, **Username**

<a id="config-root"></a>
## Configuration (config.json)

Edit your OF-Scraper settings without touching `config.json` directly. Click **Save** to write changes. Each tab has a **?** button that jumps to the relevant help section.

<a id="config-download"></a>
### Download tab

- **Min Free Space (MB)**: The minimum free disk space required before a download is allowed. Set to `0` to disable the check.
- **Auto Resume**: When enabled, partially downloaded files are resumed rather than restarted from scratch.
- **Max Post Count**: Limits how many posts are collected per model. Set to `0` for no limit.
- **FFmpeg Path**: Full path to your `ffmpeg` (or `ffmpeg.exe`) binary. Required for merging DRM video/audio streams and for integrity checking.
- **Verify All Integrity**: Also run duration checks on non-DRM video/audio (DRM merges are always checked). Uses `ffprobe` vs API duration; truncated/corrupt files are deleted and marked failed.
- **DRM Duration Match %**: After remux, require actual playback duration ≥ this percent of the API/MPD expected length (default **98**), **or** at most **1.0s** shorter (API whole-second rounding). Also rejects empty/tiny muxes (&lt; 1 KB or ~0s). Higher = stricter; lower = looser. Failed checks delete the bad file and mark the download failed for retry. Full details: Help → Configuration → Download.
- **Download Filter**: Choose which media types to include — **Images**, **Audios**, **Videos**, **Text**. This is the default filter applied to every scrape (individual runs can override it on the area selector page).
- **Post Script**: Optional path to a script that is executed after each download completes.

## Manage DBs

### Merge user_data.db files

1. Pick a **Source Folder** that contains one or more `user_data.db` files.
2. Pick a **Destination** folder for the merged output.
3. Click **Start Merge** (back up first).

## Scraping by Post URL / ID

Use **Scrape individual posts by URL or Post ID** (on the Action page) to download
specific posts without selecting a creator.

**How it works:**
1. Choose **Scrape individual posts by URL or Post ID** on the Action page and click **Next**
2. On the URL input page, enter one or more post URLs or post IDs — one per line, or comma-separated
3. Click **▶ Start Scraping**

**Accepted formats:**
- Full post URL: `https://onlyfans.com/123456789/username`
- Post ID only: `123456789`
- Profile URL: `https://onlyfans.com/username` (scrapes all accessible posts for that creator)

**Notes:**
- This is equivalent to the TUI command `ofscraper manual --url <url>`
- Model selection and area selection are skipped entirely
- Multiple URLs/IDs can be entered at once — separate them with newlines or commas
- Lines starting with `#` are treated as comments and ignored

## Common troubleshooting

- If a purge option deletes files/DB and you immediately start a download scrape, the scraper may recreate folders/databases right away.
- “Unlocked” values can include non-purchased viewable media depending on the source type (messages/PPV behavior differs from timeline posts).
"""


class HelpPage(QWidget):
    """In-app README / help page for the GUI."""

    def __init__(self, manager=None, parent=None):
        super().__init__(parent)
        self.manager = manager
        self._pending_anchor = None
        from ofscraper.gui.utils.ui_scale import get_gui_font_size

        self._font_size = get_gui_font_size()
        self._setup_ui()
        self._load_help_text()
        app_signals.theme_changed.connect(lambda _: self._load_help_text())
        try:
            app_signals.font_size_changed.connect(self._on_global_font_size_changed)
        except Exception:
            pass

    def _on_global_font_size_changed(self, size: int):
        try:
            size = int(size)
        except Exception:
            return
        self._font_size = size
        try:
            self.font_size_combo.blockSignals(True)
            idx = self.font_size_combo.findData(size)
            if idx >= 0:
                self.font_size_combo.setCurrentIndex(idx)
            self.font_size_combo.blockSignals(False)
        except Exception:
            pass
        self._sync_font_buttons()
        self._load_help_text()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        header = QLabel("Help / README")
        style_page_title(header)
        layout.addWidget(header)

        subtitle = QLabel(
            "Quick guide to the OF-Scraper GUI: what each section does and how to use it."
        )
        subtitle.setProperty("subheading", True)
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        # Actions row
        actions = QHBoxLayout()
        self.jump_combo = QComboBox()
        self.jump_combo.setMinimumWidth(260)
        self.jump_combo.addItem("Jump to…", "")
        self.jump_combo.addItem("Getting started", "getting-started")
        self.jump_combo.addItem("Plugins", "plugins-root")
        self.jump_combo.addItem("Left navigation", "nav-left")
        self.jump_combo.addItem("Scraper workflow", "scraper-workflow")
        self.jump_combo.addItem("Select Content Areas & Filters", "sca-root")
        self.jump_combo.addItem("Select Models", "models-root")
        self.jump_combo.addItem("Configuration (config.json)", "config-root")
        self.jump_combo.addItem("Configuration — Download tab", "download-tab")
        self.jump_combo.addItem("Table / Scraping page", "table-root")
        self.jump_combo.addItem("Filters", "filters-root")
        self.jump_combo.addItem("Table columns", "table-columns")
        self.jump_combo.addItem("Manage DBs", "manage-dbs")
        self.jump_combo.addItem("Tools", "tools-page")
        self.jump_combo.addItem("Troubleshooting notes", "troubleshooting")
        self.jump_combo.addItem("Auth Issues", "auth-issues")
        self.jump_combo.addItem("Scraping by Post URL / ID", "manual-url-scrape")
        self.jump_combo.currentIndexChanged.connect(self._on_jump_changed)
        actions.addWidget(self.jump_combo)

        actions.addSpacing(8)
        size_lbl = QLabel("Text size")
        size_lbl.setToolTip(
            "Global GUI text size (also under About → Text size; "
            "saved to gui_settings.json)"
        )
        actions.addWidget(size_lbl)
        self.font_smaller_btn = QPushButton("A−")
        # wide enough for its padding on Windows ("A−" showed as ".")
        self.font_smaller_btn.setMinimumWidth(max(48, self.font_smaller_btn.fontMetrics().horizontalAdvance(self.font_smaller_btn.text()) + 32))
        self.font_smaller_btn.setToolTip("Decrease GUI text size")
        self.font_smaller_btn.clicked.connect(lambda: self._nudge_font_size(-1))
        actions.addWidget(self.font_smaller_btn)
        self.font_size_combo = QComboBox()
        self.font_size_combo.setMinimumWidth(110)
        self.font_size_combo.setToolTip(
            "Global GUI text size (Help body + rest of the app)"
        )
        from ofscraper.gui.utils.ui_scale import DESIGN_BASE, allowed_sizes

        for px in allowed_sizes():
            label = f"{px} px"
            if px == DESIGN_BASE:
                label = f"{px} px (default)"
            self.font_size_combo.addItem(label, px)
        idx = self.font_size_combo.findData(self._font_size)
        self.font_size_combo.setCurrentIndex(idx if idx >= 0 else 1)
        self.font_size_combo.currentIndexChanged.connect(self._on_font_size_changed)
        actions.addWidget(self.font_size_combo)
        self.font_larger_btn = QPushButton("A+")
        # wide enough for its padding on Windows ("A−" showed as ".")
        self.font_larger_btn.setMinimumWidth(max(48, self.font_larger_btn.fontMetrics().horizontalAdvance(self.font_larger_btn.text()) + 32))
        self.font_larger_btn.setToolTip("Increase GUI text size")
        self.font_larger_btn.clicked.connect(lambda: self._nudge_font_size(1))
        actions.addWidget(self.font_larger_btn)
        self.font_reset_btn = QPushButton("Reset")
        self.font_reset_btn.setToolTip(
            f"Restore default GUI text size ({DESIGN_BASE} px)"
        )
        self.font_reset_btn.clicked.connect(self._reset_font_size)
        actions.addWidget(self.font_reset_btn)
        self._sync_font_buttons()

        actions.addStretch()

        self.additional_help_btn = QPushButton("Additional Help")
        self.additional_help_btn.clicked.connect(self._on_additional_help)
        actions.addWidget(self.additional_help_btn)

        self.welcome_btn = QPushButton("Show Welcome")
        self.welcome_btn.setToolTip("Reopen the first-run Welcome tip dialog")
        self.welcome_btn.clicked.connect(self._on_show_welcome)
        actions.addWidget(self.welcome_btn)

        self.about_btn = QPushButton("About")
        self.about_btn.setToolTip("About OF-Scraper (single window)")
        self.about_btn.clicked.connect(self._on_about)
        actions.addWidget(self.about_btn)

        self.reload_btn = QPushButton("Reload Help")
        self.reload_btn.clicked.connect(self._load_help_text)
        actions.addWidget(self.reload_btn)
        layout.addLayout(actions)

        self.viewer = HelpBrowser()
        # We'll handle all links ourselves for reliability.
        self.viewer.setOpenExternalLinks(False)
        self.viewer.setOpenLinks(False)
        # With HTML rendering, QTextBrowser's anchorClicked is reliable; keep the
        # mouse-based fallback too.
        try:
            self.viewer.anchorClicked.connect(
                lambda url: self._handle_href(url.toString())
            )
        except Exception:
            pass
        self.viewer.href_clicked.connect(self._handle_href)
        self.viewer.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction
        )
        layout.addWidget(self.viewer, stretch=1)

    def _sync_font_buttons(self):
        from ofscraper.gui.utils.ui_scale import DESIGN_BASE, allowed_sizes

        sizes = allowed_sizes()
        try:
            i = sizes.index(self._font_size)
        except ValueError:
            i = 1
        self.font_smaller_btn.setEnabled(i > 0)
        self.font_larger_btn.setEnabled(i < len(sizes) - 1)
        try:
            self.font_reset_btn.setEnabled(self._font_size != DESIGN_BASE)
        except Exception:
            pass

    def _nudge_font_size(self, delta: int):
        from ofscraper.gui.utils.ui_scale import allowed_sizes

        sizes = allowed_sizes()
        try:
            i = sizes.index(self._font_size)
        except ValueError:
            i = 1
        ni = max(0, min(len(sizes) - 1, i + int(delta)))
        self.font_size_combo.setCurrentIndex(ni)

    def _reset_font_size(self):
        from ofscraper.gui.utils.ui_scale import DESIGN_BASE

        win = self.window()
        if hasattr(win, "_reset_gui_font_size"):
            win._reset_gui_font_size()
        elif hasattr(win, "_set_gui_font_size"):
            win._set_gui_font_size(DESIGN_BASE)
        else:
            idx = self.font_size_combo.findData(DESIGN_BASE)
            if idx >= 0:
                self.font_size_combo.setCurrentIndex(idx)

    def _on_font_size_changed(self, _idx: int = 0):
        try:
            size = self.font_size_combo.currentData()
            if size is None:
                return
            size = int(size)
            if size == self._font_size:
                self._sync_font_buttons()
                return
            # Drive the global GUI size (About + QSS + Help body)
            win = self.window()
            if hasattr(win, "_set_gui_font_size"):
                win._set_gui_font_size(size)
            else:
                from ofscraper.gui.utils.ui_scale import set_gui_font_size

                self._font_size = set_gui_font_size(size, persist=True)
                self._sync_font_buttons()
                self._load_help_text()
        except Exception as e:
            log.debug(f"[GUI] Help font size change failed: {e}")

    def _on_jump_changed(self, idx: int):
        try:
            anchor = self.jump_combo.currentData()
            if anchor:
                self.scroll_to_anchor(str(anchor))
                # reset back to placeholder
                self.jump_combo.blockSignals(True)
                self.jump_combo.setCurrentIndex(0)
                self.jump_combo.blockSignals(False)
        except Exception:
            pass

    def _handle_href(self, href: str):
        """Handle internal #anchors and external links."""
        try:
            href = (href or "").strip()
            if not href:
                return
            if href.startswith("#"):
                self.scroll_to_anchor(href[1:])
                return
            url = QUrl(href)
            if url.isValid():
                QDesktopServices.openUrl(url)
        except Exception:
            pass

    def _on_additional_help(self):
        msg = f"For additional help join our discord {DISCORD_HELP_URL}"
        reply = QMessageBox.question(
            self,
            "Additional Help",
            msg + "\n\nOpen Discord invite in your browser?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            try:
                QDesktopServices.openUrl(QUrl(DISCORD_HELP_URL))
            except Exception:
                pass

    def _on_about(self):
        try:
            from ofscraper.gui.dialogs.about_dialog import show_about_dialog

            show_about_dialog(parent=self.window())
        except Exception as e:
            log.debug(f"About dialog failed: {e}")

    def _on_show_welcome(self):
        try:
            from ofscraper.gui.dialogs.welcome_dialog import show_welcome_dialog

            show_welcome_dialog(parent=self.window())
        except Exception as e:
            log.debug(f"Welcome dialog failed: {e}")

    def _help_md_path(self) -> Path:
        # ofscraper/gui/pages/help_page.py → ofscraper/gui/help/GUI_HELP.md
        return Path(__file__).resolve().parents[1] / "help" / "GUI_HELP.md"

    def scroll_to_anchor(self, anchor: str):
        """Scroll the viewer to an internal anchor (used by '?' help buttons)."""
        try:
            anchor = (anchor or "").strip().lstrip("#")
            if not anchor:
                return
            self._pending_anchor = anchor

            def _do_scroll():
                try:
                    if not self._pending_anchor:
                        return
                    a = self._pending_anchor
                    self._pending_anchor = None
                    # Qt6's scrollToAnchor() silently fails for dynamically set
                    # HTML.  Walk the document blocks manually instead.
                    if not self._scroll_to_anchor_manual(a):
                        # Fall back to the built-in as a last resort
                        self.viewer.scrollToAnchor(a)
                except Exception:
                    pass

            # Defer so markdown→html render/layout is complete.
            # 50ms avoids the race between setHtml() and the document
            # layout pass completing (which 0ms does not guarantee).
            QTimer.singleShot(50, _do_scroll)
        except Exception:
            pass

    def _scroll_to_anchor_manual(self, anchor: str) -> bool:
        """Walk QTextDocument blocks to find an anchor by name and scroll to it."""
        try:
            doc = self.viewer.document()
            layout = doc.documentLayout()
            layout.documentSize()  # force full layout pass before reading positions
            sb = self.viewer.verticalScrollBar()
            block = doc.begin()
            while block.isValid():
                it = block.begin()
                while not it.atEnd():
                    frag = it.fragment()
                    if frag.isValid():
                        fmt = frag.charFormat()
                        names = fmt.anchorNames() or []
                        if anchor in names:
                            rect = layout.blockBoundingRect(block)
                            y = max(0, int(rect.y()) - 8)
                            sb.setValue(y)
                            return True
                    it += 1
                block = block.next()
        except Exception:
            pass
        return False

    def _load_help_text(self):
        md = None
        p = self._help_md_path()
        try:
            if p.exists():
                md = p.read_text(encoding="utf-8", errors="ignore")
        except Exception as e:
            log.debug(f"Failed reading help markdown: {e}")

        if not md:
            md = _FALLBACK_HELP_MD

        try:
            _html = _help_md_to_html(md, font_size_px=self._font_size)
            self.viewer.setHtml(_html)
        except Exception:
            self.viewer.setPlainText(md)

        # If we have a pending anchor request, scroll after loading.
        try:
            if self._pending_anchor:
                a = self._pending_anchor
                self._pending_anchor = None
                QTimer.singleShot(50, lambda: self._scroll_to_anchor_manual(a)
                                  or self.viewer.scrollToAnchor(a))
        except Exception:
            pass

