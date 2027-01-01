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
class Field:
    """A text setting a tool keeps (gui_settings.json ``tool_fields``)."""

    key: str
    label: str
    tooltip: str = ""
    kind: str = "text"  # text, secret (shown as dots), lines (one value a line), graphql or folder (with Browse)
    flag: str = ""  # given on the command line, once per line for "lines"
    env: str = ""  # or given in the tool's environment (kept out of the command)
    placeholder: str = ""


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
    all_creators: bool = False  # offers "All creators" before the creators
    fields: tuple = field(default_factory=tuple)  # Field settings


STASH_FIELDS = (
    Field(
        "url", "Stash address",
        "Stash's address, as your browser shows it (e.g. http://localhost:9999); "
        "/graphql is added when it's missing. Empty: STASH_URL from the environment, or "
        "http://localhost:9999/graphql.",
        kind="graphql", env="STASH_URL", placeholder="http://localhost:9999/graphql",
    ),
    Field(
        "api_key", "API key",
        "Only if Stash has a password: Settings > Security > API Key in Stash. "
        "Passed to the tool in its environment, never shown in the command or the log.",
        kind="secret", env="STASH_API_KEY", placeholder="(only if Stash has a password)",
    ),
    Field(
        "path_map", "Path maps",
        "When Stash sees the download folders at other paths (Stash in Docker, "
        "another computer): one LOCAL=STASH a line, e.g. D:\\OnlyFans=/data.",
        kind="lines", flag="--path-map", placeholder="LOCAL=STASH, one a line (optional)",
    ),
)


TOOLS = (
    Tool(
        "doctor",
        "Check my setup",
        "Checks the config, auth, CDM keys, FFmpeg, folders and database for this site "
        "without scraping, and says what to fix. Nothing is changed.",
        needs_creator=False,
        options=(("--online", "Also test the login with the site",
                  "Contacts the site to check the auth, and Stash at the address saved for Sync to Stash."),),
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
        "stash_sync",
        "Sync to Stash",
        "Fills Stash (stashapp) with what OF-Scraper saved about your downloads: "
        "creators, studio, dates, captions, links and tags (Fansly posts and messages "
        "also get a gallery). Add the download folder to Stash's library and scan it "
        "first. The preview asks Stash what would change; nothing you set in Stash is "
        "overwritten. OnlyFans and Fansly aren't contacted.",
        can_apply=True,
        apply_label="Write to Stash",
        apply_warning="The details are written to Stash: empty fields are filled in and "
        "performers, studios, tags and galleries are created where missing. Nothing "
        "already set in Stash is changed or removed.",
        all_creators=True,
        options=(
            ("--scan", "Have Stash scan the download folders first",
             "With Write to Stash: Stash scans the folders and finishes before the details "
             "are written, so new downloads are found."),
            ("--organized", "Mark them as organized", "Also marks the synced scenes, images and galleries as organized in Stash."),
            ("--no-tags", "Don't add tags", "No source tags (e.g. OnlyFans Timeline), and for Fansly no preview tag or hashtags."),
        ),
        fields=STASH_FIELDS,
    ),
    Tool(
        "scan_ads",
        "Scan downloads for ads",
        "Looks through the downloaded images of a creator, or all creators, for ads: "
        "@username promo stickers, and with Tesseract OCR installed, tip menus and other "
        "selling text; also heavily blurred teaser previews. The preview lists them. "
        "OnlyFans and Fansly aren't contacted.",
        can_apply=True,
        apply_label="Move them to _quarantined_ads",
        apply_warning="The images found are moved into the _quarantined_ads folder in the "
        "download folder, keeping their folders, and marked in the database so they aren't "
        "downloaded again. Delete them from there once you've checked them.",
        all_creators=True,
        postgres=False,
        options=(
            ("--no-stickers", "Don't look for promo stickers and selling text", "Only blurred previews are looked for."),
            ("--no-blurs", "Don't look for blurred previews", "Only promo stickers and selling text are looked for."),
        ),
    ),
    Tool(
        "import_ofdl",
        "Import OF-DL history",
        "Copies OF-DL's download history into this profile's databases, so what OF-DL "
        "downloaded isn't downloaded again. A media counts as downloaded only if its file "
        "is on disk with the recorded name and size; the files stay where they are. "
        "OF-DL's files are only read. The preview reports what would be copied.",
        needs_creator=False,
        can_apply=True,
        apply_label="Import the history",
        apply_warning="The history is written to this profile's user_data.db files; each is "
        "copied to its backup folder first. What OF-Scraper already recorded is kept, and "
        "running it again adds nothing twice.",
        postgres=False,
        sites=("onlyfans",),
        fields=(
            Field(
                "folder", "OF-DL folder",
                "OF-DL's own folder: the one that holds __user_data__.",
                kind="folder", placeholder="the folder that holds __user_data__",
            ),
            Field(
                "path_map", "Path maps",
                "When the files have moved since OF-DL downloaded them: one RECORDED=HERE a "
                "line, e.g. D:\\OF-DL=E:\\OF-DL.",
                kind="lines", flag="--path-map", placeholder="RECORDED=HERE, one a line (optional)",
            ),
        ),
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
    everyone: bool = False  # "All creators" of the tab's site


ALL_CREATORS = Creator("All creators", everyone=True)
# the "creator" of a sync the Tools page starts after a scrape
AFTER_SCRAPE = "after the scrape"


def _field_value(fields, key) -> str:
    return str((fields or {}).get(key) or "").strip()


def graphql_address(address: str) -> str:
    """A GraphQL address as typed, completed: Stash's plain address (as the
    browser shows it) answers with its web page, so add /graphql, and http://
    when there's no scheme."""
    if "://" not in address:
        address = "http://" + address
    if not address.rstrip("/").endswith("/graphql"):
        address = address.rstrip("/") + "/graphql"
    return address


def tool_environment(tool_id: str, fields=None) -> dict:
    """The settings a tool gets in its environment (the Stash API key),
    from its saved fields; empty ones are left out."""
    tool = TOOLS_BY_ID[tool_id]
    out = {}
    for f in tool.fields:
        value = _field_value(fields, f.key)
        if f.env and value:
            out[f.env] = graphql_address(value) if f.kind == "graphql" else value
    return out


def _field_args(tool: Tool, fields) -> list[str]:
    out = []
    for f in tool.fields:
        if not f.flag:
            continue
        values = (
            [line.strip() for line in str((fields or {}).get(f.key) or "").splitlines()]
            if f.kind == "lines" else [_field_value(fields, f.key)]
        )
        for value in filter(None, values):
            if f.flag == "--path-map" and "=" not in value:
                example = "RECORDED=HERE" if tool.id == "import_ofdl" else "LOCAL=STASH"
                raise ValueError(f"{f.label}: write each one as {example}, not {value!r}")
            out += [f.flag, value]
    return out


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
    fields=None,
    creators=(),
    save_location: str = "",
) -> list[str]:
    """The command line for one run of a tool. creators, for stash_sync in
    place of creator: these creators together (the ones a scrape finished)."""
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
    elif tool_id == "stash_sync" and creators:
        if postgres:
            cmd += ["--postgres", "--site", site]
            for c in creators:
                cmd += ["--creator", c.name]  # repeatable
        else:
            for c in creators:
                if not c.database:
                    raise ValueError(f"{c.name} has no user_data.db")
                cmd.append(c.database)
        cmd += _field_args(tool, fields)
    elif tool_id == "stash_sync":
        if creator is None:
            raise ValueError("choose a creator, or All creators")
        if postgres:
            cmd += ["--postgres", "--site", site]
            if not creator.everyone:
                cmd += ["--creator", creator.name]
        elif creator.everyone:
            if not data_dir:
                raise ValueError("this profile has no .data folder")
            cmd.append(data_dir)  # each creator's user_data.db is under it
        elif creator.database:
            cmd.append(creator.database)
        else:
            raise ValueError(f"{creator.name} has no user_data.db")
        cmd += _field_args(tool, fields)
    elif tool_id == "scan_ads":
        if postgres:
            raise ValueError(f"{tool.label} works on user_data.db files only, not PostgreSQL")
        if creator is None:
            raise ValueError("choose a creator, or All creators")
        if not save_location:
            raise ValueError("this tab has no Save Location")
        cmd.append(save_location)
        if not creator.everyone:
            cmd += ["--creator", creator.name]
        if data_dir:
            cmd += ["--data-dir", data_dir]
    elif tool_id == "import_ofdl":
        if postgres:
            raise ValueError(f"{tool.label} works on user_data.db files only, not PostgreSQL")
        folder = _field_value(fields, "folder")
        if not folder:
            raise ValueError("choose OF-DL's folder")
        if not data_dir:
            raise ValueError("this profile has no .data folder")
        cmd += [folder, "--data-dir", data_dir]
        cmd += _field_args(tool, fields)
    elif tool_id == "creator_names":
        cmd += ["--all"]
        cmd += ["--postgres", "--site", site] if postgres else (["--data-dir", data_dir] if data_dir else [])
    else:
        if creator is None or creator.everyone:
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
