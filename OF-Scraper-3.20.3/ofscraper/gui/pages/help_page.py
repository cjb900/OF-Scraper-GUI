"""Help / README: the GitHub docs (README + docs/*.md) inside the GUI.

The text is the patch's bundled copy of the repository docs, rendered by
``ofscraper.gui.utils.help_docs``; pictures come from GitHub and are cached.
The ? buttons around the GUI open the GUI reference page at their option.
"""

import logging

from PyQt6.QtCore import QPoint, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QKeySequence, QShortcut, QTextCursor, QTextDocument
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ofscraper.gui.signals import app_signals
from ofscraper.gui.utils import help_docs
from ofscraper.gui.utils.ui_scale import style_page_title
from ofscraper.gui.styles import c

log = logging.getLogger("shared")

DISCORD_HELP_URL = "https://discord.gg/wN7uxEVHRK"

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




def _missing_docs_md(repo_path: str) -> str:
    return (
        "# Help files not found\n\n"
        f"The GUI's copy of `{repo_path}` is missing from this install. "
        "Run the patch script again, or read the docs on GitHub: "
        f"[{repo_path}]({help_docs.github_url(repo_path)})\n"
    )


class HelpPage(QWidget):
    """In-app copy of the GitHub docs, with the same pages and anchors."""

    def __init__(self, manager=None, parent=None):
        super().__init__(parent)
        self.manager = manager
        self._pending_anchor = None
        from ofscraper.gui.utils.ui_scale import get_gui_font_size

        self._font_size = get_gui_font_size()
        self._current = help_docs.DOC_PAGES[0][0]
        self._expanded: dict[str, set[int]] = {}
        self._rendered = None
        self._anchor_index: dict[str, str] | None = None  # name -> repo path
        self._back: list[tuple[str, int]] = []
        self._forward: list[tuple[str, int]] = []
        self._last_width = 0
        self._images = help_docs.HelpImageCache(parent=self) if help_docs.HelpImageCache else None
        self._rerender_timer = QTimer(self)
        self._rerender_timer.setSingleShot(True)
        self._rerender_timer.setInterval(250)
        self._rerender_timer.timeout.connect(lambda: self._render(keep_position=True))
        if self._images is not None:
            self._images.changed.connect(self._rerender_timer.start)
            try:
                QApplication.instance().aboutToQuit.connect(self._images.shutdown)
            except Exception:
                pass
        self._setup_ui()
        # The first render waits until the page is shown, so pictures are only
        # fetched from GitHub when someone opens Help.
        app_signals.theme_changed.connect(lambda _: self._render(keep_position=True))
        try:
            app_signals.font_size_changed.connect(self._on_global_font_size_changed)
        except Exception:
            pass

    # --- layout ------------------------------------------------------------------------

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(10)

        header = QLabel("Help / README")
        style_page_title(header)
        layout.addWidget(header)

        subtitle = QLabel(
            "The same docs as on GitHub: pick a page on the left. "
            "The ? buttons in the GUI open the GUI reference at that option."
        )
        subtitle.setProperty("subheading", True)
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        # Row 1: moving around the docs
        nav = QHBoxLayout()
        self.back_btn = QPushButton("◀ Back")
        self.back_btn.setToolTip("Back (Alt+Left)")
        self.back_btn.clicked.connect(self._go_back)
        nav.addWidget(self.back_btn)
        self.forward_btn = QPushButton("Forward ▶")
        self.forward_btn.setToolTip("Forward (Alt+Right)")
        self.forward_btn.clicked.connect(self._go_forward)
        nav.addWidget(self.forward_btn)

        self.jump_combo = QComboBox()
        self.jump_combo.setMinimumWidth(260)
        self.jump_combo.setToolTip("Sections of this page")
        self.jump_combo.currentIndexChanged.connect(self._on_jump_changed)
        nav.addWidget(self.jump_combo, 1)

        self.find_edit = QLineEdit()
        self.find_edit.setPlaceholderText("Find in page…")
        self.find_edit.setClearButtonEnabled(True)
        self.find_edit.setToolTip("Enter: next match · Shift+Enter: previous match (Ctrl+F)")
        self.find_edit.returnPressed.connect(
            lambda: self._find(
                backward=bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)
                or bool(self.find_edit.property("shift_enter"))  # from the Rust window
            )
        )
        self.find_edit.setProperty("keeps_focus", True)
        self.find_edit.setMinimumWidth(180)
        nav.addWidget(self.find_edit)
        self.find_result = QLabel("Not found")
        self.find_result.setVisible(False)
        self.find_edit.textChanged.connect(lambda _: self.find_result.setVisible(False))
        nav.addWidget(self.find_result)

        self.expand_btn = QPushButton("Show all pictures")
        self.expand_btn.setToolTip("Open every ▸ section on this page (like clicking each one)")
        self.expand_btn.clicked.connect(self._toggle_all_details)
        nav.addWidget(self.expand_btn)

        self.github_btn = QPushButton("Open on GitHub")
        self.github_btn.setToolTip("Open this page on GitHub in your browser")
        self.github_btn.clicked.connect(self._open_on_github)
        nav.addWidget(self.github_btn)
        layout.addLayout(nav)

        # Row 2: text size + other help
        actions = QHBoxLayout()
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
        self.reload_btn.setToolTip("Read the help files again and retry pictures that didn't load")
        self.reload_btn.clicked.connect(self._reload)
        actions.addWidget(self.reload_btn)
        layout.addLayout(actions)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.page_list = QListWidget()
        self.page_list.setMinimumWidth(130)
        for repo_path, title in help_docs.DOC_PAGES:
            item = QListWidgetItem(title)
            item.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)
            item.setData(Qt.ItemDataRole.UserRole, repo_path)
            item.setToolTip(repo_path)
            self.page_list.addItem(item)
        self.page_list.setCurrentRow(0)
        self.page_list.currentItemChanged.connect(self._on_page_picked)
        splitter.addWidget(self.page_list)

        self.viewer = HelpBrowser()
        # We'll handle all links ourselves for reliability.
        self.viewer.setOpenExternalLinks(False)
        self.viewer.setOpenLinks(False)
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
        splitter.addWidget(self.viewer)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([170, 900])
        layout.addWidget(splitter, stretch=1)

        # only while the Help page has the focus (it shares the window with other pages)
        for keys, slot in (
            ("Ctrl+F", self._focus_find),
            ("Alt+Left", self._go_back),
            ("Alt+Right", self._go_forward),
        ):
            sc = QShortcut(QKeySequence(keys), self)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(slot)
        self._sync_history_buttons()

    # --- text size -------------------------------------------------------------------------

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
        self._render(keep_position=True)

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
                self._render(keep_position=True)
        except Exception as e:
            log.debug(f"[GUI] Help font size change failed: {e}")

    # --- other help buttons ----------------------------------------------------------------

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

    def _open_on_github(self):
        try:
            QDesktopServices.openUrl(QUrl(help_docs.github_url(self._current)))
        except Exception:
            pass

    # --- rendering -------------------------------------------------------------------------

    def _doc_text(self, repo_path: str) -> str:
        return help_docs.read_doc(repo_path) or _missing_docs_md(repo_path)

    def _viewer_width(self) -> int:
        try:
            return max(300, self.viewer.viewport().width() - 16)
        except Exception:
            return 900

    def _top_heading(self) -> tuple[str, int] | None:
        """The heading at or above the top of the view, and how far below it we are."""
        try:
            if not self._rendered:
                return None
            names = set(self._rendered.anchors.values())
            cursor = self.viewer.cursorForPosition(QPoint(4, 4))
            block = cursor.block()
            layout = self.viewer.document().documentLayout()
            sb = self.viewer.verticalScrollBar()
            while block.isValid():
                it = block.begin()
                while not it.atEnd():
                    frag = it.fragment()
                    if frag.isValid():
                        for n in frag.charFormat().anchorNames() or []:
                            if n in names:
                                y = int(layout.blockBoundingRect(block).y())
                                return n, sb.value() - (y - 8)
                    it += 1
                block = block.previous()
        except Exception:
            pass
        return None

    def _render(self, keep_position: bool = False):
        where = self._top_heading() if keep_position else None
        old_value = self.viewer.verticalScrollBar().value() if keep_position else 0
        md = self._doc_text(self._current)
        self._last_width = self._viewer_width()
        try:
            page = help_docs.render_markdown(
                md,
                current=self._current,
                expanded=self._expanded.get(self._current, set()),
                image_state=self._images.state if self._images else None,
                width=self._last_width,
                font_px=self._font_size,
                colors=c,
            )
        except Exception as e:
            log.debug(f"[GUI] Help render failed: {e}")
            self._rendered = None
            self.viewer.setMarkdown(md)
            return
        self._rendered = page
        self.viewer.setProperty("doc", self._current)
        self.viewer.setHtml(page.html)
        if self._images is not None and page.images:
            self._images.request(page.images)
        self._fill_jump_combo(page)
        self._sync_expand_button()
        if where:
            name, offset = where
            QTimer.singleShot(0, lambda: self._scroll_to_name(name, offset))
        elif keep_position:
            QTimer.singleShot(0, lambda: self.viewer.verticalScrollBar().setValue(old_value))

    def _fill_jump_combo(self, page):
        self.jump_combo.blockSignals(True)
        self.jump_combo.clear()
        self.jump_combo.addItem("Jump to…", "")
        for h in page.headings:
            if h.level in (2, 3) and h.text:
                indent = "    " if h.level == 3 else ""
                self.jump_combo.addItem(indent + h.text, h.slug)
        self.jump_combo.setCurrentIndex(0)
        self.jump_combo.blockSignals(False)

    def _sync_expand_button(self):
        n = self._rendered.details_count if self._rendered else 0
        self.expand_btn.setEnabled(n > 0)
        opened = self._expanded.get(self._current, set())
        self.expand_btn.setText("Hide all pictures" if n and len(opened) >= n else "Show all pictures")

    def _toggle_all_details(self):
        n = self._rendered.details_count if self._rendered else 0
        opened = self._expanded.setdefault(self._current, set())
        if n and len(opened) >= n:
            opened.clear()
        else:
            opened.update(range(n))
        self._render(keep_position=True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        try:
            if self._rendered and abs(self._viewer_width() - self._last_width) > 40:
                self._rerender_timer.start()
        except Exception:
            pass

    def _reload(self):
        self._anchor_index = None
        if self._images is not None:
            self._images.retry_failed()
        self._render(keep_position=True)

    def showEvent(self, event):
        super().showEvent(event)
        if self._rendered is None:
            self._load_help_text()

    def _load_help_text(self):
        self._render()
        try:
            if self._pending_anchor:
                a = self._pending_anchor
                self._pending_anchor = None
                self.scroll_to_anchor(a)
        except Exception:
            pass

    # --- moving around ---------------------------------------------------------------------

    def _remember(self):
        self._back.append((self._current, self.viewer.verticalScrollBar().value()))
        del self._back[:-50]
        self._forward.clear()
        self._sync_history_buttons()

    def _sync_history_buttons(self):
        self.back_btn.setEnabled(bool(self._back))
        self.forward_btn.setEnabled(bool(self._forward))

    def _restore(self, entry):
        page, value = entry
        self._show_page(page)
        QTimer.singleShot(0, lambda: self.viewer.verticalScrollBar().setValue(value))
        self._sync_history_buttons()

    def _go_back(self):
        if not self._back:
            return
        self._forward.append((self._current, self.viewer.verticalScrollBar().value()))
        self._restore(self._back.pop())

    def _go_forward(self):
        if not self._forward:
            return
        self._back.append((self._current, self.viewer.verticalScrollBar().value()))
        self._restore(self._forward.pop())

    def _show_page(self, repo_path: str):
        if repo_path == self._current and self._rendered is not None:
            return
        self._current = repo_path
        self.page_list.blockSignals(True)
        for i in range(self.page_list.count()):
            if self.page_list.item(i).data(Qt.ItemDataRole.UserRole) == repo_path:
                self.page_list.setCurrentRow(i)
                break
        self.page_list.blockSignals(False)
        self._render()

    def _on_page_picked(self, item, _prev=None):
        if item is None:
            return
        repo_path = item.data(Qt.ItemDataRole.UserRole)
        if repo_path and repo_path != self._current:
            self._remember()
            self._show_page(repo_path)

    def _on_jump_changed(self, idx: int):
        try:
            anchor = self.jump_combo.currentData()
            if anchor:
                self._remember()
                self._scroll_to_name(str(anchor))
                # reset back to placeholder
                self.jump_combo.blockSignals(True)
                self.jump_combo.setCurrentIndex(0)
                self.jump_combo.blockSignals(False)
        except Exception:
            pass

    def _focus_find(self):
        self.find_edit.setFocus()
        self.find_edit.selectAll()

    def _find(self, backward: bool = False):
        text = self.find_edit.text()
        if not text:
            return
        def _find_once() -> bool:
            if backward:
                return self.viewer.find(text, QTextDocument.FindFlag.FindBackward)
            return self.viewer.find(text)

        found = _find_once()
        if not found:
            # wrap around
            before = self.viewer.textCursor()
            cur = self.viewer.textCursor()
            cur.movePosition(cur.MoveOperation.End if backward else cur.MoveOperation.Start)
            self.viewer.setTextCursor(cur)
            found = _find_once()
            if not found:
                before.clearSelection()  # the last match isn't one of this
                self.viewer.setTextCursor(before)
        self.find_result.setVisible(not found)

    def _handle_href(self, href: str):
        """Links: sections open/close, other pages, anchors, the web."""
        try:
            href = (href or "").strip()
            if not href:
                return
            kind, target, frag = help_docs.resolve_link(href, self._current)
            if kind == "toggle":
                n = int(target)
                opened = self._expanded.setdefault(self._current, set())
                opened.symmetric_difference_update({n})
                self._render(keep_position=True)
                return
            if kind in ("anchor", "doc"):
                self._remember()
                if kind == "doc":
                    self._show_page(target)
                if frag:
                    self.scroll_to_anchor(frag, page=target)
                elif kind == "doc":
                    QTimer.singleShot(0, lambda: self.viewer.verticalScrollBar().setValue(0))
                return
            url = QUrl(target)
            if url.isValid() and url.scheme() in ("http", "https", "mailto", "file"):
                QDesktopServices.openUrl(url)
        except Exception as e:
            log.debug(f"[GUI] Help link failed ({href}): {e}")

    # --- anchors ---------------------------------------------------------------------------

    def _build_anchor_index(self) -> dict[str, str]:
        """Every anchor name of every page -> its page (the GUI reference wins)."""
        if self._anchor_index is None:
            index: dict[str, str] = {}
            order = [help_docs.REFERENCE_PAGE] + [
                p for p, _t in help_docs.DOC_PAGES if p != help_docs.REFERENCE_PAGE
            ]
            for repo_path in order:
                text = help_docs.read_doc(repo_path)
                if not text:
                    continue
                try:
                    page = help_docs.render_markdown(text, current=repo_path)
                except Exception:
                    continue
                for name in page.anchors:
                    index.setdefault(name, repo_path)
            self._anchor_index = index
        return self._anchor_index

    def page_for_anchor(self, anchor: str) -> str | None:
        """Which page has this anchor: this page, then the GUI reference, then any."""
        anchor = (anchor or "").strip().lstrip("#")
        if self._rendered and anchor in self._rendered.anchors:
            return self._current
        return self._build_anchor_index().get(anchor)

    def scroll_to_anchor(self, anchor: str, page: str | None = None):
        """Show the page holding ``anchor`` and scroll to it (used by '?' buttons)."""
        try:
            anchor = (anchor or "").strip().lstrip("#")
            if not anchor:
                return
            if page is None or page == self._current:
                target = self.page_for_anchor(anchor)
            else:
                target = page
            if target and target != self._current:
                self._show_page(target)
            elif self._rendered is None:
                self._render()
            self._pending_anchor = anchor

            def _do_scroll():
                try:
                    if not self._pending_anchor:
                        return
                    a = self._pending_anchor
                    self._pending_anchor = None
                    self._scroll_to_name(a)
                except Exception:
                    pass

            # Defer so the layout pass after setHtml() is complete.
            QTimer.singleShot(50, _do_scroll)
        except Exception:
            pass

    def _scroll_to_name(self, anchor: str, offset: int = 0) -> bool:
        name = anchor
        if self._rendered:
            name = self._rendered.anchors.get(anchor, anchor)
        if self._scroll_to_anchor_manual(name, offset):
            return True
        try:
            self.viewer.scrollToAnchor(name)
        except Exception:
            pass
        return False

    def _scroll_to_anchor_manual(self, anchor: str, offset: int = 0) -> bool:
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
                            y = max(0, int(rect.y()) - 8 + int(offset or 0))
                            # Find goes on from here (this scrolls too)
                            self.viewer.setTextCursor(QTextCursor(block))
                            sb.setValue(y)
                            return True
                    it += 1
                block = block.next()
        except Exception:
            pass
        return False

    def closeEvent(self, event):
        try:
            if self._images is not None:
                self._images.shutdown()
        except Exception:
            pass
        super().closeEvent(event)
