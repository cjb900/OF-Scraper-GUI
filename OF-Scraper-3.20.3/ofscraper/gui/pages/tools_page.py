"""Tools page: ofscraper's tools (doctor, verify, rename_to_format,
move_creator_files, recover_collisions, list_paid_creators, stash_sync,
creator_names) for this tab's site.

A tool's text settings (the Stash address, key and path maps) are kept in
this tab's gui_settings.json under ``tool_fields``.

A tool that changes something runs as a preview first; Apply (after a
preview of the same tool and creator, and with no scrape running) runs it
again with --apply. Output streams into the box below, as on Manage DBs.

Sync to Stash can also run by itself after each scrape (and each daemon
pass) that downloaded or updated metadata, for the creators it finished:
gui_settings.json ``stash_sync_after_scrape``.
"""

from __future__ import annotations

import logging
import threading

from PyQt6.QtCore import QObject, QProcess, QProcessEnvironment, Qt, pyqtSlot
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ofscraper.gui.signals import app_signals
from ofscraper.gui.utils import tools_runner as tr
from ofscraper.gui.utils.ui_scale import apply_font, style_page_title
from ofscraper.gui.widgets.styled_button import StyledButton

log = logging.getLogger("shared")


def _site() -> str:
    from ofscraper.gui import site_context

    return "fansly" if site_context.is_fansly() else "onlyfans"


def _site_label() -> str:
    return "Fansly" if _site() == "fansly" else "OnlyFans"


# gui_settings.json: {"enabled": bool, "options": [the saved option flags]}
AFTER_SCRAPE_KEY = "stash_sync_after_scrape"
# the options a sync after a scrape keeps; it always has --scan and --apply
AFTER_SCRAPE_OPTIONS = ("--organized", "--no-tags")


def _media_root() -> str:
    """The folder the tab's downloads are under (Fansly's own folder when it
    shares the OnlyFans save location), or "" when it can't be worked out."""
    try:
        import ofscraper.classes.placeholder as placeholder

        return str(placeholder.default_media_root(site_name=_site_label()))
    except Exception as e:
        log.debug(f"[GUI Tools] No download folder for the tab: {e}")
        return ""


def _scrape_counts() -> bool:
    """The running scrape can change what Stash should show: it downloads or
    updates metadata, and isn't a dry run. Read from its own settings."""
    try:
        import ofscraper.utils.dry_run as dry_run
        import ofscraper.utils.settings as settings

        if dry_run.active():
            return False
        s = settings.get_settings()
        return "download" in (getattr(s, "actions", None) or ()) or getattr(s, "command", None) == "metadata"
    except Exception:
        return False


class _ScrapeWatch(QObject):
    """The creators the running scrape finished, noted on the scrape's thread
    (a direct connection) while its settings are the run's."""

    def __init__(self, parent):
        super().__init__(parent)
        self._lock = threading.Lock()
        self._names: list[str] = []

    @pyqtSlot(str, bool, str)
    def result(self, name, ok, _error=""):
        if ok and name and _scrape_counts():
            with self._lock:
                if name not in self._names:
                    self._names.append(name)

    def take(self) -> list[str]:
        with self._lock:
            names, self._names = self._names, []
        return names


class ToolsPage(QWidget):
    def __init__(self, manager=None, parent=None):
        super().__init__(parent)
        self.manager = manager
        self._process = None
        self._job = None  # (tool id, creator name, apply)
        self._cancelled = False  # Cancel was pressed for the running tool
        self._previewed = None  # (tool id, creator name) of the last good preview
        self._scraping = False
        self._creators: list[tr.Creator] = []
        self._option_boxes: dict[str, QCheckBox] = {}
        self._field_widgets: dict = {}
        self._choices: list[tr.Creator] = []  # what the creator box lists
        self._after_scrape_pending: list[str] = []  # creators waiting for a sync
        self._closing = False
        self._watch = _ScrapeWatch(self)
        self._setup_ui()
        # methods, not lambdas: Qt cuts these when the page is deleted
        app_signals.scrape_started.connect(self._on_scrape_started)
        app_signals.model_item_result.connect(self._watch.result, Qt.ConnectionType.DirectConnection)
        app_signals.scraping_finished.connect(self._on_scraping_finished)
        app_signals.stop_cancel_requested.connect(self._on_closing)
        self._on_tool_changed()

    # --- layout --------------------------------------------------------------------

    def _setup_ui(self):
        page = QVBoxLayout(self)
        page.setContentsMargins(24, 24, 24, 24)
        page.setSpacing(12)

        header = QLabel("Tools")
        style_page_title(header)
        page.addWidget(header)
        intro = QLabel(
            f"OF-Scraper's tools for {_site_label()}: they work on your downloads "
            "and databases without scraping. Tools that change something show a "
            "preview first."
        )
        intro.setWordWrap(True)
        page.addWidget(intro)

        row = QHBoxLayout()
        row.addWidget(QLabel("Tool:"))
        self.tool_combo = QComboBox()
        for tool in tr.tools_for_site(_site()):
            self.tool_combo.addItem(tool.label, tool.id)
        self.tool_combo.currentIndexChanged.connect(self._on_tool_changed)
        row.addWidget(self.tool_combo, 1)
        page.addLayout(row)

        self.what_label = QLabel()
        self.what_label.setWordWrap(True)
        page.addWidget(self.what_label)

        crow = QHBoxLayout()
        self.creator_label = QLabel("Creator:")
        crow.addWidget(self.creator_label)
        self.creator_combo = QComboBox()
        self.creator_combo.setMinimumWidth(260)
        self.creator_combo.currentIndexChanged.connect(lambda _i: self._update_buttons())
        crow.addWidget(self.creator_combo, 1)
        self.refresh_btn = StyledButton("Refresh list")
        self.refresh_btn.clicked.connect(self.refresh_creators)
        crow.addWidget(self.refresh_btn)
        page.addLayout(crow)

        self.options_row = QVBoxLayout()
        page.addLayout(self.options_row)
        self.after_scrape_box = QCheckBox("Sync after each scrape")
        self.after_scrape_box.setToolTip(
            "After each scrape on this tab (and each daemon pass) that downloaded or "
            "updated metadata, Sync to Stash runs for the creators it finished: Stash "
            "scans their folders, then the details are written, with the settings and "
            "options above. Not after a dry run. The output shows here."
        )
        self.after_scrape_box.toggled.connect(lambda _on: self._save_after_scrape())
        page.addWidget(self.after_scrape_box)

        brow = QHBoxLayout()
        self.preview_btn = StyledButton("Preview")
        self.preview_btn.clicked.connect(lambda: self._run(apply=False))
        brow.addWidget(self.preview_btn)
        self.apply_btn = StyledButton("Apply", primary=True)
        self.apply_btn.clicked.connect(lambda: self._run(apply=True))
        brow.addWidget(self.apply_btn)
        brow.addStretch()
        self.cancel_btn = StyledButton("Cancel")
        self.cancel_btn.clicked.connect(self._on_cancel)
        brow.addWidget(self.cancel_btn)
        page.addLayout(brow)

        page.addWidget(QLabel("Output:"))
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText("The tool's output appears here...")
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        self.output.setFont(mono)
        apply_font(self.output, "Consolas", 10)
        page.addWidget(self.output, 1)

    # --- state ---------------------------------------------------------------------

    def _tool(self) -> tr.Tool:
        return tr.TOOLS_BY_ID[self.tool_combo.currentData()]

    def _creator(self) -> tr.Creator | None:
        i = self.creator_combo.currentIndex()
        return self._choices[i] if 0 <= i < len(self._choices) else None

    def _fill_creator_combo(self):
        """The creators, after "All creators" for a tool that can do everyone."""
        self._choices = ([tr.ALL_CREATORS] if self._tool().all_creators else []) + list(self._creators)
        current = self.creator_combo.currentText()
        self.creator_combo.blockSignals(True)
        self.creator_combo.clear()
        for c in self._choices:
            self.creator_combo.addItem(c.name)
        if current:
            i = self.creator_combo.findText(current)
            if i >= 0:
                self.creator_combo.setCurrentIndex(i)
        self.creator_combo.blockSignals(False)

    # --- a tool's text settings (tool_fields) ---------------------------------------

    @staticmethod
    def _saved_fields(tool_id) -> dict:
        try:
            from ofscraper.gui.utils.gui_settings import load_gui_settings

            saved = (load_gui_settings().get("tool_fields") or {}).get(tool_id) or {}
            return dict(saved) if isinstance(saved, dict) else {}
        except Exception:
            return {}

    def _field_values(self) -> dict:
        out = {}
        for key, w in self._field_widgets.items():
            out[key] = w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text()
        return {k: v.strip() for k, v in out.items()}

    def _browse_folder(self, edit, title):
        folder = QFileDialog.getExistingDirectory(self, title, edit.text().strip())
        if folder:
            edit.setText(folder)
            self._save_fields()

    def _save_fields(self):
        if not self._field_widgets:
            return
        try:
            from ofscraper.gui.utils.gui_settings import load_gui_settings, save_gui_settings

            gs = load_gui_settings()
            fields = gs.get("tool_fields") if isinstance(gs.get("tool_fields"), dict) else {}
            fields[self._tool().id] = self._field_values()
            gs["tool_fields"] = fields
            save_gui_settings(gs)
        except Exception as e:
            log.warning(f"[GUI Tools] Couldn't save the tool's settings: {e}")

    def _extra_environment(self) -> dict:
        """The tool's settings that go in its environment. Check my setup gets
        the Stash ones, so Also test the login checks Stash too."""
        tool = self._tool()
        if tool.fields:
            return tr.tool_environment(tool.id, self._field_values())
        if tool.id == "doctor":
            return tr.tool_environment("stash_sync", self._saved_fields("stash_sync"))
        return {}

    # --- Sync to Stash after each scrape -----------------------------------------

    @staticmethod
    def _after_scrape_settings() -> dict:
        try:
            from ofscraper.gui.utils.gui_settings import load_gui_settings

            saved = load_gui_settings().get(AFTER_SCRAPE_KEY) or {}
            return dict(saved) if isinstance(saved, dict) else {}
        except Exception:
            return {}

    def _save_after_scrape(self):
        if self._tool().id != "stash_sync":
            return
        try:
            from ofscraper.gui.utils.gui_settings import load_gui_settings, save_gui_settings

            gs = load_gui_settings()
            gs[AFTER_SCRAPE_KEY] = {
                "enabled": self.after_scrape_box.isChecked(),
                "options": [
                    flag for flag, box in self._option_boxes.items()
                    if flag in AFTER_SCRAPE_OPTIONS and box.isChecked()
                ],
            }
            save_gui_settings(gs)
        except Exception as e:
            log.warning(f"[GUI Tools] Couldn't save Sync after each scrape: {e}")

    def _after_scrape_env(self) -> dict:
        return tr.tool_environment("stash_sync", self._saved_fields("stash_sync"))

    def _on_closing(self):
        self._closing = True  # the GUI is stopping: start nothing new

    def _after_scrape(self):
        """A scrape (or daemon pass) ended: sync the creators it finished."""
        names = self._watch.take()
        if self._closing or not names or not self._after_scrape_settings().get("enabled"):
            return
        for name in names:
            if name not in self._after_scrape_pending:
                self._after_scrape_pending.append(name)
        if self._process is not None:
            self._say("\nSync to Stash after the scrape will start after the running tool finishes.")
            return
        self._start_after_scrape()

    def _start_after_scrape(self):
        names, self._after_scrape_pending = self._after_scrape_pending, []
        if not names:
            return
        from ofscraper.gui.utils import postgres_setup as pg

        if self._tool().id == "stash_sync":
            self._save_fields()  # what's typed in the fields now
        try:
            # read again: a creator scraped for the first time is new
            if self._postgres():
                known = tr.postgres_creators(pg.active_url(), _site())
            else:
                known = tr.local_creators(pg.default_data_folder())
        except Exception as e:
            self._say(f"\nSync to Stash after the scrape: couldn't list the creators: {e}")
            log.warning(f"[GUI Tools] Sync to Stash after the scrape: couldn't list the creators: {e}")
            return
        by_name = {c.name.lower(): c for c in known}
        found, missing = [], []
        for name in names:
            c = by_name.get(name.lower())
            if c is None:
                missing.append(name)
            elif c not in found:
                found.append(c)
        self._say(f"\nSync to Stash after the scrape: {', '.join(c.name for c in found) or 'nobody'}")
        if missing:
            self._say(f"Not synced (no database for them yet): {', '.join(missing)}")
        if not found:
            return
        saved = self._after_scrape_settings()
        options = [f for f in saved.get("options", ()) if f in AFTER_SCRAPE_OPTIONS] + ["--scan"]
        try:
            command = tr.build_command(
                "stash_sync",
                python=pg.python_command(),
                site=_site(),
                creators=found,
                postgres=self._postgres(),
                data_dir=pg.default_data_folder(),
                apply=True,
                options=options,
                fields=self._saved_fields("stash_sync"),
            )
        except Exception as e:
            self._say(str(e))
            log.warning(f"[GUI Tools] Sync to Stash after the scrape: {e}")
            return
        self._start_process(command, ("stash_sync", tr.AFTER_SCRAPE, True))

    def _postgres(self) -> bool:
        try:
            from ofscraper.gui.utils import postgres_setup as pg

            return bool(pg.enabled())
        except Exception:
            return False

    def _set_scraping(self, on):
        self._scraping = bool(on)
        self._update_buttons()

    def _on_scrape_started(self):
        self._set_scraping(True)

    def _on_scraping_finished(self):
        self._set_scraping(False)
        self._after_scrape()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._creators:
            self.refresh_creators()

    def refresh_creators(self):
        self._creators = []
        try:
            if self._postgres():
                from ofscraper.gui.utils import postgres_setup as pg

                self._creators = tr.postgres_creators(pg.active_url(), _site())
            else:
                from ofscraper.gui.utils import postgres_setup as pg

                self._creators = tr.local_creators(pg.default_data_folder())
        except Exception as e:
            self._say(f"Couldn't list the creators: {e}")
        self._fill_creator_combo()
        self._update_buttons()

    def _on_tool_changed(self, *_):
        if self._field_widgets:
            self._save_fields()  # the tool being left
        tool = self._tool()
        what = tool.what
        if self._postgres() and not tool.postgres:
            what += "\n\nThis tool works on user_data.db files only; this tab uses PostgreSQL."
        self.what_label.setText(what)
        for w in (self.creator_label, self.creator_combo, self.refresh_btn):
            w.setVisible(tool.needs_creator)
        while self.options_row.count():
            item = self.options_row.takeAt(0)
            if item.widget():
                # hidden now: deleteLater waits for the event loop, and until
                # then the old tool's box showed over the new tool's fields
                item.widget().hide()
                item.widget().deleteLater()
        self._option_boxes = {}
        self._field_widgets = {}
        if tool.fields:
            box = QWidget()
            form = QFormLayout(box)
            form.setContentsMargins(0, 0, 0, 0)
            saved = self._saved_fields(tool.id)
            for f in tool.fields:
                if f.kind == "lines":
                    w = QPlainTextEdit()
                    w.setPlainText(str(saved.get(f.key) or ""))
                    w.setFixedHeight(64)
                else:
                    w = QLineEdit(str(saved.get(f.key) or ""))
                    if f.kind == "secret":
                        w.setEchoMode(QLineEdit.EchoMode.Password)
                    w.editingFinished.connect(self._save_fields)
                w.setPlaceholderText(f.placeholder)
                w.setToolTip(f.tooltip)
                label = QLabel(f"{f.label}:")
                label.setToolTip(f.tooltip)
                if f.kind == "folder":
                    row = QWidget()
                    row_layout = QHBoxLayout(row)
                    row_layout.setContentsMargins(0, 0, 0, 0)
                    row_layout.addWidget(w, 1)
                    browse = QPushButton("Browse...")
                    browse.clicked.connect(lambda _=False, edit=w, title=f.label: self._browse_folder(edit, title))
                    row_layout.addWidget(browse)
                    form.addRow(label, row)
                else:
                    form.addRow(label, w)
                self._field_widgets[f.key] = w
            self.options_row.addWidget(box)
        stash = tool.id == "stash_sync"
        after = self._after_scrape_settings() if stash else {}
        for flag, label, tip in tool.options:
            box = QCheckBox(label)
            box.setToolTip(tip)
            if stash and flag in AFTER_SCRAPE_OPTIONS:
                box.setChecked(flag in after.get("options", ()))
                box.toggled.connect(lambda _on: self._save_after_scrape())
            self.options_row.addWidget(box)
            self._option_boxes[flag] = box
        self.after_scrape_box.blockSignals(True)
        self.after_scrape_box.setChecked(bool(after.get("enabled")))
        self.after_scrape_box.blockSignals(False)
        self.after_scrape_box.setVisible(stash)
        self._fill_creator_combo()
        self.preview_btn.setText("Preview" if tool.can_apply else "Run")
        self.apply_btn.setText(tool.apply_label)
        self.apply_btn.setVisible(tool.can_apply)
        self._previewed = None
        self._update_buttons()

    def _update_buttons(self):
        tool = self._tool()
        busy = self._process is not None
        creator = self._creator()
        has_creator = (not tool.needs_creator) or creator is not None
        usable = not (self._postgres() and not tool.postgres)
        self.preview_btn.setEnabled(not busy and has_creator and usable)
        previewed = self._previewed == (tool.id, creator.name if creator else "")
        self.apply_btn.setEnabled(
            not busy and has_creator and usable and tool.can_apply and previewed and not self._scraping
        )
        self.apply_btn.setToolTip(
            "Wait for the scrape to finish" if self._scraping
            else "" if previewed else "Run the preview first"
        )
        self.cancel_btn.setEnabled(busy)
        self.tool_combo.setEnabled(not busy)
        self.creator_combo.setEnabled(not busy)

    # --- running -------------------------------------------------------------------

    def _say(self, text):
        try:
            from ofscraper.gui.utils.privacy_mode import redact_log_message

            text = redact_log_message(text)
        except Exception:
            pass
        self.output.appendPlainText(text)

    def _command(self, apply):
        import ofscraper.utils.paths.common as common_paths
        from ofscraper.gui.utils import postgres_setup as pg

        try:
            import ofscraper.utils.profiles.data as profile_data

            profile = str(profile_data.get_active_profile() or "")
        except Exception:
            profile = ""
        options = [flag for flag, box in self._option_boxes.items() if box.isChecked()]
        return tr.build_command(
            self._tool().id,
            python=pg.python_command(),
            site=_site(),
            config=str(common_paths.get_config_path()),
            profile=profile,
            creator=self._creator(),
            postgres=self._postgres(),
            data_dir=pg.default_data_folder(),
            apply=apply,
            options=options,
            fields=self._field_values(),
            save_location=_media_root(),
        )

    def _run(self, apply):
        if self._process is not None:
            return
        tool = self._tool()
        creator = self._creator()
        if apply:
            if self._scraping:
                QMessageBox.warning(self, "Tools", "Wait for the scrape to finish first.")
                return
            who = f" for {creator.name}" if creator else ""
            if QMessageBox.question(
                self,
                "Tools",
                f"{tool.apply_label}{who}?\n\n{tool.apply_warning}\n\n"
                "Make sure no scrape is running for this creator in either tab "
                "(including daemon mode).",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                return
        try:
            command = self._command(apply)
        except Exception as e:
            self._say(str(e))
            return
        self._save_fields()
        self._start_process(command, (tool.id, creator.name if creator else "", apply))

    def _start_process(self, command, job):
        """Run a command for job (tool id, creator name, apply)."""
        from ofscraper.gui.utils import postgres_setup as pg

        proc = QProcess(self)
        env = QProcessEnvironment()
        run_env = pg.command_environment(pg.active_url() if self._postgres() else None)
        run_env.update(self._after_scrape_env() if job[1] == tr.AFTER_SCRAPE else self._extra_environment())
        for k, v in run_env.items():
            env.insert(k, v)
        proc.setProcessEnvironment(env)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(self._read)
        proc.finished.connect(self._finished)
        proc.errorOccurred.connect(self._process_error)
        self._process = proc
        self._job = job
        self._cancelled = False
        self._say(f"\n$ {pg.shown_command(command)}")
        log.info(f"[GUI Tools] {pg.shown_command(command)}")
        self._update_buttons()
        proc.start(command[0], command[1:])

    def _read(self):
        if self._process is None:
            return
        data = bytes(self._process.readAllStandardOutput()).decode("utf-8", "replace")
        self._say(data.rstrip("\n"))

    def _process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart and self._process is not None:
            self._say("Couldn't start the tool.")
            if self._job and self._job[1] == tr.AFTER_SCRAPE:
                log.warning("[GUI Tools] Sync to Stash after the scrape couldn't start")
            self._process = None
            self._job = None
            self._update_buttons()

    def _finished(self, code, _status=None):
        self._report_finished(code)
        if self._after_scrape_pending and self._process is None and not self._closing:
            self._start_after_scrape()  # it waited for this tool

    def _report_finished(self, code):
        tool_id, name, apply = self._job or (None, "", False)
        cancelled, self._cancelled = self._cancelled, False
        self._process = None
        self._job = None
        tool = tr.TOOLS_BY_ID.get(tool_id)
        if cancelled:
            # the kill's exit code (9 here, 1 on Windows) says nothing more
            self._previewed = None
            self._say("Cancelled. What it had already done stays done." if apply else "Cancelled.")
            self._update_buttons()
            return
        if code not in (0, None):
            self._say(f"(exit code {code})")
        if name == tr.AFTER_SCRAPE:
            self._previewed = None
            if code == 0:
                self._say("Synced to Stash.")
                log.info("[GUI Tools] Sync to Stash after the scrape finished")
            else:
                self._say("Sync to Stash after the scrape didn't finish; see the output above.")
                log.warning(
                    "[GUI Tools] Sync to Stash after the scrape didn't finish"
                    f" (exit code {code}): see Tools for its output"
                )
        elif tool and tool.can_apply:
            if apply:
                self._previewed = None
                self._say("Done." if code == 0 else "It didn't finish; see the output above.")
            elif code == 0:
                self._previewed = (tool_id, name)
                self._say(f"Preview done: press \"{tool.apply_label}\" to do it.")
            else:
                self._previewed = None
        self._update_buttons()

    def _on_cancel(self):
        if self._process is not None:
            self._say("Cancelling...")
            self._cancelled = True
            self._process.kill()
