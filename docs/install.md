[🏠 README](../README.md) · [Install](install.md) · [GUI guide](gui-guide.md) · [GUI reference](gui-reference.md) · [Command line](command-line.md) · [Docker](docker.md) · [PostgreSQL](postgresql.md) · [Plugins](plugins.md) · [Versions](versions.md) · [Troubleshooting](troubleshooting.md)

---

# Install and patch

## Prerequisites

You need one of these before running the patch script:

- **OF-Scraper is already installed.** Install it from [OF-Scraper on GitHub](https://github.com/datawhores/OF-Scraper) if you don't have it. The patch script finds your install and patches it.
- **If OF-Scraper is not installed:** you need **Python** ([supported versions](#python-version)) and one of **pip**, **pipx** or **uv**. The patch script uses it to install OF-Scraper for you ([see below](#if-of-scraper-is-not-detected)).

## Supported platforms and install methods

Check this **before** installing or patching. Unsupported or untested platforms may fail in ways that are hard to diagnose.

| Platform | pip | pipx | uv |
|----------|:---:|:----:|:--:|
| Windows  | ✅  | ✅   | ✅ |
| Linux (Debian-based) | ❌  | ✅   | ✅ |
| Mac OS   | ❌ | ❌  | ❌ |
| Docker   | ✅ | — | — |
* ❌ not tested

### Platform notes

- **Windows**: Tested on **Windows 11** but should work on Windows 10 and other versions
- **Linux**: Only **Debian-based** distributions are supported (Ubuntu, Debian, Linux Mint, KDE Neon, Pop!_OS, etc.). Other distributions (Arch, Fedora, etc.) have not been tested and may require additional setup
- **Mac**: Mac OS has not been tested with this GUI patch
- **Docker**: Runs on any host that supports Docker. The container uses Ubuntu 24.04 with TigerVNC and noVNC — no display required on the host. See [Docker](docker.md)

### Python version

- Python **3.11** and **3.12** are supported
- Newer versions also work. The patch script installs OF-Scraper with Python 3.12 (through uv or pipx, which download it if it isn't installed) on **Python 3.15+** with the 3.17.1 and later patches (3.20.3 included), and on **Python 3.13+** with the 3.14.7 patch
- **If you run into issues with a newer Python version, use Python [3.11.6](https://www.python.org/downloads/release/python-3116/)** (recommended)
- Python below 3.11 is **not supported**

### FFmpeg

FFmpeg is needed to merge DRM audio and video and to check downloaded files. Set its path in **Configuration → Download → FFmpeg Path**.

- FFmpeg **6 or newer** works, including FFmpeg 8
- **If you run into issues with a version above 7.1.1, use FFmpeg 7.1.1**
- Windows builds: [gyan.dev](https://www.gyan.dev/ffmpeg/builds/). Linux: your package manager (`sudo apt install ffmpeg`)
- The Docker image includes its own FFmpeg; don't mount a host copy into it

### Linux system libraries

The GUI's Qt needs some system libraries that a desktop install may not have (Ubuntu 26.04 lacks several). The GUI runs on X11, and on a Wayland desktop it goes through XWayland, so a Wayland desktop needs the same libraries.

**The patch script installs them for you** (3.17.1 from `v490`, 3.14.7 from `v491`, and every 3.18.x patch). On a Linux desktop it shows whether you're on Wayland or X11, lists any that are missing and offers to install them:

```
Desktop session:  Wayland (the GUI runs on XWayland, which needs the X11 libraries)
Missing system libraries for the GUI: libGL.so.1, libxcb-cursor.so.0
Install them now with 'sudo apt-get install -y libgl1 libxcb-cursor0'? (yes/no):
```

- It uses `apt-get`, `dnf`, `pacman` or `zypper`, whichever is installed, and `sudo` asks for your password
- With `-y` it installs them without asking. With `--skip-deps` or `--dry-run` it only prints the command
- If you answer no or the install fails, it prints the command to run yourself and still patches
- Without a desktop (a server, or the Docker build) it skips the check

To install them yourself on Ubuntu or Debian:

```bash
sudo apt install libgl1 libegl1 libfontconfig1 libdbus-1-3 libxkbcommon0 \
  libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
  libxcb-render-util0 libxcb-xinerama0 libxcb-xkb1 libxcb-shape0 libxkbcommon-x11-0
```

The Docker image already includes them.

## Running the patch script

Download the patch script for your OF-Scraper version from the repository root and run it with Python. Use `patch_ofscraper_3.20.3_gui.py` (recommended: OnlyFans and Fansly) unless you need to stay on OF-Scraper 3.14.7 (`patch_ofscraper_3.14.7_gui.py`, OnlyFans only). If OF-Scraper isn't installed yet, the script offers to install it ([see below](#if-of-scraper-is-not-detected)).

**Updating:** to move to a newer GUI patch, download the new script and run it again. It replaces the patched files and makes a fresh backup first. With the 3.17.1 and later patches you can also update from inside the GUI ([see below](#updating-from-the-gui-update-now)).

**The new window (trial, from v574):** on 64-bit Windows and Linux PCs, `ofscraper --gui` opens a new window written in Rust. Nothing else has to be installed for it. On Linux it needs a recent system (glibc 2.39: Ubuntu 24.04, Debian 13 or later). On other systems and in Docker, the PyQt6 window opens as before. The browser-window login and sticky columns aren't in the new window yet; for those, start the PyQt6 one: on Linux `OFSC_GUI_FRONTEND=qt ofscraper --gui`; on Windows, in PowerShell, `$env:OFSC_GUI_FRONTEND="qt"; ofscraper --gui`.

**If the GUI is open:** the script (3.20.3 patch, from v573) says so before it changes anything and offers to close it for you, to check again once you closed it, or to exit. It closes the GUI the normal way, so a running scrape is stopped first; only if the GUI is still open after 45 seconds does it offer to force it. `-y` doesn't skip this question. A GUI in Docker and command-line scrapes aren't checked.

```bash
# Basic usage — auto-detect and patch (replace version number as needed)
python patch_ofscraper_3.20.3_gui.py

# Skip confirmation prompt
python patch_ofscraper_3.20.3_gui.py -y

# Force-reinstall ofscraper 3.20.3 and all GUI dependencies, then patch
python patch_ofscraper_3.20.3_gui.py --force

# Force-reinstall ofscraper only (skip GUI dependency reinstall)
python patch_ofscraper_3.20.3_gui.py --force --skip-deps

# Dry run — see what would happen without making changes
python patch_ofscraper_3.20.3_gui.py --dry-run

# Specify install path manually
python patch_ofscraper_3.20.3_gui.py --target /path/to/site-packages/ofscraper

# Skip PyQt6 installation (if already installed)
python patch_ofscraper_3.20.3_gui.py --skip-pyqt6

# Restore original files from backup
python patch_ofscraper_3.20.3_gui.py --restore /path/to/backup
```

The same flags apply to `patch_ofscraper_3.14.7_gui.py`. The older `patch_ofscraper_3.14.5_gui.py`, `patch_ofscraper_3.14.3_gui.py` and `patch_ofscraper_3.12.9_gui.py` take them too, except `--force` (3.14.7 from `v409`, and 3.17.1 and later). Those three patches have not been updated and may not work properly; new work goes into the 3.19.0 patch (see [Versions](versions.md)). The 3.18.2 and 3.19.0 patches also take `--testing`, which adds the test control tools ([Testing tools](testing-tools.md)).

### Upgrading from an older OF-Scraper (3.14.7, 3.17.1, 3.18.x, 3.19.0 or 3.20.0 → 3.20.3)

Run the 3.20.3 patch script the same way. When it finds an older OF-Scraper (3.14.7, the `ofscraper-community` 3.16.x package, 3.17.1, 3.18.0 to 3.18.2, 3.19.0, or 3.20.0 to 3.20.2) it asks:

```
Installed ofscraper version: 3.14.7
This patch is designed for ofscraper 3.20.3.
It can't be applied to 3.14.7: ofscraper would no longer start.

Upgrade ofscraper to 3.20.3 now? (yes/no):
```

- **yes** upgrades OF-Scraper with the method it was installed with (pip, pipx or uv), then patches it. A pipx install is upgraded inside its existing venv, so the GUI packages stay. An `ofscraper-community` package is removed first, because 3.20.3 is published as `ofscraper`. A PostgreSQL driver you installed is kept.
- **no** stops without changing anything: a 3.20.3 patch on 3.20.1 or older would leave OF-Scraper unable to start. (On 3.20.2 it asks whether to patch without upgrading.)
- Your config, login, profiles and databases are kept. If the upgrade fails, nothing is patched and your old version is left as it was.

Coming from 3.14.7, the first time the GUI starts after the upgrade, the **OnlyFans** tab may ask about your downloads. If your OnlyFans Save Location is still the default (`~/Data/ofscraper`) and creator folders are saved there, it offers to move them into `~/Data/ofscraper/OnlyFans` (next to Fansly's `Fansly` folder) and updates the download paths in the databases, or to keep them where they are. With nothing saved yet it switches quietly. A Save Location you set yourself is never changed.

### Repairing a broken install (`--force`)

If OF-Scraper or the GUI won't start after an interrupted or failed install, or after patching, `--force` rebuilds it from scratch and then patches it:

- **ofscraper** (3.20.3, 3.20.0, 3.19.0, 3.18.2, 3.17.1 or 3.14.7, whichever the script is for) is reinstalled with all of its dependencies, using the same method it was installed with:
  - **uv:** `uv tool install --force --reinstall`, with the GUI packages listed so they are not dropped
  - **pipx:** `pipx uninstall ofscraper`, then a fresh `pipx install`, so the whole venv is new
  - **pip:** `pip install --upgrade --force-reinstall`
- **GUI dependencies** (PyQt6, PyQt6-WebEngine, browser_cookie3, secretstorage, pycryptodome) are all reinstalled, even the ones that are already there
- **The GUI patch** is then applied as usual, with a new backup

With `--skip-deps`, only ofscraper is reinstalled and the GUI packages you already have are kept (pipx: reinstalled inside the existing venv). `--force --dry-run` only prints what it would reinstall. Your config, auth and downloads are not touched.

## After patching
<img src="images/patch-success.png" width="700" alt="patch_ofscraper_3.17.1_gui.py on Windows (pipx install): ofscraper 3.17.1 found, GUI dependencies already installed, patch v482 applied to 156 files with a backup, &quot;Patch applied successfully.&quot; and the offer to launch the GUI">

Launch the GUI with:

```bash
ofscraper --gui
```

The patch script will also offer to launch the GUI for you immediately after a successful patch. The GUI it starts is its own window, so closing the console doesn't close it.

With the 3.17.1 and later patches the window has an **OnlyFans** tab and a **Fansly** tab. Each site keeps its own files: OnlyFans uses `~/.config/ofscraper/` as before, Fansly uses `~/.config/ofscraper/fansly/` (its own `config.json`, `fansly_auth.json`, profile, databases, logs, GUI settings and plugins). See [OnlyFans and Fansly](gui-guide.md#onlyfans-and-fansly).

## Updating from the GUI (Update now)

With the 3.17.1 and later patches the GUI checks this repository's GitHub releases for a newer patch (never a bare OF-Scraper upgrade from PyPI). The 3.14.7 patch uses the same check, but has no **Update now** button.

- When a newer patch is out, the update prompt and **About** offer **Update now**. It downloads the patch script, checks it (it must compile and carry the announced patch id), closes the GUI and runs the script in a console window, so you can answer its prompts. The script can start the GUI again when it's done.
- On Linux without a terminal program, the GUI shows the command to run instead.
- **About → Include testing builds** (off by default) also offers builds from the `testing` branch. They're for trying fixes before a release and may have bugs.

The downloaded script is kept in the `gui_updates` folder in your config folder.
> **Note:** If you run the patch script from inside a source directory (e.g. `OF-Scraper-3.20.3/`), use `python -m ofscraper --gui` from a different directory (e.g. your home directory) to ensure the installed version is used rather than the local source files.

## How it detects your installation

The script automatically detects how OF-Scraper was installed by checking (in order):

1. **uv tool directories** — looks for ofscraper in `~/.local/share/uv/tools/` (Linux) or `%USERPROFILE%\AppData\Local\uv\tools\` (Windows)
2. **pipx virtual environments** — checks `~/.local/share/pipx/venvs/ofscraper/` (Linux) or `~\pipx\venvs\ofscraper\` (Windows), including the `$PIPX_HOME` environment variable
3. **Executable path** — runs `which ofscraper` / `where ofscraper` and infers the method from the path
4. **Python import** — attempts `import ofscraper` and locates the package via `__path__` (standard pip/venv installs)

### Broken installation detection

The **3.12.9** patch script checks for broken ofscraper installations before patching, for example when a previous pip install was interrupted mid-way and left behind a corrupt `~fscraper` artifact in site-packages. When it finds one, it runs `pip install ofscraper==3.12.9 --force-reinstall` to repair it before applying the GUI patch.

The **3.14.7**, **3.17.1** and **3.18.x** patch scripts don't detect broken installs on their own. Run it with `--force` to rebuild the install ([see above](#repairing-a-broken-install---force)).

## If OF-Scraper is not detected

If the script cannot find an existing installation, it presents an interactive menu:

```
ofscraper was not detected on this system.

Choose an option:
  1) Install ofscraper with pip
  2) Install ofscraper with pipx
  3) Install ofscraper with uv
  4) Specify install path manually (ofscraper is already installed)
  5) Exit

Enter choice (1-5):
```

- **Options 1-3** install OF-Scraper using your chosen package manager, then continue with patching
- **Option 4** lets you provide the path to your ofscraper package directory manually (e.g. `/path/to/site-packages/ofscraper`). The script validates the path contains `__main__.py` before proceeding
- You can also use `--target /path/to/ofscraper` to skip detection entirely

## OF-Scraper Tools

<img src="images/tools-menu.png" width="700" alt="OF-Scraper Tools main menu on Windows: detected install, config and download paths, Uninstall options 1-4, Data management options 5-7 and 0 to exit">

A standalone maintenance and removal tool (`ofscraper_tools.py`) is included. It detects your install method automatically (uv / pipx / pip) and presents two groups of options.

**Run it with:**

```bash
python ofscraper_tools.py
```

### Uninstall options

1. **Just uninstall ofscraper** — removes the package only; config and downloaded content are kept
2. **Just remove the GUI patch** — uninstalls the patched version and reinstalls stock ofscraper from PyPI; your config is kept
3. **Remove ofscraper + all config files** — uninstalls ofscraper and deletes `~/.config/ofscraper/` (includes settings, auth, logs, and databases — everything ofscraper stores outside your download folder; with 3.17.1 and later that includes the Fansly files in `fansly/`)
4. **Purge everything** — uninstalls ofscraper, deletes config, and deletes your downloaded content. The download path is read from `file_options.save_location` in `config.json` **before** the config is deleted, so the correct path is always used regardless of where you saved content

### Data management options *(ofscraper stays installed)*

5. **Delete model DB(s) only** — lists every individual model database found across all profiles, showing the creator's username (read directly from the DB) and their numeric ID. You can delete one, several (comma-separated), or all. Only the selected model's `.data/<id>/` folder is removed, leaving all other models and your downloaded files untouched. Resetting a model's DB causes ofscraper to treat all of that creator's content as new on the next run
6. **Delete downloaded content only** — lists every model folder found inside your download root (`file_options.save_location` in `config.json`), along with each folder's total size on disk. You can delete one, several (comma-separated), or all. Only the selected folders are removed; config and model DBs are not affected. Requires two confirmations. Prompts for the download path if it cannot be read from `config.json`
7. **Delete SQL cache only** — deletes the `cache_sql/` folder(s) under each profile (`~/.config/ofscraper/<profile>/cache_sql/`). The cache holds API responses that speed up repeated runs; clearing it forces ofscraper to re-fetch everything from the API on the next run. Config, model DBs, and downloaded files are not affected

All destructive options require explicit confirmation before proceeding. Options 4, 5, and 6 require two confirmations.

> **Fansly (3.17.1 and later):** options 4–7 only look at OnlyFans: the Save Location in `config.json` and the profiles directly under `~/.config/ofscraper/`. Fansly's downloads, databases and cache (in its own Save Location and `~/.config/ofscraper/fansly/`) aren't listed or deleted by them. Option 3 does delete `fansly/` along with the rest of the config folder.

> **Note:** `uninstall_ofscraper.py` (the previous name for this script) is superseded by `ofscraper_tools.py`.

## Backups and restore

- A backup of all modified files is saved to your system temp directory before patching
- The `--restore` flag can undo the patch using any previous backup
- PyQt6 is installed automatically via the same package manager used for OF-Scraper (pip/pipx inject/uv)
