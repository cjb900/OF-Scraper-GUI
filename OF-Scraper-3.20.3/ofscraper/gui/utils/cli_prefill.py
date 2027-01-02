"""Command-line options in the GUI (``ofscraper --gui --after 2026-12-01 ...``).

At launch, ``capture()`` notes which options were typed and their values
(the run's arguments change later: each scrape writes the GUI's choices into
them). ``apply(window)`` then sets the matching GUI controls, after the
pages have restored their saved settings, so the command line wins at start
and anything changed in the GUI afterwards is what a scrape uses.

Options with no GUI control still apply to the scrape, as they always did;
``pass_through_text()`` names them for a note on the Areas page and the log.
"""
from __future__ import annotations

import copy
import logging
import sys

log = logging.getLogger("shared")

# dests the GUI has a control for (set by apply())
GUI_CONTROLLED = frozenset(
    {
        "actions", "usernames", "userlist",
        "posts", "download_area", "like_area", "mediatypes",
        "after", "before", "quality", "allow_dupe_downloads", "dry_run",
        "scrape_paid", "text", "daemon", "refresh_users", "discord_ping",
        "discord_level",
        "sub_status", "renewal", "promo", "free_trial", "last_seen",
        "restricted", "sort", "desc", "current_price_min", "current_price_max",
    }
)
# about starting the program, not a scrape: not named in the note
PROGRAM = frozenset(
    {
        "version", "config", "profile", "site", "env_files", "gui",
        "output_level", "no_rich", "log_level", "profiles", "live",
        "live_watch", "live_interval", "live_jitter", "live_max",
        "live_chat", "migrate_sqlite_to_postgres",
        # prints the creators bought from and exits (no GUI)
        "list_paid_creators",
    }
)
# their values are file paths: the note gives only the option
NAME_ONLY = frozenset(
    {
        "private_key", "client_id", "after_action_script", "naming_script",
        "post_script", "alert_script", "after_download_script",
        "skip_download_script",
    }
)

_given: list[tuple[str, list[str]]] = []  # (dest, tokens as typed), in order
_values: dict = {}  # dest -> value from the parsed arguments


def _options():
    """{option string: (dest, is_flag)} for the main program."""
    from ofscraper.utils.args.parse.commands.main import program

    out = {}
    for p in program.params:
        flag = bool(getattr(p, "is_flag", False)) or bool(getattr(p, "count", False))
        for opt in list(getattr(p, "opts", []) or []) + list(getattr(p, "secondary_opts", []) or []):
            out[opt] = (p.name, flag)
    return out


def _is_value(token: str) -> bool:
    if not token.startswith("-"):
        return True
    try:
        float(token)  # a negative number
        return True
    except ValueError:
        return False


def given(argv=None, options=None) -> list[tuple[str, list[str]]]:
    """The options in ``argv`` (default: this process's), as
    (dest, [option, values...]) in the order typed."""
    argv = list(sys.argv[1:] if argv is None else argv)
    options = _options() if options is None else options
    out = []
    i = 0
    while i < len(argv):
        token = argv[i]
        name = token.split("=", 1)[0] if token.startswith("--") else token
        found = options.get(name)
        if not found:
            i += 1
            continue
        dest, flag = found
        tokens = [token]
        i += 1
        if not flag and "=" not in token:
            while i < len(argv) and _is_value(argv[i]):
                tokens.append(argv[i])
                i += 1
        out.append((dest, tokens))
    return out


def capture(args=None, argv=None) -> None:
    """Note the typed options and the GUI-controlled values (call once, at launch)."""
    global _given, _values
    try:
        if args is None:
            import ofscraper.utils.args.accessors.read as read_args

            args = read_args.retriveArgs()
        found = given(argv)
    except Exception as e:
        log.debug(f"[GUI] Couldn't read the command-line options: {e}")
        found = []
    _given = found
    names = {dest for dest, _ in found}
    _values = {}
    for dest in names & GUI_CONTROLLED:
        try:
            _values[dest] = copy.deepcopy(getattr(args, dest, None))
        except Exception:
            _values[dest] = getattr(args, dest, None)
    if names & {"posts", "download_area", "like_area"}:
        try:
            _values["_areas"] = _areas(_values)
        except Exception as e:
            log.debug(f"[GUI] Couldn't work out the command-line areas: {e}")
    if found:
        log.info(f"[GUI] Command-line options: {' '.join(t for _, ts in found for t in _shown(_, ts))}")


def _shown(dest, tokens):
    return tokens[:1] if dest in NAME_ONLY else tokens


def values() -> dict:
    return dict(_values)


def pass_through() -> list[str]:
    """Typed options the GUI has no control for, as typed (paths left out)."""
    out = []
    for dest, tokens in _given:
        if dest in GUI_CONTROLLED or dest in PROGRAM:
            continue
        out.append(" ".join(_shown(dest, tokens)))
    return out


def pass_through_text(privacy=None) -> str:
    """'Also from the command line: ...' or '' when there are none. With
    privacy mode on, only the options are named, not their values."""
    items = pass_through()
    if not items:
        return ""
    if privacy is None:
        try:
            from ofscraper.gui.utils.privacy_mode import is_privacy_mode

            privacy = is_privacy_mode()
        except Exception:
            privacy = False
    if privacy:
        items = [i.split(" ", 1)[0].split("=", 1)[0] for i in items]
    return "Also from the command line (no control here, used for each scrape): " + ", ".join(items)


def clear() -> None:
    global _given, _values
    _given, _values = [], {}


# --- setting the controls -------------------------------------------------------


def _set(name, fn):
    try:
        fn()
    except Exception as e:
        log.debug(f"[GUI] Command-line {name} not applied: {e}")


def apply(window) -> list[str]:
    """Set the GUI controls from the captured options. Returns the dests set."""
    v = values()
    done = []
    action_page = getattr(window, "action_page", None)
    area_page = getattr(window, "area_page", None)
    model_page = getattr(window, "model_page", None)
    if action_page is not None:
        done += _apply_action_page(action_page, v)
    if area_page is not None:
        done += _apply_area_page(area_page, v)
        _set("note", lambda: area_page.set_cli_note(pass_through_text()))
    if model_page is not None:
        done += _apply_model_page(model_page, v)
    if done:
        log.info(f"[GUI] Set from the command line: {', '.join(done)}")
    return done


def _apply_action_page(page, v) -> list[str]:
    done = []
    actions = {str(a).lower() for a in (v.get("actions") or [])}
    if actions:
        def _pick():
            for button in page._button_group.buttons():
                if set(button.property("actions") or ()) == actions:
                    button.setChecked(True)
                    # setChecked doesn't send idClicked: run the page's
                    # handler so Next and the sub-options see the choice
                    page._on_action_changed(page._button_group.id(button))
                    done.append("actions")
                    return
            log.warning(f"[GUI] No action in the GUI matches --action {','.join(sorted(actions))}")

        _set("--action", _pick)
    lists = [str(u) for u in (v.get("userlist") or []) if str(u).strip()]
    if lists:
        def _lists():
            page._userlist_input.setText(", ".join(lists))
            done.append("userlist")

        _set("--user-list", _lists)
    return done


def _areas(v) -> set:
    """The areas to tick: like areas for a like/unlike-only run, else
    download areas (as the run would scrape them, from the settings at
    launch)."""
    import ofscraper.utils.args.accessors.areas as areas_accessor

    actions = {str(a).lower() for a in (v.get("actions") or [])}
    like_only = bool(actions) and "download" not in actions
    if like_only and (v.get("like_area") or v.get("posts")):
        found = set(areas_accessor.get_like_area() or set())
    elif v.get("posts") or v.get("download_area"):
        found = set(areas_accessor.get_download_area() or set())
    else:
        return set()
    return found


def _apply_area_page(page, v) -> list[str]:
    done = []

    def _area_checks():
        areas = v.get("_areas")
        if not areas:
            return
        for area, cb in page._area_checks.items():
            cb.setChecked(area in areas)
        done.append("areas")

    _set("areas", _area_checks)

    types = {str(t).lower() for t in (v.get("mediatypes") or [])}
    if types:
        def _types():
            for mt, cb in page._mediatype_checks.items():
                cb.setChecked(mt.lower() in types)
            done.append("mediatypes")

        _set("--mediatype", _types)

    for dest, prefix in (("after", "after"), ("before", "before")):
        if v.get(dest) is not None:
            def _date(dest=dest, prefix=prefix):
                import arrow
                from ofscraper.gui.toolkit import QDate

                # the date as typed: 12/1/2026 parses as midnight UTC, which
                # is still Nov 30 west of UTC
                when = arrow.get(v[dest])
                side = page.filter_sidebar
                getattr(side, f"{prefix}_mode_combo").setCurrentText("Fixed date")
                getattr(side, "min_date" if prefix == "after" else "max_date").setDate(
                    QDate(when.year, when.month, when.day)
                )
                getattr(side, f"{prefix}_enabled").setChecked(True)
                done.append(dest)

            _set(f"--{dest}", _date)

    if v.get("quality"):
        def _quality():
            i = page.quality_combo.findText(str(v["quality"]))
            if i >= 0:
                page.quality_combo.setCurrentIndex(i)
                done.append("quality")

        _set("--quality", _quality)

    simple = (
        ("allow_dupe_downloads", "allow_dupes_check"),
        ("dry_run", "dry_run_check"),
        ("scrape_paid", "scrape_paid_check"),
        ("text", "include_text_check"),
    )
    for dest, widget in simple:
        if dest in v and v[dest] is not None:
            def _check(dest=dest, widget=widget):
                getattr(page, widget).setChecked(bool(v[dest]))
                done.append(dest)

            _set(dest, _check)

    if v.get("daemon") is not None:
        def _daemon():
            minutes = float(v["daemon"])
            page.daemon_check.setChecked(minutes > 0)
            if minutes > 0:
                page.daemon_interval.setValue(minutes)
            done.append("daemon")

        _set("--daemon", _daemon)
    if v.get("refresh_users"):
        _set("--refresh-users", lambda: (page.daemon_refresh_check.setChecked(True), done.append("refresh_users")))
    if v.get("discord_ping"):
        _set("--discord-ping", lambda: (page.daemon_discord_ping_check.setChecked(True), done.append("discord_ping")))

    level = str(v.get("discord_level") or "").strip().upper()
    if level in ("SUMMARY", "LOW", "NORMAL"):
        def _discord():
            page._block_discord_prompt = True
            try:
                if page.discord_updates_check.isEnabled():
                    page.discord_updates_check.setChecked(True)
                    page.discord_level_combo.setCurrentText(level)
                    done.append("discord_level")
                else:
                    log.warning("[GUI] --discord: no Discord webhook is set in Configuration")
            finally:
                page._block_discord_prompt = False

        _set("--discord", _discord)
    elif level == "OFF" and "discord_level" in v:
        _set("--discord", lambda: (page.discord_updates_check.setChecked(False), done.append("discord_level")))
    return done


# Select Models: the index of each choice in its combo
_TRI_STATE = (
    ("sub_status", "status_combo"),  # 1 Active Only, 2 Expired Only
    ("renewal", "renewal_combo"),  # 1 Renewal On, 2 Renewal Off
    ("promo", "promo_combo"),  # 1 Has Claimable Promo, 2 No Promo
    ("free_trial", "free_trial_combo"),  # 1 Free Trial Only, 2 No Free Trial
    ("last_seen", "last_seen_combo"),  # 1 Visible, 2 Hidden
)


def _apply_model_page(page, v) -> list[str]:
    done = []
    for dest, widget in _TRI_STATE:
        if v.get(dest) is not None:
            def _combo(dest=dest, widget=widget):
                getattr(page, widget).setCurrentIndex(1 if v[dest] else 2)
                done.append(dest)

            _set(dest, _combo)
    # --restricted any / only / skip: All, Restricted Only, Not Restricted
    restricted = str(v.get("restricted") or "").strip().lower()
    if restricted in ("any", "only", "skip"):
        def _restricted():
            page.restricted_combo.setCurrentIndex({"any": 0, "only": 1, "skip": 2}[restricted])
            done.append("restricted")

        _set("--restricted", _restricted)
    for dest, widget in (("current_price_min", "price_min"), ("current_price_max", "price_max")):
        if v.get(dest) is not None:
            def _price(dest=dest, widget=widget):
                getattr(page, widget).setValue(float(v[dest]))
                done.append(dest)

            _set(dest, _price)
    if v.get("sort"):
        def _sort():
            from ofscraper.gui.pages.model_selector_page import SORT_OPTIONS

            want = str(v["sort"]).lower()
            for i, (_label, key) in enumerate(SORT_OPTIONS):
                if key == want:
                    page.sort_combo.setCurrentIndex(i)
                    done.append("sort")
                    return

        _set("--sort", _sort)
    if v.get("desc"):
        _set("--desc", lambda: (page.sort_desc_check.setChecked(True), done.append("desc")))
    return done
