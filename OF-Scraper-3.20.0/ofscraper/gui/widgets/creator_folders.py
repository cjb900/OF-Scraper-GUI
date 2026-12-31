"""The per-creator folders editor: config.json's ``creator_options``.

Each entry is keyed by a creator's username (matched without regard to case)
or account ID (which keeps working after a rename, and wins over the
username), and can set ``save_location``, ``dir_format`` and ``file_format``.
A field left empty comes from ``type_options``, then ``file_options``.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ofscraper.gui.widgets.styled_button import StyledButton

FIELDS = ("save_location", "dir_format", "file_format")
COLUMNS = ("Creator (username or ID)", "Save Location", "Directory Format", "File Format")


def normalized_key(name) -> str:
    return str(name or "").strip().lstrip("@").strip()


class CreatorFoldersEditor(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._original: dict = {}
        self._privacy = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setMinimumHeight(200)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        head.setStretchLastSection(True)
        head.resizeSection(0, 200)
        head.resizeSection(1, 240)
        head.resizeSection(2, 240)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        layout.addWidget(self.table)
        row = QHBoxLayout()
        self.add_btn = StyledButton("Add creator")
        self.add_btn.clicked.connect(self.add_row)
        self.folder_btn = StyledButton("Choose save location…")
        self.folder_btn.clicked.connect(self._choose_folder)
        self.remove_btn = StyledButton("Remove", danger=True)
        self.remove_btn.clicked.connect(self._remove_selected)
        for b in (self.add_btn, self.folder_btn, self.remove_btn):
            row.addWidget(b)
        row.addStretch()
        layout.addLayout(row)
        self.privacy_note = QLabel("Privacy mode is on: the names and paths are hidden. Turn it off to edit them.")
        self.privacy_note.setWordWrap(True)
        self.privacy_note.setProperty("hint", True)
        self.privacy_note.hide()
        layout.addWidget(self.privacy_note)
        self._update_buttons()

    # --- the values ----------------------------------------------------------------

    def set_entries(self, entries, privacy: bool = False):
        """Show config.json's creator_options (anything that isn't an object of
        strings is kept as it was, and not shown)."""
        from ofscraper.gui.utils.privacy_mode import display_or_mask, mask_username

        self._original = dict(entries) if isinstance(entries, dict) else {}
        self._privacy = bool(privacy)
        self.table.setRowCount(0)
        for name, entry in self._original.items():
            if not isinstance(entry, dict):
                continue
            values = [str(name)] + [entry.get(f) if isinstance(entry.get(f), str) else "" for f in FIELDS]
            if self._privacy:
                values = [mask_username(values[0]), display_or_mask(values[1]), values[2], values[3]]
            self._append(values)
        editable = not self._privacy
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.AllEditTriggers if editable
            else QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.privacy_note.setVisible(self._privacy)
        self._update_buttons()

    def entries(self) -> dict:
        """creator_options as the table has them. Empty fields are left out, and
        so are rows without a creator or without any field. Fields the GUI
        doesn't edit, and entries that weren't objects, are kept."""
        if self._privacy:
            return dict(self._original)
        out = {
            name: entry for name, entry in self._original.items() if not isinstance(entry, dict)
        }
        originals = {
            normalized_key(name).lower(): entry
            for name, entry in self._original.items() if isinstance(entry, dict)
        }
        for r in range(self.table.rowCount()):
            values = [self._text(r, c) for c in range(len(COLUMNS))]
            name = normalized_key(values[0])
            if not name:
                continue
            kept = {
                k: v for k, v in (originals.get(name.lower()) or {}).items() if k not in FIELDS
            }
            fields = {f: v for f, v in zip(FIELDS, values[1:]) if v}
            if fields or kept:
                out[name] = {**kept, **fields}
        return out

    def duplicate_names(self) -> list[str]:
        """Creators listed twice (names match without regard to case). None in
        Privacy mode: the table can't be edited then, and masked names look alike."""
        if self._privacy:
            return []
        seen, dupes = set(), []
        for r in range(self.table.rowCount()):
            name = normalized_key(self._text(r, 0)).lower()
            if name and name in seen and name not in dupes:
                dupes.append(name)
            seen.add(name)
        return dupes

    # --- editing -------------------------------------------------------------------

    def add_row(self):
        self._append(["", "", "", ""])
        r = self.table.rowCount() - 1
        self.table.selectRow(r)
        self.table.editItem(self.table.item(r, 0))

    def _append(self, values):
        r = self.table.rowCount()
        self.table.insertRow(r)
        for c, text in enumerate(values):
            item = QTableWidgetItem(text)
            if c > 0:
                item.setToolTip(
                    "Leave empty to use the setting from File Options (or type_options)."
                )
            self.table.setItem(r, c, item)

    def _text(self, row, column) -> str:
        item = self.table.item(row, column)
        return item.text().strip() if item is not None else ""

    def _selected_row(self):
        rows = {i.row() for i in self.table.selectedItems()}
        return min(rows) if rows else None

    def _remove_selected(self):
        r = self._selected_row()
        if r is not None:
            self.table.removeRow(r)
        self._update_buttons()

    def _choose_folder(self):
        r = self._selected_row()
        if r is None:
            return
        folder = QFileDialog.getExistingDirectory(self, "Save location for this creator", self._text(r, 1))
        if folder:
            item = self.table.item(r, 1) or QTableWidgetItem()
            item.setText(folder)
            self.table.setItem(r, 1, item)

    def _update_buttons(self):
        editable = not self._privacy
        selected = self._selected_row() is not None
        self.add_btn.setEnabled(editable)
        self.folder_btn.setEnabled(editable and selected)
        self.remove_btn.setEnabled(editable and selected)
        self.table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
