"""Persistent GUI-specific settings stored in gui_settings.json.

The file lives next to the ofscraper config (e.g.
  Windows: C:\\Users\\<user>\\.config\\ofscraper\\gui_settings.json
  Linux:   /home/<user>/.config/ofscraper/gui_settings.json
)
and is completely separate from the main ofscraper config so it never
interferes with the scraper's own schema/migration logic.

Currently stored keys:
  "theme"         -> "dark" | "light"  (default: "dark" if absent)
  "verbose_log"   -> bool
  "privacy_mode"  -> bool  (hide secrets/paths for screenshots)
  "dismissed_update_version" -> str  (GitHub GUI release tag the user dismissed)
  "update_channel" -> str  ("release", or "testing" to be told about testing builds)
  "first_run_welcome_seen" -> bool  (first-run Getting started dialog shown)
  "skip_scrape_confirm" -> bool  (skip typical pre-scrape size/ETA confirms)
  "skip_cart_confirm" -> bool  (skip large download-cart confirms)
  "skip_disk_space_check" -> bool  (skip typical low-disk warnings; critical still prompts)
  "auth_login_timeout_min" -> int  (browser login hard timeout minutes; default 10; 0=off)
  "console_height" -> int  (Scraping page console pane height in px; drag splitter to change)
  "gui_font_size"  -> int  (global GUI text size in px; default 13; typical 12–20; also drives Help)
  "help_font_size" -> int  (legacy; migrated to gui_font_size)
"""

import json
import os
import time
import logging
from pathlib import Path

log = logging.getLogger("shared")

_SETTINGS_FILE = "gui_settings.json"


def _settings_path() -> Path:
    try:
        import ofscraper.utils.paths.common as common_paths
        return common_paths.get_config_home() / _SETTINGS_FILE
    except Exception:
        return Path.home() / ".config" / "ofscraper" / _SETTINGS_FILE


def load_gui_settings() -> dict:
    """Load gui_settings.json and return the contents as a dict.
    Returns an empty dict if the file doesn't exist or can't be parsed."""
    p = _settings_path()
    # retried: on Windows a read while another process replaces the file can
    # fail for a moment, and {} handed to a caller that then saves would wipe
    # every setting
    for attempt in range(10):
        if not p.exists():
            return {}
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            if attempt == 9:
                log.warning(f"[GUI] Could not read {_SETTINGS_FILE}: {e}")
                return {}
            time.sleep(0.05)
    return {}


def _replace(tmp: Path, target: Path) -> None:
    """os.replace, retried for up to 2 s: on Windows the target can be open
    in another process (the other tab, antivirus) for a moment."""
    for attempt in range(20):
        try:
            os.replace(tmp, target)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.1)


def save_settings_file(path, changes: dict) -> bool:
    """Merge ``changes`` into another gui_settings.json (``path``), whole
    file or nothing, as save_gui_settings does."""
    path = Path(path)
    try:
        data = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                return False  # unreadable now: don't replace it with a stub
            if not isinstance(data, dict):
                return False
        data.update(changes)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
        _replace(tmp, path)
        return True
    except Exception as e:
        log.warning(f"[GUI] Could not save {path}: {e}")
        return False


def save_gui_settings(settings: dict, *, quiet: bool = False) -> bool:
    """Write *settings* dict to gui_settings.json.  Returns True on success.

    ``quiet=True`` skips the routine debug log (e.g. debounced console resize).
    """
    p = _settings_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        # whole or not at all: the tab window and the sites write this file
        # too, and a read in the middle of a plain rewrite saw an empty file
        # (load returned {}, and the next save kept only its own key)
        tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=4)
        _replace(tmp, p)
        if not quiet:
            log.debug(f"[GUI] Saved {_SETTINGS_FILE} -> {p}")
        return True
    except Exception as e:
        log.warning(f"[GUI] Could not save {_SETTINGS_FILE}: {e}")
        try:
            p.with_name(f".{p.name}.{os.getpid()}.tmp").unlink(missing_ok=True)
        except Exception:
            pass
        return False
