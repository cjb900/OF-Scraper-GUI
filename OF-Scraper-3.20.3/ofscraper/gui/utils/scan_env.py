"""Careful mode and how often to scan in full: upstream reads these from the
environment (OFSC_CAREFUL, OFSC_FULL_SCAN_DAYS, OFSC_FANSLY_FULL_SCAN_DAYS),
not from config.json.

The GUI keeps them in an env file of its own (``gui_options.env`` in the
OnlyFans config folder) and lists it under advanced_options.env_files in the
OnlyFans and Fansly config.json, as Manage DBs does for PostgreSQL, so both
tabs, the command line and upstream's tools use the same values. The file
holds only values that differ from upstream's defaults: a variable you set
yourself still counts unless the GUI sets that one. With nothing to keep, the
file is deleted and no longer listed.

Upstream reads them when a tab starts, so a change applies after a restart.
"""

from __future__ import annotations

import logging
import os
import pathlib

log = logging.getLogger("shared")

ENV_FILE_NAME = "gui_options.env"
CAREFUL = "OFSC_CAREFUL"
FULL_SCAN_DAYS = "OFSC_FULL_SCAN_DAYS"
FANSLY_FULL_SCAN_DAYS = "OFSC_FANSLY_FULL_SCAN_DAYS"
DEFAULTS = {CAREFUL: False, FULL_SCAN_DAYS: 7, FANSLY_FULL_SCAN_DAYS: 7}
DAYS_RANGE = (0, 365)
_TRUE = ("true", "1")  # what upstream reads as on (of_env/values/req/api.py)


def env_file_path() -> pathlib.Path:
    from ofscraper.gui import site_context

    return site_context.default_config_home() / ENV_FILE_NAME


def _parse(key, raw):
    if raw is None or str(raw).strip() == "":
        return None
    text = str(raw).strip()
    if key == CAREFUL:
        return text.lower() in _TRUE
    try:
        return min(max(int(text), DAYS_RANGE[0]), DAYS_RANGE[1])
    except ValueError:
        return None


def saved() -> dict:
    """The values in the GUI's file ({} when there is none)."""
    path = env_file_path()
    if not path.is_file():
        return {}
    try:
        from dotenv import dotenv_values

        found = dotenv_values(path)
    except Exception as e:
        log.debug(f"[GUI options] couldn't read {path}: {e}")
        return {}
    out = {}
    for key in DEFAULTS:
        value = _parse(key, found.get(key))
        if value is not None:
            out[key] = value
    return out


def current() -> dict:
    """What a tab started now would use: the GUI's file, else the
    environment, else upstream's default."""
    file_values = saved()
    out = {}
    for key, default in DEFAULTS.items():
        if key in file_values:
            out[key] = file_values[key]
            continue
        value = _parse(key, os.environ.get(key))
        out[key] = default if value is None else value
    return out


def _text(values: dict) -> str:
    lines = [
        "# Written by the OF-Scraper GUI (Configuration > Performance).",
        "# Careful mode and how often to scan in full; read when OF-Scraper starts.",
    ]
    for key in DEFAULTS:
        if key in values:
            value = values[key]
            lines.append(f"{key}={'True' if value is True else 'False' if value is False else value}")
    return "\n".join(lines) + "\n"


def save(updates: dict) -> list[str]:
    """Merge ``updates`` into the GUI's file (only values that differ from the
    defaults are kept) and list the file in each site's config.json, or delete
    it and stop listing it when nothing is left. Returns what was done."""
    from ofscraper.gui.utils import postgres_setup as pg

    before = saved()
    values = {**before, **{k: v for k, v in updates.items() if k in DEFAULTS}}
    keep = {}
    for key, raw in values.items():
        value = _parse(key, raw)
        if value is None:
            continue
        # a default is written only to outvote a variable set outside the GUI
        # (the environment holds the file's own value once it has been loaded)
        outside = None if key in before else _parse(key, os.environ.get(key))
        if value != DEFAULTS[key] or (outside is not None and outside != value):
            keep[key] = value
    path = env_file_path()
    done = []
    if keep:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(_text(keep), encoding="utf-8")
        os.replace(tmp, path)
    elif path.exists():
        path.unlink()
        done.append(f"Deleted {path}: everything is at upstream's default.")
    for label, config in pg.config_files():
        if not config.is_file():
            continue
        try:
            if pg._set_listed(config, path, bool(keep)):
                done.append(
                    f"{label}: {'added to' if keep else 'removed from'} env_files in {config}."
                )
        except Exception as e:
            done.append(f"{label}: couldn't update env_files in {config}: {e}")
    return done
