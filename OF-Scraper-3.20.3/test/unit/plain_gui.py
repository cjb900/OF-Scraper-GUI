"""Loads the GUI's modules as the Rust window's process does: without PyQt6.

Used next to the PyQt6 versions, which stay loaded for the other tests."""

import importlib
import sys

PAGES = {
    "profiles": ("ofscraper.gui.dialogs.profile_dialog", "ProfilePage"),
    "merge": ("ofscraper.gui.dialogs.merge_dialog", "MergePage"),
    "tools": ("ofscraper.gui.pages.tools_page", "ToolsPage"),
    "help": ("ofscraper.gui.pages.help_page", "HelpPage"),
    "action": ("ofscraper.gui.pages.action_page", "ActionPage"),
    "models": ("ofscraper.gui.pages.model_selector_page", "ModelSelectorPage"),
    "areas": ("ofscraper.gui.pages.area_selector_page", "AreaSelectorPage"),
    "urls": ("ofscraper.gui.pages.url_input_page", "UrlInputPage"),
    "table": ("ofscraper.gui.pages.table_page", "TablePage"),
}
WIDGETS = ("sidebar", "data_table", "console_log", "progress_panel", "status_strip", "model_badge_bar")
MODULES = (
    "ofscraper.gui.toolkit", "ofscraper.gui.dialogs.postgres_panel",
    "ofscraper.gui.dialogs.postgres_creators_panel", "ofscraper.gui.utils.group_layout",
    "ofscraper.gui.dialogs.history_dialog", "ofscraper.gui.dialogs.failure_summary_dialog",
    *(f"ofscraper.gui.widgets.{name}" for name in WIDGETS), *(m for m, _ in PAGES.values()),
)


def load(monkeypatch, module):
    """``module`` and what it uses, plain; the other tests keep theirs."""
    missing = object()
    with monkeypatch.context() as m:
        m.setenv("OFSC_GUI_RUST", "1:x")
        for loaded in MODULES:
            m.delitem(sys.modules, loaded, raising=False)
        # a package keeps its modules as attributes too: put those back
        kept = []
        for loaded in MODULES:
            package, _, short = loaded.rpartition(".")
            package = importlib.import_module(package)
            kept.append((package, short, getattr(package, short, missing)))
        try:
            return importlib.import_module(module)
        finally:
            for loaded in MODULES:
                sys.modules.pop(loaded, None)
            for package, short, before in kept:
                if before is not missing:
                    setattr(package, short, before)
                elif hasattr(package, short):
                    delattr(package, short)
