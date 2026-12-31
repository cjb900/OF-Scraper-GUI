"""The folder override editors: config.json's ``creator_options`` and
``type_options``.

Each entry can set ``save_location``, ``dir_format`` and ``file_format``. A
creator's entry wins over a type's, which wins over ``file_options``, field by
field.

- ``creator_options`` is keyed by a creator's username (matched without regard
  to case) or account ID (which keeps working after a rename, and wins over
  the username).
- ``type_options`` is keyed by a post area, a media type or ``livestreams``,
  matched without regard to case (``post`` means ``timeline``, ``message``
  means ``messages``).
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ofscraper.gui.widgets.styled_button import StyledButton

FIELDS = ("save_location", "dir_format", "file_format")
FIELD_COLUMNS = ("Save Location", "Directory Format", "File Format")
COLUMNS = ("Creator (username or ID)", *FIELD_COLUMNS)
# a username or account ID holds none of these
NOT_IN_A_CREATOR = set("{}/\\") | {" ", "\t"}


def normalized_key(name) -> str:
    return str(name or "").strip().lstrip("@").strip()


def creator_name_problem(name) -> str | None:
    """Why this isn't a creator's username or account ID, or None."""
    text = normalized_key(name)
    if any(ch in NOT_IN_A_CREATOR for ch in text):
        return "isn't a username or account ID (it holds a space, /, \\, { or })"
    return None


def type_key(name) -> str:
    """A type_options name as upstream compares it (post is timeline)."""
    from ofscraper.utils.config.naming_check import type_name

    return type_name(name)


def type_suggestions() -> list[str]:
    """The names a type_options entry is usually given."""
    from ofscraper.utils.config.naming_check import MEDIA_TYPES, POST_AREAS

    return sorted(POST_AREAS) + sorted(MEDIA_TYPES) + ["livestreams"]


class _ChoiceDelegate(QStyledItemDelegate):
    """The key column as an editable list: a suggestion or anything typed."""

    def __init__(self, choices, parent=None):
        super().__init__(parent)
        self._choices = list(choices)

    def createEditor(self, parent, option, index):
        box = QComboBox(parent)
        box.setEditable(True)
        box.addItems(self._choices)
        return box

    def setEditorData(self, editor, index):
        editor.setCurrentText(index.data() or "")

    def setModelData(self, editor, model, index):
        model.setData(index, editor.currentText().strip())


class FolderOverridesEditor(QWidget):
    """A table of entries: a key column, then the three fields."""

    #: what the rows are called on the buttons and in the folder dialog
    noun = "entry"
    key_column = "Name"
    mask_keys = False
    key_tooltip = ""
    fallback_hint = "Leave empty to use the setting from File Options."

    def __init__(self, parent=None, *, choices=None):
        super().__init__(parent)
        self._original: dict = {}
        self._privacy = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        columns = (self.key_column, *FIELD_COLUMNS)
        self.table = QTableWidget(0, len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        if self.key_tooltip:
            self.table.horizontalHeaderItem(0).setToolTip(self.key_tooltip)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setMinimumHeight(200)
        if choices:
            self.table.setItemDelegateForColumn(0, _ChoiceDelegate(choices, self.table))
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        head.setStretchLastSection(True)
        head.resizeSection(0, 200)
        head.resizeSection(1, 240)
        head.resizeSection(2, 240)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        layout.addWidget(self.table)
        row = QHBoxLayout()
        self.add_btn = StyledButton(f"Add {self.noun}")
        self.add_btn.clicked.connect(self.add_row)
        self.folder_btn = StyledButton("Choose save location…")
        self.folder_btn.clicked.connect(self._choose_folder)
        self.remove_btn = StyledButton("Remove", danger=True)
        self.remove_btn.clicked.connect(self._remove_selected)
        for b in (self.add_btn, self.folder_btn, self.remove_btn):
            row.addWidget(b)
        row.addStretch()
        layout.addLayout(row)
        hidden = "the names and paths are" if self.mask_keys else "the paths are"
        self.privacy_note = QLabel(f"Privacy mode is on: {hidden} hidden. Turn it off to edit them.")
        self.privacy_note.setWordWrap(True)
        self.privacy_note.setProperty("hint", True)
        self.privacy_note.hide()
        layout.addWidget(self.privacy_note)
        self._update_buttons()

    # --- how keys are read and compared (overridden) ---------------------------------

    def clean_key(self, name) -> str:
        return str(name or "").strip()

    def compare_key(self, name) -> str:
        return self.clean_key(name).lower()

    # --- the values ----------------------------------------------------------------

    def set_entries(self, entries, privacy: bool = False):
        """Show the entries (anything that isn't an object is kept as it was,
        and not shown)."""
        from ofscraper.gui.utils.privacy_mode import display_or_mask, mask_username

        self._original = dict(entries) if isinstance(entries, dict) else {}
        self._privacy = bool(privacy)
        self.table.setRowCount(0)
        for name, entry in self._original.items():
            if not isinstance(entry, dict):
                continue
            values = [str(name)] + [entry.get(f) if isinstance(entry.get(f), str) else "" for f in FIELDS]
            if self._privacy:
                key = mask_username(values[0]) if self.mask_keys else values[0]
                values = [key, display_or_mask(values[1]), values[2], values[3]]
            self._append(values)
        editable = not self._privacy
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.AllEditTriggers if editable
            else QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.privacy_note.setVisible(self._privacy)
        self._update_buttons()

    def entries(self) -> dict:
        """The entries as the table has them. Empty fields are left out, and
        so are rows without a name or without any field. Fields the GUI
        doesn't edit, and entries that weren't objects, are kept."""
        if self._privacy:
            return dict(self._original)
        out = {
            name: entry for name, entry in self._original.items() if not isinstance(entry, dict)
        }
        originals = {
            self.compare_key(name): entry
            for name, entry in self._original.items() if isinstance(entry, dict)
        }
        for r in range(self.table.rowCount()):
            values = [self._text(r, c) for c in range(len(COLUMNS))]
            name = self.clean_key(values[0])
            if not name:
                continue
            kept = {
                k: v for k, v in (originals.get(self.compare_key(name)) or {}).items() if k not in FIELDS
            }
            fields = {f: v for f, v in zip(FIELDS, values[1:]) if v}
            if fields or kept:
                out[name] = {**kept, **fields}
        return out

    def duplicate_names(self) -> list[str]:
        """Names listed twice (as compare_key compares them). None in Privacy
        mode: the table can't be edited then, and masked names look alike."""
        if self._privacy:
            return []
        seen, dupes = set(), []
        for r in range(self.table.rowCount()):
            name = self.compare_key(self._text(r, 0))
            if name and name in seen and name not in dupes:
                dupes.append(name)
            seen.add(name)
        return dupes

    def duplicate_spellings(self) -> list[str]:
        """Each name listed twice, with every spelling used ("post and timeline")."""
        groups: dict[str, list[str]] = {}
        for r in range(self.table.rowCount()):
            text = self.clean_key(self._text(r, 0))
            spellings = groups.setdefault(self.compare_key(text), [])
            if text and text not in spellings:
                spellings.append(text)
        out = []
        for name in self.duplicate_names():
            spellings = groups.get(name) or [name]
            out.append(" and ".join(spellings) if len(spellings) > 1 else spellings[0])
        return out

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
                item.setToolTip(self.fallback_hint)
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
        folder = QFileDialog.getExistingDirectory(self, f"Save location for this {self.noun}", self._text(r, 1))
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


class CreatorFoldersEditor(FolderOverridesEditor):
    """creator_options: one row per creator."""

    noun = "creator"
    key_column = COLUMNS[0]
    mask_keys = True
    fallback_hint = "Leave empty to use the setting from Type Folders, then File Options."

    def clean_key(self, name) -> str:
        return normalized_key(name)


class TypeFoldersEditor(FolderOverridesEditor):
    """type_options: one row per post area, media type or livestreams."""

    noun = "type"
    key_column = "Type"
    key_tooltip = "A post area (timeline, messages, stories…), a media type (videos, images, audios, text) or livestreams."
    fallback_hint = (
        "Leave empty to use the setting from File Options "
        "(for livestreams, the livestream settings)."
    )

    def __init__(self, parent=None):
        super().__init__(parent, choices=type_suggestions())

    def compare_key(self, name) -> str:
        return type_key(name)
