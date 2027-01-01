[🏠 README](../README.md) · [Install](install.md) · [GUI guide](gui-guide.md) · [GUI reference](gui-reference.md) · [Command line](command-line.md) · [Docker](docker.md) · [PostgreSQL](postgresql.md) · [Plugins](plugins.md) · [Versions](versions.md) · [Troubleshooting](troubleshooting.md)

---

# Versions

Each patch script works with exactly one OF-Scraper version. To see which patch you have installed, click the version button at the bottom of the sidebar (**About → GUI patch**), e.g. `20270101_gui_3_20_3_v578_native3`.

> [!WARNING]
> New features go into the **3.20.3** patch. The 3.17.1, 3.18.0, 3.18.1, 3.18.2, 3.19.0 and 3.20.0 patches were the recommended ones before it and aren't updated any more: move to 3.20.3 with its patch script or **Update now**. The 3.14.7 patch (OnlyFans only) has had fixes up to v491. The 3.12.9, 3.14.3 and 3.14.5 patches have not been updated and may not work properly.

| Patch script | OF-Scraper version | Status |
|---|---|---|
| `patch_ofscraper_3.20.3_gui.py` | 3.20.3 | **Recommended.** All current features, OnlyFans and Fansly, optional PostgreSQL |
| `patch_ofscraper_3.20.0_gui.py` | 3.20.0 | Previous release; not updated (last v570) |
| `patch_ofscraper_3.19.0_gui.py` | 3.19.0 | Previous release; not updated (last v556) |
| `patch_ofscraper_3.18.2_gui.py` | 3.18.2 | Previous release; not updated (last v551) |
| `patch_ofscraper_3.18.1_gui.py` | 3.18.1 | Previous release; not updated (last v517) |
| `patch_ofscraper_3.18.0_gui.py` | 3.18.0 | Previous release; not updated (last v505) |
| `patch_ofscraper_3.17.1_gui.py` | 3.17.1 | Previous release; not updated (last v490). No PostgreSQL |
| `patch_ofscraper_3.14.7_gui.py` | 3.14.7 | OnlyFans only; fixes up to v491 |
| `patch_ofscraper_3.14.5_gui.py` | 3.14.5 | Not updated, may not work properly |
| `patch_ofscraper_3.14.3_gui.py` | 3.14.3 | Not updated, may not work properly |
| `patch_ofscraper_3.12.9_gui.py` | 3.12.9 | Not updated, may not work properly |

## Feature availability by version

| Feature | 3.12.9 | 3.14.3 | 3.14.5 | 3.14.7 | 3.17.1 | 3.18.0 | 3.18.1 | 3.18.2 | 3.19.0 | 3.20.0 | 3.20.3 |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Core scraper workflow (download, like/unlike) | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Authentication, Configuration, Profiles, Merge / Manage DBs | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Daemon mode | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Discord webhook toggle | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| DRM Key Creation | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Table page (filters, sort, cart, avatars) | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| CLI auto-start (`--username`, `-a`, `-o`) | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Check modes (Post / Message / Paid / Story Check) | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Include Post Text | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| User Lists (`-ul` / `--userlist`) + Reload Models | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Discord notification level selector (LOW / NORMAL) | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Per-run Discord scrape summary | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Scrape by URL / Post ID | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| CLI auto-start with `-ul` | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Video quality selector (`-q` / `--quality`) | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Login in Browser (embedded auth) | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Confirm scrape (pre-start review + ETA) | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Privacy / demo mode | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Status strip + Auth/Config/Key health chips | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Plugins page (Load / Unload now) | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| History / filter presets / sticky columns / CSV | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Allow duplicates (+ Messages/Purchased keep-both before 3.18.0)¹ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅¹ | ✅¹ | ✅¹ | ✅¹ | ✅ | ✅ |
| Windows path backslashes in Config | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Scripts tab + preferred file extensions | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Crash diagnostics (`gui_crash_logs/`) | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| About dialog (sidebar `v…`) + global text size | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Duplicate column in content table | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Save/Reset Settings confirmation dialogs | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| TUI-style scrape summary with global totals | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Collapsible filter sidebar | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Update metadata options (Update / Check / Complete, mark locked, hashes) | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Download all purchased content (all creators, exclude list) | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Recover files lost to old filename collisions (`recover_collisions`) | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Clear one-time message when manual-mode CDM key files are missing | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Clean stop on SIGTERM; SIGUSR1 starts the next daemon run | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Docker `MODE=cli` (CLI daemon without the GUI) | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Login window DevTools off by default (`OFSCRAPER_GUI_WEBENGINE_DEBUG=1`) | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Check options (fetch fresh data, compare with files on disk) and Check messages filter | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Download speed limit that works (KB/s on the Config page) | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| "Network or server problem" and age-verification messages in Test Credentials | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Labels stop paging when nothing is new | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Non-blocking startup dependency popup | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Plugin system (JoyCaption, LLM, Live Monitor, Trial Links) | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| OnlyFans and Fansly tabs in one window, both scraping at once | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Fansly: Profile (avatar and banner), Timeline, Messages, Purchased and Walls; HLS/DASH videos | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Fansly check mode (compare with files on disk, cart) | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Fansly My lists and black lists (`-ul` or `-ml` / `--ml`, `-bl`; My Lists box) | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Docker: start both sites (`ONLYFANS_GUI_ARGS`, `FANSLY_GUI_ARGS`) | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Discord: site in the sender name, totals card, model avatars option | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Update now (download and apply a newer patch from the GUI) | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Warning when both sites share a temp folder | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| PostgreSQL database (Manage DBs → PostgreSQL, Install driver, import / export) | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| PostgreSQL creators tab (list, details, delete) | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Merge DBs renamed Manage DBs | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| About: Python version and how ofscraper was installed | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Discord webhook never written in full to a log | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| A rejected or uncheckable login ends the run with an error box | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Configuration saves apply at once; untouched values kept | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Testing installs (`--testing`): test control (MCP) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Failed** status after a run that stopped with an error | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ |
| Tools page (Check my setup, Check downloaded files, Rename to format, Move files, Find overwritten files, Past usernames) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ |
| Dry run (`--dry-run`) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ |
| Daemon: refresh the creator list before each run (`--refresh-users`) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ |
| Discord SUMMARY level (one message per run) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ |
| Unattended auto-start (Docker) logs config warnings instead of waiting on a dialog | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ |
| After action script runs from the GUI | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ |
| Fansly: scrape posts and messages by link (post links, post ids, `fansly.com/messages/...`) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅² | ✅ | ✅ | ✅ |
| .nfo files for Jellyfin, Kodi and Emby (`--nfo`, Configuration) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ |
| Tools: List creators I bought from (`--list-paid-creators`, OnlyFans) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ |
| Tools: Sync to Stash (`stash_sync`; settings, All creators, PostgreSQL) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ |
| Sync to Stash after each scrape (and daemon pass) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ |
| Download media in messages you sent (a checkbox) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ | ✅ |
| Download only the media in messages you sent (`--self-media-only`, a choice in Configuration) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| Block ads in images and blurred previews (Configuration) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| Tools: Scan downloads for ads (`scan_ads`) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| Tools: Import OF-DL history (`import_ofdl`, OnlyFans) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| Select Models: Restricted filter (`--restricted`) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| Live page: record livestreams without a browser (`--live-watch`, OnlyFans and Fansly; chat, VLC, Discord, download new / mark read) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| Authentication: Log in in a browser window (OF-Scraper's own login; saves OnlyFans' signing rule), OnlyFans and Fansly | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| Configuration: Careful mode, Scan in full every, Same File Name, Alert Script, One Log File per Run, Delete Logs After | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| Configuration: Creator Folders (`creator_options`: save location, folder and file format per creator) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| Configuration: Type Folders (`type_options`: save location, folder and file format per post area, media type or livestreams) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| Fansly: GUI repeat runs stop the timeline and messages where the last finished scan began (`FANSLY_FULL_SCAN_DAYS` applies) | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| Fansly: GUI repeat runs leave the walls out when the timeline has nothing new | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |

¹ From 3.18.0 the GUI uses OF-Scraper's own **Allow duplicates**: media in several posts downloads once for each post. The separate *Also keep Messages + Purchased copies* box is gone.

² On 3.18.2, post links and post ids only (from v550).
