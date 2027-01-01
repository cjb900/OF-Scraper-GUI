<p align="center">
  <img src="docs/images/logo.png" width="128" alt="OF-Scraper GUI logo">
</p>

<h1 align="center">OF-Scraper GUI</h1>

<p align="center">
  <b>A full desktop GUI for OF-Scraper: pick, browse and download from OnlyFans and Fansly in one window instead of the command line.</b>
</p>

<p align="center">
  <img alt="OF-Scraper 3.20.3" src="https://img.shields.io/badge/OF--Scraper-3.20.3-3b82f6">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776ab?logo=python&logoColor=white">
  <img alt="PyQt6" src="https://img.shields.io/badge/GUI-PyQt6-41cd52?logo=qt&logoColor=white">
  <img alt="Windows, Linux, Docker" src="https://img.shields.io/badge/runs%20on-Windows%20%7C%20Linux%20%7C%20Docker-6b7280">
  <a href="https://github.com/cjb900/OF-Scraper-GUI/actions/workflows/codecov.yml?query=branch%3Atesting"><img alt="tests (testing branch)" src="https://github.com/cjb900/OF-Scraper-GUI/actions/workflows/codecov.yml/badge.svg?branch=testing"></a>
</p>

<p align="center">
  <a href="#quick-start"><b>Get started</b></a> •
  <a href="docs/install.md">Install</a> •
  <a href="docs/gui-guide.md">GUI guide</a> •
  <a href="docs/command-line.md">Command line</a> •
  <a href="#docker">Docker</a> •
  <a href="docs/plugins.md">Plugins</a> •
  <a href="docs/versions.md">Versions</a> •
  <a href="docs/troubleshooting.md">Troubleshooting</a>
</p>

---

A self-contained Python script that patches an installed (non-binary) copy of [OF-Scraper](https://github.com/datawhores/OF-Scraper) to add a full **PyQt6 GUI**, opened with `ofscraper --gui`.

**Supported OF-Scraper versions:** `3.20.3` (`patch_ofscraper_3.20.3_gui.py`, recommended: OnlyFans and Fansly) and `3.14.7` (`patch_ofscraper_3.14.7_gui.py`, OnlyFans only).

> [!WARNING]
> New features go into the **3.20.3** patch. The **3.17.1**, **3.18.0**, **3.18.1**, **3.18.2**, **3.19.0** and **3.20.0** patches are no longer updated: run the 3.20.3 patch script (or **Update now**) to move to it. The patches for **3.12.9**, **3.14.3** and **3.14.5** are still in the repository but have not been updated and may not work properly. See [Versions](docs/versions.md).

<p align="center">
  <img src="docs/images/Select-Action-OnlyFans.png" width="600" alt="Select Action on the OnlyFans tab (3.17.1): Download content from a user (with the User Lists box), like/unlike, download + like/unlike, scrape by URL, Update metadata, Download all purchased content, and the Check Modes">
  <img src="docs/images/Scraping-Page-OnlyFans.png" width="600" alt="Scraping page on the OnlyFans tab during a daemon run (Privacy mode on): Cancel and Stop Daemon in the toolbar, the filter sidebar, the media table with Download Cart, Downloaded, Duplicate and Unlocked columns, the log below, and the status strip with Running, Auth, Config and Key chips and the download progress bar; post IDs and the log are blurred">
</p>

## Contents

- [What it adds](#what-it-adds)
- [Before you start](#before-you-start)
- [Quick start](#quick-start)
- [Docker](#docker)
- [Documentation](#documentation)
- [Notes](#notes)
- [Disclaimer](#disclaimer)

## What it adds

- **OnlyFans and Fansly in one window**: each site in its own tab with its own settings, login, databases and download folder, and both can scrape at the same time. Fansly covers Profile (avatar and banner), Timeline, Messages, Purchased and Walls, and has its own check mode
- **A step-by-step scrape wizard**: pick an action, content areas and filters, and models, then watch progress in a live table and log
- **Check modes** to browse everything a creator posted (including locked items), spot files you've deleted from disk, and download only what you pick
- **Authentication made easier**: import cookies from your browser, or log in through a browser window, instead of copying headers by hand. For Fansly, **Import from browser** reads the sign-in from Firefox, Zen or Chrome on the same computer
- **Every setting in one place**, with checks that stop bad paths and file names before a scrape starts
- **Notifications**: a desktop notice when a run finishes, and Discord messages with one message per creator and a totals card, or just one line per run at the SUMMARY level
- **Update from the GUI**: when a newer patch is out, **Update now** downloads it, closes the GUI and applies it. **About → Include testing builds** also offers test versions
- **A Tools page** (3.18.2 and later): check your setup, find downloads missing from disk, rename files after changing the name format, and more, without scraping
- **Dry run** (3.18.2 and later): see what a download would get before anything is downloaded or changed
- **Sync to Stash** (3.19.0): fill [Stash](https://stashapp.cc) with the creators, dates, captions, links and tags of your downloads, from the Tools page, or by itself after each scrape
- **.nfo files for Jellyfin, Kodi and Emby** (3.19.0): a checkbox in Configuration writes the caption, date and creator of each downloaded video next to it
- **Media in messages you sent** (3.19.0): Configuration also downloads what you sent a creator, not only what they sent you, or (3.20.0) only what you sent
- **Ads in images** (3.20.0): skip promo stickers, tip menus and blurred teasers as they download, and find the ones already downloaded with **Tools → Scan downloads for ads**
- **Import OF-DL history** (3.20.0): Tools copies OF-DL's download history, so its downloads aren't downloaded again
- **Optional PostgreSQL database** (3.18.0 and later): every creator, on both sites, in one database on a server you run
- **DRM key creation**, profiles, database merging, daemon mode (it can pick up new subscriptions before each run), scrape history, CSV export and more
- **Plugins** (experimental): AI image tagging, an AI assistant, live stream capture and trial-link scanning
- **Docker** support: run the GUI on a server and open it in your browser

<table>
  <tr>
    <td align="center" width="33%"><img src="docs/images/confirm-downloads.png" width="100%" alt="Check mode: a creator's posts in a table with a download cart"><br><em>Check mode</em></td>
    <td align="center" width="33%"><img src="docs/images/live-stream-monitor.png" width="100%" alt="Live Stream Monitor plugin recording a live stream"><br><em>Live Stream Monitor plugin</em></td>
    <td align="center" width="33%"><img src="docs/images/Theme-Light-OnlyFans.png" width="100%" alt="Select Content Areas &amp; Filters on the OnlyFans tab in light mode"><br><em>Light and dark themes</em></td>
  </tr>
</table>

The [GUI guide](docs/gui-guide.md) walks through every page.

## Before you start

| Platform | pip | pipx | uv |
|----------|:---:|:----:|:--:|
| Windows  | ✅  | ✅   | ✅ |
| Linux (Debian-based) | ❌  | ✅   | ✅ |
| Mac OS   | ❌ | ❌  | ❌ |
| Docker   | ✅ | — | — |

❌ = not tested. Windows is tested on Windows 11; Linux on Debian-based distributions (Ubuntu, Debian, Mint, KDE neon, Pop!_OS, …).

- **Python:** 3.11 and 3.12 are supported, and newer versions also work (the patch installs OF-Scraper with Python 3.12 on Python 3.15+ for the 3.17.1 and later patches, and on 3.13+ for the 3.14.7 patch). **If you run into issues with a newer Python version, use Python [3.11.6](https://www.python.org/downloads/release/python-3116/)** (recommended).
- **FFmpeg** (needed for DRM videos): version 6 or newer works. **If you run into issues with a version above 7.1.1, use FFmpeg 7.1.1.**

More detail: [Install](docs/install.md).

## Quick start

**Prerequisites:** you need one of these:

- **OF-Scraper already installed** ([OF-Scraper on GitHub](https://github.com/datawhores/OF-Scraper)), or
- **If OF-Scraper is not installed:** **Python** and one of **pip**, **pipx** or **uv**, so the patch script can install OF-Scraper for you.

More detail: [Prerequisites](docs/install.md#prerequisites).

1. Download the patch script for your OF-Scraper version from this repository, e.g. `patch_ofscraper_3.20.3_gui.py`.
2. Run it. It finds your OF-Scraper install (or offers to install it), backs up the files it changes, installs PyQt6 (and on Linux the [system libraries](docs/install.md#linux-system-libraries) Qt needs), and applies the patch:

   ```bash
   python patch_ofscraper_3.20.3_gui.py
   ```
  <img src="docs/images/patch-success.png" width="700" alt="patch_ofscraper_3.17.1_gui.py on Windows (pipx install): ofscraper 3.17.1 found, GUI dependencies already installed, patch v482 applied to 156 files with a backup, &quot;Patch applied successfully.&quot; and the offer to launch the GUI">

3. Start the GUI:

   ```bash
   ofscraper --gui
   ```
  <img src="docs/images/Start-GUI.png" width="600" alt="ofscraper --gui in PowerShell: the OF-Scraper window opens with OnlyFans and Fansly tabs and shows Starting OnlyFans… while the console logs the OnlyFans tab starting">
  

4. In the GUI, pick the **OnlyFans** or **Fansly** tab, then: **Authentication** → log in or import your sign-in; **Configuration** → set your Save Location and FFmpeg path; then **Scraper** → pick an action and go. Each tab has its own settings, so set up both if you use both sites.

**Coming from an older patch (3.14.7, 3.17.1, 3.18.0, 3.18.1, 3.18.2, 3.19.0 or 3.20.0)?** Run the 3.20.3 patch script the same way. It upgrades OF-Scraper to 3.20.3 with the same method you installed it with (pip, pipx or uv) and keeps your settings, login and databases. Coming from 3.14.7, the first time, the OnlyFans tab offers to move your downloads from the default folder into `OnlyFans/` next to Fansly's folder; a Save Location you set yourself is never changed.

To update later, use **Update now** in the GUI or download the newer patch script and run it again. To undo the patch: `python patch_ofscraper_3.20.3_gui.py --restore /path/to/backup`. All options: [Install](docs/install.md).

## Docker

Run the GUI on a machine without a desktop and open it at `http://<host>:6699/` in your browser, or run only the command-line daemon with `MODE=cli`. On Linux:

```bash
# edit the /home/YOU/... volume paths in docker-compose.yml first
docker compose build ofscraper-gui
docker compose up -d ofscraper-gui
```
<img src="docs/images/docker-novnc.png" width="700" alt="OF-Scraper GUI in Docker, open in a web browser through noVNC on port 6699: both the OnlyFans and Fansly tabs show a dot because both sites are scraping in one container (daemon mode, Privacy mode on); the host address is blurred">

The desktop resizes to fit your browser window, and the GUI stays maximized in it: resize the window or go full screen and the GUI follows. `SCREEN_WIDTH` / `SCREEN_HEIGHT` in `docker-compose.yml` are only the starting size.

One container can scrape both sites at once: set `ONLYFANS_GUI_ARGS` and `FANSLY_GUI_ARGS` in `docker-compose.yml`. Set `VNC_PASSWORD` too if the host can be reached from other computers: without it, anyone who can open port 6699 controls the GUI.

`docker-compose.yml` uses host networking, which only works on Linux. **On Docker Desktop (Windows / macOS) you must change it first.** Setup, volumes, CDM keys, start-up options, `MODE=cli` and troubleshooting: [Docker](docs/docker.md).

## Documentation

| Guide | What's in it |
|---|---|
| [Install](docs/install.md) | Platforms, Python and FFmpeg, patch script options, how your install is detected, backups and restore, `ofscraper_tools.py` (uninstall and data clean-up) |
| [GUI guide](docs/gui-guide.md) | Every page and feature, in the order you use them, including the Tools page |
| [GUI reference](docs/gui-reference.md) | Every option and setting, one by one (what the GUI's **?** buttons open) |
| [Docker](docs/docker.md) | Running the GUI or the CLI daemon in a container |
| [PostgreSQL](docs/postgresql.md) | Setting up a PostgreSQL server (Docker Compose example) for the optional database (3.18.0 and later) |
| [Testing tools](docs/testing-tools.md) | `--testing` installs: test control, an MCP server for driving the GUI in tests |
| [Plugins](docs/plugins.md) | The plugin system, where to get the plugins, and each plugin's setup |
| [Versions](docs/versions.md) | Which features each patch version has |
| [Troubleshooting](docs/troubleshooting.md) | Login, DRM keys, FFmpeg, lost files, crashes |
| [Plugin development](PLUGIN_DEVELOPMENT.md) | Writing your own plugin |

The GUI's **Help / README** page shows these same docs inside the app; every **?** button opens the GUI reference at the matching option.

## Notes

- A backup of all modified files is saved to your system temp directory before patching; `--restore` undoes the patch.
- This was created with the help of AI and has been tested to the best of my ability. I take no responsibility for any damage or loss of data. Backups are recommended.

## Disclaimer

1. This tool is not affiliated, associated, or partnered with OnlyFans or Fansly in any way. We are not authorized, endorsed, or sponsored by OnlyFans or Fansly. All OnlyFans trademarks remain the property of Fenix International Limited; all Fansly trademarks remain the property of their owner.
2. This is a theoretical program only and is for educational purposes. If you choose to use it then it may or may not work. You solely accept full responsibility and indemnify the creator, hosts, contributors and all other involved persons from any and all responsibility.
