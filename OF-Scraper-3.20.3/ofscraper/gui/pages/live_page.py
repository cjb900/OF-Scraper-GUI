"""Live page: record livestreams while this tab is open, without a browser.

ofscraper's own recorder (--live-watch), through gui/utils/live_recorder.py:
which creators, how often to check, how many at a time, chat, VLC, Discord
messages, starting with the GUI, and on OnlyFans the creators whose new posts
are downloaded and whose chats are marked read while it watches.
"""

from __future__ import annotations

import logging
import time

from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ofscraper.gui.signals import app_signals
from ofscraper.gui.utils import live_recorder as lr
from ofscraper.gui.utils.ui_scale import style_page_title
from ofscraper.gui.widgets.styled_button import StyledButton

log = logging.getLogger("shared")

STATUS_TEXT = {
    "offline": "Not live",
    "online": "Live",
    "queued": "Live, waiting for a free slot",
    "joining": "Joining",
    "recording": "Recording",
    "retrying": "Reconnecting",
    "remuxing": "Converting",
    "stopping": "Finishing the file",
    "ended": "Ended",
    "failed": "Failed",
}
COLUMNS = ("Creator", "Status", "Length", "Title", "Files", "Details")
START_DELAY_MS = 3000  # starting with the GUI: after the window is up


def status_text(entry) -> str:
    if entry.status == "stopped":
        return "Stopped" if entry.user_stopped else "Ended"
    return STATUS_TEXT.get(entry.status, entry.status.capitalize())


def _length(entry, now: float) -> str:
    if entry.status in lr.RECORDING or entry.status in {"ended", "failed", "stopped"} and entry.part_paths:
        return entry.uptime_str(now)
    return ""


class LivePage(QWidget):
    def __init__(self, manager=None, parent=None, *, recorder=None):
        super().__init__(parent)
        self.manager = manager
        self.recorder = recorder or lr.LiveRecorder()
        self.values = lr.load_settings()
        self._lists = lr.config_lists()
        self._loading = False
        self._setup_ui()
        self._load_values()
        self.recorder.changed.connect(self._refresh)
        self.recorder.running_changed.connect(self._on_running_changed)
        self.recorder.message.connect(self._show_message)
        app_signals.privacy_mode_changed.connect(lambda _on: self._on_privacy_changed())
        self._tick = QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self._refresh)
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._on_quit)
        self._on_running_changed(False)
        if self.values["start_with_gui"] and self.values["watching"]:
            QTimer.singleShot(START_DELAY_MS, self._start_from_settings)

    # --- layout --------------------------------------------------------------------

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(scroll)
        body = QWidget()
        scroll.setWidget(body)
        page = QVBoxLayout(body)
        page.setContentsMargins(24, 24, 24, 24)
        page.setSpacing(12)

        header = QLabel("Live")
        style_page_title(header)
        page.addWidget(header)
        intro = QLabel(
            f"Records {lr.site_label()} livestreams of the creators you follow while this tab "
            "is open, without a browser: OF-Scraper's own recorder (the command line's "
            "--live-watch). Recordings are saved as MP4 (with ffmpeg) under your save "
            "location, in <site>/<creator>/Livestreams unless Configuration sets the "
            "livestream folders."
        )
        intro.setWordWrap(True)
        page.addWidget(intro)

        self.warning_label = QLabel()
        self.warning_label.setWordWrap(True)
        self.warning_label.setProperty("warning", True)
        self.warning_label.hide()
        page.addWidget(self.warning_label)

        row = QHBoxLayout()
        self.start_btn = StyledButton("Start watching", primary=True)
        self.start_btn.clicked.connect(self._on_start_stop)
        row.addWidget(self.start_btn)
        self.check_btn = StyledButton("Check now")
        self.check_btn.setToolTip("Check who is live now instead of waiting for the next check")
        self.check_btn.clicked.connect(self._on_check_now)
        row.addWidget(self.check_btn)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        row.addWidget(self.status_label, 1)
        page.addLayout(row)

        # creators
        who = QGroupBox("Creators to watch")
        wl = QFormLayout(who)
        pick = QHBoxLayout()
        self.all_radio = QRadioButton("Everyone you follow")
        self.some_radio = QRadioButton("Only these:")
        self.all_radio.toggled.connect(self._on_scope_changed)
        pick.addWidget(self.all_radio)
        pick.addWidget(self.some_radio)
        pick.addStretch()
        wl.addRow(pick)
        self.usernames_edit = QLineEdit()
        self.usernames_edit.setPlaceholderText("usernames, separated by commas or spaces")
        self.usernames_edit.editingFinished.connect(self._save_values)
        wl.addRow("Creators:", self.usernames_edit)
        self.excluded_edit = QLineEdit()
        self.excluded_edit.setPlaceholderText("never record these (optional)")
        self.excluded_edit.editingFinished.connect(self._save_values)
        wl.addRow("Except:", self.excluded_edit)
        self.scope_note = QLabel("Changes to the creators and the check interval apply when watching starts again.")
        self.scope_note.setWordWrap(True)
        wl.addRow(self.scope_note)
        page.addWidget(who)

        # recording
        rec = QGroupBox("Recording")
        rl = QFormLayout(rec)
        self.interval_spin = QSpinBox()
        self.interval_spin.setMaximumWidth(140)
        self.interval_spin.setRange(*lr.INTERVAL_RANGE)
        self.interval_spin.setSuffix(" s")
        self.interval_spin.setToolTip(
            "Seconds between checks, plus up to 10 random seconds. On OnlyFans a creator "
            "is also checked as soon as OnlyFans says their stream started."
        )
        self.interval_spin.valueChanged.connect(lambda _v: self._save_values())
        rl.addRow("Check every:", self.interval_spin)
        self.max_spin = QSpinBox()
        self.max_spin.setMaximumWidth(140)
        self.max_spin.setRange(*lr.MAX_RANGE)
        self.max_spin.setToolTip("Most livestreams recorded at the same time; the others wait for a free slot")
        self.max_spin.valueChanged.connect(self._on_max_changed)
        rl.addRow("At most at a time:", self.max_spin)
        self.chat_box = QCheckBox("Also save the chat")
        self.chat_box.setToolTip(
            "OnlyFans: comments and the tips' total as subtitles beside the recording (kept "
            "7 days), tips and viewer counts in the database. Fansly: a .jsonl file."
        )
        self.chat_box.toggled.connect(self._on_chat_toggled)
        rl.addRow(self.chat_box)
        self.view_box = QCheckBox("Open each recording in VLC")
        self.view_box.setToolTip(
            "VLC has to be installed. With the chat saved, the newest comments are shown "
            "over the picture, about 12 seconds behind. Applies when watching starts."
        )
        self.view_box.toggled.connect(lambda _on: self._save_values())
        rl.addRow(self.view_box)
        page.addWidget(rec)

        # Discord
        dis = QGroupBox("Discord")
        dl = QVBoxLayout(dis)
        self.discord_start_box = QCheckBox("Send a message when a recording starts")
        self.discord_here_box = QCheckBox("with @here")
        self.discord_end_box = QCheckBox("Send a message when a recording ends")
        for box in (self.discord_start_box, self.discord_here_box, self.discord_end_box):
            box.toggled.connect(lambda _on: self._save_values())
        self.discord_start_box.toggled.connect(lambda on: self.discord_here_box.setEnabled(on))
        srow = QHBoxLayout()
        srow.addWidget(self.discord_start_box)
        srow.addWidget(self.discord_here_box)
        srow.addStretch()
        dl.addLayout(srow)
        dl.addWidget(self.discord_end_box)
        self.discord_note = QLabel("Uses the webhook in Configuration → Advanced. There is none yet.")
        self.discord_note.setWordWrap(True)
        dl.addWidget(self.discord_note)
        page.addWidget(dis)

        self.start_with_gui_box = QCheckBox("Start watching when the GUI opens, if it was watching when it closed")
        self.start_with_gui_box.toggled.connect(lambda _on: self._save_values())
        page.addWidget(self.start_with_gui_box)

        # OnlyFans: download new / mark read
        self.extras_box = QGroupBox("While watching (OnlyFans)")
        el = QFormLayout(self.extras_box)
        self.download_new_edit = QLineEdit()
        self.download_new_edit.setPlaceholderText("usernames (optional)")
        self.download_new_edit.setToolTip(
            "Their new posts and messages are downloaded as they arrive, with your usual "
            "options and filters: OnlyFans tells the watch about each one, so nothing is polled."
        )
        el.addRow("Download new posts and messages of:", self.download_new_edit)
        self.mark_read_edit = QLineEdit()
        self.mark_read_edit.setPlaceholderText("usernames (optional)")
        self.mark_read_edit.setToolTip(
            "Their chats are marked as read as messages arrive, paid messages and tips "
            "included. Other chats aren't touched."
        )
        el.addRow("Mark these chats as read:", self.mark_read_edit)
        lrow = QHBoxLayout()
        self.lists_btn = StyledButton("Save lists")
        self.lists_btn.clicked.connect(self._save_lists)
        lrow.addWidget(self.lists_btn)
        self.lists_note = QLabel(
            "Saved in config.json (live_options); a running watch takes a change within a few seconds."
        )
        self.lists_note.setWordWrap(True)
        lrow.addWidget(self.lists_note, 1)
        el.addRow(lrow)
        self.extras_box.setVisible(lr._site() == "onlyfans")
        page.addWidget(self.extras_box)

        # the table
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setMinimumHeight(220)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        head.setSectionResizeMode(COLUMNS.index("Details"), QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._update_row_buttons)
        self.table.cellDoubleClicked.connect(lambda _r, _c: self._on_open_folder())
        page.addWidget(self.table, 1)

        brow = QHBoxLayout()
        self.stop_rec_btn = StyledButton("Stop recording")
        self.stop_rec_btn.clicked.connect(self._on_stop_recording)
        self.resume_btn = StyledButton("Record again")
        self.resume_btn.setToolTip("Record this creator's stream again, after Stop recording")
        self.resume_btn.clicked.connect(self._on_resume)
        self.vlc_btn = StyledButton("Watch in VLC")
        self.vlc_btn.clicked.connect(self._on_vlc)
        self.folder_btn = StyledButton("Open folder")
        self.folder_btn.clicked.connect(self._on_open_folder)
        for b in (self.stop_rec_btn, self.resume_btn, self.vlc_btn, self.folder_btn):
            brow.addWidget(b)
        brow.addStretch()
        page.addLayout(brow)

    # --- settings ------------------------------------------------------------------

    def _load_values(self):
        from ofscraper.gui.utils.privacy_mode import display_or_mask

        self._loading = True
        try:
            v = self.values
            self.all_radio.setChecked(v["all_creators"])
            self.some_radio.setChecked(not v["all_creators"])
            self.usernames_edit.setText(display_or_mask(", ".join(v["usernames"])))
            self.excluded_edit.setText(display_or_mask(", ".join(v["excluded"])))
            self.interval_spin.setValue(v["interval"])
            self.max_spin.setValue(v["max_concurrent"])
            self.chat_box.setChecked(v["chat"])
            self.view_box.setChecked(v["view"])
            self.discord_start_box.setChecked(v["discord_start"])
            self.discord_here_box.setChecked(v["discord_here"])
            self.discord_here_box.setEnabled(v["discord_start"])
            self.discord_end_box.setChecked(v["discord_end"])
            self.start_with_gui_box.setChecked(v["start_with_gui"])
            download_new, mark_read = self._lists
            self.download_new_edit.setText(display_or_mask(", ".join(download_new)))
            self.mark_read_edit.setText(display_or_mask(", ".join(mark_read)))
        finally:
            self._loading = False
        # not _on_scope_changed: opening the page doesn't save anything
        self.usernames_edit.setEnabled(self.some_radio.isChecked())
        self._update_notes()

    def _read_values(self) -> dict:
        from ofscraper.gui.utils.privacy_mode import resolve_saved_value

        v = dict(self.values)
        v["all_creators"] = self.all_radio.isChecked()
        v["usernames"] = lr.names(resolve_saved_value(self.usernames_edit.text(), ", ".join(self.values["usernames"])))
        v["excluded"] = lr.names(resolve_saved_value(self.excluded_edit.text(), ", ".join(self.values["excluded"])))
        v["interval"] = self.interval_spin.value()
        v["max_concurrent"] = self.max_spin.value()
        v["chat"] = self.chat_box.isChecked()
        v["view"] = self.view_box.isChecked()
        v["discord_start"] = self.discord_start_box.isChecked()
        v["discord_here"] = self.discord_here_box.isChecked()
        v["discord_end"] = self.discord_end_box.isChecked()
        v["start_with_gui"] = self.start_with_gui_box.isChecked()
        return lr.normalized(v)

    def _save_values(self):
        if self._loading:
            return
        self.values = self._read_values()
        # the recorder's copy: the Discord choices apply at once
        for key in ("discord_start", "discord_here", "discord_end"):
            self.recorder.values[key] = self.values[key]
        lr.save_settings(self.values)

    def _save_lists(self):
        from ofscraper.gui.utils.privacy_mode import (
            display_or_mask,
            resolve_saved_value,
        )

        old_new, old_read = self._lists
        download_new = lr.names(resolve_saved_value(self.download_new_edit.text(), ", ".join(old_new)))
        mark_read = lr.names(resolve_saved_value(self.mark_read_edit.text(), ", ".join(old_read)))
        try:
            lr.save_config_lists(download_new, mark_read)
        except Exception as e:
            QMessageBox.warning(self, "Live", f"The lists weren't saved: {e}")
            return
        self._lists = (download_new, mark_read)
        self.download_new_edit.setText(display_or_mask(", ".join(download_new)))
        self.mark_read_edit.setText(display_or_mask(", ".join(mark_read)))
        self._show_message("Lists saved in config.json.")

    def _on_scope_changed(self, *_):
        self.usernames_edit.setEnabled(self.some_radio.isChecked())
        self._save_values()

    def _on_max_changed(self, value):
        self._save_values()
        self.recorder.set_max_concurrent(value)

    def _on_chat_toggled(self, on):
        self._save_values()
        self.recorder.set_chat(on)

    def _on_privacy_changed(self):
        self._load_values()
        self._refresh()

    def _update_notes(self):
        webhook = lr.has_webhook()
        self.discord_note.setVisible(not webhook)
        warnings = []
        if lr.plugin_capturing():
            warnings.append(
                "The Live Stream Monitor plugin is watching too: a stream could be recorded "
                "twice. Turn off its auto-capture, or don't start watching here."
            )
        if lr._site() == "onlyfans" and not lr.ffmpeg_found():
            warnings.append(
                "ffmpeg wasn't found: OnlyFans recordings stay as they were recorded instead "
                "of MP4. Set its path in Configuration."
            )
        self.warning_label.setText("\n".join(warnings))
        self.warning_label.setVisible(bool(warnings))

    def showEvent(self, event):
        super().showEvent(event)
        self._update_notes()

    # --- watching ------------------------------------------------------------------

    def _start_from_settings(self):
        if not self.recorder.running():
            self._start()

    def _on_start_stop(self):
        if self.recorder.running():
            self.recorder.stop()
            self.values["watching"] = False
            lr.save_settings(self.values)
            return
        self._start()

    def _start(self):
        self._save_values()
        if not self.values["all_creators"] and not self.values["usernames"]:
            self._show_message("Name the creators to watch, or choose Everyone you follow.")
            return
        self._update_notes()
        if self.recorder.start(self.values):
            self.values["watching"] = True
            lr.save_settings(self.values)

    def _on_check_now(self):
        if not self.recorder.check_now():
            self._show_message("Not watching yet.")

    def _on_running_changed(self, running: bool):
        self.start_btn.setText("Stop watching" if running else "Start watching")
        self.check_btn.setEnabled(running)
        if running:
            self._tick.start()
        else:
            self._tick.stop()
        self._refresh()

    def _on_quit(self):
        """Closing the GUI: the recordings are finished (and converted) first;
        start_with_gui starts watching again next time."""
        if self.recorder.running():
            log.warning("[GUI Live] Finishing the livestream recordings before closing")
            self.recorder.stop(wait=30)

    def _show_message(self, text: str):
        from ofscraper.gui.utils.privacy_mode import redact_status_message

        self.status_label.setText(redact_status_message(text))
        app_signals.status_message.emit(redact_status_message(text))

    # --- the table -----------------------------------------------------------------

    def _status_line(self) -> str:
        poll = self.recorder.poll
        state = poll["state"]
        if state == "stopped":
            return "Not watching."
        if state == "starting":
            return "Starting..."
        if state == "stopping":
            return "Stopping: finishing the recordings..."
        recording = self.recorder.recording_count()
        parts = [f"{recording} recording"]
        if state == "polling":
            parts.append("checking now")
        elif state == "error":
            parts.append(f"the last check failed: {poll['error']}")
        elif state == "paused":
            parts.append("paused")
        elif poll["next_at"]:
            parts.append(f"next check in {max(0, int(poll['next_at'] - time.time()))} s")
        if poll["targets"]:
            who = f"Watching {poll['targets']} creator(s)"
        elif self.recorder.values.get("all_creators"):
            # Fansly says only who is live: the table lists just those
            who = "Watching everyone you follow"
        else:
            who = "Watching"
        return f"{who}: " + ", ".join(parts) + "."

    def _refresh(self):
        from ofscraper.gui.utils.privacy_mode import mask_username

        self.status_label.setText(self._status_line())
        rows = self.recorder.rows()
        selected = self._selected_key()
        now = time.time()
        self.table.setRowCount(len(rows))
        for r, entry in enumerate(rows):
            # OnlyFans' .mkv and the .mp4 made from it are one file
            files = len({p.with_suffix("") for p in entry.part_paths})
            values = (
                mask_username(entry.username),
                status_text(entry),
                _length(entry, now),
                entry.title or "",
                str(files) if files else "",
                entry.reason or "",
            )
            for c, text in enumerate(values):
                item = self.table.item(r, c)
                if item is None:
                    item = QTableWidgetItem()
                    self.table.setItem(r, c, item)
                if item.text() != text:
                    item.setText(text)
                if c == 0:
                    item.setData(Qt.ItemDataRole.UserRole, entry.key)
        if selected is not None:
            for r, entry in enumerate(rows):
                if entry.key == selected:
                    self.table.selectRow(r)
                    break
        self._update_row_buttons()

    def _selected_key(self):
        items = self.table.selectedItems()
        if not items:
            return None
        first = self.table.item(items[0].row(), 0)
        return first.data(Qt.ItemDataRole.UserRole) if first is not None else None

    def _selected(self):
        key = self._selected_key()
        return self.recorder.store.streams.get(key) if key is not None else None

    def _update_row_buttons(self):
        from ofscraper.classes.live_tui.state import (
            RESUMABLE_STATUSES,
            STOPPABLE_STATUSES,
        )

        entry = self._selected()
        running = self.recorder.running()
        self.stop_rec_btn.setEnabled(bool(entry and running and entry.status in STOPPABLE_STATUSES))
        self.resume_btn.setEnabled(bool(entry and running and entry.status in RESUMABLE_STATUSES))
        self.vlc_btn.setEnabled(bool(entry and entry.status in lr.RECORDING and entry.part_paths))
        self.folder_btn.setEnabled(entry is not None)

    def _on_stop_recording(self):
        entry = self._selected()
        if entry is not None and not self.recorder.stop_recording(entry):
            self._show_message("Not watching.")

    def _on_resume(self):
        entry = self._selected()
        if entry is not None and not self.recorder.resume_recording(entry):
            self._show_message("Not watching.")

    def _on_vlc(self):
        entry = self._selected()
        if entry is None:
            return
        try:
            if not self.recorder.watch_in_vlc(entry):
                self._show_message("It's open in VLC already.")
        except FileNotFoundError as e:
            QMessageBox.information(self, "Live", str(e))

    def _on_open_folder(self):
        entry = self._selected()
        if entry is None:
            return
        latest = entry.latest_existing_file()
        folder = latest.parent if latest else lr.recordings_folder(self.recorder.site, entry.username)
        if folder is None or not folder.exists():
            folder = lr.recordings_folder(self.recorder.site)
        if folder is None or not folder.exists():
            self._show_message("Nothing is recorded for this creator yet.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
