"""The hook for the developer and testing tools (ofscraper/gui/devtools).

Only a testing install has them: the patch writes that package with
``--testing`` and removes it otherwise. A normal install has only this
module, which then does nothing.
"""

from __future__ import annotations

import importlib.util
import logging

log = logging.getLogger("shared")

PACKAGE = "ofscraper.gui.devtools"


def available() -> bool:
    """Whether this is a testing install (the devtools package is there)."""
    try:
        return importlib.util.find_spec(PACKAGE) is not None
    except Exception:
        return False


def install(window, nav_layout, style_button) -> None:
    """Add the developer tools to the main window, when installed."""
    if not available():
        return
    try:
        from ofscraper.gui import devtools

        devtools.install(window, nav_layout, style_button)
    except Exception as e:
        log.warning(f"[GUI] developer tools couldn't be loaded: {e}")


def install_window(host) -> None:
    """Add test control for the whole tab window (both tabs), when installed."""
    if not available():
        return
    try:
        from ofscraper.gui import devtools

        devtools.install_window(host)
    except Exception as e:
        log.warning(f"[GUI] window test control couldn't be loaded: {e}")


def site_environment(host, site: str) -> dict:
    """What a site started in the tab window needs for test control (the
    window's settings for it); {} on a normal install."""
    control = getattr(host, "_ofs_test_control", None)
    if control is None:
        return {}
    try:
        return control.site_environment(site)
    except Exception as e:
        log.warning(f"[GUI] test control settings for {site} couldn't be made: {e}")
        return {}


def patch_args() -> list[str]:
    """Extra patch arguments for Update now: a testing install stays one."""
    return ["--testing"] if available() else []
