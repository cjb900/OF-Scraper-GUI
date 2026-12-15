"""ofscraper's offline tools (3.18.1+) for the GUI's Tools page.

Each tool runs as ``python -m ofscraper <tool>`` in its own process (the
``python -m ofscraper.commands.<tool>`` form stops on a circular import in
3.18.2; ofscraper's own entry point imports in an order that works),
for the tab's site: the tab's config.json and profile, and with PostgreSQL on,
``--postgres --creator NAME --site SITE`` instead of a creator's user_data.db.
A tool that changes something is run without ``--apply`` first (a preview of
what it would do); Apply runs it again with ``--apply``. A tool with a
``flag`` is a main-program option instead (``--list-paid-creators``, 3.19.0).
"""

from __future__ import annotations

import pathlib
import sqlite3
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Tool:
    id: str  # the ofscraper.commands module
    label: str
    what: str  # one or two sentences for the page
    needs_creator: bool = True
    can_apply: bool = False
    apply_label: str = "Apply"
    apply_warning: str = ""
    options: tuple = field(default_factory=tuple)  # (flag, label, tooltip)
    postgres: bool = True  # works on a PostgreSQL database too
    sites: tuple = ("onlyfans", "fansly")  # the tabs that offer it
    # set for a main-program option (``python -m ofscraper <flag>``) instead
    # of an ofscraper.commands tool
    flag: str = ""


TOOLS = (
    Tool(
        "doctor",
        "Check my setup",
        "Checks the config, auth, CDM keys, FFmpeg, folders and database for this site "
        "without scraping, and says what to fix. Nothing is changed.",
        needs_creator=False,
        options=(("--online", "Also test the login with the site", "Contacts the site to check the auth."),),
    ),
    Tool(
        "verify",
        "Check downloaded files",
        "Compares a creator's downloaded files with the database: files that are "
        "missing or the wrong size. Apply marks the missing ones as not downloaded, "
        "so the next scrape downloads them again.",
        can_apply=True,
        apply_label="Mark missing as not downloaded",
        apply_warning="The files the preview found missing are marked as not downloaded, "
        "so the next scrape downloads them again. Files on disk aren't touched.",
        options=(
            ("--hash", "Compare file contents too (slower)", "Hashes each file; finds files that are damaged but the right size."),
        ),
    ),
    Tool(
        "rename_to_format",
        "Rename files to the current name format",
        "After changing the file or folder format in Configuration, renames a creator's "
        "existing files to match, instead of downloading them again. The preview lists "
        "the new names.",
        can_apply=True,
        apply_label="Rename the files",
        apply_warning="The files are renamed and moved to the current format, and the "
        "database is updated. An undo file is written; the output says where.",
        postgres=False,
    ),
    Tool(
        "move_creator_files",
        "Move files after a username change",
        "When a creator changed username, moves their files from the old name's folder "
        "to the current one and updates the database.",
        can_apply=True,
        apply_label="Move the files",
        apply_warning="The files are moved to the folder of the creator's current name, "
        "and the database is updated.",
    ),
    Tool(
        "recover_collisions",
        "Find files that overwrote each other",
        "Finds downloads that were saved to the same file name (one replaced the other). "
        "Apply marks them as not downloaded so the next scrape gets each one again.",
        can_apply=True,
        apply_label="Mark them for download",
        apply_warning="The media that share a file are marked as not downloaded, so the "
        "next scrape downloads each again. An undo file is written.",
    ),
    Tool(
        "list_paid_creators",
        "List creators I bought from",
        "Lists every OnlyFans creator you bought anything from, with their account id "
        "and how many posts and messages you bought, including expired and deleted "
        "accounts. It reads your purchases from OnlyFans; nothing is downloaded or changed.",
        needs_creator=False,
        sites=("onlyfans",),
        flag="--list-paid-creators",
    ),
    Tool(
        "creator_names",
        "Show creators' past usernames",
        "Lists every username each creator account has been seen with.",
        needs_creator=False,
    ),
)

TOOLS_BY_ID = {t.id: t for t in TOOLS}


def tools_for_site(site: str) -> list[Tool]:
    """The tools the site's tab offers."""
    return [t for t in TOOLS if site in t.sites]


@dataclass
class Creator:
    name: str
    database: str = ""  # the user_data.db; "" with PostgreSQL


def _db_username(db: pathlib.Path) -> str:
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            row = con.execute(
                "SELECT username FROM profiles ORDER BY last_seen_at DESC LIMIT 1"
            ).fetchone()
        finally:
            con.close()
        return str(row[0]) if row and row[0] else ""
    except Exception:
        return ""


def local_creators(folder) -> list[Creator]:
    """The creators with a user_data.db under folder (the profile's .data),
    by the name they were seen with last; the folder's name if none."""
    root = pathlib.Path(folder) if folder else None
    if not root or not root.is_dir():
        return []
    out = []
    for db in sorted(root.rglob("user_data.db")):
        out.append(Creator(_db_username(db) or db.parent.name, str(db)))
    return sorted(out, key=lambda c: c.name.lower())


def postgres_creators(url, site) -> list[Creator]:
    from ofscraper.gui.utils import postgres_creators as pgc

    return sorted(
        (Creator(c.username or str(c.model_id)) for c in pgc.list_creators(url, site)),
        key=lambda c: c.name.lower(),
    )


def build_command(
    tool_id: str,
    *,
    python: list[str],
    site: str,
    config: str = "",
    profile: str = "",
    creator: Creator | None = None,
    postgres: bool = False,
    data_dir: str = "",
    apply: bool = False,
    options=(),
) -> list[str]:
    """The command line for one run of a tool."""
    tool = TOOLS_BY_ID[tool_id]
    if site not in tool.sites:
        raise ValueError(f"{tool.label} isn't available for {site}")
    if tool.flag:
        # a main-program option: it reads the tab's config and profile
        cmd = list(python) + ["-m", "ofscraper", tool.flag, "--site", site, "--no-rich"]
        if config:
            cmd += ["--config", config]
        if profile:
            cmd += ["--profile", profile]
        if apply:
            raise ValueError(f"{tool.label} doesn't change anything")
        return cmd
    cmd = list(python) + ["-m", "ofscraper", tool_id]
    if tool_id == "doctor":
        cmd += ["--site", site]
        if config:
            cmd += ["--config", config]
        if profile:
            cmd += ["--profile", profile]
    elif tool_id == "creator_names":
        cmd += ["--all"]
        cmd += ["--postgres", "--site", site] if postgres else (["--data-dir", data_dir] if data_dir else [])
    else:
        if creator is None:
            raise ValueError("choose a creator")
        if postgres and not tool.postgres:
            raise ValueError(f"{tool.label} works on user_data.db files only, not PostgreSQL")
        if postgres:
            cmd += ["--postgres", "--creator", creator.name, "--site", site]
        else:
            if not creator.database:
                raise ValueError(f"{creator.name} has no user_data.db")
            cmd.append(creator.database)
        if tool_id == "rename_to_format":
            if config:
                cmd += ["--config", config]
            if profile:
                cmd += ["--profile", profile]
            if not postgres:
                cmd += ["--username", creator.name]
    allowed = {flag for flag, _, _ in tool.options}
    cmd += [flag for flag in options if flag in allowed]
    if apply:
        if not tool.can_apply:
            raise ValueError(f"{tool.label} doesn't change anything")
        cmd.append("--apply")
    return cmd
