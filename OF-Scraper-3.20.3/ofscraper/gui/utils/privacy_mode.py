"""Privacy / demo mode — hide secrets and paths in the GUI for screenshots.

Mirrors SubScraper's ``--hide-private-info`` UX: display placeholders while
keeping real values for save/scrape operations.
"""
from __future__ import annotations

import logging
import re
from typing import Optional

log = logging.getLogger("shared")

PRIVACY_PLACEHOLDER = "[Hidden for Privacy]"
# grey hint in a locked, empty Configuration field
PRIVACY_EDIT_HINT = "Hidden by Privacy mode — turn it off to edit"

# Config QLineEdit keys that should show the placeholder when privacy is on.
PRIVACY_CONFIG_KEYS = frozenset(
    {
        "save_location",
        "discord",
        "ffmpeg",
        "client-id",
        "private-key",
        "temp_dir",
    }
)

_enabled = False


def is_privacy_mode() -> bool:
    return bool(_enabled)


def set_privacy_mode(enabled: bool, *, persist: bool = True, emit: bool = True) -> None:
    """Enable/disable privacy mode. Optionally persist and emit Qt signal."""
    global _enabled
    enabled = bool(enabled)
    _enabled = enabled
    if persist:
        _persist(enabled)
    if emit:
        try:
            from ofscraper.gui.signals import app_signals

            app_signals.privacy_mode_changed.emit(enabled)
        except Exception:
            pass
    log.info(f"[GUI] Privacy / demo mode {'On' if enabled else 'Off'}")


def _shared_settings_path():
    """The OnlyFans gui_settings.json: Privacy mode is one setting for both
    tabs, kept there too (the Fansly tab came back from a restart with it
    off while the OnlyFans tab kept it on)."""
    try:
        from ofscraper.gui import site_context

        return site_context.default_config_home() / "gui_settings.json"
    except Exception:
        return None


def load_privacy_mode_from_settings() -> bool:
    """Load preference from gui_settings.json into module state (no emit):
    the shared value (see _shared_settings_path) when there is one."""
    global _enabled
    value = None
    try:
        import json

        path = _shared_settings_path()
        if path is not None and path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "privacy_mode" in data:
                value = bool(data["privacy_mode"])
    except Exception:
        value = None
    if value is None:
        try:
            from ofscraper.gui.utils.gui_settings import load_gui_settings

            value = bool(load_gui_settings().get("privacy_mode", False))
        except Exception:
            value = False
    _enabled = value
    return _enabled


def _persist(enabled: bool) -> None:
    try:
        from ofscraper.gui.utils.gui_settings import (
            _settings_path,
            load_gui_settings,
            save_gui_settings,
            save_settings_file,
        )

        s = load_gui_settings()
        s["privacy_mode"] = bool(enabled)
        save_gui_settings(s)
        shared = _shared_settings_path()
        if shared is not None and shared != _settings_path():
            save_settings_file(shared, {"privacy_mode": bool(enabled)})
    except Exception as e:
        log.warning(f"[GUI] Could not save Privacy mode: {e}")


def is_privacy_placeholder(text: Optional[str]) -> bool:
    return (text or "").strip() == PRIVACY_PLACEHOLDER


def display_or_mask(value: Optional[str]) -> str:
    """Return placeholder when privacy is on and value is non-empty."""
    text = "" if value is None else str(value)
    if is_privacy_mode() and text.strip():
        return PRIVACY_PLACEHOLDER
    return text


def resolve_saved_value(displayed: Optional[str], actual: Optional[str]) -> str:
    """When saving, keep the stashed actual value if the field still shows the placeholder."""
    shown = "" if displayed is None else str(displayed).strip()
    if is_privacy_placeholder(shown):
        return "" if actual is None else str(actual)
    return shown


def mask_username(username: Optional[str]) -> str:
    if not is_privacy_mode():
        return "" if username is None else str(username)
    text = "" if username is None else str(username).strip()
    return PRIVACY_PLACEHOLDER if text else ""


# Status / log lines that embed a model username after a fixed prefix.
_STATUS_USER_PREFIXES = (
    r"Processing\s+",
    r"Skipping download for\s+",
    r"Starting download of \d+ items for\s+",
    r"Download complete for\s+",
    r"Running actions for\s+",
    r"Finished\s+",
)

_STATUS_USER_RE = re.compile(
    r"(?i)\b((?:"
    + "|".join(_STATUS_USER_PREFIXES)
    + r"))([A-Za-z0-9_.-]+)"
)


def redact_status_message(message: str) -> str:
    """Mask model usernames in short status-bar lines when privacy is on."""
    if not is_privacy_mode() or not message:
        return message
    try:
        return _STATUS_USER_RE.sub(rf"\1{PRIVACY_PLACEHOLDER}", str(message))
    except Exception:
        return message


def format_model_list_line(
    name: str,
    *,
    sub_date: str = "N/A",
    price=0,
    style: str = "page",
    name_width: int = 28,
) -> str:
    """Display line for Select Models list. Masks identity when privacy is on.

    ``style`` is ``page`` or ``dialog`` (same column layout). Columns are
    fixed-width (username / date / price) — the list widget must use a
    monospace font or padding will not line up under Segoe UI.
    """
    width = max(12, min(int(name_width or 28), 40))

    def _pad_name(raw: str) -> str:
        text = str(raw or "")
        if len(text) > width:
            return text[: max(1, width - 1)] + "…"
        return text.ljust(width)

    date_s = str(sub_date or "N/A").strip() or "N/A"
    if len(date_s) > 10:
        date_s = date_s[:10]
    date_col = date_s.ljust(10)

    try:
        price_col = f"{float(price):>8g}"
    except (TypeError, ValueError):
        price_col = f"{str(price if price is not None else 0):>8}"

    if not is_privacy_mode():
        return f"{_pad_name(name)}  {date_col}  {price_col}"
    return f"{_pad_name(PRIVACY_PLACEHOLDER)}  {'[hidden]':<10}  {'[hidden]':>8}"


def model_list_header_line(name_width: int = 28) -> str:
    """Column header matching ``format_model_list_line`` widths."""
    width = max(12, min(int(name_width or 28), 40))
    return f"{'Username'.ljust(width)}  {'Subscribed':<10}  {'Price':>8}"


_EXTRA_REDACTIONS = [
    (re.compile(r"(?i)\bsess=[^\s;\"']+"), "sess={hidden}"),
    (re.compile(r"(?i)\bauth_id=[^\s;\"']+"), "auth_id={hidden}"),
    (re.compile(r"(?i)\bauth_uid[^=\s]*=[^\s;\"']+"), "auth_uid={hidden}"),
    (re.compile(r"(?i)\bx-bc[\"']?\s*[:=]\s*[^\s,\"']+"), "x-bc={hidden}"),
    (re.compile(r"(?i)\"x-bc\"\s*:\s*\"[^\"]+\""), '"x-bc":"{hidden}"'),
    (re.compile(r"(?i)cookie:\s*[^\n]+"), "Cookie: {hidden}"),
    (
        re.compile(
            r"(?i)https?://(?:discord(?:app)?\.com|discord\.com)/api/webhooks/[^\s\"']+"
        ),
        "https://discord.com/api/webhooks/{hidden}",
    ),
    # Common Windows/Unix home path prefixes in logs
    (
        re.compile(r"(?i)(?:[A-Z]:\\|/)Users[/\\][^/\\\s]+"),
        r"{home}",
    ),
    (re.compile(r"(?i)/home/[^/\\\s]+"), "/home/{user}"),
    # Dict / log dumps of usernames
    (
        re.compile(r"(?i)(['\"]username['\"]\s*:\s*['\"])[^'\"]+(['\"])"),
        r"\1{hidden}\2",
    ),
    (
        re.compile(r"(?i)(['\"]model_username['\"]\s*:\s*['\"])[^'\"]+(['\"])"),
        r"\1{hidden}\2",
    ),
    (
        re.compile(r"(?i)\buser_name['\"]?\s*[:=]\s*['\"]?[A-Za-z0-9_.-]+"),
        "user_name={hidden}",
    ),
    # Arg dumps with lists of usernames, e.g. 'url': ['name'] (check modes),
    # 'usernames': ['a', 'b'], 'excluded_username': [...]
    (
        re.compile(
            r"(?i)(['\"](?:usernames?|check_usernames|excluded_usernames?|urls?)['\"]\s*:\s*\[)"
            r"[^\]]*[^\]\s][^\]]*(\])"
        ),
        r"\1'{hidden}'\2",
    ),
]


_KNOWN_CACHE: dict = {"key": None, "names": None, "ids": None}
_NAME_EDGE = r"A-Za-z0-9_.\-"


def _loaded_subs_dicts() -> list:
    """Model dicts (username -> Model) that already exist; never creates managers."""
    out = []
    try:
        import ofscraper.managers.manager as _manager

        mgr = _manager.Manager
    except Exception:
        return out
    if mgr is None:
        return out
    try:
        mm = getattr(mgr, "_model_manager", None)
        if mm is not None:
            out.append(getattr(mm, "_all_subs_dict", None) or {})
    except Exception:
        pass
    try:
        pm = getattr(mgr, "_profile_manager", None)
        for mm in (getattr(pm, "model_managers", None) or {}).values():
            out.append(getattr(mm, "_all_subs_dict", None) or {})
    except Exception:
        pass
    return [d for d in out if d]


def _known_model_patterns():
    """(name_regex, id_regex) for every loaded subscription, cached per load."""
    dicts = _loaded_subs_dicts()
    key = tuple((id(d), len(d)) for d in dicts)
    if key == _KNOWN_CACHE["key"]:
        return _KNOWN_CACHE["names"], _KNOWN_CACHE["ids"]
    names, ids = set(), set()
    for d in dicts:
        for name, model in list(d.items()):
            if name and len(str(name)) >= 3:
                names.add(str(name))
            try:
                mid = str(getattr(model, "id", "") or "")
            except Exception:
                mid = ""
            if mid.isdigit() and len(mid) >= 5:
                ids.add(mid)
    name_re = id_re = None
    if names:
        alt = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
        name_re = re.compile(rf"(?i)(?<![{_NAME_EDGE}])(?:{alt})(?![{_NAME_EDGE}])")
    if ids:
        alt = "|".join(sorted(ids, key=len, reverse=True))
        # not next to a letter or digit, so an id inside a longer token
        # (such as the session cookie value) isn't cut out of it
        id_re = re.compile(rf"(?<![0-9A-Za-z])(?:{alt})(?![0-9A-Za-z])")
    _KNOWN_CACHE.update(key=key, names=name_re, ids=id_re)
    return name_re, id_re


def redact_known_models(message: str) -> str:
    """Replace usernames and model IDs of loaded subscriptions anywhere in text."""
    try:
        name_re, id_re = _known_model_patterns()
        if name_re is not None:
            # the same words as everywhere else in Privacy mode: "{model}"
            # read like a template the log forgot to fill in
            message = name_re.sub(PRIVACY_PLACEHOLDER, message)
        if id_re is not None:
            message = id_re.sub(PRIVACY_PLACEHOLDER, message)
    except Exception:
        pass
    return message


def redact_log_message(message: str) -> str:
    """Extra redaction applied to GUI console lines when privacy mode is on."""
    if not is_privacy_mode() or not message:
        return message
    # Model names and ids first: the mask table's broad rules (home folder
    # name anywhere, the user's own id) would otherwise rewrite part of a
    # creator name so the name rule no longer matches it.
    out = redact_known_models(str(message))
    out = redact_status_message(out)
    try:
        from ofscraper.utils.logs.utils.sensitive import getSenstiveDict

        for pattern, replacement in getSenstiveDict().items():
            if not callable(replacement):  # some rules decide per match
                replacement = str(replacement)
            try:
                out = re.sub(pattern, replacement, out)
            except re.error:
                if isinstance(replacement, str):
                    out = out.replace(str(pattern), replacement)
    except Exception:
        pass
    for regex, replacement in _EXTRA_REDACTIONS:
        try:
            out = regex.sub(replacement, out)
        except Exception:
            pass
    return out


class MaskedPathFields:
    """Hide path QLineEdits in Privacy mode while keeping the real values.

    Read paths with ``value(edit)`` and set them with ``set_value(edit, path)``;
    a masked field is read-only so the placeholder can't be edited by mistake.
    """

    def __init__(self, *edits):
        self._edits = list(edits)
        self._actual = {}
        try:
            from ofscraper.gui.signals import app_signals

            app_signals.privacy_mode_changed.connect(self.apply)
        except Exception:
            pass
        self.apply()

    def apply(self, _enabled=None) -> None:
        on = is_privacy_mode()
        for edit in self._edits:
            shown = edit.text()
            if not is_privacy_placeholder(shown):
                self._actual[edit] = shown
            actual = self._actual.get(edit, "")
            edit.setText(display_or_mask(actual) if on else actual)
            edit.setReadOnly(on and bool(actual.strip()))

    def value(self, edit) -> str:
        return resolve_saved_value(edit.text(), self._actual.get(edit, "")).strip()

    def set_value(self, edit, path: str) -> None:
        self._actual[edit] = path or ""
        edit.setText(display_or_mask(path))
        edit.setReadOnly(is_privacy_mode() and bool((path or "").strip()))
