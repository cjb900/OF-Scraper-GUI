"""config.json changed while the Configuration page was open.

The page reads config.json when it loads and writes the whole file on Save,
so a change made to the file in between (in an editor, or by another page of
the GUI) was lost without a word. Save compares three versions, setting by
setting: the file as the page loaded it, the file now, and the page.
"""

import copy
import json

# what the page shows; a change elsewhere in the file is kept without asking
PAGE_KEYS = {
    "main_profile", "metadata", "discord", "file_options", "download_options",
    "binary_options", "script_options", "performance_options",
    "content_filter_options", "cdm_options", "advanced_options",
    "responsetype", "creator_options", "type_options",
}
_MISSING = object()
_EMPTY = (None, "", [], {})


def read_file():
    """config.json as it is on disk, or None when there is none. Raises
    ValueError when it isn't a JSON object."""
    from ofscraper.utils.config import file as config_file
    from ofscraper.utils.paths import common

    if not common.get_config_path().is_file():
        return None
    data = json.loads(config_file.config_string())
    data = config_file.unwrap(data) if isinstance(data, dict) else data
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    return copy.deepcopy(data)


def _settings(config):
    """{(key,) or (section, key): value}. An entry of creator_options or
    type_options is one value."""
    out = {}
    for key, value in config.items():
        if isinstance(value, dict):
            out.update({(key, name): item for name, item in value.items()})
        else:
            out[(key,)] = value
    return out


def _same(a, b):
    if a is _MISSING or b is _MISSING:
        return a is b
    # the page writes an empty box as "" or null, whichever the setting uses
    return a == b or any(a == e for e in _EMPTY) and any(b == e for e in _EMPTY)


def compare(loaded, now, page):
    """(kept, asked, both): the settings changed in the file since it was
    loaded that the page doesn't show, that it shows, and, of those, the ones
    that were changed on the page too (to something else)."""
    loaded, now, page = _settings(loaded), _settings(now), _settings(page)
    kept, asked, both = [], [], []
    for path in sorted({*loaded, *now}):
        was, there, here = (d.get(path, _MISSING) for d in (loaded, now, page))
        if _same(was, there) or _same(there, here):
            continue
        # one the page neither shows nor holds can't be lost knowingly
        if path[0] not in PAGE_KEYS or (was is _MISSING and here is _MISSING and not _is_entry(path)):
            kept.append(path)
            continue
        asked.append(path)
        if not _same(was, here):
            both.append(path)
    return kept, asked, both


def _is_entry(path):
    return len(path) == 2 and path[0] in ("creator_options", "type_options")


def take(page, now, paths):
    """A copy of ``page`` with the settings in ``paths`` as ``now`` has them."""
    out, there = copy.deepcopy(page), _settings(now)
    for path in paths:
        value = there.get(path, _MISSING)
        section = out
        if len(path) == 2:
            section = out.get(path[0])
            if not isinstance(section, dict):
                if value is _MISSING:
                    continue
                section = out[path[0]] = {}
        if value is _MISSING:
            section.pop(path[-1], None)
        else:
            section[path[-1]] = copy.deepcopy(value)
    return out


def names(paths):
    """The settings' names to show: never a value, nor a creator's name."""
    out, creators = [], 0
    for path in paths:
        if path[0] == "creator_options" and len(path) == 2:
            creators += 1
        else:
            out.append(".".join(path))
    if creators:
        out.append(f"Creator Folders ({creators} {'entry' if creators == 1 else 'entries'})")
    return out
