import logging

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSpacerItem,
    QVBoxLayout,
    QWidget,
)

from ofscraper.gui.signals import app_signals
from ofscraper.gui.utils.ui_scale import apply_font, style_page_title
from ofscraper.gui.styles import c
from ofscraper.gui.widgets.styled_button import StyledButton

log = logging.getLogger("shared")

ACTION_CHOICES = [
    ("Download content from a user", {"download"}),
    ("Like a selection of a user's posts", {"like"}),
    ("Unlike a selection of a user's posts", {"unlike"}),
    ("Download + Like", {"like", "download"}),
    ("Download + Unlike", {"unlike", "download"}),
    ("Scrape individual posts by URL or Post ID", {"manual_url"}),
    ("Update metadata from files on disk (no downloads)", {"metadata"}),
    ("Download all purchased content (all creators)", {"paid_all"}),
]

_ACTION_TIPS = {
    "Download content from a user": "Scrape media from selected content areas and build the download table.\nYou can then select items to download from the table.",
    "Like a selection of a user's posts": "Automatically like posts in the selected content areas for chosen models.",
    "Unlike a selection of a user's posts": "Automatically unlike previously liked posts in the selected content areas.",
    "Download + Like": "Scrape and download content, then also like the posts.",
    "Download + Unlike": "Scrape and download content, then also unlike previously liked posts.",
    "Scrape individual posts by URL or Post ID": (
        "Download specific posts by providing {site} post URLs or post IDs.\n"
        "Model and area selection are skipped — enter URLs directly on the next page.\n"
        "Equivalent to the TUI 'manual --url' command."
    ),
    "Update metadata from files on disk (no downloads)": (
        "Bring the database up to date without downloading anything.\n"
        "Files already on disk are marked as downloaded, and post info is\n"
        "refreshed from the API. Equivalent to the CLI 'metadata' command."
    ),
}

_ACTION_TIPS["Download all purchased content (all creators)"] = (
    "Download everything you have bought, from every creator — including\n"
    "expired and deleted accounts that can't be picked on the Models page.\n"
    "Areas and Models are skipped. Equivalent to the CLI '--scrape-paid',\n"
    "with '--excluded-username' for the Exclude box."
)

PAID_ALL_MEDIATYPES = ["Images", "Videos", "Audios"]

# Metadata modes (CLI: ofscraper metadata -md MODE)
METADATA_MODES = [
    ("update", "Update (recommended)",
     "Mark files already on disk as downloaded, then refresh post info from the API."),
    ("check", "Check",
     "Only refresh post info from the API. Download status and filenames are not changed."),
    ("complete", "Complete",
     "Mark EVERYTHING in the chosen areas as downloaded, even media that is not on disk,\n"
     "and refresh post info from the API. You will be asked to confirm before it runs."),
]

CHECK_CHOICES = [
    ("Check posts: build table of timeline/pinned/archived media", {"post_check"}),
    ("Check messages: build table of message & paid media", {"msg_check"}),
    ("Check paid content: build table of all paid/purchased media", {"paid_check"}),
    ("Check stories: build table of story & highlight media", {"story_check"}),
]

_CHECK_TIPS = {
    "Check posts: build table of timeline/pinned/archived media":
        "Fetches timeline, pinned, archived, label, and stream posts for the selected models\n"
        "and builds an interactive table showing downloaded/unlocked status.\n"
        "Select items in the table then click 'Send Downloads' to download them.",
    "Check messages: build table of message & paid media":
        "Fetches direct messages and paid content for the selected models\n"
        "and builds a browsable table. Select items to download.",
    "Check paid content: build table of all paid/purchased media":
        "Fetches all purchased/paid content for the selected models\n"
        "and builds a browsable table. Select items to download.",
    "Check stories: build table of story & highlight media":
        "Fetches stories and highlights for the selected models\n"
        "and builds a browsable table. Select items to download.",
}

# Fansly has no pinned, archived or stream lists: the posts check reads the
# timeline and the walls (labels).
_FANSLY_CHECK_LABELS = {
    "Check posts: build table of timeline/pinned/archived media":
        "Check posts: build table of timeline/walls media",
}
_FANSLY_CHECK_TIPS = {
    "Check posts: build table of timeline/pinned/archived media":
        "Fetches timeline posts, and wall posts when Walls is ticked, for the selected models\n"
        "and builds an interactive table showing downloaded/unlocked status.\n"
        "Select items in the table then click 'Send Downloads' to download them.",
}


def _check_choice_text(label, site_is_fansly):
    """(shown label, tooltip) of a check choice on this site."""
    if site_is_fansly:
        return (
            _FANSLY_CHECK_LABELS.get(label, label),
            _FANSLY_CHECK_TIPS.get(label, _CHECK_TIPS.get(label, "")),
        )
    return label, _CHECK_TIPS.get(label, "")

ALL_CHOICES = ACTION_CHOICES + CHECK_CHOICES

CHECK_ACTIONS = {"post_check", "msg_check", "paid_check", "story_check"}

# Message filter values emitted via signal
MSG_FILTER_PAID_ONLY = "paid_only"
MSG_FILTER_FREE_ONLY = "free_only"
MSG_FILTER_ALL = "all"


class ActionPage(QWidget):
    """Action selection page — replaces the InquirerPy action prompt."""

    def __init__(self, manager=None, parent=None):
        super().__init__(parent)
        self.manager = manager
        self._selected_actions = set()
        self._setup_ui()

    def _setup_ui(self):
        # Outer 0-margin layout so plugin bars can be injected at index 0
        # above the scroll area (matching area_selector_page structure).
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        # Header
        header = QLabel("Select Action")
        style_page_title(header)
        layout.addWidget(header)

        subtitle = QLabel("Choose what you want to do with the selected models.")
        subtitle.setProperty("subheading", True)
        layout.addWidget(subtitle)

        layout.addSpacing(16)

        # Action radio buttons
        self._button_group = QButtonGroup(self)
        self._button_group.setExclusive(True)

        # Build userlist sub-widget — inserted after the Download radio
        self._userlist_widget = self._build_userlist_widget()
        # Metadata options sub-widget — inserted after the Metadata radio
        self._metadata_widget = self._build_metadata_widget()
        # All-purchased options sub-widget — inserted after its radio
        self._paid_all_widget = self._build_paid_all_widget()

        from ofscraper.gui import site_context

        def _supported(actions):
            return all(site_context.action_supported(a) for a in actions)

        for i, (label, actions) in enumerate(ACTION_CHOICES):
            radio = QRadioButton(label.replace("&", "&&"))
            apply_font(radio, "Segoe UI", 13)
            radio.setStyleSheet("QRadioButton { padding: 8px 4px; }")
            radio.setProperty("actions", actions)
            radio.setToolTip(
                _ACTION_TIPS.get(label, "").replace(
                    "{site}", "Fansly" if site_context.is_fansly() else "OnlyFans"
                )
            )
            self._button_group.addButton(radio, i)
            layout.addWidget(radio)
            if i == 0:  # "Download content from a user"
                layout.addWidget(self._userlist_widget)
            if "metadata" in actions:
                layout.addWidget(self._metadata_widget)
            if "paid_all" in actions:
                layout.addWidget(self._paid_all_widget)
            if not _supported(actions):
                # Fansly: OnlyFans-only action
                radio.hide()

        # Separator between action modes and check modes
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addSpacing(8)
        layout.addWidget(sep)

        check_label = QLabel("Check Modes  (browse & selectively download)")
        apply_font(check_label, "Segoe UI", 11)
        check_label.setProperty("subheading", True)
        layout.addWidget(check_label)

        # Build the message filter sub-widget (hidden until msg_check is selected)
        self._msg_filter_widget = self._build_msg_filter_widget()

        _site_is_fansly = site_context.is_fansly()
        for i, (label, actions) in enumerate(CHECK_CHOICES):
            shown, tip = _check_choice_text(label, _site_is_fansly)
            radio = QRadioButton(shown.replace("&", "&&"))
            apply_font(radio, "Segoe UI", 13)
            radio.setStyleSheet("QRadioButton { padding: 8px 4px; }")
            radio.setProperty("actions", actions)
            radio.setToolTip(tip)
            self._button_group.addButton(radio, len(ACTION_CHOICES) + i)
            layout.addWidget(radio)

            if "msg_check" in actions:
                layout.addWidget(self._msg_filter_widget)
            if not _supported(actions):
                radio.hide()

        if not any(_supported(actions) for _, actions in CHECK_CHOICES):
            # a site with none of the check tables
            sep.hide()
            check_label.hide()

        # Options for every check action (hidden until one is selected)
        self._check_options_widget = self._build_check_options_widget()
        layout.addWidget(self._check_options_widget)

        # Select first by default
        first = self._button_group.button(0)
        if first:
            first.setChecked(True)
            self._selected_actions = ACTION_CHOICES[0][1]

        self._button_group.idClicked.connect(self._on_action_changed)

        layout.addStretch()

        # Fixed nav bar pinned to bottom (outside the scroll area)
        self._nav_bar = QWidget()
        self._nav_bar.setFixedHeight(56)
        self._nav_bar.setStyleSheet(f"background-color: {c('mantle')};")
        nav_layout = QHBoxLayout(self._nav_bar)
        nav_layout.setContentsMargins(24, 8, 24, 8)
        nav_layout.addStretch()

        self.next_btn = StyledButton("Next  >>", primary=True)
        self.next_btn.setFixedWidth(160)
        self.next_btn.setFixedHeight(38)
        apply_font(self.next_btn, "Segoe UI", 12, QFont.Weight.Bold)
        self.next_btn.setStyleSheet(
            f"QPushButton {{ background-color: {c('blue')}; color: {c('base')};"
            f" font-weight: bold; border: none; border-radius: 6px; padding: 6px 16px; }}"
            f" QPushButton:hover {{ background-color: {c('sky')}; }}"
        )
        self.next_btn.clicked.connect(self._on_next)
        nav_layout.addWidget(self.next_btn)

        outer.addWidget(self._nav_bar)
        app_signals.theme_changed.connect(self._apply_theme)

    def _build_userlist_widget(self):
        """Build the User List Filter sub-widget shown under Download."""
        from ofscraper.gui import site_context

        site = site_context.site_label()
        fansly = site_context.is_fansly()
        # each site's own name for these lists: OnlyFans "User Lists",
        # Fansly "My lists"
        self._userlist_title = "My Lists" if fansly else "User Lists"
        container = QWidget()
        container.setVisible(True)  # visible by default (Download is default)

        inner = QVBoxLayout(container)
        inner.setContentsMargins(28, 0, 0, 4)
        inner.setSpacing(4)

        if fansly:
            hint_text = (
                "Load only the creators on your Fansly My lists.\n"
                "Use lists you made (VIP Accounts, Blocked, Muted and DM Allow can't be used).\n"
                "Leave blank to load everyone you follow (default)."
            )
        else:
            hint_text = (
                f"Load only the models on your {site} user list(s).\n"
                "Leave blank to load all subscribed models (default)."
            )
        hint = QLabel(hint_text)
        apply_font(hint, "Segoe UI", 10)
        hint.setProperty("muted", True)
        hint.setWordWrap(True)
        inner.addWidget(hint)

        row = QHBoxLayout()
        lbl = QLabel(f"{self._userlist_title}:")
        apply_font(lbl, "Segoe UI", 11)
        row.addWidget(lbl)

        self._userlist_input = QLineEdit()
        self._userlist_input.setPlaceholderText("e.g.  testing, vip  (comma-separated list names)")
        self._userlist_input.setToolTip(
            f"Enter one or more {site} list names separated by commas.\n"
            "Only models who are members of these lists will be loaded.\n"
            "List names are case-insensitive.\n"
            + (
                "Leave blank to load everyone you follow."
                if fansly
                else "Leave blank to load all subscribed models."
            )
        )
        # Pre-populate from CLI args (e.g. -ul testing), stripping reserved names
        try:
            import ofscraper.utils.settings as _s_init
            _ul_init = getattr(_s_init.get_settings(), "userlist", None) or []
            _ul_init = self._strip_reserved_lists([u.lower() for u in _ul_init if u])
            if _ul_init:
                self._userlist_input.setText(", ".join(_ul_init))
        except Exception:
            pass
        row.addWidget(self._userlist_input)
        inner.addLayout(row)

        return container

    @staticmethod
    def _strip_reserved_lists(names):
        """Remove ofscraper's built-in reserved list names ('main', 'ofscraper.main')."""
        try:
            import ofscraper.utils.of_env.of_env as _of_env
            reserved = {
                (_of_env.getattr("OFSCRAPER_RESERVED_LIST") or "").lower(),
                (_of_env.getattr("OFSCRAPER_RESERVED_LIST_ALT") or "").lower(),
            }
        except Exception:
            reserved = {"ofscraper.main", "main"}
        return [n for n in names if n.lower() not in reserved]

    def get_userlist(self):
        """Return the current userlist as a list of lowercase strings (empty = no filter)."""
        text = self._userlist_input.text().strip()
        if not text:
            return []
        raw = [u.strip().lower() for u in text.split(",") if u.strip()]
        return self._strip_reserved_lists(raw)

    def _apply_userlist_to_args(self):
        """Write the current userlist into ofscraper args and refresh settings cache."""
        try:
            import ofscraper.utils.args.accessors.read as _ra
            import ofscraper.utils.settings as _settings_mod
            _ul = self.get_userlist()
            _ra.retriveArgs().userlist = _ul
            _settings_mod.update_settings()
            if _ul:
                log.info(f"[GUI] User list filter set: {_ul}")
            else:
                log.info("[GUI] No user list filter — loading all subscribed models")
        except Exception as e:
            log.warning(f"[GUI] Could not apply userlist to args: {e}")

    def _build_metadata_widget(self):
        """Build the metadata options sub-widget (hidden until Metadata is selected)."""
        container = QWidget()
        container.setVisible(False)

        inner = QVBoxLayout(container)
        inner.setContentsMargins(28, 0, 0, 4)
        inner.setSpacing(2)

        label = QLabel("Metadata mode:")
        apply_font(label, "Segoe UI", 10)
        label.setProperty("muted", True)
        inner.addWidget(label)

        self._metadata_mode_group = QButtonGroup(container)
        self._metadata_mode_group.setExclusive(True)
        self._metadata_mode_radios = {}
        for idx, (value, text, tip) in enumerate(METADATA_MODES):
            rb = QRadioButton(text)
            apply_font(rb, "Segoe UI", 11)
            rb.setToolTip(tip)
            rb.setProperty("metadata_mode", value)
            self._metadata_mode_group.addButton(rb, idx)
            inner.addWidget(rb)
            self._metadata_mode_radios[value] = rb
        self._metadata_mode_radios["update"].setChecked(True)

        self._metadata_mark_stray_check = QCheckBox("Mark unmatched media as locked")
        apply_font(self._metadata_mark_stray_check, "Segoe UI", 11)
        self._metadata_mark_stray_check.setToolTip(
            "Media in the database that the API no longer returns for the chosen\n"
            "areas is marked as locked (CLI: --mark-stray-locked)."
        )
        inner.addWidget(self._metadata_mark_stray_check)

        self._metadata_hash_check = QCheckBox("Check file hashes this run (slower)")
        apply_font(self._metadata_hash_check, "Segoe UI", 11)
        self._metadata_hash_check.setToolTip(
            "Reads every matching file on disk and stores its hash.\n"
            "Starts with your Config setting (Remove Hash Match) and only\n"
            "applies to this run; the config is not changed."
        )
        self._metadata_hash_check.setChecked(self._config_hash_default())
        inner.addWidget(self._metadata_hash_check)

        return container

    def _build_paid_all_widget(self):
        """Build the exclude list + media types sub-widget for the all-purchased action."""
        container = QWidget()
        container.setVisible(False)

        inner = QVBoxLayout(container)
        inner.setContentsMargins(28, 0, 0, 4)
        inner.setSpacing(4)

        hint = QLabel(
            "Skips the Areas and Models pages. Creators you list here are left out,\n"
            "including deleted accounts (use the name shown in your downloads)."
        )
        apply_font(hint, "Segoe UI", 10)
        hint.setProperty("muted", True)
        hint.setWordWrap(True)
        inner.addWidget(hint)

        row = QHBoxLayout()
        lbl = QLabel("Exclude creators:")
        apply_font(lbl, "Segoe UI", 11)
        row.addWidget(lbl)
        self._paid_all_exclude_input = QLineEdit()
        self._paid_all_exclude_input.setPlaceholderText("e.g.  name1, name2  (comma-separated usernames)")
        self._paid_all_exclude_input.setToolTip(
            "Usernames to skip, separated by commas. Case doesn't matter.\n"
            "Equivalent to the CLI '--excluded-username'."
        )
        row.addWidget(self._paid_all_exclude_input)
        # Privacy mode shows a placeholder instead of the usernames.
        from ofscraper.gui.utils.privacy_mode import MaskedPathFields

        self._paid_all_exclude_mask = MaskedPathFields(self._paid_all_exclude_input)
        self._paid_all_pick_btn = QPushButton("Pick…")
        self._paid_all_pick_btn.setToolTip(
            "Choose from the creators OF-Scraper knows about: your loaded\n"
            "subscriptions and creators seen in earlier all-purchased runs."
        )
        self._paid_all_pick_btn.clicked.connect(self._on_paid_all_pick)
        row.addWidget(self._paid_all_pick_btn)
        inner.addLayout(row)

        types_row = QHBoxLayout()
        types_lbl = QLabel("Media types:")
        apply_font(types_lbl, "Segoe UI", 11)
        types_row.addWidget(types_lbl)
        self._paid_all_type_checks = {}
        for mt in PAID_ALL_MEDIATYPES:
            cb = QCheckBox(mt)
            apply_font(cb, "Segoe UI", 11)
            cb.setChecked(True)
            types_row.addWidget(cb)
            self._paid_all_type_checks[mt] = cb
        types_row.addStretch()
        inner.addLayout(types_row)

        self._load_paid_all_settings()
        return container

    def _load_paid_all_settings(self):
        try:
            from ofscraper.gui.utils.gui_settings import load_gui_settings

            gs = load_gui_settings()
        except Exception:
            return
        excluded = gs.get("paid_all_excluded") or []
        if isinstance(excluded, list):
            self._set_paid_all_excluded_text(", ".join(str(x) for x in excluded))
        types = gs.get("paid_all_media_types")
        if isinstance(types, dict):
            for mt, cb in self._paid_all_type_checks.items():
                cb.setChecked(bool(types.get(mt, True)))

    def _save_paid_all_settings(self, options):
        try:
            from ofscraper.gui.utils.gui_settings import load_gui_settings, save_gui_settings

            gs = load_gui_settings()
            gs["paid_all_excluded"] = list(options["excluded"])
            gs["paid_all_media_types"] = {
                mt: mt in options["mediatypes"] for mt in PAID_ALL_MEDIATYPES
            }
            save_gui_settings(gs, quiet=True)
        except Exception as e:
            log.debug(f"[GUI] Could not save all-purchased settings: {e}")

    def get_paid_all_options(self):
        """Return {"excluded": [lowercase names], "mediatypes": [...]}."""
        text = self._paid_all_excluded_text()
        excluded = []
        for name in text.split(","):
            name = name.strip().lstrip("@").lower()
            if name and name not in excluded:
                excluded.append(name)
        types = [mt for mt, cb in self._paid_all_type_checks.items() if cb.isChecked()]
        return {"excluded": excluded, "mediatypes": types or list(PAID_ALL_MEDIATYPES)}

    @staticmethod
    def known_creator_names():
        """Creators to offer in Pick…: loaded subscriptions + earlier all-purchased runs."""
        names = set()
        try:
            import ofscraper.managers.manager as _manager

            mgr = _manager.Manager
        except Exception:
            mgr = None
        # The Areas page puts loaded subscriptions on ``model_manager``; a
        # scrape fills the profile's ``current_model_manager``. Read both.
        for attr in ("model_manager", "current_model_manager"):
            try:
                mm = getattr(mgr, attr, None) if mgr is not None else None
                subs = getattr(mm, "all_subs", None) or []
                names.update(m.name for m in subs if getattr(m, "name", None))
            except Exception:
                pass
        try:
            from ofscraper.gui.utils.gui_settings import load_gui_settings

            names.update(str(n) for n in (load_gui_settings().get("paid_all_known_creators") or []))
        except Exception:
            pass
        return sorted(names, key=str.lower)

    def _on_paid_all_pick(self):
        from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QListWidget, QListWidgetItem

        current = set(self.get_paid_all_options()["excluded"])
        names = self.known_creator_names()
        # keep names typed by hand in the list too
        names += sorted((n for n in current if n not in {x.lower() for x in names}), key=str.lower)
        if not names:
            if self._load_subscriptions_for_pick():
                return
            QMessageBox.information(
                self,
                "No creators known yet",
                "OF-Scraper doesn't know any creator names yet.\n\n"
                "Type the usernames instead. After the first all-purchased\n"
                "run, every creator from it is listed here too.",
            )
            return

        dlg = QDialog(self)
        dlg.setWindowTitle("Exclude creators")
        lay = QVBoxLayout(dlg)
        search = QLineEdit()
        search.setPlaceholderText("Search…")
        lay.addWidget(search)
        lst = QListWidget()
        try:
            from ofscraper.gui.utils.privacy_mode import mask_username
        except Exception:
            mask_username = None
        for n in names:
            # Privacy mode: show the placeholder; the real name stays in
            # UserRole so search and the result still use it.
            shown = (mask_username(n) if mask_username else None) or n
            item = QListWidgetItem(shown)
            item.setData(Qt.ItemDataRole.UserRole, n)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if n.lower() in current else Qt.CheckState.Unchecked
            )
            lst.addItem(item)
        lay.addWidget(lst)
        search.textChanged.connect(
            lambda t: [
                lst.item(i).setHidden(
                    t.lower() not in str(lst.item(i).data(Qt.ItemDataRole.UserRole)).lower()
                )
                for i in range(lst.count())
            ]
        )
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        dlg.resize(360, 460)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        chosen = [
            str(lst.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(lst.count())
            if lst.item(i).checkState() == Qt.CheckState.Checked
        ]
        self._set_paid_all_excluded_text(", ".join(chosen))

    def _paid_all_excluded_text(self):
        """Real Exclude creators text, also while Privacy mode masks the box."""
        mask = getattr(self, "_paid_all_exclude_mask", None)
        if mask is None:
            return self._paid_all_exclude_input.text()
        return mask.value(self._paid_all_exclude_input)

    def _set_paid_all_excluded_text(self, text):
        mask = getattr(self, "_paid_all_exclude_mask", None)
        if mask is None:
            self._paid_all_exclude_input.setText(text)
        else:
            mask.set_value(self._paid_all_exclude_input, text)

    def _load_subscriptions_for_pick(self):
        """No names yet: offer to load the subscription list (the same
        background load the Areas page does), then reopen Pick….
        Returns False if it can't, so the caller explains instead."""
        area_page = getattr(self.window(), "area_page", None)
        if area_page is None or not hasattr(area_page, "_start_model_load"):
            return False
        if getattr(area_page, "_models_loaded", False):
            return False  # loaded, but no subscriptions
        answer = QMessageBox.question(
            self,
            "Load your subscriptions?",
            "OF-Scraper doesn't know any creator names yet.\n\n"
            "Load your subscription list now? It takes a few seconds,\n"
            "and then this list opens again.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return True
        if not getattr(area_page, "_models_loading", False):
            area_page._start_model_load()
        self._paid_all_pick_btn.setEnabled(False)
        self._paid_all_pick_btn.setText("Loading…")
        timer = QTimer(self)
        timer.setInterval(250)

        def _check():
            if getattr(area_page, "_models_loading", False):
                return
            timer.stop()
            timer.deleteLater()
            self._paid_all_pick_btn.setText("Pick…")
            self._paid_all_pick_btn.setEnabled(True)
            if getattr(area_page, "_models_loaded", False):
                self._on_paid_all_pick()
            # on failure the Areas page already showed why

        timer.timeout.connect(_check)
        timer.start()
        return True

    @staticmethod
    def _config_hash_default():
        try:
            import ofscraper.utils.config.data as _config_data

            return bool(_config_data.get_hash())
        except Exception:
            return False

    def get_metadata_options(self):
        """Return the chosen metadata options as a dict for the workflow."""
        checked = self._metadata_mode_group.checkedButton()
        mode = checked.property("metadata_mode") if checked else "update"
        return {
            "mode": mode or "update",
            "mark_stray": self._metadata_mark_stray_check.isChecked(),
            "hash": self._metadata_hash_check.isChecked(),
        }

    def _build_msg_filter_widget(self):
        """Build the three-option message filter sub-widget."""
        container = QWidget()
        container.setVisible(False)

        inner = QVBoxLayout(container)
        inner.setContentsMargins(28, 0, 0, 4)
        inner.setSpacing(2)

        label = QLabel("Show messages:")
        apply_font(label, "Segoe UI", 10)
        label.setProperty("muted", True)
        inner.addWidget(label)

        self._msg_filter_group = QButtonGroup(container)
        self._msg_filter_group.setExclusive(True)

        _options = [
            (MSG_FILTER_PAID_ONLY, "Paid / PPV only",
             "Show only paid and PPV messages — hides free messages.\nLocked (unpurchased) items are always shown."),
            (MSG_FILTER_FREE_ONLY, "Free messages only",
             "Show only free messages — hides paid and PPV content."),
            (MSG_FILTER_ALL, "All messages",
             "Show all messages: both free and paid/PPV."),
        ]

        self._msg_filter_radios = {}
        for idx, (value, text, tip) in enumerate(_options):
            rb = QRadioButton(text)
            apply_font(rb, "Segoe UI", 11)
            rb.setToolTip(tip)
            rb.setProperty("msg_filter_value", value)
            self._msg_filter_group.addButton(rb, idx)
            inner.addWidget(rb)
            self._msg_filter_radios[value] = rb

        # Default: paid only
        self._msg_filter_radios[MSG_FILTER_PAID_ONLY].setChecked(True)
        self._msg_filter_group.idClicked.connect(self._on_msg_filter_changed)

        return container

    def _build_check_options_widget(self):
        """Options shared by the four check actions."""
        container = QWidget()
        container.setVisible(False)
        inner = QVBoxLayout(container)
        inner.setContentsMargins(28, 4, 0, 4)
        inner.setSpacing(2)
        label = QLabel("Check options:")
        apply_font(label, "Segoe UI", 10)
        label.setProperty("muted", True)
        inner.addWidget(label)
        from ofscraper.gui import site_context

        self._check_fresh_check = QCheckBox(
            f"Fetch fresh data from {site_context.site_label()}"
        )
        apply_font(self._check_fresh_check, "Segoe UI", 11)
        self._check_fresh_check.setToolTip(
            "Checks keep each creator's results for 3 days and reuse them.\n"
            "Tick this to fetch everything again now, so posts from the last\n"
            "3 days are included. Like the CLI's --force."
        )
        inner.addWidget(self._check_fresh_check)
        self._check_disk_check = QCheckBox("Compare with files on disk")
        apply_font(self._check_disk_check, "Segoe UI", 11)
        self._check_disk_check.setToolTip(
            "Look for each downloaded item's file on disk. Items whose file\n"
            "is missing (for example deleted) show as not downloaded, so they\n"
            "can be added to the cart and downloaded again."
        )
        inner.addWidget(self._check_disk_check)
        return container

    def get_check_options(self) -> dict:
        return {
            "fresh": self._check_fresh_check.isChecked(),
            "disk": self._check_disk_check.isChecked(),
        }

    def reset_to_defaults(self):
        """Reset action selection to the first option (default)."""
        first = self._button_group.button(0)
        if first:
            first.setChecked(True)
            self._selected_actions = ACTION_CHOICES[0][1]
        self._msg_filter_widget.setVisible(False)
        self._msg_filter_radios[MSG_FILTER_PAID_ONLY].setChecked(True)
        self._check_options_widget.setVisible(False)
        self._check_fresh_check.setChecked(False)
        self._check_disk_check.setChecked(False)
        self._userlist_input.clear()
        self._userlist_widget.setVisible(True)
        self._metadata_widget.setVisible(False)
        self._metadata_mode_radios["update"].setChecked(True)
        self._metadata_mark_stray_check.setChecked(False)
        self._metadata_hash_check.setChecked(self._config_hash_default())
        self._paid_all_widget.setVisible(False)

    def _on_action_changed(self, btn_id):
        if 0 <= btn_id < len(ALL_CHOICES):
            self._selected_actions = ALL_CHOICES[btn_id][1]
        self._msg_filter_widget.setVisible("msg_check" in self._selected_actions)
        self._check_options_widget.setVisible(
            bool(self._selected_actions & CHECK_ACTIONS)
        )
        self._metadata_widget.setVisible("metadata" in self._selected_actions)
        self._paid_all_widget.setVisible("paid_all" in self._selected_actions)
        # Show userlist widget only for "Download content from a user" (btn_id 0)
        self._userlist_widget.setVisible(btn_id == 0)

    def _on_msg_filter_changed(self, btn_id):
        checked = self._msg_filter_group.checkedButton()
        if checked:
            value = checked.property("msg_filter_value")
            app_signals.msg_check_include_free_toggled.emit(value)

    def _on_next(self):
        if self._selected_actions:
            # Apply userlist BEFORE emitting so model loading uses the correct filter
            self._apply_userlist_to_args()
            if "metadata" in self._selected_actions:
                app_signals.metadata_options_changed.emit(self.get_metadata_options())
            if self._selected_actions & CHECK_ACTIONS:
                app_signals.check_options_changed.emit(self.get_check_options())
            if "msg_check" in self._selected_actions:
                # the radio only reports clicks; send the current choice too
                self._on_msg_filter_changed(None)
            if "paid_all" in self._selected_actions:
                options = self.get_paid_all_options()
                self._save_paid_all_settings(options)
                app_signals.paid_all_options_changed.emit(options)
            log.info(f"Actions selected: {self._selected_actions}")
            app_signals.action_selected.emit(self._selected_actions)
        else:
            app_signals.error_occurred.emit(
                "No Action", "Please select an action to continue."
            )

    def _apply_theme(self, _is_dark=True):
        """Update hardcoded styles when the theme changes."""
        self._nav_bar.setStyleSheet(f"background-color: {c('mantle')};")
        self.next_btn.setStyleSheet(
            f"QPushButton {{ background-color: {c('blue')}; color: {c('base')};"
            f" font-weight: bold; border: none; border-radius: 6px; padding: 6px 16px; }}"
            f" QPushButton:hover {{ background-color: {c('sky')}; }}"
        )
