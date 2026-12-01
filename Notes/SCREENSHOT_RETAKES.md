# OF-Scraper GUI: screenshot retakes after v531–v533

This is a follow-up to **`SCREENSHOT_SHOTLIST.md`**, which has the ground rules, setup, the two ways to take a picture (section 1b) and the full steps for every entry. Read that file first; this one only says **which pictures from `screenshots-v530/` must be taken again, why, and what has to look different now**. Entry numbers (A1, B21, C27, …) are the ones in `SCREENSHOT_SHOTLIST.md`.

The first round (`screenshots-v530/`, with its `REPORT.md`) found bugs that patches **v531** and **v532** fixed. **v533** (the current testing build) adds no visible changes: it keeps the OnlyFans tab from closing itself a few seconds after starting (see section 1). Many of the fixes change what the GUI looks like, so the pictures that show those places are out of date, and some pictures needed hand-blurring that the GUI now does itself.

---

## 1. Before you start

- **GUI patch v533 or later**, installed with `--testing`. Check **About → GUI patch** reads `20261130_gui_3_18_2_v533` (or later). If it's older, stop and ask for an update.
- Everything in `SCREENSHOT_SHOTLIST.md` section 1 still applies: Privacy mode **on**, no secrets, no explicit images, no testing tools in any picture, Verbose Log **off** in both tabs, Dark theme, text size 13, window maximized.
- **Keep the old pictures** that aren't listed here: they're still good (section 4).
- Put the new pictures in a new folder, **`screenshots-v533`**, with the same file names, plus a `REPORT.md` like last time (section 5 of the shot list). Say for each picture which way it was taken (A: test control, B: Snipping Tool).

- **If the OnlyFans tab closed itself** a few seconds after starting (it did on v532 on one PC): on v533 it stays open, and its log / console shows a line starting **"[GUI] the channel to the tab window ended while the window is still running"**. If you see that line, copy it whole into `REPORT.md` with the time (it names the threads and plugins running, which is what we need to find the cause), then carry on with the pictures. If the tab still closes by itself, stop and report it.

### What v531–v532 changed that you'll see

| Change | Where it shows |
|---|---|
| **Response Type filter** (left filter sidebar on the scraping page) now lists the types the table's rows have: Timeline, Messages, Profile, Pinned, Purchased, … on OnlyFans; Profile, Timeline, Messages, Purchased, Walls on Fansly. Before a scan it reads *"Shown when the table has rows"*. Before, it always showed the same six OnlyFans boxes (Pinned, Archived, Timeline, Stories, Highlights, Streams), also on Fansly | every picture with the filter sidebar |
| **Privacy mode hides the Text column** (post captions): it reads `[Hidden for Privacy]` | every picture of the table with the Text column |
| **Post Date** is now local time in every table (it was UTC in the scrape table) | table pictures (no visual check needed, just don't be surprised) |
| **Auth chip** turns orange (**Auth !**) after a run that couldn't use the login | status-failed |
| **Log panel**: no `[DEBUG]` lines and no tracebacks with Verbose Log off; no blank `[WARNING]` lines | every picture with the log panel |
| **About**: the tip text isn't cut off; **A− / A+** show as A− / A+ (they were ".") | About, Help |
| **Select Models**: no big empty gap above the list | every Select Models picture |
| **Welcome**: the plugins folder reads `[Hidden for Privacy]` | Welcome |
| **Fansly Authentication**: the user agent shows as dots and the *Saved in …* line reads `[Hidden for Privacy]` | Fansly-Auth |
| **Import Results** (OnlyFans): the profile path is hidden; on Windows no "(apt)" and no Linux tip | Import-Cookies-Done |
| **Manage DBs → PostgreSQL**: host, database, user and the server address in the status lines read `[Hidden for Privacy]` | ManageDBs-PostgreSQL, ManageDBs-PG-Creators |
| **Key Mode list**: *manual (recommended)* is highlighted in blue and readable | CDM |
| **Cart**: Add Selected skips downloaded rows; Select All says how many it added | confirm-downloads |
| **Discord**: no "Download error … coroutine ignored GeneratorExit" line | Discord |
| **Console**: no "[GUI crash diag]" lines at start | Start-GUI |
| **Daemon**: no "Waiting for post-scrape plugins…" when no plugins are installed | daemon-toolbar |
| **Test control screenshots** now work on Configuration → General, File Options and CDM (way A) | — |

---

## 2. Retake these (required)

Take them in this order; it follows the GUI page by page. For each: follow the entry's steps in `SCREENSHOT_SHOTLIST.md`, then check the **"Must look like now"** line below. **No hand-blurring is needed** for anything the table says the GUI now hides; if something the GUI should hide is still readable, don't blur it: write it down as a bug in the report and blur it for the picture.

| # | File | Entry | Why it's retaken | Must look like now |
|---|---|---|---|---|
| 1 | `About.png` | B1 | Tip text was cut off; A− / A+ showed as "."; the patch id must be v533 | Whole tip text visible to "…Reset restores the default."; buttons read **A−** and **A+**; GUI patch `…_v533` (or later) |
| 2 | `Help.png` | C4 | A− / A+ in the toolbar showed as blank buttons | Toolbar: Jump to…, Text size, **A−**, size box, **A+**, Reset |
| 3 | `Welcome.png` | C3 | Plugins path was readable (hand-blurred) | *Plugins folder: [Hidden for Privacy]* |
| 4 | `CDM.png` | B12 | *manual (recommended)* was unreadable | List open; *manual (recommended)* in a blue band, readable; the three *(currently not working)* below. Way A works here now; way B is fine too (the open list is a popup, so way B is safer) |
| 5 | `Fansly-Auth.png` | B11 | Auth file path readable, user agent unmasked | User agent as dots; *Saved in [Hidden for Privacy]* under the status line |
| 6 | `Import-Cookies-Done.png` | C7 | Zen profile path readable; "Zen Browser (apt)" and a Linux tip on Windows | *Profile source: Zen Browser* (no "(apt)"), path line `[Hidden for Privacy]`, no "Tip: leave the browser open … Linux" line. Way B (Authentication page). Same caution as last time about importing (C6/C7 notes) |
| 7 | `ManageDBs-PostgreSQL.png` | A4 | Host / database / user / address readable (hand-blurred) | Host, Database, User read `[Hidden for Privacy]` (the fields are read-only while hidden); status line *This window uses PostgreSQL at [Hidden for Privacy]*; password dots |
| 8 | `ManageDBs-PG-Creators.png` | A5 | Address readable in the header line | *OnlyFans creators in PostgreSQL at [Hidden for Privacy].*; names and IDs hidden as before |
| 9 | `Select-Models.png` | C25 | Large gap above the list | Title, the one line under it, then the search box and list straight after (no empty band) |
| 10 | `Privacy-On.png` | C2 | Same gap | As 9, Privacy on |
| 11 | `Privacy-Off.png` | C1 | Same gap | As 9, Privacy **off** only for this picture, then on again at once. Blur the whole list again (real names) |
| 12 | `models-hidden-search.png` | B20 | Same gap; the dialog was pasted in | Way **B** (the dialog over the window, with its title bar). No gap |
| 13 | `dry-run-report.png` | A2 | Response Type filter; the dialog was pasted in | Way **B**. Filter sidebar's Response Type shows the rows' types (Timeline, …). Log: no DEBUG lines |
| 14 | `status-failed.png` | A3 | Auth chip stayed green; traceback in the log | Red **Failed** badge, **Auth !** chip in orange (hover it: "The last run couldn't use the login: …"), the error box, and **no traceback** in the log panel. Response Type reads *Shown when the table has rows* (nothing scanned) |
| 15 | `Scraping-Page-OnlyFans.png` | B21 | Response Type filter | Daemon run, Cancel + Stop Daemon, dot on the tab, Response Type lists the rows' types. Blur Post ID / Media ID and the log as before |
| 16 | `Scraping-Page-Fansly.png` | B22 | Response Type filter, **and** last time it was taken after a run, not during a daemon run | **During a daemon run** on the Fansly tab: Cancel + Stop Daemon in the toolbar, **●** on the Fansly tab, Running in the strip. Response Type lists Fansly's types (e.g. Profile, Timeline, Messages, Walls), not Pinned / Archived / Stories / Highlights / Streams. No DEBUG lines in the log |
| 17 | `cancelling.png` | B24 | Response Type filter; captions in the Text column were readable (hand-blurred) | Text column `[Hidden for Privacy]`; Cancelling… state as before |
| 18 | `Duplicate-Column.png` | C26 | Response Type filter | Duplicate rows in orange as before; Response Type lists the rows' types (Timeline, Messages, …) |
| 19 | `Sticky-Columns.png` | C27 | Captions (explicit, naming people) were readable in the Text column | Text column `[Hidden for Privacy]`. Number / Download Cart pinned while scrolled right |
| 20 | `PostID-Links.png` | C29 | Same captions readable | Text column `[Hidden for Privacy]`; tooltip "Open this post on OnlyFans" |
| 21 | `Export-CSV.png` | C30 | Same captions behind the save dialog | Text column `[Hidden for Privacy]` behind the dialog; user name in the dialog's path bar still needs blurring (Windows' own dialog) |
| 22 | `History.png` | C28 | Response Type filter behind; the dialog was pasted in | Way **B** |
| 23 | `Check-Mode-Table-Locked-OnlyFans.png` | B25 | Response Type filter | Cart: 3 items, [added] / [downloaded] / Locked rows, Response Type lists the check's types |
| 24 | `Check-Mode-Table-Locked-Fansly.png` | B26 | Response Type filter; last time **Cart: 0 items** (no not-downloaded rows) | Needs a Fansly creator with some media **not** downloaded (tick *Compare with files on disk* after moving one file out of the folder temporarily, or use a creator not fully downloaded), so three rows can be **[added]**. Put any moved file back afterwards. If that's not possible, take it as before and say so |
| 25 | `confirm-downloads.png` | B23 | A downloaded row went into the cart; the dialog was pasted in | Way **B**. Use the cart's **Select All** button (not Ctrl+A + Add Selected): the status line says *Added N row(s) to cart*; no `[downloaded]` row shows `[added]`. Cancel the dialog; nothing downloads |
| 26 | `Confirm-Scrape.png` | C35 | Triggered by daemon mode, not 2 creators / Rescrape; the dialog was pasted in | Way **B**. Start a normal scrape with **two creators** (daemon off) so the *Review this scrape before starting* dialog opens; then Cancel |
| 27 | `daemon-toolbar.png` | B28 | Status read "Waiting for post-scrape plugins…" with no plugins | Between runs: *Daemon waiting…*, Stop Daemon, *Next run in mm:ss*; footer status no longer mentions plugins (if a plugin is loaded it may, so unload Live Stream Monitor first or take it with no plugins) |
| 28 | `FFmpeg-OnlyFans.png` | B8 | Privacy was **off**; the delete options were ticked behind the dialog | Privacy **on** (check after the restart, see note below), and on the Areas page behind the dialog **Delete model DB** / **Delete downloaded files** / **Rescrape everything** unticked (untick them for the session; don't press Save Settings). Put the FFmpeg path back afterwards |
| 29 | `FFmpeg-Fansly.png` | B9 | Privacy was off | Privacy **on**. Put the FFmpeg path back afterwards |
| 30 | `Start-GUI.png` | B3 | "[GUI crash diag]" lines in the console | Console shows `ofscraper --gui` and the *[GUI] starting OnlyFans …* line only; no crash-diag lines, no *[Developer]* line (turn test control off for this one, as the shot list says) |
| 31 | `Discord.png` | B29 | "[GUI] Download error … coroutine ignored GeneratorExit" in the run's messages | A normal run at Discord level LOW with at least one new file. No "Download error" line. Blur the creator name as before. If the GeneratorExit line still appears in Discord, that's a bug: note the time |
| 32 | `patch-success.png` | B2 | Shows patch v530 | Run with `--testing`, patch id v533 (or later); crop out or cover the `--testing` and *Developer tools: installed* lines as before. Take it **at** the *Launch OF-Scraper GUI now?* question, then answer no |

**Privacy after a restart (bug #17 last time):** after every GUI restart in this round (FFmpeg pictures, Start-GUI), check the sidebar still reads **Privacy: On** in **both** tabs *before* taking anything. If it reads Off, write down the time, which tab, and what you did just before the restart (this is the bug we're still looking for), then turn it on and go on.

---

## 3. Optional

| File | Entry | Why | Notes |
|---|---|---|---|
| `docker-novnc.png` | B31 | Response Type filter in the sidebar; the container must be rebuilt with v533 | Only if the maintainer's Docker setup is rebuilt with v533; otherwise keep the old one |
| `Trial-Link-Scanner.png` | (C table, last row) | Skipped last time | Only if the Trial Link Scanner plugin is installed and has results |

---

## 4. Keep (no retake)

These pictures from `screenshots-v530/` don't show anything v531–v532 changed:

`Tools-Page.png`, `Theme-Dark-OnlyFans.png`, `Theme-Light-OnlyFans.png`, `Theme-Dark-Fansly.png`, `Theme-Light-Fansly.png`, `OnlyFans-Auth.png`, `Fansly-Config-Advanced.png`, `DRM-Key-Creation.png`, `DRM-Key-Cleanup.png`, `DRM-Key-Finished.png`, `DRM-Key-Config-Updated.png`, `DRM-Key-Cleanup-Done.png`, `Select-Action-OnlyFans.png`, `Select-Action-Fansly.png`, `action-update-metadata.png`, `action-purchased.png`, `check-options.png`, `daemon-options.png`, `Fansly-Plugins.png`, `live-stream-monitor.png`, `Import-Cookies-Dropdown.png`, `Import-Cookies-Loading.png`, `Login-System-Browser.png`, `Login-System-Browser-Captured.png`, `Login-System-Browser-Imported.png`, `Login-App-Browser.png`, `Config-General.png`, `Config-File-Options.png`, `Config-Download.png`, `Config-Scripts.png`, `Config-Performance.png`, `Config-Content.png`, `OnlyFans-Config-Advanced.png`, `Config-Response-Type.png`, `Profile-Manager.png`, `Merge-DBs.png`, `Manual-URL-Action.png`, `Manual-URL-Input.png`, `Cancel.png`, `Status-Before.png`, `Status-During.png`, `Status-Finished.png`, `Plugins-Page.png`, `Plugin-Loaded.png`.

Notes on a few of them:

- `action-purchased.png` was a pasted dialog; it's a list on the page, not a separate window, so it's fine as it is.
- `Theme-Light-OnlyFans.png` shows the daemon interval as 2.0 minutes (left over from a run). Fine for the docs; retake only if you're on that page anyway.
- `live-stream-monitor.png` shows the plugin's contradictory terminal messages (a plugin bug, separate from the GUI patch). Keep it.

---

## 5. Checks while you're there (report, don't fix)

These are things v531–v532 changed that the pictures above don't fully show. Please try them while taking the pictures and note the result in `REPORT.md`:

1. **Response Type filter:** on a scraping table with Timeline and Messages rows, untick **Messages** → only Messages rows disappear; tick it again → they come back. Before, unticking any box hid every Messages row whatever it was.
2. **Cart:** Ctrl+A in a check table, then **Add Selected**: rows already `[downloaded]` stay `[downloaded]`. Then **Remove Selected**: the added rows go back to `[]`, downloaded rows still read `[downloaded]`.
3. **Check mode Review:** after a daemon run, untick daemon mode and start **Check posts**: the *Review* dialog must **not** list "Daemon every … min", a date filter, or any Delete option.
4. **Fansly Review:** a Fansly scrape's *Review* dialog lists **Walls**, not Labels.
5. **Post Date:** the same post shows the same date and time in the scrape table and in a Check posts table.
6. **Privacy after restart** (section 2 note).
7. **Test control screenshot** (way A) of Configuration → General and → File Options: it works now (it was refused before).

---

## 6. Send back

Folder **`screenshots-v533`** with the retaken pictures (same names) and `REPORT.md`: one row per picture (file, done / skipped, size, tab, way A / B, what's blurred, differences or problems), the section 5 results, and anything that looked like a bug with its time. Zip it and share it.
