# OF-Scraper GUI: screenshot shot list (3.18.2, patch v530)

This file is a brief for an assistant (or a person) on a **Windows** computer. It lists every screenshot the OF-Scraper GUI docs use, says which ones need to be taken again and exactly how to take each one. The finished pictures go back to the maintainer, who puts them into the docs.

Work through it in order. Don't change any setting that this file doesn't ask you to change, and put every setting back when you're done.

---

## 1. Ground rules (read first)

### Safety and privacy: these are not optional

1. **Turn on Privacy mode** (bottom of the left sidebar) before every GUI screenshot, unless the entry says otherwise. It hides logins, paths, the webhook and creator names.
2. **Never show a secret**, even partly: no cookies (`sess`, `auth_id`, `auth_uid`, `x-bc`), no Fansly token, no Discord webhook address, no passwords (PostgreSQL included), no email address, no CDM key file contents. If one is on screen, don't take the picture; fix the screen first.
3. **Don't open or read** `auth.json`, `fansly_auth.json`, `postgresql.env`, the `discord` value in `config.json`, or the CDM key files. You never need them for these pictures.
4. **No explicit images.** The content is adult content. Keep **Show Avatars** off on Select Models, keep thumbnails and media previews out of the picture, and don't open any media. If an explicit picture appears anywhere in a shot (an avatar, a Discord preview, a live stream frame), blur it or don't use the shot.
5. **Blur anything identifying that Privacy mode doesn't hide**: post IDs and media IDs in tables, the log panel when it shows creator names or IDs, creator names in Discord, and the PC's user name in paths (e.g. `C:\Users\<name>`). Use the blur script in section 4. Blur heavily: it must not be readable.
6. **Don't run anything that changes data** beyond what an entry asks for. In particular: never press **Apply** / **Mark … / Rename the files / Move the files** on the Tools page, never **Delete selected creators**, never **Delete model DB** or **Delete downloaded files**, never **Clear** on an Authentication page, and never **Use user_data.db files again** on the PostgreSQL tab.
7. If something looks wrong in the GUI (an error box, a crash, a wrong number), **stop and write it down** in the report (section 5) rather than working around it. That's a bug report, and it's useful.
8. **No testing tools in any picture.** This PC has a *testing* install (`--testing`), which adds things normal users never see: the **Test control** button at the top right beside the tabs, and a **Test control: …** button in each tab's sidebar (above the version button). These pictures go into the public docs, so **neither button may appear in any picture**. Section 1b says how to keep them out. Before saving any picture, look for the words "Test control" anywhere in it; if they're there, take it again.

### Setup

- **GUI version:** OF-Scraper **3.18.2** with GUI patch **v530** or later (testing branch, installed with `--testing`). Check: click the version button at the bottom of the sidebar; **About** must say `GUI patch 20261130_gui_3_18_2_v530` (or later). If it's older, stop and ask for an update first: older patches can't keep the testing buttons out of pictures.
- Start the GUI with `ofscraper --gui` in PowerShell.
- **Both tabs** (OnlyFans and Fansly) must be started for most shots: click **Start Fansly** / **Start OnlyFans** in the other tab.
- **Theme: Dark**, unless the entry says Light. **Text size: 13** (the default; About → Reset).
- **Window: maximized** on the main monitor. The existing pictures are 2560 × 1440; use that resolution if the monitor has it, with Windows display scaling at 100%. If not, use the monitor's own resolution and note it in the report.
- Turn **Verbose Log** off in **both** tabs (the sidebar button must read *Verbose Log: Off*).
- The left sidebar must show, in this order: ⚡ Scraper, 🔑 Authentication, ⚙️ Configuration, 🔒 DRM Key Creation (OnlyFans tab only), 👥 Profiles, 🗄️ Manage DBs, 🧰 Tools, 🧩 Plugins, 📖 Help / README, then any plugin pages (e.g. 📺 Live Monitor). At the bottom: the theme button, *Verbose Log: Off*, *Privacy: On* and the version button, **and nothing else** (no *Test control* button: see section 1b). (Most old pictures still show "Merge DBs" and no Tools, which is why they need taking again.)
- For scrapes, pick **one small creator** you're subscribed to (a few dozen posts), and on the Areas page set **Post Date Range → After** to a recent date so runs are short. Use the same creator throughout. On Fansly, the same: one small creator.

### Taking the picture

- **Full window:** maximize the GUI, then `Win + Shift + S` → **Window** mode → click the GUI window → open the notification and **Save as** PNG. (Or PowerShell: see section 4.) Or use test control's `screenshot` (section 1b).
- **Dialog only:** same, but click the dialog window.
- **Region:** `Win + Shift + S` → **Rectangle** mode, drag around the part named in the entry.
- Save as **PNG**, with **exactly the file name** given in the entry (case matters).
- Put all files in one folder, `screenshots-v530`, together with the report (section 5).

### 1b. Keeping the testing tools out of the pictures

There are two ways to take a picture. Use whichever fits the entry; both keep the testing buttons out.

**A. Through test control (recommended for full-window pictures).** If you (the assistant) are connected to the GUI's test control server (`ofscraper-gui`, port 8764):

- One server controls the whole window. Use `list_tabs` to see which sites are started, `start_site` to start one, and `switch_tab` (or the `site` argument) to choose the tab. Every tool takes `site: "onlyfans"` or `"fansly"`; without it, it acts on the tab that is showing.
- `screenshot` with `site` and **`max_width: 3840`** (so the picture keeps its full size) gives the **whole window with its tab bar**, so the picture shows which tab it is. Its text says so too ("Tab showing: Fansly"): check it matches the entry's **Tab**.
- These pictures **always leave the Test control buttons out**, by themselves. Nothing to set.
- Screenshots must be allowed in the Test control panel (**Allow screenshots of this window**). Ask the person to tick it if `screenshot` says they're turned off; don't change it yourself.
- Limits: there's **no picture while a tab shows its Authentication page** (it's refused, to keep logins out), so entries B10, B11 and C5–C11 are taken with way B. A **dialog** comes back as a *second* picture on its own, not on top of the window: for entries whose picture must show a dialog over the window (B8–B9, B20, B23, A3, C35), use way B. Pictures of other programs (PowerShell, Discord, a browser) are way B too.
- Don't use test control to change settings that the entries don't ask for, and never for Like / Unlike.

**B. With the Snipping Tool (or PowerShell).** Before the first picture taken this way:

1. Click the **Test control** button at the top right, beside the tabs (or press **Ctrl+Alt+T** in the GUI if it's already hidden).
2. Tick **Hide the Test control buttons (Ctrl+Alt+T opens this panel)** and click **Save**. Leave everything else in the panel as it is.
3. Check: the top-right button and the *Test control: …* button in **both** tabs' sidebars are gone. Test control itself keeps working.

When all pictures are done, put it back the way it was: **Ctrl+Alt+T** → untick **Hide the Test control buttons** → **Save**.

---

## 2. Summary of what's needed

| Group | What | How many |
|---|---|---|
| **A. New** | Pictures for features the docs describe but have no picture of yet | 3 required, 2 optional |
| **B. Retake** | Local pictures (`docs/images/…`) that show an older version (3.17.1, "Merge DBs" in the sidebar, missing options) | 30 |
| **C. Replace** | Old pictures hosted on GitHub (`user-attachments`), taken before the Fansly tab existed. Each becomes a local file | 37 |
| **D. Keep** | Already current; nothing to do | 3 |

Do group **A** first, then **B**, then **C**. In each group the entries are in the order of the docs, so you go through the GUI page by page.

If you run short of time, A and B matter most. In C, the ones marked **(low)** can wait.

---

## 3. The shots

Each entry has:

- **File**: the name to save it as
- **Used in**: the doc and section (so you know what it illustrates)
- **Tab**: OnlyFans, Fansly or either
- **Steps**: how to get the screen into the right state
- **Must show**: check these before you save
- **Hide**: what to blur or keep out
- **Crop**: full window, dialog or region
- **Alt text** (proposed): what the maintainer will write under it. If your picture differs, say how in the report

---

### Group A: new pictures

#### A1. `Tools-Page.png` (required)

- **Used in:** GUI guide → Tools
- **Tab:** OnlyFans
- **Steps:**
  1. Sidebar → **🧰 Tools**.
  2. Tool: **Check my setup**. Leave **Also test the login with the site** unticked.
  3. Press **Run** and wait until the output stops (a few seconds).
- **Must show:** the page title **Tools**, the intro sentence, the **Tool** list with *Check my setup*, its description, the **Also test the login** box, **Run** and **Cancel**, and the **Output** box with the command line (`$ python -m ofscraper doctor --site onlyfans …`) and the PASS / WARN / FAIL / SKIP rows. The sidebar with 🧰 Tools highlighted.
- **Hide:** the user name inside paths in the output (`C:\Users\<name>\…`). Blur it. Check the output for anything else personal.
- **Crop:** full window.
- **Alt text:** "The Tools page on the OnlyFans tab: the Tool list with Check my setup chosen, its description, Also test the login with the site, the Run and Cancel buttons, and the Check my setup report in the Output box with PASS, WARN and SKIP rows"

#### A2. `dry-run-report.png` (required)

- **Used in:** GUI guide → Select Content Areas & Filters → Dry run
- **Tab:** OnlyFans
- **Steps:**
  1. Scraper → **New Scrape** if needed → **Download content from a user** → Next.
  2. On the Areas page: tick **Timeline** only (untick the rest), **Post Date Range → After** about two weeks ago, and under **Advanced Scrape Options** tick **Dry run**. Daemon mode must be off.
  3. Pick your test creator → Next → **Start Scraping >>** (confirm if asked).
  4. When the run ends, the **Dry run** window opens. If it says 0 files, set the date earlier (or pick a creator with media you haven't downloaded) and try again: the picture is better with a few files listed.
- **Must show:** the **Dry run** window: "a download would attempt N files", the per-area counts and a few example paths, and the **Show Details** button. The GUI behind it is fine.
- **Hide:** creator names and the user name in the example paths. Blur them.
- **Crop:** the dialog, or the dialog plus a little of the window behind it.
- **After:** untick **Dry run** (or press **New Scrape**, which unticks it). Nothing was downloaded; that's expected.
- **Alt text:** "The Dry run window after a dry run of one creator: how many files a download would attempt, per area, with a few example paths, and the Show Details button"

#### A3. `status-failed.png` (required)

- **Used in:** GUI guide → Scraping page → Status strip and health chips
- **Tab:** Fansly (OnlyFans works too)
- **Steps:**
  1. Set up a normal scrape of your test creator (Timeline, recent date), daemon mode **off**, but don't start it yet.
  2. **Disconnect the internet** (turn Wi-Fi off or unplug the cable).
  3. **Start Scraping >>**. Within a few seconds an error box says it couldn't check the auth / couldn't reach the site, and the status strip turns red.
  4. Take the picture with the error box still open.
  5. Reconnect the internet, close the error box.
- **Must show:** the red **Failed** badge in the status strip at the bottom, the status text *Scrape failed — see the error message and the log*, and the error box.
- **Hide:** the log panel if it shows the creator name.
- **Crop:** full window.
- **Alt text:** "The status strip after a run that couldn't reach the site: a red Failed badge and Scrape failed — see the error message and the log, with the error box above"

#### A4. `ManageDBs-PostgreSQL.png` (optional, only if this PC uses PostgreSQL)

- **Used in:** GUI guide → Manage Databases → PostgreSQL (new picture)
- **Tab:** OnlyFans
- **Steps:** Sidebar → **🗄️ Manage DBs** → **PostgreSQL** tab. Don't press any buttons.
- **Must show:** the status line ("This window uses PostgreSQL at …" or "uses user_data.db files"), the connection fields, **Test connection**, **Save and use PostgreSQL**, the import area with **Preview import** / **Import**, **Export**, **Use user_data.db files again**.
- **Hide:** host, user, password, the database address in the status line. Privacy mode should already hide them; blur anything it doesn't.
- **Crop:** full window.
- **Alt text:** "Manage DBs → PostgreSQL on the OnlyFans tab: the status line, connection details (hidden), Test connection and Save and use PostgreSQL, the import folder with Preview import and Import, Export, and Use user_data.db files again"

#### A5. `ManageDBs-PG-Creators.png` (optional, only if this PC uses PostgreSQL)

- **Used in:** GUI guide → Manage Databases → PostgreSQL creators (new picture)
- **Tab:** OnlyFans
- **Steps:** Manage DBs → **PostgreSQL creators** → **OnlyFans** → **Refresh**. Click one creator row so its details show below. **Do not** press Delete.
- **Must show:** the table with its columns (Creator, ID, Media, Downloaded, Not downloaded, Size, Posts, Messages, Stories, Other, Newest post, Last seen), the filter box, the details of the selected creator, **Delete selected creators…** (not pressed).
- **Hide:** Privacy mode hides names and IDs; check it does.
- **Crop:** full window.
- **Alt text:** "Manage DBs → PostgreSQL creators: every OnlyFans creator in the database with media, downloaded and not downloaded counts, size, posts, messages, newest post and last seen (names hidden by Privacy mode), and one creator's usernames and media by area below"

---

### Group B: retake (local pictures that are out of date)

#### B1. `About.png`

- **Used in:** GUI guide → About & text size
- **Tab:** either
- **Steps:** click the version button at the bottom of the sidebar. In About, press **Check for updates** and wait for the status line. **Include testing builds** ticked (as on this PC).
- **Must show:** App version **3.18.2**, GUI patch **20261130_gui_3_18_2_v530** (or the later one installed), Operating system, **Python**, **Installed with**, FFmpeg and FFprobe, the Updates line, Text size controls, Include testing builds, Check for updates, Open Help / Discord / Close.
- **Hide:** the user name in the FFmpeg / FFprobe paths.
- **Crop:** the About window only (it was 502 × 472 before; whatever its size is now is fine).
- **Alt text:** "About OF-Scraper: app version 3.18.2, GUI patch 20261130_gui_3_18_2_v530, operating system, Python and how ofscraper was installed, FFmpeg and FFprobe, Updates status, Text size controls, Include testing builds ticked, Check for updates, and Open Help / Discord / Close"

#### B2. `patch-success.png`

- **Used in:** README → Quick start, Install → After patching
- **Tab:** — (PowerShell)
- **Steps:** this needs the patch script run in PowerShell, so only take it when the maintainer has a new patch for this PC anyway, or run `python patch_ofscraper_3.18.2_gui.py --testing` again (it re-applies the same patch with a fresh backup; it doesn't change settings). **Always add `--testing`**: without it, the patch removes the testing tools from this PC. At the end it asks whether to start the GUI: take the picture **at that question**, then answer **no**.
- **Must show:** ofscraper 3.18.2 found, the install method, GUI dependencies, "Patch applied successfully", the backup path, the patch id (v530 or later), the start question.
- **Hide:** the user name in paths, and the testing lines: `--testing` on the command line and the line **"Developer tools: installed (… files, --testing)"**. Crop them out if they're at the top or bottom; otherwise cover them with a box the colour of the console background (not a blur: it must look like they were never there), and say so in the report.
- **Crop:** the PowerShell window, trimmed to the script's output.
- **Alt text:** "patch_ofscraper_3.18.2_gui.py on Windows: ofscraper 3.18.2 found, GUI dependencies already installed, patch v530 applied with a backup, Patch applied successfully. and the offer to launch the GUI"

#### B3. `Start-GUI.png`

- **Used in:** README → Quick start
- **Steps:**
  1. Test control writes a line to the console when it starts (*[Developer] test control (MCP) is on …*). Turn it off for this picture: **Ctrl+Alt+T** → untick **Allow test control while the GUI runs** → **Save**. (If you, the assistant, are using test control, this disconnects you: the person takes this picture.)
  2. Close the GUI. In PowerShell run `ofscraper --gui` and take the picture while the window shows **Starting OnlyFans…** (it's quick: be ready).
  3. Check the picture: no *Developer* / *Test control* line in the console, no Test control button in the window.
  4. Turn test control back on: **Ctrl+Alt+T** → tick **Allow test control while the GUI runs** → **Save**.
- **Must show:** the PowerShell line `ofscraper --gui`, the console lines about the OnlyFans tab starting, and the new window with OnlyFans and Fansly tabs.
- **Hide:** user name in paths.
- **Crop:** the whole screen or both windows.
- **Alt text:** "ofscraper --gui in PowerShell: the OF-Scraper window opens with OnlyFans and Fansly tabs and shows Starting OnlyFans… while the console logs the OnlyFans tab starting"

#### B4–B7. Theme pictures: `Theme-Dark-OnlyFans.png`, `Theme-Light-OnlyFans.png`, `Theme-Dark-Fansly.png`, `Theme-Light-Fansly.png`

- **Used in:** GUI guide → Theme, and → Select Content Areas & Filters (the Dark ones); README → What it adds (Light OnlyFans)
- **Steps (each tab):**
  1. Scraper → **Download content from a user** → Next, so the **Select Content Areas & Filters** page shows.
  2. Leave the default areas ticked (OnlyFans: all; Fansly: Profile, Timeline, Messages, Purchased, Walls). Scroll to the top.
  3. Take the Dark picture. Then click the theme button at the bottom of the sidebar (**Light Mode**) and take the Light picture. Switch back to Dark.
- **Must show:** the content areas, media types, Additional Options (with **Include Post Text**), Advanced Scrape Options (with **Dry run**), Daemon Mode, and **Next: Select Models** bottom right. The sidebar with 🧰 Tools. The theme button reading **Light Mode** (in Dark) or **Dark Mode** (in Light).
- **Hide:** nothing usually; the username filter should be empty.
- **Crop:** full window.
- **Alt text:**
  - Dark OnlyFans: "Select Content Areas & Filters on the OnlyFans tab in Dark mode: content areas (Profile, Timeline, Pinned, Archived, Highlights, Stories, Messages, Purchased, Streams, Labels), media types, post text, additional, advanced (with Dry run) and daemon options; the sidebar button reads Light Mode"
  - Light OnlyFans: "The same page in Light mode; the sidebar button reads Dark Mode"
  - Dark Fansly: "Select Content Areas & Filters on the Fansly tab in Dark mode: Profile, Timeline, Messages, Purchased and Walls"
  - Light Fansly: "The Fansly tab in Light mode"

#### B8–B9. `FFmpeg-OnlyFans.png`, `FFmpeg-Fansly.png`

- **Used in:** GUI guide → Startup dependency check
- **Steps:** this dialog appears at start-up when the FFmpeg path is missing. To get it **without losing your setting**:
  1. Configuration → Download → copy the current **FFmpeg Path** into Notepad (it's hidden by Privacy mode: turn Privacy off just for this, then back on).
  2. Empty the field, **Save**.
  3. Close and start the GUI again; go to the Areas page (Scraper → Download → Next). The dialog appears.
  4. Take the picture on each tab.
  5. **Put the FFmpeg path back** on both tabs and Save. Check the **Config** chip in the status strip turns green again.
- **Must show:** "Missing configuration paths", FFmpeg path missing, the FFmpeg 7.1.1 download link, **Open Config → Download (FFmpeg)**, Close. On the OnlyFans tab, CDM keys only if they're also missing (they shouldn't be).
- **Crop:** full window (the Areas page behind the dialog).
- **Alt text:** "Missing configuration paths dialog on the OnlyFans tab over the Areas page: FFmpeg path missing, with the FFmpeg 7.1.1 download link, Open Config → Download (FFmpeg) and Close" / "The same dialog on the Fansly tab; Fansly only checks FFmpeg (no CDM keys)"
- **Skip this pair** if it can't be done safely; say so in the report.

#### B10. `OnlyFans-Auth.png`

- **Used in:** GUI guide → Authentication
- **Tab:** OnlyFans
- **Steps:** Sidebar → 🔑 Authentication. **Privacy mode on.** Don't click anything except to scroll.
- **Must show:** Credentials (all masked), Import Cookies from Local Browser (browser list, **Import Cookies**), Login in Browser (System / App), Still having issues?, and **Open auth.json / Reload / Test Credentials / Save**.
- **Hide:** confirm every credential box shows the masked text. If any value is readable, stop.
- **Crop:** full window.
- **Alt text:** "Authentication on the OnlyFans tab (Privacy mode on, every credential masked): Credentials (sess, auth_id, auth_uid, user agent, x-bc), Import Cookies from Local Browser with Select Browser and Import Cookies, Login in Browser with Login in System Browser and Login in App Browser, Still having issues?, and Open auth.json / Reload / Test Credentials / Save"

#### B11. `Fansly-Auth.png`

- **Used in:** GUI guide → Fansly authentication
- **Tab:** Fansly
- **Steps:** Sidebar → 🔑 Authentication. Privacy on. Don't click Clear.
- **Must show:** Authorization token (masked), User agent, Check key; **Log in with browser**, **Save & Test**, **Save**, **Reload**, **Clear**, **Open fansly_auth.json**, **Open folder**; Import from a browser on this computer, the browser list, **Import from browser**; the status line.
- **Crop:** the page area (the old one was a wide strip, 2560 × 580); full window is fine too.
- **Alt text:** "Fansly Authentication (Privacy mode on, token masked): Authorization token, User agent and optional Check key; Log in with browser, Save & Test, Save, Reload, Clear, Open fansly_auth.json and Open folder; Import from a browser on this computer with a browser list and Import from browser"

#### B12. `CDM.png`

- **Used in:** GUI guide → Configuration (CDM)
- **Tab:** OnlyFans
- **Steps:** Configuration → **CDM** tab. Click the **Key Mode** list so it opens. Don't pick anything else (press Esc after the picture).
- **Must show:** the open list with **manual (recommended)** first and cdrm / cdrm2 / keydb marked *(currently not working)*; Client ID File and Private Key File hidden by Privacy mode.
- **Crop:** region: the CDM settings strip (the old one was 2560 × 420).
- **Alt text:** "Configuration → CDM with the Key Mode list open: manual (recommended) first, then cdrm, cdrm2 and keydb marked (currently not working); Client ID File and Private Key File show [Hidden for Privacy]"

#### B13. `Fansly-Config-Advanced.png`

- **Used in:** GUI guide → Configuration (Advanced)
- **Tab:** Fansly
- **Steps:** Configuration → **Advanced**. Scroll to the top.
- **Must show:** the Fansly Advanced rows (Media Host Suffixes, Cache Mode, Download Bars, Sanitize Text, hash handling, Temp Directory hidden by Privacy, Infinite Loop, Default User List, Default Black List, SSL Verify, Env Files); the OnlyFans-only rows absent.
- **Crop:** full window.
- **Alt text:** "Configuration → Advanced on the Fansly tab: the OnlyFans-only request-signing rows are hidden, leaving Media Host Suffixes, Cache Mode, Download Bars, Sanitize Text, hash handling, Temp Directory (hidden by Privacy mode), Infinite Loop, Default User List, Default Black List, SSL Verify and Env Files"

#### B14. `DRM-Key-Creation.png` (low)

- **Used in:** GUI guide → DRM Key Creation
- **Tab:** OnlyFans
- **Steps:** Sidebar → 🔒 DRM Key Creation. **Don't** generate keys (it takes up to 90 minutes and changes the key files). Just take the page as it is.
- **Must show:** the Generate Keys button, the console area, Requirements & Information.
- **Hide:** paths with the user name.
- **Crop:** full window.
- **Alt text:** "DRM Key Creation on the OnlyFans tab: the Generate Keys button and the console at the top, Requirements & Information below"
- **Note:** the old picture shows a finished run. Say in the report that this one is the page before a run.

#### B15–B16. `Select-Action-OnlyFans.png`, `Select-Action-Fansly.png`

- **Used in:** GUI guide → Select Action; README top (OnlyFans)
- **Steps:** Scraper → **New Scrape** if needed, so **Select Action** shows. **Download content from a user** selected, the User Lists / My Lists box empty.
- **Must show:** OnlyFans: Download (with User Lists), like/unlike, download + like/unlike, scrape by URL, Update metadata, Download all purchased content, the Check Modes. Fansly: Download with My Lists and the Check Modes (posts, messages, paid). The sidebar with 🧰 Tools.
- **Crop:** full window.
- **Alt text:** "Select Action on the OnlyFans tab (3.18.2): Download content from a user (with the User Lists box), like/unlike, download + like/unlike, scrape by URL, Update metadata, Download all purchased content, and the Check Modes" / "Select Action on the Fansly tab: Download content from a user with the My Lists box (lists you made on Fansly), and the Check Modes for timeline/walls posts, messages and paid content; the OnlyFans-only actions are hidden"

#### B17. `action-update-metadata.png`

- **Used in:** GUI guide → Update metadata
- **Tab:** OnlyFans
- **Steps:** Select Action → **Update metadata**. Don't press Next.
- **Must show:** Metadata mode (Update (recommended), Check, Complete), **Mark unmatched media as locked**, **Check file hashes this run**.
- **Crop:** full window.
- **Alt text:** "Select Action with Update metadata chosen: Metadata mode Update (recommended), Check or Complete, plus Mark unmatched media as locked and Check file hashes this run (slower)"

#### B18. `action-purchased.png`

- **Used in:** GUI guide → Download all purchased content
- **Tab:** OnlyFans
- **Steps:** Select Action → **Download all purchased content (all creators)** → press **Pick…** so the list opens. Don't press Next. Close the list after the picture.
- **Must show:** Exclude creators box, **Pick…**, media types, the open Pick list with every name hidden by Privacy mode.
- **Crop:** full window.
- **Alt text:** "Select Action with Download all purchased content chosen: Exclude creators box, Pick… button and media types, with the Pick… list open (Privacy mode on, every creator shown as Hidden for Privacy)"

#### B19. `check-options.png`

- **Used in:** GUI guide → Check options
- **Tab:** OnlyFans
- **Steps:** Select Action → **Check messages**. Don't press Next.
- **Must show:** the message filter (Paid / PPV only, Free messages only, All) and the Check options (**Fetch fresh data from OnlyFans**, **Compare with files on disk**).
- **Crop:** full window.
- **Alt text:** "Select Action with Check messages chosen: the message filter (Paid / PPV only, Free messages only, All) and the Check options, Fetch fresh data from OnlyFans and Compare with files on disk"

#### B20. `models-hidden-search.png`

- **Used in:** GUI guide → Select Models
- **Tab:** OnlyFans
- **Steps:**
  1. Scraper → Download → Next → wait for models → **Next: Select Models**.
  2. Tick three creators. Type in the search box so that one of the three is hidden (the count turns orange: `3 / N selected (1 hidden by search)`).
  3. Press **Next >>**: the "Selected Models Hidden by Search" dialog opens. Take the picture, then press **Go back**.
- **Must show:** the orange count and the dialog with **Scrape all 3**, **Only the 2 shown**, **Go back**.
- **Hide:** Privacy mode hides the names. The search text itself may be a name: blur the search box.
- **Crop:** full window.
- **Alt text:** "Select Models with Privacy mode on: the count reads 3 / N selected (1 hidden by search) and the Selected Models Hidden by Search dialog offers Scrape all 3, Only the 2 shown, or Go back"

#### B21–B22. `Scraping-Page-OnlyFans.png`, `Scraping-Page-Fansly.png`

- **Used in:** GUI guide → Scraping page; README top (OnlyFans); README → Docker area uses another picture
- **Steps (each tab):** a **daemon** scrape of your test creator: Areas page → Daemon Mode on, interval 5 minutes; pick the creator; Start. Take the picture **while it's downloading** (if nothing is new, set the date back a little so a few files download). Then **Stop Daemon**.
- **Must show:** **Cancel** and **Stop Daemon** in the toolbar, the filter sidebar, the media table (Download Cart, Downloaded, Duplicate, Unlocked columns), the log, the status strip with Running, Auth, Config and Key chips and the progress bar. On the Fansly picture, the **●** on the Fansly tab.
- **Hide:** blur the Post ID and Media ID columns and the log text.
- **Crop:** full window.
- **Alt text:** "Scraping page on the OnlyFans tab during a daemon run (Privacy mode on): Cancel and Stop Daemon in the toolbar, the filter sidebar, the media table with Download Cart, Downloaded, Duplicate and Unlocked columns, the log below, and the status strip with Running, Auth, Config and Key chips and the download progress bar; post IDs and the log are blurred" / same for Fansly "…with a dot on the Fansly tab while it downloads…"

#### B23. `confirm-downloads.png`

- **Used in:** GUI guide → Safer cancel and confirms; README → What it adds
- **Tab:** OnlyFans
- **Steps:** a **Check posts** of a creator with many items (25+). In the table: **Select All** → **Add Selected** (cart 25+) → **>> Send Downloads**. The **Confirm downloads** dialog opens. Take the picture, then press **Cancel** (don't download them all).
- **Must show:** items in cart, models, counts by type and by model (masked), the rough ETA, **Don't ask again for large carts**.
- **Hide:** blur Post IDs in the table behind.
- **Crop:** full window.
- **Alt text:** "Check mode with N items in the cart: the Confirm downloads dialog shows items in cart, models, counts by type and by model (masked in Privacy mode), a rough ETA, and a Don't ask again for large carts option"

#### B24. `cancelling.png`

- **Used in:** GUI guide → Safer cancel and confirms
- **Tab:** OnlyFans
- **Steps:** start a normal scrape that downloads a bigger file (a video), press **Cancel** in the toolbar, and take the picture straight away while it reads **Cancelling…**. (Cancelling is safe: the file resumes next time.)
- **Must show:** toolbar buttons reading **Cancelling…**, status "Cancelling… finishing current work".
- **Hide:** blur IDs and log.
- **Crop:** the top part of the window with the toolbar and table (the old one was 2560 × 988), or full window.
- **Alt text:** "Scraping page after Cancel: the toolbar buttons read Cancelling… and the status says Cancelling… finishing current work while the current download finishes"

#### B25–B26. `Check-Mode-Table-Locked-OnlyFans.png`, `Check-Mode-Table-Locked-Fansly.png`

- **Used in:** GUI guide → Check Mode
- **Steps (each tab):** **Check posts** for a creator who has locked (not bought) paid posts. When the table fills, click three not-downloaded rows' Download Cart cells so they read **[added]** (cart: 3 items). **Don't** press Send Downloads. Afterwards remove them (Deselect All / Remove Selected).
- **Must show:** Cart: 3 items; Select All, Deselect All, Add Selected, Remove Selected, Send Downloads; rows marked [downloaded], three [added], and **Locked** rows greyed with Downloaded N/A; the "Check for …" totals line in the log.
- **Hide:** blur Post IDs and the creator name in the log line.
- **Crop:** full window.
- **Alt text:** "Post Check on the OnlyFans tab (Privacy mode on): Cart: 3 items with Select All, Deselect All, Add Selected, Remove Selected and Send Downloads in the toolbar; rows marked [downloaded], three marked [added], and paid media not bought shown greyed as Locked with Downloaded N/A; the check totals line in the log; post IDs blurred" / Fansly: "Post Check on the Fansly tab: the same toolbar and cart, with Locked, [added] and [downloaded] rows and the check totals line; post IDs blurred"

#### B27. `daemon-options.png`

- **Used in:** GUI guide → Daemon mode
- **Tab:** OnlyFans
- **Steps:** Areas page → **Daemon Mode** → tick **Enable daemon mode** so the options below become active, and tick **Refresh the creator list before each run**.
- **Must show:** Enable daemon mode, Interval, **Refresh the creator list before each run**, System notification when a run finishes, notification and sound when scraping starts, @here Discord mention.
- **Crop:** region: just the Daemon Mode box.
- **After:** untick Enable daemon mode (don't Save Settings).
- **Alt text:** "Daemon Mode options on the Areas page: enable daemon mode, interval in minutes, refresh the creator list before each run, system notification when a run finishes, system notification and sound alert when scraping starts, @here Discord mention when new content is found"

#### B28. `daemon-toolbar.png`

- **Used in:** GUI guide → Daemon mode
- **Tab:** OnlyFans
- **Steps:** run a daemon (interval 2–5 minutes) of the test creator; after the first run ends and it's **waiting**, take the picture. Then Stop Daemon.
- **Must show:** **Daemon waiting…**, **Stop Daemon**, "Next run in mm:ss (≈ time)" in the toolbar; in the footer the **Daemon** badge, the "Last run #1: … dl · … MB" chip and the countdown.
- **Crop:** region: the toolbar and the footer (the old one was a 2269 × 289 strip), or two regions put together; full window is OK too.
- **Alt text:** "Between daemon runs: Start shows Daemon waiting…, a Stop Daemon button and Next run in mm:ss in the toolbar; the footer shows the Daemon phase badge, the Last run #1 chip and the Next run countdown"

#### B29. `Discord.png` (low)

- **Used in:** GUI guide → Discord webhook integration
- **Tab:** OnlyFans
- **Steps:** a normal scrape at Discord level **LOW** with **Send updates to Discord** on, with at least one new file (so the green card shows). Take the picture in the Discord app.
- **Must show:** "OF-Scraper · OnlyFans", "▶ Scrape started · OnlyFans · 1 model", the creator's lines, the Final Stats Summary code block, the green **Run finished · OnlyFans** card, the Scrape Results block.
- **Hide:** blur the creator name everywhere, and any avatar or media preview. The webhook address isn't shown in Discord; keep it that way (don't open the webhook settings).
- **Crop:** the Discord message area only.
- **Alt text:** "A 3.18.2 run in Discord: messages from OF-Scraper · OnlyFans start with ▶ Scrape started · OnlyFans · 1 model, the progress lines for the creator are sent together, the Final Stats Summary is in a code block, a green Run finished · OnlyFans card shows downloads, data, skipped and failed, and the Scrape Results summary follows; the creator name is blurred"

#### B30. `Fansly-Plugins.png`

- **Used in:** Plugins → Plugins page
- **Tab:** Fansly
- **Steps:** Sidebar → 🧩 Plugins.
- **Must show:** the banner that plugins are OnlyFans only, the empty list "No Fansly plugins found".
- **Crop:** full window.
- **Alt text:** "The Plugins page on the Fansly tab: a banner says plugins are OnlyFans only and aren't supported on Fansly yet; the list is empty and reads No Fansly plugins found"

#### B31. `docker-novnc.png` (only if the maintainer's Docker test is running)

- **Used in:** README → Docker; Docker → Accessing the GUI
- **Steps:** open `http://<docker host>:6699/` in a browser while the container runs both sites in daemon mode with Privacy on.
- **Must show:** the browser with the noVNC page and the GUI in it, a **●** on both tabs.
- **Hide:** blur the host address in the browser's address bar.
- **Crop:** the browser window.
- **Alt text:** "OF-Scraper GUI in Docker, open in a web browser through noVNC on port 6699: both the OnlyFans and Fansly tabs show a dot because both sites are scraping in one container (daemon mode, Privacy mode on); the host address is blurred"

#### B32. `live-stream-monitor.png` (low, only if the Live Stream Monitor plugin is installed)

- **Used in:** README → What it adds; Plugins → Live Stream Monitor
- **Steps:** OnlyFans tab → the Live Monitor page. Don't start a recording just for the picture; the idle page is fine.
- **Hide:** any stream picture (explicit content), creator names.
- **Crop:** full window.
- **Alt text:** "Live Monitor page (plugin, Privacy mode on): monitor options on the left and the recordings list"

---

### Group C: replace the old GitHub-hosted pictures

These are in the docs as `https://github.com/user-attachments/assets/…` links. They were taken before the Fansly tab, the status strip changes and the new sidebar. Each one becomes a local file in `docs/images/` with the name below. Take each on the **OnlyFans** tab unless it says otherwise, full window, Dark theme, Privacy on.

| # | File | Old picture (alt text) | Used in (GUI guide unless said) | Steps and what must show |
|---|---|---|---|---|
| C1 | `Privacy-Off.png` | Privacy Mode Off | Privacy / demo mode | Select Models list with Privacy **off**. **Careful:** real names show. Use a creator list with harmless names, or blur every name after: the point is the *difference* with C2. If that's not possible, skip C1 and say so |
| C2 | `Privacy-On.png` | Privacy Mode On | Privacy / demo mode | The same screen with Privacy **on**: names read [Hidden for Privacy] |
| C3 | `Welcome.png` | Welcome to OF_Scraper GUI | Welcome to OF-Scraper GUI | Help / README toolbar → **Show Welcome**. Dialog only |
| C4 | `Help.png` | Help / README | Help / README | Sidebar → 📖 Help / README; the contents list and the **Jump to…** box visible |
| C5 | `Import-Cookies-Dropdown.png` | Import Cookies Dropdown | Authentication | Authentication → the **Select Browser** list open. Don't import |
| C6 | `Import-Cookies-Loading.png` (low) | Import Cookies loading | Authentication | Only if you can import safely: press **Import Cookies** with your usual browser and catch the loading state. Privacy on. If it would change the saved login, skip |
| C7 | `Import-Cookies-Done.png` (low) | Imported Cookies | Authentication | After C6, the "imported" message, every value masked. Then **Reload** (don't Save if anything differs) |
| C8 | `Login-System-Browser.png` (low) | Login System Browser | Authentication | Skip unless the maintainer asks: it opens a browser login |
| C9 | `Login-System-Browser-Captured.png` (low) | …Credentials captured | Authentication | Skip (as C8) |
| C10 | `Login-System-Browser-Imported.png` (low) | …Credentials imported | Authentication | Skip (as C8) |
| C11 | `Login-App-Browser.png` (low) | Login in App Browser | Login in Browser | **Login in App Browser…** opens a window with the OnlyFans login page. Picture of that window **before** typing anything, then **Cancel Login** |
| C12 | `Config-General.png` | Configuration | Configuration (General) | Configuration → **General**. Webhook hidden by Privacy |
| C13 | `Config-File-Options.png` | File Options | Configuration | Configuration → **File Options** |
| C14 | `Config-Download.png` | Downloads | Configuration | Configuration → **Download** (FFmpeg path hidden) |
| C15 | `Config-Scripts.png` | Scripts | Configuration | Configuration → **Scripts** |
| C16 | `Config-Performance.png` | Performance | Configuration | Configuration → **Performance** |
| C17 | `Config-Content.png` | Content | Configuration | Configuration → **Content** |
| C18 | `OnlyFans-Config-Advanced.png` | Configuration → Advanced on the OnlyFans tab … | Configuration (Advanced) | Configuration → **Advanced** on the OnlyFans tab, top of the page: Dynamic Mode, API Path, Manual Dynamic Rules, Dynamic Rules URL, API Endpoint Overrides, Media Host Suffixes |
| C19 | `Config-Response-Type.png` | Response Type | Configuration | Configuration → **Response Type** |
| C20 | `DRM-Key-Cleanup.png` (low) | DRM Key Creation Clean up | DRM Key Creation | Skip unless the maintainer asks: needs a key run |
| C21 | `Profile-Manager.png` | Profile Manager | Profile Manager | Sidebar → 👥 Profiles. Don't create or delete |
| C22 | `Merge-DBs.png` | Merge Database | Manage Databases → Merge | Sidebar → 🗄️ Manage DBs → **Merge user_data.db files** tab. Don't merge |
| C23 | `Manual-URL-Action.png` | Scrape individual posts | Scrape by URL | Select Action → **Scrape individual posts by URL or Post ID** selected |
| C24 | `Manual-URL-Input.png` | Scrape individual posts by URL or Post ID | Scrape by URL | Next → the URL box with an **example** like `https://onlyfans.com/123456789/username` typed in (not a real post). Don't start |
| C25 | `Select-Models.png` | Select Models | Select Models | Select Models with a few ticked, **Show Avatars off**, names hidden |
| C26 | `Duplicate-Column.png` | Duplicate Column | Scraping page | A finished scrape table where some rows read **Duplicate** (orange). Blur IDs |
| C27 | `Sticky-Columns.png` | Table with sticky columns | Scraping page | The table scrolled sideways so Number / Download Cart stay pinned at the left. Blur IDs |
| C28 | `History.png` | History toolbar | Scraping page | Toolbar → **History** open, with a few runs. Names hidden |
| C29 | `PostID-Links.png` (low) | Post ID / Media ID link cells | Scraping page | Hover a Post ID cell so it shows as a link. **Blur the IDs** (the point is the link style) |
| C30 | `Export-CSV.png` | Export CSV | Scraping page | Toolbar → **Export CSV** → the save dialog. Then Cancel. Blur the user name in the folder path |
| C31 | `Cancel.png` | Cancel | Scraping page | The toolbar during a scrape with **Cancel** visible (before pressing it). Region: the toolbar |
| C32 | `Status-Before.png` | Status Strip Before Scan | Status strip | Region: the status strip at the bottom **before** Start (Ready) |
| C33 | `Status-During.png` | Status Strip During Scan | Status strip | Region: the status strip **while running** (Running badge, timer, progress) |
| C34 | `Status-Finished.png` | Status Strip Scan Finished | Status strip | Region: the status strip **after** the run (Complete) |
| C35 | `Confirm-Scrape.png` | Confirm scrape — Review this scrape before starting | Confirm scrape | Start a scrape with **2 creators** (or Rescrape everything ticked) → the **Review this scrape before starting** dialog. Picture, then **Cancel** |
| C36 | `Plugins-Page.png` | Plugin Page | Plugins → Plugins page | OnlyFans tab → 🧩 Plugins, the list of installed plugins |
| C37 | `Plugin-Loaded.png` (low) | Plugin Loaded | Plugins → Plugins page | A plugin loaded (its page in the sidebar). Only if a plugin is installed; don't install one for this |
| — | `Trial-Link-Scanner.png` (low) | Trial Link Scanner | Plugins → Trial Link Scanner | Only if that plugin is installed and has results; blur links and names |

---

### Group D: keep (nothing to do)

| File | Why |
|---|---|
| `tools-menu.png` | `ofscraper_tools.py` hasn't changed |
| `Discord-summary.png` | Taken on 2026-11-29 with v528 (SUMMARY level) |
| `logo.png` | The logo |

Not used by any doc (ignore): `Check-Mode-Table.png`, `Check-Mode-Table-Locked.png`.

---

## 4. Helpers

### Blur part of a picture

Save as `blur.py` (in its own folder, not the screenshots folder) and run with Python that has Pillow (`pip install pillow`):

```python
"""blur.py FILE x1,y1,x2,y2 [x1,y1,x2,y2 ...]
Blurs each rectangle (pixel coordinates, top-left to bottom-right) in place.
Find coordinates by hovering in Paint (bottom-left shows them)."""
import sys
from PIL import Image, ImageFilter

path, boxes = sys.argv[1], sys.argv[2:]
im = Image.open(path)
for b in boxes:
    x1, y1, x2, y2 = map(int, b.split(","))
    region = im.crop((x1, y1, x2, y2)).filter(ImageFilter.GaussianBlur(14))
    im.paste(region, (x1, y1))
im.save(path)
print("blurred", len(boxes), "area(s) in", path)
```

Example: `python blur.py Scraping-Page-OnlyFans.png 600,300,900,1200 0,1100,2560,1380`

Open the result and check the blurred text can't be read. If it still can, run it again on the same box.

### Take a full-screen picture from PowerShell (if the Snipping Tool isn't handy)

```powershell
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
[System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
$bmp.Save("$PWD\shot.png", [System.Drawing.Imaging.ImageFormat]::Png)
```

Then crop and rename as needed.

---

## 5. What to send back

A folder `screenshots-v530` with:

1. The PNG files, named exactly as above.
2. `REPORT.md` with one line per file:

   ```
   | File | Done / Skipped | Size (px) | Tab | What's blurred | Differences from the entry, or problems seen |
   ```

   Also note at the top: Windows version, monitor resolution and scaling, theme, text size, the GUI patch id from About, and for each picture whether it was taken through test control (way A) or the Snipping Tool (way B).
3. Anything that looked like a bug, with the time it happened (the maintainer can find it in the log).

Zip the folder and share it.

**Before sending, check every picture once more against section 1:** Privacy mode on, no secret, no explicit image, no readable IDs or user names, **no "Test control" button or text anywhere**, and *Verbose Log: Off*. Then turn **Hide the Test control buttons** off again (section 1b).
