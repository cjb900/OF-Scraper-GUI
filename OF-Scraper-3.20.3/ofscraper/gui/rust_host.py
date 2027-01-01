"""Start the Rust window for ``ofscraper --gui`` (trial).

The Rust program shows the OnlyFans / Fansly tabs and starts one GUI process
per site, as site_host.py does. Each site process is the normal GUI without a
visible window; rust_bridge.py connects it to the Rust window.

OFSC_GUI_FRONTEND=qt uses the PyQt6 windows instead. They are also used in
Docker, and when the Rust program is missing or can't start.
"""

from __future__ import annotations

import json
import logging
import os
import pathlib
import platform
import signal
import subprocess
import sys
import threading

log = logging.getLogger("shared")

ENV_FRONTEND = "OFSC_GUI_FRONTEND"
ENV_PLAN = "OFSC_GUI_HOST_PLAN"
# "port:token" of the Rust window's listener, set for each site process
ENV_RUST = "OFSC_GUI_RUST"
# the program's exit code for "the window never opened"
NOT_STARTED = 97


def wanted() -> bool:
    from ofscraper.gui.utils.install_info import in_docker

    # not tried in Docker, which has no graphics card: only when asked for
    usual = "qt" if in_docker() else "rust"
    return (os.environ.get(ENV_FRONTEND) or usual).strip().lower() not in ("qt", "pyqt", "python")


def binary() -> pathlib.Path | None:
    """The Rust program for this computer, or None."""
    machine = platform.machine().lower()
    machine = {"amd64": "x86_64", "arm64": "aarch64"}.get(machine, machine)
    name = f"ofscraper-gui-{platform.system().lower()}-{machine}"
    if sys.platform == "win32":
        name += ".exe"
    path = pathlib.Path(__file__).parent / "rust_bin" / name
    return path if path.is_file() else None


def build_plan(args, argv) -> dict:
    """What the Rust window needs: the sites, how to start each, and which to
    start now with the command line's options."""
    from ofscraper.gui import site_context, site_host

    requested = getattr(args, "site", None)
    initial = requested if requested in site_context.SITES else None
    initial = initial or site_host._last_site() or site_context.ONLYFANS
    config = getattr(args, "config", None)
    forwarded = site_context.strip_site_args(argv)
    start = [
        {"site": site, "command": site_context.site_command(site, extra=extra, config=config)}
        for site, extra in site_context.startup_plan(
            initial, forwarded, site_context.startup_site_args()
        )
    ]
    sites = []
    for site in site_context.SITES:
        env = site_context.child_environment(False, site)
        sites.append({
            "site": site,
            "label": site_context.SITE_LABELS[site],
            "command": site_context.site_command(site, config=config),
            "env": {k: v for k, v in env.items() if os.environ.get(k) != v},
        })
    try:
        from ofscraper.gui.utils.gui_settings import load_gui_settings

        theme = load_gui_settings().get("theme", "dark")
    except Exception:
        theme = "dark"
    return {"sites": sites, "start": start, "theme": theme,
            "prefix": site_context.CHANNEL_PREFIX}


# the Rust window's app id (APP_ID in main.rs)
APP_ID = "io.github.cjb900.ofscraper-gui"


def _write_desktop_entry() -> None:
    """Wayland desktops take a window's icon from the desktop entry named after
    its app id. This one isn't shown in the applications menu."""
    if not sys.platform.startswith("linux"):
        return
    icon = pathlib.Path(__file__).parent / "assets" / "icon.png"
    text = ("[Desktop Entry]\nType=Application\nName=OF-Scraper\nExec=ofscraper --gui\n"
            f"Icon={icon}\nStartupWMClass={APP_ID}\nNoDisplay=true\n")
    home = os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local" / "share"
    path = pathlib.Path(home) / "applications" / f"{APP_ID}.desktop"
    try:
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    except (OSError, ValueError) as e:
        log.debug(f"[GUI] the window's desktop entry couldn't be written: {e}")


def _make_runnable(path: pathlib.Path) -> None:
    """Files unpacked by the patch script don't keep their executable bit."""
    if os.name != "nt" and not os.access(path, os.X_OK):
        path.chmod(path.stat().st_mode | 0o755)


def _show_output(stream) -> None:
    """Print what the window and the sites print, in this terminal."""
    with stream:
        for raw in iter(stream.readline, b""):
            out = sys.stdout
            if out is None:  # started without a terminal: still read it all
                continue
            text = raw.decode("utf-8", "replace").rstrip("\r\n") + "\n"
            try:
                try:
                    out.write(text)
                except UnicodeEncodeError:
                    out.write(text.encode("ascii", "replace").decode("ascii"))
                out.flush()
            except (OSError, ValueError):  # the terminal was closed
                continue


def _start(command, env):
    """Start the program. On Windows it is a program without a terminal, so
    its output is read here; elsewhere it writes to this terminal itself."""
    if sys.platform != "win32":
        return subprocess.Popen(command, env=env)
    process = subprocess.Popen(
        command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    threading.Thread(target=_show_output, args=(process.stdout,), name="rust-output", daemon=True).start()
    return process


def run(manager=None) -> bool:
    """Run the Rust window until it closes. False: use the PyQt6 windows."""
    if not wanted():
        return False
    program = binary()
    if program is None:
        log.warning("[GUI] the Rust window isn't available for this system; using the PyQt6 one")
        return False
    import ofscraper.utils.args.accessors.read as read_args

    try:
        _make_runnable(program)
        _write_desktop_entry()
        env = dict(os.environ)
        env[ENV_PLAN] = json.dumps(build_plan(read_args.retriveArgs(), sys.argv[1:]))
        process = _start([str(program)], env)
    except Exception as e:
        log.warning(f"[GUI] the Rust window couldn't start ({e}); using the PyQt6 one")
        return False

    def _pass_on(signum, _frame):
        process.terminate()

    try:
        signal.signal(signal.SIGTERM, _pass_on)
    except ValueError:  # not the main thread
        pass
    while True:
        try:
            code = process.wait()
            break
        except KeyboardInterrupt:  # Ctrl+C reaches the window too; let it finish
            continue
    # Linux, before the program itself runs: 127, a system library isn't there;
    # 1, the system is older than the one it was built on (glibc)
    if code in (NOT_STARTED, 127, 1):
        log.warning("[GUI] the Rust window couldn't open; using the PyQt6 one")
        return False
    return True
