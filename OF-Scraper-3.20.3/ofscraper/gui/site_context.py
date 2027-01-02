"""Which site (OnlyFans or Fansly) this GUI process works on, and where its files live.

Each site runs in its own GUI process with its own config.json, profile and
auth file, so the two never share settings or a login:

    ~/.config/ofscraper/config.json            OnlyFans
    ~/.config/ofscraper/main_profile/auth.json
    ~/.config/ofscraper/fansly/config.json     Fansly
    ~/.config/ofscraper/fansly/main_profile/site.json         {"site": "fansly"}
    ~/.config/ofscraper/fansly/main_profile/fansly_auth.json

Downloads go to each config's save location, by default
~/Data/ofscraper/OnlyFans and ~/Data/ofscraper/Fansly.

The GUI's own files (gui_settings.json, scrape history, layouts, presets,
crash logs) sit next to the config.json in use, so each site has its own too.

The tab window (site_host.py) starts one child process per site. A child talks
to it over its standard streams:
  stdout  lines starting with CHANNEL_PREFIX (window id, busy/idle, notices)
  stdin   "quit" asks the child to stop its scrape and close
"""

from __future__ import annotations

import base64
import json
import logging
import os
import pathlib
import shlex
import sys
import threading

log = logging.getLogger("shared")

ONLYFANS = "onlyfans"
FANSLY = "fansly"
SITES = (ONLYFANS, FANSLY)
SITE_LABELS = {ONLYFANS: "OnlyFans", FANSLY: "Fansly"}
# each site's downloads folder under the built-in save root (~/Data/ofscraper)
SITE_FOLDERS = {ONLYFANS: "OnlyFans", FANSLY: "Fansly"}

# Fansly's config folder, inside the default OnlyFans one
FANSLY_FOLDER = "fansly"

# set by the tab window for the processes it starts
ENV_CHILD = "OFSC_GUI_CHILD"
ENV_EMBED = "OFSC_GUI_EMBED"
# OFSC_GUI_TABS=0: no tab window, the GUI runs in this process as before
ENV_TABS = "OFSC_GUI_TABS"

CHANNEL_PREFIX = "@@OFSC_GUI "
# testing installs: the tab window's test control settings for this site
# (base64 JSON; see gui/devtools/window.py)
ENV_DEVTOOLS = "OFSC_GUI_DEVTOOLS"
# the tab window's process id: a site whose channel ends checks it is gone
ENV_HOST_PID = "OFSC_GUI_HOST_PID"
# a file the tab window creates to ask the site to close, for a site whose
# stdin channel has ended (it can't read "quit" any more)
ENV_QUIT_FILE = "OFSC_GUI_QUIT_FILE"
# the private channel: a local server (a named pipe on Windows) the tab window
# opens for each site. The window's messages go over it once the site has
# connected; stdin is the fallback. On one Windows PC the OnlyFans tab's stdin
# ended seconds after every start (v532-v537, cause unknown), so the tab
# stopped hearing the window (Privacy / theme / test control changes)
ENV_LOCAL_CHANNEL = "OFSC_GUI_LOCAL_CHANNEL"

# GUI settings copied into a new site's gui_settings.json from the OnlyFans one
SHARED_GUI_SETTINGS = ("theme", "gui_font_size", "help_font_size", "privacy_mode")


# --- this process --------------------------------------------------------------

def current_site() -> str:
    try:
        import ofscraper.sites as sites

        return sites.current_site()
    except Exception:
        return ONLYFANS


def is_fansly() -> bool:
    return current_site() == FANSLY


def site_label(site: str | None = None) -> str:
    return SITE_LABELS.get(site or current_site(), "OnlyFans")


def is_child() -> bool:
    return os.environ.get(ENV_CHILD) == "1"


def is_embedded() -> bool:
    return is_child() and os.environ.get(ENV_EMBED) == "1"


def tabs_enabled() -> bool:
    return os.environ.get(ENV_TABS, "1").strip().lower() not in ("0", "false", "no", "off")


# --- what each site supports ---------------------------------------------------------

# GUI actions that read OnlyFans only: likes, the stories check, purchases of
# every creator and metadata. The posts, messages and purchased check tables
# and individual posts by link or id work on Fansly too.
ONLYFANS_ONLY_ACTIONS = frozenset(
    {"like", "unlike", "story_check", "metadata", "paid_all"}
)


def site_areas(site: str | None = None) -> tuple | None:
    """Content areas the site can scrape, or None for no limit (OnlyFans)."""
    if (site or current_site()) != FANSLY:
        return None
    try:
        from ofscraper.sites.fansly import scrape as fansly_scrape

        return tuple(fansly_scrape.AREAS)
    except Exception:
        return ("Timeline", "Messages", "Purchased", "Labels")


def area_label(area: str, site: str | None = None) -> str:
    """How an area is shown: Fansly calls labels walls."""
    if area == "Labels" and (site or current_site()) == FANSLY:
        return "Walls"
    return area


def area_default(area: str, site: str | None = None) -> bool:
    """Whether an area starts ticked: every area on both sites (Fansly's
    walls included, as OnlyFans' labels are)."""
    return True


def action_supported(action: str, site: str | None = None) -> bool:
    return (site or current_site()) != FANSLY or action not in ONLYFANS_ONLY_ACTIONS


# --- links to the site ---------------------------------------------------------------

def profile_url(username: str, site: str | None = None) -> str:
    host = "fansly.com" if (site or current_site()) == FANSLY else "onlyfans.com"
    return f"https://{host}/{username}"


MESSAGE_AREAS = ("messages", "message")


def post_url(
    post_id, username: str = "", responsetype: str = "", site: str | None = None, chat_id=None
):
    """Page of a table row's post on its site, or None when there isn't one.

    OnlyFans: /{post_id}/{username}. Fansly: /post/{post_id}. A message opens
    its conversation (``chat_id``), or the inbox when that isn't known.
    """
    post_id = str(post_id or "").strip()
    message = bool(chat_id) or str(responsetype or "").strip().lower() in MESSAGE_AREAS
    if (site or current_site()) == FANSLY:
        if message:
            return f"https://fansly.com/messages/{chat_id or ''}".rstrip("/")
        return f"https://fansly.com/post/{post_id}" if post_id else None
    if message:
        if chat_id and post_id:
            return f"https://onlyfans.com/my/chats/chat/{chat_id}/?firstId={post_id}"
        return "https://onlyfans.com/my/chats/"
    username = str(username or "").strip()
    if not post_id or not username:
        return None
    return f"https://onlyfans.com/{post_id}/{username}"


def manual_url(row: dict, site: str | None = None):
    """The link ``ofscraper manual --url`` downloads a table row's post or
    message with, or None when it can't: a story, a highlight, a profile
    picture, or a message whose conversation isn't known."""
    site = site or current_site()
    area = str(row.get("responsetype") or "").strip().lower()
    post_id = str(row.get("post_id") or "").strip()
    chat_id = row.get("chat_id")
    if not post_id.isdigit() or area in ("stories", "highlights", "profile"):
        return None
    if chat_id:
        if site == FANSLY:
            return f"https://fansly.com/messages/{chat_id}/{post_id}"
        return post_url(post_id, site=site, chat_id=chat_id)
    if area in MESSAGE_AREAS:
        return None
    # a purchase: Fansly lists media, not posts, and a row from the database
    # doesn't say if it was a message
    if area in ("paid", "purchased") and (site == FANSLY or chat_id is None):
        return None
    username = row.get("username")
    return post_url(post_id, username if isinstance(username, str) else "", area, site)


# --- paths -----------------------------------------------------------------------

def default_config_home() -> pathlib.Path:
    """The OnlyFans config folder used without --config (~/.config/ofscraper)."""
    try:
        import ofscraper.utils.of_env.of_env as of_env

        return pathlib.Path.home() / of_env.getattr("configPath")
    except Exception:
        return pathlib.Path.home() / ".config" / "ofscraper"


def config_file_name() -> str:
    try:
        import ofscraper.utils.of_env.of_env as of_env

        return of_env.getattr("configFile") or "config.json"
    except Exception:
        return "config.json"


def fansly_config_home() -> pathlib.Path:
    return default_config_home() / FANSLY_FOLDER


def fansly_config_path() -> pathlib.Path:
    return fansly_config_home() / config_file_name()


def site_config_home(site: str) -> pathlib.Path:
    return fansly_config_home() if site == FANSLY else default_config_home()


def _same_path(a, b) -> bool:
    try:
        return pathlib.Path(a).expanduser().resolve() == pathlib.Path(b).expanduser().resolve()
    except Exception:
        return False


def uses_own_fansly_config() -> bool:
    """A run with the GUI's Fansly config.json (only ever used for Fansly).

    Its save location is Fansly's alone and is used as it is; a Fansly run on
    a config shared with OnlyFans saves to ``<save location>/Fansly``.
    Reads only the arguments: it runs while a new config.json is written,
    before the settings exist.
    """
    import ofscraper.utils.paths.common as common_paths

    if _offline_tool() or not _args_parsed():
        # an offline tool (ofscraper doctor, verify, ...) parses its own
        # options: reading ours would parse them and exit; it's on the
        # shared config then
        return False
    return _same_path(common_paths.get_config_path(), fansly_config_path())


def _offline_tool() -> bool:
    """Whether an offline tool (ofscraper doctor, verify, ...) is running."""
    try:
        import ofscraper.commands.tools as tools

        return tools.RUNNING is not None
    except Exception:
        return False


def _args_parsed() -> bool:
    """Whether this process's options were already parsed (a scrape, the
    GUI). Offline tools never parse them."""
    try:
        import ofscraper.utils.args.globals as global_args

        return bool(global_args.args)
    except Exception:
        return False


def _run_is_fansly() -> bool:
    """This run's site, without building the settings if they don't exist yet
    (asking for them while they're being set up would wait on their lock)."""
    import ofscraper.sites as sites
    import ofscraper.utils.settings as settings

    if _offline_tool():
        return False  # see uses_own_fansly_config
    if settings.settings:
        return sites.is_fansly()
    if not _args_parsed():
        return False  # options not parsed yet: see uses_own_fansly_config
    return sites.normalize(getattr(settings.get_args(), "site", None)) == FANSLY


def default_save_folder() -> str | None:
    """Folder under the built-in save root for this run's site, or None for
    the bare root (a Fansly run sharing OnlyFans' config gets /Fansly later)."""
    if uses_own_fansly_config():
        return SITE_FOLDERS[FANSLY]
    return None if _run_is_fansly() else SITE_FOLDERS[ONLYFANS]


# --- OnlyFans downloads in their own folder ---------------------------------------------

# gui_settings.json key: the user chose (or didn't need to choose) where existing
# OnlyFans downloads in the bare default save location go
_ONLYFANS_SAVE_DECIDED = "onlyfans_save_folder_decided"


def _builtin_save_root() -> pathlib.Path:
    import ofscraper.utils.of_env.of_env as of_env

    return pathlib.Path(of_env.getattr("SAVE_PATH_DEFAULT")).expanduser()


def onlyfans_folder_plan():
    """What to do about OnlyFans downloads saved straight into the default
    save location (~/Data/ofscraper) from before each site had a folder.

    None: nothing to do (Fansly, already decided, or a custom save location).
    Otherwise (root, target, folders): ``folders`` are the model folders in
    ``root`` (empty: nothing saved yet, so the setting can just change).
    """
    import ofscraper.utils.paths.common as common_paths
    from ofscraper.gui.utils.gui_settings import load_gui_settings

    if is_fansly() or load_gui_settings().get(_ONLYFANS_SAVE_DECIDED):
        return None
    root = _builtin_save_root()
    if not _same_path(common_paths.get_save_location(), root):
        _mark_onlyfans_folder_decided()
        return None
    target = root / SITE_FOLDERS[ONLYFANS]
    skip = {name.lower() for name in SITE_FOLDERS.values()}
    folders = []
    if root.is_dir():
        folders = sorted(
            p.name for p in root.iterdir()
            if p.is_dir() and not p.name.startswith(".") and p.name.lower() not in skip
        )
    return root, target, folders


def _mark_onlyfans_folder_decided() -> None:
    from ofscraper.gui.utils.gui_settings import load_gui_settings, save_gui_settings

    settings = load_gui_settings()
    settings[_ONLYFANS_SAVE_DECIDED] = True
    save_gui_settings(settings, quiet=True)


def _set_save_location(location) -> None:
    import ofscraper.utils.config.file as config_file
    import ofscraper.utils.paths.common as common_paths

    path = common_paths.get_config_path()
    config = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    config = config.get("config") or config
    config.setdefault("file_options", {})["save_location"] = str(location)
    config.pop("save_location", None)
    config_file.write_config(config)


def _relocated(directory, moves):
    for old, new in moves:
        try:
            return str(pathlib.Path(new) / pathlib.Path(directory).relative_to(old))
        except ValueError:
            continue
    return None


def _update_download_paths(moves, databases) -> int:
    """Point the databases' download folders (medias.directory) at the moved folders."""
    import sqlite3

    changed = 0
    for db in databases:
        try:
            conn = sqlite3.connect(str(db))
        except sqlite3.Error:
            continue
        try:
            rows = conn.execute(
                "SELECT rowid, directory FROM medias WHERE directory IS NOT NULL"
            ).fetchall()
            for rowid, directory in rows:
                new = _relocated(directory, moves)
                if new:
                    conn.execute("UPDATE medias SET directory=? WHERE rowid=?", (new, rowid))
                    changed += 1
            conn.commit()
        except sqlite3.Error as e:
            log.warning(f"Could not update download paths in {db}: {e}")
        finally:
            conn.close()
    return changed


def _onlyfans_databases(target: pathlib.Path):
    """OnlyFans user_data.db files: in the config folder (not Fansly's), and in
    the save location when the metadata format puts them there."""
    import ofscraper.utils.config.data as config_data

    fansly_home = fansly_config_home()
    found = [
        db for db in default_config_home().rglob("user_data.db")
        if fansly_home not in db.parents
    ]
    try:
        metadata = str(config_data.get_metadata() or "")
    except Exception:
        metadata = ""
    if any(key in metadata for key in ("save_location", "savelocation", "{root}")):
        found += list(target.rglob("user_data.db"))
    return found


def _update_postgres_download_paths(moves) -> int:
    """With PostgreSQL on, the recorded download folders are there too (the
    user_data.db files, updated above, are only the copy from before)."""
    try:
        from ofscraper.gui.utils import postgres_setup

        if not postgres_setup.enabled():
            return 0
        from ofscraper.gui.utils import database_reads

        return database_reads.move_download_paths(moves, _relocated)
    except Exception as e:
        log.warning(f"Could not update the download folders in PostgreSQL: {e}")
        return 0


def apply_onlyfans_folder(plan, move: bool) -> dict:
    """Carry out the choice for onlyfans_folder_plan().

    move=True (or nothing saved yet): model folders go into ``target``, the
    databases follow, and OnlyFans saves to ``target`` from now on.
    move=False: everything stays where it is, the save location too.
    The question is never asked again either way.
    """
    import shutil

    root, target, folders = plan
    result = {"moved": [], "skipped": [], "failed": [], "paths_updated": 0}
    if move or not folders:
        target.mkdir(parents=True, exist_ok=True)
        moves = []
        for name in folders:
            src, dst = root / name, target / name
            if dst.exists():
                result["skipped"].append(name)
                continue
            try:
                shutil.move(str(src), str(dst))
                moves.append((src, dst))
                result["moved"].append(name)
            except OSError as e:
                log.warning(f"Could not move {src} to {dst}: {e}")
                result["failed"].append(name)
        if moves:
            result["paths_updated"] = _update_download_paths(moves, _onlyfans_databases(target))
            result["paths_updated"] += _update_postgres_download_paths(moves)
        _set_save_location(target)
        log.info(f"OnlyFans downloads now go to {target}; moved {len(result['moved'])} model folder(s)")
    _mark_onlyfans_folder_decided()
    return result


# gui_settings.json key: the Fansly save location already names its own folder
_FANSLY_SAVE_MIGRATED = "fansly_save_location_is_own"


def migrate_fansly_save_location() -> None:
    """Fansly's config.json from before its save location was used as it is
    (v426) meant ``<save location>/Fansly``; write that, once, so its files
    keep going to the same folder."""
    import ofscraper.utils.config.file as config_file
    import ofscraper.utils.paths.common as common_paths
    from ofscraper.gui.utils.gui_settings import load_gui_settings, save_gui_settings

    if not uses_own_fansly_config():
        return
    settings = load_gui_settings()
    if settings.get(_FANSLY_SAVE_MIGRATED):
        return
    path = common_paths.get_config_path()
    if path.exists():
        config = json.loads(path.read_text(encoding="utf-8"))
        config = config.get("config") or config
        options = config.setdefault("file_options", {})
        location = options.get("save_location") or config.get("save_location")
        if location and pathlib.PurePath(str(location)).name.lower() != FANSLY:
            options["save_location"] = str(pathlib.Path(str(location)) / SITE_FOLDERS[FANSLY])
            config.pop("save_location", None)
            config_file.write_config(config)
            log.info(f"Fansly save location is now {options['save_location']} (same folder as before)")
    settings[_FANSLY_SAVE_MIGRATED] = True
    save_gui_settings(settings)


# --- starting a site's GUI process ------------------------------------------------

_VALUE_OPTIONS = ("--site", "--config")


def strip_site_args(argv: list[str]) -> list[str]:
    """argv without --gui, --site X and --config X (the tab window sets those)."""
    out, skip = [], False
    for arg in argv:
        if skip:
            skip = False
            continue
        if arg == "--gui":
            continue
        if arg in _VALUE_OPTIONS:
            skip = True
            continue
        if any(arg.startswith(opt + "=") for opt in _VALUE_OPTIONS):
            continue
        out.append(arg)
    return out


# Per-site start-up options (Docker: one container scraping both sites).
# Each holds what GUI_ARGS would, for that site only.
SITE_ARGS_ENV = {ONLYFANS: "ONLYFANS_GUI_ARGS", FANSLY: "FANSLY_GUI_ARGS"}


def startup_site_args(env=None) -> dict[str, list[str]]:
    """{site: options} from ONLYFANS_GUI_ARGS / FANSLY_GUI_ARGS, for the
    sites where one is set. --gui, --site and --config are dropped: the tab
    window sets those for each site."""
    env = os.environ if env is None else env
    found = {}
    for site, name in SITE_ARGS_ENV.items():
        raw = (env.get(name) or "").strip()
        if raw:
            found[site] = strip_site_args(shlex.split(raw))
    return found


def startup_plan(
    initial: str, forwarded: list[str], per_site: dict[str, list[str]]
) -> list[tuple[str, list[str]]]:
    """The sites the tab window starts at launch, with their options; the
    shown site first.

    Without per-site options this is as before: only ``initial`` starts, with
    the command line's options (Docker's GUI_ARGS). With them, every site
    that has options starts with its own, and the command line's options are
    not used (they would land on whichever tab was used last).
    """
    if not per_site:
        return [(initial, list(forwarded))]
    plan = [(initial, list(per_site.get(initial, [])))]
    for site in SITES:
        if site != initial and site in per_site:
            plan.append((site, list(per_site[site])))
    return plan


def site_arguments(site: str, extra: list[str] | None = None, config: str | None = None) -> list[str]:
    """ofscraper arguments for one site's GUI process."""
    args = ["--gui", "--site", site]
    if site == FANSLY:
        args += ["--config", str(fansly_config_path())]
    elif config:
        # an OnlyFans --config the user gave keeps working
        args += ["--config", config]
    return args + list(extra or [])


def site_command(site: str, extra: list[str] | None = None, config: str | None = None) -> list[str]:
    """Full command line that starts a site's GUI process."""
    args = site_arguments(site, extra, config)
    if getattr(sys, "frozen", False):  # PyInstaller build: the executable is ofscraper
        return [sys.executable, *args]
    return [sys.executable, "-m", "ofscraper", *args]


def standalone_environment(env=None) -> dict:
    """``env`` (default: this process's) without the tab-child variables, for a
    program that must start its own GUI window, not an embedded tab."""
    env = dict(os.environ if env is None else env)
    for name in (ENV_CHILD, ENV_EMBED, ENV_DEVTOOLS, ENV_HOST_PID, ENV_QUIT_FILE, ENV_LOCAL_CHANNEL):
        env.pop(name, None)
    return env


def local_channel_name(site: str) -> str:
    """A name for ``site``'s private channel, new for each start."""
    import secrets

    return f"ofscraper-gui-{os.getpid()}-{site}-{secrets.token_hex(4)}"


def quit_file_for(site: str) -> pathlib.Path:
    """The file the tab window creates to ask ``site``'s process to close."""
    import tempfile

    return pathlib.Path(tempfile.gettempdir()) / f"ofscraper-gui-{os.getpid()}-{site}.quit"


def child_environment(embed: bool, site: str | None = None) -> dict:
    env = dict(os.environ)
    if site:
        env[ENV_QUIT_FILE] = str(quit_file_for(site))
    env[ENV_CHILD] = "1"
    env[ENV_EMBED] = "1" if embed else "0"
    env[ENV_HOST_PID] = str(os.getpid())
    # the child's channel lines must reach the tab window unbuffered and whole
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


# --- preparing this site's files ----------------------------------------------------

def prepare_site_files() -> None:
    """Make sure this site's profile and auth file exist (called by launch_gui).

    OnlyFans: auth.json. Fansly: site.json, so the profile stays a Fansly profile
    for CLI runs too, and fansly_auth.json. A new site's gui_settings.json starts
    from the OnlyFans one's look (theme, font size).
    """
    import ofscraper.utils.paths.common as common_paths

    profile = common_paths.get_profile_path()
    profile.mkdir(parents=True, exist_ok=True)
    if is_fansly():
        import ofscraper.sites as sites
        import ofscraper.sites.fansly.auth as fansly_auth

        if not (profile / sites.SITE_FILE).exists():
            sites.write_profile_site(profile, FANSLY)
            log.info(f"Marked {profile} as a Fansly profile")
        path = fansly_auth.auth_path()
        if not path.exists():
            path.write_text(json.dumps(fansly_auth.empty(), indent=4), encoding="utf-8")
            log.info(f"Created empty Fansly auth file at {path}")
        _seed_gui_settings()
        try:
            migrate_fansly_save_location()
        except Exception as e:
            log.warning(f"Could not update the Fansly save location: {e}")
        return
    import ofscraper.utils.auth.utils.dict as auth_dict

    auth_file = common_paths.get_auth_file()
    if not auth_file.exists():
        auth_file.write_text(json.dumps(auth_dict.get_empty(), indent=4), encoding="utf-8")
        log.info(f"Created empty auth.json at {auth_file}")


def _seed_gui_settings() -> None:
    try:
        import ofscraper.utils.paths.common as common_paths

        target = common_paths.get_config_home() / "gui_settings.json"
        source = default_config_home() / "gui_settings.json"
        if target.exists() or not source.exists() or target == source:
            return
        data = json.loads(source.read_text(encoding="utf-8"))
        seed = {k: data[k] for k in SHARED_GUI_SETTINGS if k in data}
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(seed, indent=2), encoding="utf-8")
    except Exception as e:
        log.debug(f"[GUI] could not copy the GUI look to the new site: {e}")


def temp_folder_conflict(config: dict | None = None) -> str | None:
    """A warning when both sites download to the same temp folder.

    A run cleans up stray .part/temp_ files in its temp folder when it starts,
    which would delete the other site's files mid-download. ``config`` is this
    site's settings as just saved; without it the current config is read.
    """
    try:
        import ofscraper.utils.config.data as config_data

        mine = (
            config_data.get_TempDir(config=config)
            if config is not None
            else config_data.get_TempDir()
        )
        if not mine:
            return None
        other_site = ONLYFANS if is_fansly() else FANSLY
        other_path = site_config_home(other_site) / config_file_name()
        if not other_path.exists():
            return None
        other_config = json.loads(other_path.read_text(encoding="utf-8"))
        # same unwrapping as config_file.open_config
        other_config = other_config.get("config") or other_config
        other = config_data.get_TempDir(config=other_config)
        if other and pathlib.Path(other).expanduser().resolve() == pathlib.Path(mine).expanduser().resolve():
            return (
                f"OnlyFans and Fansly use the same temp folder ({mine}). A run cleans "
                "up leftover temporary files there when it starts, which can delete "
                "the other site's downloads in progress. Set a different temp folder "
                "for one of them in Configuration."
            )
    except Exception as e:
        log.debug(f"[GUI] temp folder check skipped: {e}")
    return None


# --- child side of the channel to the tab window ------------------------------------

def send(kind: str, payload=None) -> None:
    """Send a message to the tab window (no-op outside a child process)."""
    if not is_child():
        return
    line = CHANNEL_PREFIX + kind
    if payload is not None:
        line += " " + base64.b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    try:
        stream = sys.__stdout__ or sys.stdout
        stream.write(line + "\n")
        stream.flush()
    except Exception:
        pass


# settings both tabs share while running: a change in one tab is applied in
# the other (MainWindow._on_shared_setting); keys of gui_settings.json
LIVE_SHARED_SETTINGS = ("privacy_mode", "theme", "gui_font_size")


def share_setting(key: str, value, **extra) -> None:
    """Tell the other tab (through the tab window) that ``key`` changed here."""
    if key in LIVE_SHARED_SETTINGS:
        send("shared_setting", {"key": key, "value": value, **extra})


def encode_payload(payload) -> str:
    return base64.b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")


def decode_payload(data: str):
    try:
        return json.loads(base64.b64decode(data).decode("utf-8"))
    except Exception:
        return None


def process_alive(pid) -> bool | None:
    """Whether process ``pid`` is running; None when it can't be told."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    if pid <= 0:
        return None
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.windll.kernel32
            kernel32.OpenProcess.restype = wintypes.HANDLE
            handle = kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
            if not handle:
                return False
            try:
                code = wintypes.DWORD()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return None
                return code.value == 259  # STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return None
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except Exception:
        return None


def host_alive() -> bool | None:
    """Whether the tab window that started this site still runs."""
    return process_alive(os.environ.get(ENV_HOST_PID))


def _channel_end_details() -> str:
    """What was running when the channel ended (to find what ended it)."""
    parts = []
    try:
        parts.append("threads=" + ",".join(sorted(t.name for t in threading.enumerate())))
    except Exception:
        pass
    try:
        from ofscraper.plugins.manager import plugin_manager

        names = [getattr(p, "name", type(p).__name__) for p in (plugin_manager.plugins or [])]
        parts.append("plugins=" + (",".join(map(str, names)) or "none"))
    except Exception:
        pass
    return " ".join(parts)


def child_message(kind: str, payload=None) -> bytes:
    """A line the tab window writes to a child's stdin ("quit", or a kind
    with a payload, e.g. "devtools")."""
    line = kind if payload is None else f"{kind} {encode_payload(payload)}"
    return (line + "\n").encode("utf-8")


# child side: handlers for the tab window's messages other than "quit"
_message_handlers: dict = {}


def on_message(kind: str, handler) -> None:
    """Call ``handler(payload)`` on the main thread when the tab window sends
    ``kind`` (no-op outside a child process)."""
    _message_handlers.setdefault(kind, []).append(handler)


def _dispatch_message(kind, payload) -> None:
    for handler in list(_message_handlers.get(kind, ())):
        try:
            handler(payload)
        except Exception as e:
            log.warning(f"[GUI] handling the tab window's {kind!r} message failed: {e}")


def parse_channel_line(line: str):
    """(kind, payload) for a channel line, else None."""
    if not line.startswith(CHANNEL_PREFIX):
        return None
    rest = line[len(CHANNEL_PREFIX):].strip()
    kind, _, data = rest.partition(" ")
    payload = None
    if data:
        try:
            payload = json.loads(base64.b64decode(data).decode("utf-8"))
        except Exception:
            payload = None
    return kind, payload


def private_channel():
    """The tab window's channel as a private stream, with this process's own
    stdin pointed at the null device.

    Every program the GUI starts (the DRM key tool, adb, browsers, ffmpeg)
    inherits stdin unless told otherwise, so with the channel left on stdin
    one of them could read it or close it, and the tab would quit as if the
    tab window had gone. Returns None when there is no stdin to read.
    """
    try:
        fd = sys.stdin.fileno()
    except (AttributeError, OSError, ValueError):
        return None
    private = os.dup(fd)  # not inherited by child processes
    stream = os.fdopen(private, "r", encoding="utf-8", errors="replace")
    null = os.open(os.devnull, os.O_RDONLY)
    try:
        os.dup2(null, fd)
    finally:
        os.close(null)
    if os.name == "nt":
        try:
            import ctypes
            import msvcrt

            ctypes.windll.kernel32.SetStdHandle(-10, msvcrt.get_osfhandle(fd))  # STD_INPUT_HANDLE
        except Exception as e:
            log.debug(f"[GUI] could not point the console stdin at NUL: {e}")
    try:
        sys.stdin = open(fd, "r", encoding="utf-8", errors="replace", closefd=False)
    except OSError:
        pass
    return stream


# --- keyboard focus in an embedded window (Windows) -----------------------------------
#
# The tab window shows each site's window as a child window of another process.
# Windows doesn't always move keyboard focus into it on a click (after Alt+Tab,
# a dialog, a tab switch), and Qt in the site process then sees no focused
# window: text fields show a cursor but take no typing. Both processes share
# one input queue (parent and child windows), so either side can set the focus.


def _focus_api():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.GetFocus.argtypes = []
    user32.GetFocus.restype = wintypes.HWND
    user32.SetFocus.argtypes = [wintypes.HWND]
    user32.SetFocus.restype = wintypes.HWND
    user32.IsChild.argtypes = [wintypes.HWND, wintypes.HWND]
    user32.IsChild.restype = wintypes.BOOL
    return user32


def take_keyboard_focus(win_id, user32=None) -> bool:
    """Give ``win_id`` the keyboard focus unless it or one of its children has
    it. True when the focus was moved."""
    if not win_id:
        return False
    try:
        if user32 is None:
            if sys.platform != "win32":
                return False
            user32 = _focus_api()
        focused = int(user32.GetFocus() or 0)
        if focused and (focused == int(win_id) or user32.IsChild(win_id, focused)):
            return False
        user32.SetFocus(win_id)
        return True
    except Exception as e:
        log.debug(f"[GUI] could not set the keyboard focus: {e}")
        return False


def install_focus_on_click(app, window) -> None:
    """In an embedded site window: a click inside it takes the keyboard focus
    if Windows left it elsewhere (logged, so a log shows when it happened)."""
    from PyQt6.QtCore import QEvent, QObject
    from PyQt6.QtWidgets import QWidget

    class _FocusOnClick(QObject):
        def eventFilter(self, obj, event):
            try:
                if (
                    event.type() == QEvent.Type.MouseButtonPress
                    and isinstance(obj, QWidget)
                    and obj.window() is window
                    and take_keyboard_focus(int(window.winId()))
                ):
                    log.info("[GUI] this tab didn't have the keyboard focus; took it on a click")
            except Exception:
                pass
            return False

    app._ofs_focus_on_click = _FocusOnClick(app)  # keep it alive
    app.installEventFilter(app._ofs_focus_on_click)


def local_connected(sock) -> bool:
    try:
        from PyQt6.QtNetwork import QLocalSocket

        return sock is not None and sock.state() == QLocalSocket.LocalSocketState.ConnectedState
    except Exception:
        return False


def _connect_local_channel(app, handle_line):
    """Connect to the private channel the tab window opened for this site
    (ENV_LOCAL_CHANNEL); its lines go to ``handle_line`` on the GUI thread.
    None when there is none (an older window, or it couldn't open one)."""
    name = os.environ.get(ENV_LOCAL_CHANNEL)
    if not name:
        return None
    try:
        from PyQt6.QtNetwork import QLocalSocket

        sock = QLocalSocket(app)
        app._ofs_local_channel = sock  # keep it alive
        buffer = bytearray()

        def _read():
            buffer.extend(bytes(sock.readAll()))
            while b"\n" in buffer:
                i = buffer.index(b"\n")
                line = bytes(buffer[:i]).decode("utf-8", "replace")
                del buffer[: i + 1]
                if handle_line(line):
                    return

        sock.readyRead.connect(_read)
        sock.disconnected.connect(
            lambda: log.debug("[GUI] the private channel to the tab window closed")
        )
        sock.connectToServer(name)
        if not sock.waitForConnected(3000):
            log.warning(f"[GUI] no private channel to the tab window ({sock.errorString()}); using stdin")
            return sock
        log.debug("[GUI] private channel to the tab window connected")
        return sock
    except Exception as e:
        log.warning(f"[GUI] no private channel to the tab window ({e}); using stdin")
        return None


def install_child_channel(app, window) -> None:
    """In a child process: report the window, busy/idle and notices to the tab
    window, and quit cleanly when it sends "quit" on stdin."""
    if not is_child():
        return
    from ofscraper.gui.core.events import Signal
    from ofscraper.gui.core.loop import call_later
    from ofscraper.gui.signals import app_signals

    class _Bridge:
        quit_requested = Signal()
        message = Signal(str, object)

    bridge = _Bridge()
    app._ofs_site_bridge = bridge  # keep it alive
    bridge.message.connect(_dispatch_message)

    def _quit():
        try:
            from ofscraper.gui.utils.shutdown import request_shutdown

            request_shutdown(app, window.workflow)
        except Exception as e:
            log.warning(f"[GUI] stop from the tab window failed: {e}")
            app.quit()

    bridge.quit_requested.connect(_quit)

    def _handle_line(line: str) -> bool:
        """One message from the tab window; True for "quit"."""
        kind, _, data = line.strip().partition(" ")
        if kind == "quit":
            log.info("[GUI] the tab window asked this tab to close")
            bridge.quit_requested.emit()
            return True
        if kind:
            bridge.message.emit(kind, decode_payload(data) if data else None)
        return False

    local = _connect_local_channel(app, _handle_line)

    channel = private_channel()

    def _read_stdin():
        if channel is None:
            log.warning("[GUI] no channel to the tab window; this tab can't be stopped from it")
            return
        try:
            for line in channel:
                if _handle_line(line):
                    return
        except Exception as e:
            log.warning(f"[GUI] reading the tab window's channel failed: {e}")
        else:
            log.info("[GUI] the tab window's channel closed")
        # The channel normally ends because the tab window is gone. On Windows
        # the OnlyFans tab saw it end seconds after starting while the window
        # ran on (something in this process ended it), and closed itself.
        # Stay open while the window runs; go when it's gone.
        if host_alive():
            try:
                from ofscraper.gui.utils import crash_diagnostics as _cd

                _cd.breadcrumb("channel_lost", _channel_end_details())
            except Exception:
                pass
            if local_connected(local):
                # the private channel carries the window's messages: nothing lost
                log.info(
                    "[GUI] stdin from the tab window ended; its messages come over "
                    f"the private channel ({_channel_end_details()})"
                )
            else:
                log.warning(
                    "[GUI] the channel to the tab window ended while the window is still "
                    "running; this tab stays open and closes when the window does "
                    f"({_channel_end_details()})"
                )
            import time as _time

            quit_file = os.environ.get(ENV_QUIT_FILE)
            while True:
                _time.sleep(1.0)
                if quit_file and os.path.exists(quit_file):
                    log.info("[GUI] the tab window asked this tab to close (quit file)")
                    try:
                        os.remove(quit_file)
                    except OSError:
                        pass
                    break
                if host_alive() is False:
                    log.info("[GUI] the tab window has gone; closing this tab")
                    break
        bridge.quit_requested.emit()

    threading.Thread(target=_read_stdin, name="site-host-stdin", daemon=True).start()

    app_signals.scrape_started.connect(lambda: send("busy"))
    app_signals.scraping_finished.connect(lambda: send("idle"))

    def _notify(title, message):
        from ofscraper.gui.utils.privacy_mode import redact_log_message as private

        send("notify", {"title": private(title), "message": private(message)})

    app_signals.show_notification.connect(_notify)

    if is_embedded():
        if sys.platform == "win32":
            install_focus_on_click(app, window)
        # after show(): the window id must exist and the window be mapped
        call_later(0, lambda: send("window", {"id": int(window.winId())}))
    handler = getattr(window, "_on_shared_setting", None)
    if handler is not None:
        on_message("shared_setting", handler)
    send("ready", {"site": current_site()})
