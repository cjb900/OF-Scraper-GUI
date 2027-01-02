[🏠 README](../README.md) · [Install](install.md) · [GUI guide](gui-guide.md) · [GUI reference](gui-reference.md) · [Command line](command-line.md) · [Docker](docker.md) · [PostgreSQL](postgresql.md) · [Plugins](plugins.md) · [Versions](versions.md) · [Troubleshooting](troubleshooting.md)

---

# GUI guide

This guide describes the **3.20.3** patch. The 3.17.1, 3.18.0 and 3.18.1 patches have most of these pages; the **Tools** page, **Dry run**, **Refresh the creator list** in daemon mode and the Discord **SUMMARY** level need 3.18.2 or later, and PostgreSQL needs 3.18.0 or later. The 3.14.7 patch has the same pages for OnlyFans, but no Fansly tab and no **Update now**; older patches have fewer features. See [Versions](versions.md) for what each one includes.

Every **?** button in the app opens the matching part of the built-in **Help / README** page, which has the full field-by-field reference.

## OnlyFans and Fansly

The window has an **OnlyFans** tab and a **Fansly** tab (3.17.1 and later). Each tab is its own copy of the GUI with its own settings, login and databases, so both sites can scrape at the same time without mixing anything. A tab whose site is downloading shows **●** before its name.

- The window opens on the site you used last (or the one given with `--site onlyfans` / `--site fansly`). Click **Start Fansly** (or **Start OnlyFans**) in the other tab to run both
- Closing the window stops both sites cleanly; if one is still downloading you're asked first
- On macOS and on Linux sessions without X11 (XWayland works) the window can't hold the sites as tabs, so it lists them and each site opens in its own window
- `OFSC_GUI_TABS=0` turns the tab window off: `ofscraper --gui` then opens a single OnlyFans GUI, as before

**Where each site's files are**

| | OnlyFans | Fansly |
|---|---|---|
| Settings | `~/.config/ofscraper/config.json` | `~/.config/ofscraper/fansly/config.json` |
| Login | `~/.config/ofscraper/main_profile/auth.json` | `~/.config/ofscraper/fansly/main_profile/fansly_auth.json` |
| Databases, logs, GUI settings | under `~/.config/ofscraper/` | under `~/.config/ofscraper/fansly/` |
| Downloads (default Save Location) | `~/Data/ofscraper/OnlyFans` | `~/Data/ofscraper/Fansly` |

- **Moving old OnlyFans downloads:** if OnlyFans creator folders were saved straight into `~/Data/ofscraper` (the old default), the OnlyFans tab asks once whether to move them into `OnlyFans/` (their download records in the databases follow) or keep them where they are. With nothing saved yet it switches quietly. A Save Location you set yourself is never changed
- **Temp folder:** give each site its own **Temp Directory** if you set one. A run clears leftover temporary files in its temp folder when it starts, which would remove the other site's downloads in progress. Saving Configuration with the same temp folder as the other site shows a warning, and the GUI logs one at start-up

**Fansly differences**

- Content areas: **Profile** (the creator's avatar and banner), **Timeline**, **Messages**, **Purchased** and **Walls** (Fansly's named profile tabs, like OnlyFans labels). All five start ticked. A new avatar or banner is saved as a new file; the old one is kept. Walls hold timeline posts, so scanning them reads most of the timeline again, once per wall; untick Walls for a faster scan if you don't sort files by wall
- Fansly videos (HLS/DASH) download without DRM keys. Some older videos have a separate audio track the CDN no longer serves: those download as the plain MP4 when the post has one, otherwise they fail at once instead of being retried
- Post text has Fansly's style codes (`[s:lg]…[/s]`, `[c:blue]…[/c]`, `**bold**`, `*italic*`) removed, so they don't end up in file names or text files
- [Check Mode](#check-mode) works on Fansly for posts, messages and purchased content
- **My Lists** (Fansly's name for user lists, after its *My lists* page) loads only the creators on lists you made on fansly.com (VIP Accounts, Blocked, Muted and DM Allow can't be used); black lists (`-bl` / `--blacklist`) work too
- Not available on Fansly: Story Check, Like / Unlike, Update metadata, Download all purchased content, scraping by post URL, and DRM Key Creation (Fansly videos aren't DRM-protected)
- **Plugins are OnlyFans only for now.** The Fansly tab's Plugins page says so at the top. Plugins load per site (`~/.config/ofscraper/plugins` for OnlyFans, `~/.config/ofscraper/fansly/plugins` for Fansly), but no Fansly plugins exist yet
- The command line works the same way: `ofscraper --config ~/.config/ofscraper/fansly/config.json` runs Fansly with the GUI's Fansly settings

Signing in to Fansly: see [Fansly authentication](#fansly-authentication).

## Getting around

### Application icon
- The GUI displays its own icon in the **title bar**, **taskbar**, and **system tray** instead of the generic Python icon
- On Windows, the correct AppUserModelID is registered so the taskbar groups and identifies the app as OF-Scraper rather than Python

### Theme

<table>
  <tr>
    <td align="center"><img src="images/Theme-Dark-OnlyFans.png" width="100%" alt="Select Content Areas &amp; Filters on the OnlyFans tab in Dark mode; the sidebar button reads Light Mode"><br><em>Dark</em></td>
    <td align="center"><img src="images/Theme-Light-OnlyFans.png" width="100%" alt="The same page in Light mode; the sidebar button reads Dark Mode"><br><em>Light</em></td>
  </tr>
  <tr>
    <td align="center"><img src="images/Theme-Dark-Fansly.png" width="100%" alt="Select Content Areas &amp; Filters on the Fansly tab in Dark mode: Timeline, Messages, Purchased and Walls"><br><em>Fansly tab, dark</em></td>
    <td align="center"><img src="images/Theme-Light-Fansly.png" width="100%" alt="The Fansly tab in Light mode"><br><em>Fansly tab, light</em></td>
  </tr>
</table>

- Toggle between **Dark** and **Light** mode using the button at the bottom of the left sidebar
- Theme preference is saved to `gui_settings.json` in your ofscraper config directory
- Both tabs follow: switching the theme in one switches the other and the tab bar too; saving it as the default saves it for both
- Left-nav pages use **colored icons** next to each label (Scraper, Authentication, Configuration, …); plugin pages get their own sidebar entry when loaded
- While a model list is loading or a scrape is running, theme changes wait until that work finishes

### About & text size

Click the sidebar version button (e.g. **`v3.20.3`**) — or **Help / README → About** — to open **About OF-Scraper**. Opening it again focuses the same window (it does not stack duplicates).

<details><summary>Screenshot</summary>

<img src="images/About.png" width="500" alt="About OF-Scraper: app version 3.17.1, GUI patch 20261116_gui_3_17_1_v482, operating system, FFmpeg and FFprobe versions, Updates status, Text size controls, Include testing builds ticked, Check for updates and Open testing branch buttons, and Open Help / Discord / Close">

</details>

**About shows**
- **App version** — installed OF-Scraper version
- **GUI patch** — applied patch id (useful when reporting issues)
- **Operating system**
- **Python**: the Python ofscraper runs on, e.g. `3.12.13 (64-bit)`
- **Installed with**: how ofscraper was installed: **pipx**, **uv (uv tool)**, **pip** (or **pip (in a virtual environment)**), with **Docker image** added inside the container, or **Standalone download**. Hover over it to see the environment's folder.
- **FFmpeg** and **FFprobe** paths/status
- **Updates** — status line after you run **Check for updates**, which looks for a new release of this GUI on GitHub, plus **Open GUI releases**
- On startup the GUI also quietly checks GitHub; if a new GUI release exists you get a one-time prompt (Open release page / Dismiss this version / Later)
- **Update now** (3.17.1 and later; in the update prompt and in About when an update is found) — downloads the new patch script, checks it's the expected patch, closes OF-Scraper (asking first if a site is downloading) and runs the script in a console window. Answer its questions there; at the end it offers to start the GUI again. On Linux it needs a terminal program (gnome-terminal, konsole, xterm, …); without one you're shown the command to run. See [Install → Updating from the GUI](install.md#updating-from-the-gui-update-now)
- **Include testing builds** (3.17.1 and later, off by default) — also offers builds from the GUI's `testing` branch before they're released. For testers; testing builds can have bugs
- Newer OF-Scraper versions on PyPI are never offered: a bare OF-Scraper upgrade can stop the GUI from starting. Update by running the new release's patch script (or **Update now**), which installs the OF-Scraper version the GUI was tested with

**Text size (global GUI scaling)**
- Controls live in **About** and on the **Help / README** toolbar: **A−**, size dropdown, **A+**, and **Reset**
- Sizes: **12**, **13** (default), **14**, **16**, **18**, **20** px
- Scales the whole app (theme, pages, dialogs, Help). Preference is saved as `gui_font_size` in `gui_settings.json` (legacy `help_font_size` is migrated)
- **Reset** restores the default **13** px
- The sidebar ASCII logo stays at a fixed size and is **not** scaled with text size
- Like the theme toggle, size changes wait if a model list is loading or a scrape is running
- Both tabs follow: a size set in one tab is used in the other right away

### Verbose Log
- Toggle **Verbose Log** mode using the button in the bottom-left navigation bar (below the Theme button)
- When enabled, all log levels are shown in the in-app log panel and a dedicated verbose log file is written to your ofscraper config directory (e.g. `ofscraper_gui_verbose_<profile>_<timestamp>.log`)
- Verbose logging is disabled by default and the preference is saved to `gui_settings.json`

### Privacy / demo mode

<details><summary>Screenshots</summary>

<table>
  <tr>
    <td align="center">
      <img src="https://github.com/user-attachments/assets/07de2297-8a07-412c-9247-a23baac8d5f5" width="100%" alt="Privacy Mode Off">
    </td>
    <td align="center">
      <img src="https://github.com/user-attachments/assets/9ea980c7-328c-423d-8557-ea5d2c1daf59" width="100%" alt="Privacy Mode On">
    </td>
  </tr>
</table>

</details>

- Toggle **Privacy** in the bottom of the sidebar for safe screenshots / demos
- Masks auth fields, Save Location / webhook / FFmpeg / CDM paths, model names, table usernames and the Fansly signed-in name
- One switch for both tabs: turning it on or off in one tab does the same in the other
- Masked Configuration fields can't be edited; an empty one shows *Hidden by Privacy mode — turn it off to edit*
- Discord messages are not masked: they need the creator names
- Extra redaction in the console log; preference saved in `gui_settings.json`

### Context-sensitive help
- Every section and option throughout the GUI has a small **?** button next to it
- Clicking a **?** button navigates directly to the matching section in the Help / README page
- Authentication options (Credentials, Import Cookies, System Browser, App Browser) each have dedicated Help sections

### Welcome to OF-Scraper GUI
- An initial start-up window welcoming you to OF-Scraper GUI with brief helpful information
- Shown **before** the Missing FFmpeg/CDM paths dialog so first-run messaging is not buried behind dependency prompts

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/5bc8e9d4-7619-4475-9873-be4f6c14546d" width="600" alt="Welcome to OF_Scraper GUI">

</details>

### Startup dependency check
- On launch (after Welcome when applicable), the GUI checks whether **FFmpeg** and **CDM key paths** are configured
- If either is missing, a notice appears from **Configuration** (and related entry points). On the Areas page, missing paths are shown as a status tip so you can keep configuring while models load
- **Open Config → Download (FFmpeg)** and **Open Config → CDM (Manual keys)** navigate the main window to the relevant config tab
- **Generate DRM Keys** closes the dialog and navigates to the DRM Key Creation page
- On the **Fansly** tab only FFmpeg is checked: Fansly videos aren't DRM-protected, so no CDM keys are needed. FFmpeg is still used to join Fansly's video and audio streams

<details><summary>Screenshot</summary>

<table>
  <tr>
    <td align="center"><img src="images/FFmpeg-OnlyFans.png" width="100%" alt="Missing configuration paths dialog on the OnlyFans tab over the Areas page: FFmpeg path missing, with the FFmpeg 7.1.1 download link, Open Config → Download (FFmpeg) and Close"><br><em>OnlyFans tab</em></td>
    <td align="center"><img src="images/FFmpeg-Fansly.png" width="100%" alt="The same dialog on the Fansly tab; Fansly only checks FFmpeg (no CDM keys)"><br><em>Fansly tab</em></td>
  </tr>
</table>

</details>

### Help / README

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/fd82cfcc-6ca4-4fba-9099-e9d1b0515b52" width="600" alt="Help / README">

</details>

The same docs you are reading on GitHub, inside the app (they come with the patch, so they match the version you have):

- **Pages** on the left: README, Install, GUI guide, GUI reference, Docker, PostgreSQL, Plugins, Versions, Troubleshooting and Testing tools. Links between pages open in the Help page; links to other websites open in your browser
- **GUI reference** is the detailed page: every option and setting, one by one. Every **?** button in the GUI opens it at that option
- **◀ Back** / **Forward ▶** (Alt+Left / Alt+Right), **Jump to…** (the sections of the page you are on) and **Find in page** (Ctrl+F; Enter for the next match, Shift+Enter for the previous one; **Not found** shows when the page doesn't have it)
- **▸ Screenshot** lines open and close like on GitHub; **Show all pictures** opens every one on the page. Pictures are downloaded from GitHub the first time they are shown and kept in `gui_help_cache` in the config folder; without internet a picture shows its description instead
- **Open on GitHub** opens the page you are on in your browser
- **About**, **Text size** (**A−** / **A+** / size list / **Reset**; see [About & text size](#about--text-size)), **Show Welcome** (the first-run tip) and **Additional Help** (the project Discord)
- **Reload Help** reads the pages again and retries pictures that didn't load

## Authentication

<details><summary>Screenshot</summary>

<img src="images/OnlyFans-Auth.png" width="700" alt="Authentication on the OnlyFans tab (Privacy mode on, every credential masked): Credentials (sess, auth_id, auth_uid, user agent, x-bc), Import Cookies from Local Browser with Select Browser and Import Cookies, Login in Browser with Login in System Browser and Login in App Browser, Still having issues?, and Open auth.json / Reload / Test Credentials / Save">

</details>

Manage the credentials OF-Scraper uses to connect to OnlyFans (the Fansly tab has its own page: see [Fansly authentication](#fansly-authentication)). Each option has a **?** button that jumps to the matching Help section:

- **Credentials** — paste `sess` / `auth_id` / `auth_uid` / user-agent / `x-bc` manually from DevTools
- **Log in in a browser window** *(3.20.0)* — OF-Scraper's own browser login (the command line's **Log In With …**): pick an installed browser (Chrome, Edge, Brave, Vivaldi, Chromium, Firefox, LibreWolf; Safari on a Mac) and press **Log in…**. It opens with an empty profile of its own, deleted afterwards. Log in, finish any age or ID check, then close the window: the login is saved and tested. It also saves OnlyFans' signing rule (`signing_rule.json` in the config folder), which OF-Scraper falls back on when no published dynamic rule works. **Cancel** closes that browser without using the login
- **Import Cookies** *(recommended when already logged in)* — read allowlisted cookies from the selected browser profile on disk (Zen/Firefox on Windows; any listed browser on Linux). Chrome-family **Import Cookies** is Linux-only on Windows builds
  - **User-Agent** — filled to match the selected browser: live `navigator.userAgent` when the browser is available via remote debugging, otherwise the install / profile Gecko user agent

<details><summary>Screenshots</summary>

<img src="https://github.com/user-attachments/assets/90cb1eec-4f76-46f8-8737-693a3e7836f4" width="600" alt="Import Cookies Dropdown">
<img src="https://github.com/user-attachments/assets/3a825b47-7e8d-4bed-a945-ef132ca01491" width="600" alt="Import Cookies loading">
<img src="https://github.com/user-attachments/assets/2a2cce6a-dea1-443f-9efd-56a50cc9f669" width="600" alt="Imported Cookies">

</details>

- **Login in System Browser…** — opens a temporary copy of any browser from the dropdown (including Chrome on Windows) and captures credentials after you log in

<details><summary>Screenshots</summary>

<img src="https://github.com/user-attachments/assets/b18b70c4-c349-435e-be52-0cb398e980a6" width="600" alt="Login System Browser">
<img src="https://github.com/user-attachments/assets/1c324b6a-e00d-459b-b85a-29dd183a4963" width="600" alt="Login System Browser Credentials captured">
<img src="https://github.com/user-attachments/assets/80ab1b74-a12c-402e-9a5a-4ba085b4e971" width="600" alt="Login System Browser Credentials imported">

</details>

- **Login in App Browser…** — embedded Chromium window inside the app (`PyQt6-WebEngine`)
- Cookie allowlist + restrictive `auth.json` file permissions — only auth cookies/headers are kept, plus OnlyFans' other cookies under `cookies` (3.20.0 sends them with its requests; a browser window login brings them, and **Save** keeps them); unrelated browser cookies are dropped
- Cancel support for Import Cookies and browser login, plus an optional hard login timeout

If scraping fails with an auth error, the GUI will offer a direct link to jump to this page. Footer **Auth / Config / Key** health chips also surface auth problems at a glance.

### Login in Browser

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/f2d615cc-5064-4caf-afd7-dca6dcbdb574" width="600" alt="Login in App Browser">

</details>

Two ways to capture credentials by logging in (plus Import Cookies / manual paste):

**Login in App Browser…**
- Opens an embedded Chromium window inside the app
- Log in to OnlyFans normally — the GUI watches for session cookies in the background
- All credential fields start blank (`—`); values are revealed only after `auth_id` is confirmed
- **"Use These Credentials"** is only enabled after a valid `auth_id` is confirmed
- `x-bc` is captured automatically; if missing, use DevTools Network tab
- Requires `PyQt6-WebEngine` — `pip install PyQt6-WebEngine` or `pipx inject ofscraper PyQt6-WebEngine`
- **Cancel Login** aborts without importing; optional hard timeout (default 10 minutes)
- The window's **DevTools ↗** button is **off by default**: it needs Chromium remote debugging, and while that is on any program on your computer can control the login window. To use it, start the GUI with `OFSCRAPER_GUI_WEBENGINE_DEBUG=1` (Linux/macOS: `OFSCRAPER_GUI_WEBENGINE_DEBUG=1 ofscraper --gui`; Windows Command Prompt: `set OFSCRAPER_GUI_WEBENGINE_DEBUG=1` first). Turn it off again when you're done, or copy `x-bc` from your normal browser's DevTools instead

**Login in System Browser…**
- Opens a **temporary** copy of whichever browser is selected under **Select Browser** (including Chrome / Edge / Brave on Windows)
- Fresh empty profile — you must log in again; this is not your everyday session
- The Import Cookies “Linux only” limit does **not** apply here
- Prefer Import Cookies when you are already logged in on Zen/Firefox (Windows) or any browser (Linux)

> **KDE Plasma note:** On KDE Plasma / KDE neon the embedded App Browser view may briefly appear blank while the page loads. This is cosmetic — the page loads correctly regardless.

> **Window flashing:** on Windows and Linux the GUI turns on Qt's newer widget renderer (`QT_WIDGETS_RHI=1`) so opening the App Browser doesn't make the whole window flash. If you see drawing problems, start the GUI with `QT_WIDGETS_RHI=0` to turn it off. Docker is not affected.

### Fansly authentication

<details><summary>Screenshot</summary>

<img src="images/Fansly-Auth.png" width="700" alt="Fansly Authentication (Privacy mode on, token masked): Authorization token, User agent and optional Check key; Log in with browser, Save &amp; Test, Save, Reload, Clear, Open fansly_auth.json and Open folder; Import from a browser on this computer with a browser list (Zen Browser) and Import from browser; Credentials saved">

</details>

The Fansly tab's **Authentication** page needs an authorization token and the user agent of the browser it came from. Four ways to fill them:

- **Log in in a browser window** *(3.20.0)* — pick an installed browser and press **Log in…**: log in to fansly.com in the window that opens (an empty profile of its own, deleted afterwards), then close it. The token and user agent are saved and tested
- **Log in with the built-in browser** — log in to fansly.com in the built-in browser; the GUI reads the session token when you're signed in
- **Import from browser** — pick a browser on this computer that is signed in to fansly.com (Firefox, Zen, LibreWolf, Floorp, Waterfox, Chrome, Edge, Brave, Opera, Vivaldi or Chromium) and click **Import from browser**. It reads the token from that browser's saved site data and checks it
- **By hand** — in your browser's developer tools on fansly.com: **Application → Local Storage → `session_active_session` → `token`**, plus that browser's user agent

Buttons:

- **Save & Test** — saves and checks the login with Fansly. A failure is explained in plain words: the token is invalid, expired or signed out; the user agent doesn't match the browser the token came from; Fansly is limiting requests; or the network can't reach Fansly
- **Save** — keeps your edits without checking
- **Clear** — removes the saved token and user agent from the GUI. Tick **Also sign out of Fansly in the built-in browser** to sign out the GUI's login browser too (off by default); your own browsers are never touched
- **Open fansly_auth.json** — opens the file (`~/.config/ofscraper/fansly/main_profile/fansly_auth.json`); **Open folder** opens the folder it's in; **Reload** reads it again

### Auth failure handling

- When the model list cannot be loaded (auth error), a dialog appears offering:
  - **Retry** — re-fetch models without leaving the page
  - **Go to Authentication** — jump directly to the auth page
  - **Dynamic Mode (Config)** — jump directly to Configuration → Advanced → Dynamic Mode field
  - **SSL Verify (Config)** — jump to Configuration → Advanced → SSL Verify (try **`false`** if credentials are correct but TLS/proxy issues persist; less secure)
  - **Help / README** — navigate to the Auth Issues section of the built-in help
- A **Retry** button also appears inline in the navigation bar
- When OnlyFans or the dynamic rules can't be reached, **Test Credentials** and the model list say **network or server problem** instead of blaming your credentials. Check your connection or try again later before changing your auth
- If OnlyFans asks for **age verification** (error code 117), Test Credentials explains it. Finish the verification in your browser, then copy the auth by hand from a request made after it (Import Cookies and the browser login don't pick up the verified session). Steps: in-app **Help → Auth Issues → Age verification**
- Dialog text also suggests trying Dynamic Mode and/or SSL Verify → `false` when auth looks correct but model load still fails
- **During a scrape**, a login the site rejects ends the run at once with *<site> rejected the login. Update the auth on the Authentication page…* instead of carrying on until the first download fails. A run that can't check the login at all (offline, VPN blocked) ends with the reason in an error box, the status bar says **Failed**, and History records it as an error. In daemon mode the next run still starts on schedule
- Missing or incomplete Fansly auth ends the run and points at the Authentication page; the GUI never waits for a token typed in the terminal behind it

## Configuration

Edit all OF-Scraper settings without touching `config.json` directly. Settings are organized into tabs. Each tab’s **?** button jumps to the matching section in the built-in Help page (full field reference, placeholders, and examples).

**Save** and scrape start both validate key settings (Save Location, File Format uniqueness, Directory Format under Save Location, length bounds, FFmpeg path, empty download filters). **Errors block** save/start; **warnings** ask whether to continue.

A saved change applies straight away, including to **Test Credentials** (for example a new Dynamic Mode), without waiting for the next scrape. Values you didn't touch are saved exactly as they were: a space replacer of one space, a size limit of `0` and an empty black list are kept, not turned into empty text.

- **General** — profile name, metadata path, Discord webhook
  - **Main Profile** / **Metadata Path** — default profile and where model DB/metadata files live (supports placeholders)
  - **Discord Webhook URL** — optional; [Discord webhook setup](https://support.discord.com/hc/en-us/articles/228383668-Intro-to-Webhooks). Enable sending from **Select Content Areas → Additional Options** after pasting the URL

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/99b30f74-3a1e-4ee8-94bc-6b523cd3ed81" width="600" alt="Configuration">

</details>

- **File Options** — where files are saved, folder and filename format, date format, text length, and **Same File Name** (what happens when two media get the same name). *(On Windows, filesystem paths display and save with backslashes; `config.json` stores them as escaped `\\`. Directory/File Format templates still use `/`.)*
  - **Save Location** — root download directory
  - **Directory Format** — folder template under Save Location (must stay **relative**; no absolute paths or `..`). Invalid templates are blocked on Save / scrape start
  - **File Format** — must include a uniqueness token: `{filename}`, `{media_id}`, or `{original_filename}`
  - **Date Format** — Arrow/Moment-style tokens (e.g. `YYYY-MM-DD`); avoid Windows-illegal characters like `:`
  - **Text Length / Space Replacer / Truncation** — caption length in names, space substitution, OS path truncation
  - **Forbidden Characters** — characters Windows doesn't allow in names (`: ? /` and the rest): removed, or with **replace** shown as look-alikes (`： ？ ⧸`)
  - Full placeholder list: in-app **Help → Configuration → File Options**

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/0c83a457-b49a-4ffb-95b6-7fdc6f90aa07" width="600" alt="File Options">

</details>

- **Creator Folders** *(3.20.0)* — a save location, folder format or file format for particular creators (`creator_options`), by username or account ID; empty fields come from File Options
- **Type Folders** *(3.20.0)* — a save location, folder format or file format for a post area, media type or livestreams (`type_options`); a Creator Folders entry wins over it
- **Download** — free space minimum, auto-resume, post count limit, media type filter (Images / Audios / Videos / Text); **DRM Duration Match %**, Verify All Integrity, **Save Preview When Photo Is Gone** (save OnlyFans' smaller preview of a photo whose full-size file is empty; on by default from the 3.19.0 patch), **Write .nfo Files for Videos** (3.19.0: an `.nfo` file with the caption, date and creator next to each downloaded video, for Jellyfin, Kodi and Emby), **Download Media in Messages** (only the creator's, the default; the creator's and the ones you sent; or only the ones you sent), FFmpeg path
  - **DRM Duration Match %** (default **98**) — after remux, rejects truncated/empty files vs expected duration (higher = stricter). DRM merges always use this gate; enable **Verify All Integrity** to apply it to non-DRM media too
  - **FFmpeg Path** — required to merge DRM audio/video and for duration checks. FFmpeg **6 or newer** works (including 8). If you run into issues with a version above **7.1.1**, use **7.1.1**
  - Automatic resilience: stall timeout/retry, stricter `.part` finalize, media/DRM host allowlist (`onlyfans.com` / `cloudfront.net` + **Media Host Suffixes**), paths confined under Save Location

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/f9ff5b18-f616-44f2-8014-fcc940c56b93" width="600" alt="Downloads">

</details>

- **Scripts** — optional external scripts under `script_options` in `config.json` (leave paths empty/`null` to disable), including the **Alert Script** *(3.20.0)* that runs when the login is rejected, the disk is full or a daemon pass fails:
  - **After Action Script** — runs after an action (download, like or unlike) for each model has completed; GUI runs call it too since v528 (before that only command-line runs did)
  - **Post Script** — runs after all actions for all models have completed
  - **Naming Script** — can rewrite the final filename/path before download (disabled by default)
  - **Preferred file extensions** — optional per-type remaps (each type off by default). Check **Images**, **Videos**, and/or **Audios** to replace only that type’s `{ext}` in the saved filename (**no convert/remux**). Settings live under `file_options` (`override_*_extension` + `image_extension` / `video_extension` / `audio_extension`)
  - **After Download Script** — runs after each individual media download completes
  - **Skip Download Script** — runs before a download; return `"False"` or empty stdout to skip that file
  - Older builds used typo key `scripts_options`; current **Save** migrates values into `script_options`

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/ca9e90a8-1429-4089-adbf-2c87a5f665ae" width="600" alt="Scripts">

</details>

- **Performance** — concurrent downloads, thread count, speed limit; **Careful mode** and **Scan in full every** *(3.20.0)*, kept in `gui_options.env` for the command line too and applied when the GUI starts again
  - **Thread Count**, **Download Semaphores** (downloader concurrency), **Download Speed Limit** (KB/s, where 1 KB = 1000 bytes; `0` = unlimited). One limit is shared by all downloads. If you set a limit with a GUI older than v420, open this page and save it again: older versions saved the number in the wrong unit, so `500` became about 1 KB/s

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/4575261f-3377-497a-baad-a6d4105e2335" width="600" alt="Performance">

</details>

- **Content** — file size limits, duration limits, ad blocking
  - **Block Ads**, **Block Ads in Images** and **Block Blurred Previews** (3.20.0: promo stickers, selling text with Tesseract OCR, blurred teasers); min/max file size (e.g. `500MB`, `2GB`, or `0` for no limit); min/max length in **seconds**

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/71b71f09-e35f-4390-9753-1ff80f6f6ce1" width="600" alt="Content">

</details>

- **CDM** — DRM key mode and key file paths (needed for protected content); new installs default to **manual**; remote modes warn and never send session cookies
  - Prefer **manual** + local `client_id.bin` / `private_key.pem` (use **DRM Key Creation**). The Key Mode list marks **manual** as *(recommended)*
  - The remote modes `cdrm` / `cdrm2` / `keydb` are marked *(currently not working)* in the list. They stay there in case they come back; use **manual**
  - In **manual** mode, if `client-id` or `private-key` is blank or the file is missing, the log shows **one** error saying so and DRM videos are skipped right away (no download, no retries). Videos whose key was saved by an earlier run still download. See [Troubleshooting](troubleshooting.md#drm-videos-are-skipped-or-fail)
  - Existing configs keep their saved key mode (new-install default does not rewrite `config.json`)

<details><summary>Screenshot</summary>

<img src="images/CDM.png" width="700" alt="Configuration → CDM with the Key Mode list open: manual (recommended) first, then cdrm, cdrm2 and keydb marked (currently not working); Client ID File and Private Key File show [Hidden for Privacy]">

</details>

- **Advanced** — dynamic mode, cache mode, download bars, logging options (**One Log File per Run**, **Delete Logs After**), and more. **OnlyFans API resilience** settings:
  - **Dynamic Mode** — signing-rules source (`datawhores`, `digital`, `xagler`, `rafa`, `generic`, `manual`). `digital` is the default; `digitalcriminals` and `dc` are other names for it. Try switching on 401/403 or signature failures
  - **SSL Verify** — `custom` (built-in CA bundle), `true` (system certs), or `false` (disable verification). If auth/model load fails with good credentials (proxies / TLS-inspecting AV / broken CA store), try **`false`**, Save, then Retry — less secure; use only when needed
  - **API Path** — change the `/api2/v2` prefix globally if OnlyFans renames the API path (`OFSC_API_PATH`)
  - **Manual Dynamic Rules** — paste / load local signing-rules JSON when Dynamic Mode is `manual` (`OFSC_DYNAMIC_RULE_MANUAL`)
  - **Dynamic Rules URL** — custom remote rules JSON URL when Dynamic Mode is `generic` (`OF_DYNAMIC_GENERIC_URL` / `OFSC_DYNAMIC_GENERIC_URL`)
  - **API Endpoint Overrides** — JSON map of individual endpoint keys (e.g. `meEP`) to full URL templates (`OFSC_API_*` env still wins when set)
  - **Media Host Suffixes** — extra allowed media/DRM CDN hosts beyond `onlyfans.com` / `cloudfront.net` (`OFSC_MEDIA_HOST_SUFFIXES`)
  - **Backend** — `aio` (aiohttp) or `httpx`; switch if proxy/TLS issues
  - **Cache Mode** — `sqlite` / `json` / `disabled` / `api_disabled` (`api_disabled` turns off only the API response cache, like `--no-api-cache`; prefer GUI rescrape over disabling cache globally)
  - **Code Execution** — enables `eval()` in placeholders; leave off for untrusted content
  - **Download Bars / Append Log / Sanitize Text** — console bars (can slow high thread counts); daily vs per-run logs; clean text before DB insert
  - **Remove Hash Match** — skip hash / hash only / hash + **delete** duplicate files (deletion is permanent)
  - **Enable Auto After** — speeds rescrapes via cutoff; disable temporarily if older content seems missing
  - **Temp Directory** — optional temp/`.part` root; empty = default. With both sites in tabs, give each its own: **Save** warns when OnlyFans and Fansly share one ([why](#onlyfans-and-fansly))
  - **Infinite Loop (Action Mode)** / **Default User & Black Lists** — mainly CLI/automation defaults (comma-separated list names)

<details><summary>Screenshot</summary>

<table>
  <tr>
    <td align="center"><img src="https://github.com/user-attachments/assets/e6d7c171-79e9-404d-8ae6-2cc7ce81d4e2" width="100%" alt="Configuration → Advanced on the OnlyFans tab: Dynamic Mode, API Path, Manual Dynamic Rules, Dynamic Rules URL, API Endpoint Overrides, Media Host Suffixes and the general options"><br><em>OnlyFans tab</em></td>
    <td align="center"><img src="images/Fansly-Config-Advanced.png" width="100%" alt="Configuration → Advanced on the Fansly tab: the OnlyFans-only request-signing rows are hidden, leaving Media Host Suffixes, Cache Mode, Download Bars, Sanitize Text, hash handling, Incremental Downloads, Temp Directory (hidden by Privacy mode), Infinite Loop, Default User List, Default Black List, Skip Unavailable Content, SSL Verify and Env Files"><br><em>Fansly tab</em></td>
  </tr>
</table>

On the Fansly tab, the OnlyFans-only rows (Dynamic Mode, API Path, Manual Dynamic Rules, Dynamic Rules URL, API Endpoint Overrides) are hidden.

</details>

- **Response Type** — customize how content type folders are named
  - Rename aliases for posts / messages / paid / archived / etc. These pair with `{responsetype}` / `{response_type}` in Directory Format

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/277d208c-cfe4-432a-850c-2a4e51841f54" width="600" alt="Response Type">

</details>

- **Overwrites** *(3.12.9 only)* — per-media-type overrides for file format, size limits, and more

Deep field docs, placeholders, and DRM Match % details: in-app **Help / README → Configuration**. Background: [OF-Scraper GitBook](https://of-scraper.gitbook.io/of-scraper).

## DRM keys, profiles and databases

### DRM Key Creation

<details><summary>Screenshots</summary>

<img src="images/DRM-Key-Creation.png" width="700" alt="DRM Key Creation on 3.17.1 after a successful run: the log shows the device info, the exported client_id.bin and private_key.pem files (not their contents), Key extraction completed successfully, and the Update Configuration dialog asks whether to save the two key paths to config.json and set Key Mode to manual; paths show {home} and the script path is hidden by Privacy mode">
<img src="https://github.com/user-attachments/assets/f862e757-df08-444a-95de-65010bfe6def" width="600" alt="DRM Key Creation Clean up">

</details>

A built-in tool for generating the DRM decryption keys required to download protected (DRM-locked) content. You need these keys if you want to download videos that are encrypted with Widevine DRM.

> **Note:** DRM key generation is **not supported in Docker**. Use the GUI on a normal host system (Windows/Linux desktop) instead of a container when generating `client_id.bin` and `private_key.pem`.

- **Fully automated** — downloads the Android SDK, sets up an emulator, and extracts the keys without any manual steps
- **Streams output** directly into the app so you can follow progress in real time — the Generate Keys button and live console are at the top of the page; Requirements & Information sits below the console
- **Auto-configures** — once keys are generated, it offers to save the two key paths to `config.json` and set Key Mode to `manual` (**Yes** / **No**). No need to edit `config.json` by hand
- **Virtualization checks** — checks that CPU virtualization / Hyper-V is available before running the Android emulator used for key extraction
- **Private key kept out of the log** — the device private key the tool prints is replaced with a "private key hidden" note in the page and the log file, so a log you share doesn't contain it. The key file itself is saved as normal
- Starting the key tool no longer affects the site tab it was started from
- OnlyFans only: the Fansly tab has no DRM Key Creation page (Fansly videos aren't DRM-protected)
- Accessible from the sidebar or via the quick link in the startup notice if CDM keys are not yet configured

> The key extraction process can take 10–90 minutes depending on your hardware. A progress log is shown throughout.

### Profile Manager

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/003fe840-0604-4c58-b16d-05c496639718" width="600" alt="Profile Manager">

</details>

Profiles let you maintain completely separate configurations and credentials — useful if you manage multiple accounts or want different download settings for different use cases.

- **Create** a new profile with a custom name
- **Rename** or **delete** existing profiles
- **Switch** between profiles — the active profile is shown in the navigation bar
- Each profile has its own `auth.json` and data directory

### Manage Databases

The **🗄️ Manage DBs** page (called Merge DBs before v500) has three tabs: **Merge user_data.db files**, **PostgreSQL** and **PostgreSQL creators**.

#### Merge user_data.db files

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/c7916662-5dc8-4f7d-a81a-47a136f93643" width="600" alt="Merge Database">

</details>

Merge data from one OF-Scraper database into another. This is useful if you have downloaded content across multiple profiles or machines and want to consolidate your records.

- Select a **source database** (the one to merge from)
- Select a **target database** (the one to merge into)
- Duplicate records are handled automatically — only new entries are added

#### PostgreSQL (optional, 3.18.0)

Open **Manage DBs** and choose the **PostgreSQL** tab.

**What it is.** By default OF-Scraper keeps each creator's records in a small `user_data.db` file (SQLite) of their own. These records include what was found, what was downloaded and what was unlocked. Since 3.18.0, it can instead keep every creator in one PostgreSQL database on a server you run. Nothing changes unless you turn it on, and you can switch back at any time.

**Benefits**
- **One place for everything.** Every creator, on both sites, is in one database, so you can query it and back it up as a whole (`pg_dump`).
- **Several computers, one library.** Two or more computers or containers can scrape into the same database at the same time. If both save the same row, the second keeps the first one's copy.
- **Other tools can read it.** Stash (`stash_sync --postgres`), dashboards and plain SQL can read it directly. IDs are numbers, yes/no columns are true/false and dates are timestamps.

**Side effects and things to know**
- **You run the server.** It must be PostgreSQL 15 or newer, with a login that can create tables in the database. [Setting up a PostgreSQL server](postgresql.md) has a Docker Compose example.
- **It isn't faster on one computer.** Scraping speed is set by the network and downloads, not the database.
- **No automatic backup copies.** The scraper backs up a `user_data.db` before upgrading it, but there's no equivalent for PostgreSQL. Back up with `pg_dump`.
- **Every profile shares the one database.** Data is split by site (OnlyFans and Fansly each get their own schema), not by profile.
- **Already-downloaded checks stay per creator**, just as with the files. Media is never skipped because another creator has it.
- **Merging user_data.db files still works only on `user_data.db` files.** It doesn't see anything scraped since the switch.
- **Your `user_data.db` files are never changed or deleted.** They aren't used while PostgreSQL is on; keep them as a backup from before the switch.
- **Driver.** PostgreSQL needs a driver (psycopg). Since 3.18.1 it's installed with ofscraper on most systems (Windows, macOS, and Linux on common processors), and the Docker image includes it; the tab's status line says whether it's there. The standalone `.exe` can't use PostgreSQL. Where the driver is missing, use **Install driver** on the tab. It installs the driver the same way ofscraper was installed, and if pipx or uv can't be found, it shows the command to run yourself:
  - pipx: `pipx inject ofscraper "psycopg[binary,pool]>=3.3.9"`
  - uv: `uv pip install --python <ofscraper's python> "psycopg[binary,pool]>=3.3.9"`
  - pip: `python -m pip install "psycopg[binary,pool]>=3.3.9"`

  Upgrading with the GUI patch script keeps the driver.
- **If the server can't be reached when the GUI starts**, the GUI opens anyway and the log says why (the command line stops instead). Scrapes stop with the same reason until the server is back, or until you change or turn off PostgreSQL on this tab.

**Turning it on**
1. **Connection.** Enter the host, port, database, user and password, then click **Test connection**. **Save and use PostgreSQL** tests the connection again and saves it. Before asking, it checks what the server already holds: on a server that already has your creators (set up from another computer, or earlier), it says so, and how many of your `user_data.db` files are for creators it doesn't have yet.
   - The address is saved to `postgresql.env` next to your OnlyFans `config.json`, readable only by your user. That file is listed under **Env Files** in both the OnlyFans and Fansly settings. The password is never written to `config.json`.
   - If the Fansly tab has never been opened, open it once, then save again.
2. **Bring your files in.** Do this before your next scrape: until then a creator PostgreSQL doesn't have yet looks new, and everything of theirs would download again. On a server that already has all your creators, there's nothing to bring in.
   - The folder defaults to your profile's `.data` folder. Click **Preview import** to see the files, creators and rows found, and anything that blocks them.
   - Then click **Import**. It's all or nothing, and your files aren't changed.
   - A creator that PostgreSQL already has is refused, so nothing is imported twice.
   - If two files hold the same creator (after a rename, for example), combine them with **Merge user_data.db files** first.
   - **Skip files that can't be brought in** imports the rest and lists the files it skipped.
3. **Restart the GUI** (both tabs). The scraper connects to the database once, at startup. The tab's status line says which database this window uses.

**Going back to `user_data.db` files**
- **Use user_data.db files again** stops listing `postgresql.env` and deletes it. Nothing in PostgreSQL is deleted.
- After a restart the scraper uses your old files as they were before the switch, without anything scraped since.
- **To keep what was scraped since:** first **Export** to an empty folder, choosing one site at a time when both have rows. Each creator gets `<folder>/<creator id>/user_data.db`. Then merge those files into yours with **Merge user_data.db files**.

**What the GUI does with PostgreSQL on**
- These use PostgreSQL:
  - scraping and downloads
  - check mode
  - the results table and its "DB: downloaded/total" counts
  - showing only what's new since the last run
- **Delete model DB** (Advanced Scrape Options) deletes the creator's rows from PostgreSQL and keeps their old `user_data.db`.
- The **PostgreSQL creators** tab lists and deletes creators (below).
- The one-time OnlyFans folder move updates the download folders recorded in PostgreSQL too.

**Docker:** `OFSC_DATABASE_URL` can also be set under `environment:` in `docker-compose.yml`. If you save a connection on this tab as well, the saved one wins, because env files override the environment. Use one or the other.

**Before importing or exporting:** make sure no scrape is running in either tab, including daemon mode.

#### PostgreSQL creators

Open **Manage DBs** and choose the **PostgreSQL creators** tab. It works once this window uses PostgreSQL (after the restart in step 3 above).

**The table.** Pick **OnlyFans** or **Fansly**. Each creator in the database for that site gets a row:

| Column | What it is |
|---|---|
| Creator, ID | The username seen last, and the creator's ID |
| Media, Downloaded, Not downloaded | Media found, and how many of them are downloaded (a media in several posts counts once) |
| Size | Total size of the downloaded files |
| Posts, Messages, Stories, Other | Rows saved for each (Other: other posts and products) |
| Newest post, Last seen | The newest media's post date, and when the username was last seen |

- Click a column heading to sort, and type in **Filter by name or ID** to narrow the list.
- Select one creator to see every username they've had (with dates) and their media by area (Timeline, Messages, Archived…) and type, with how many are downloaded.
- **Refresh** reads the database again. The tab shows the database as it was when it was read.
- With Privacy mode on, names and IDs are hidden; the filter still matches them.

**Deleting a creator.** This is the PostgreSQL version of deleting a creator's `user_data.db`, to scrape them from scratch:

1. Select one or more creators (Ctrl or Shift to select several).
2. Click **Delete selected creators…** and confirm. The dialog lists them with their counts.

- Their records go: what was found, downloaded and unlocked. The next scrape treats everything as new and **downloads it all again**. A file that is already there with the same content is kept, so you don't get a second copy; a different file with the same name is saved as `name_<media id>`.
- **Downloaded files are never deleted.**
- **Also forget their usernames** (on by default) removes their usernames too, as deleting the file did. They then leave the list until they are scraped again. Turn it off to keep them listed with no media.
- It's all or nothing: if a scrape is writing that creator's rows at the same moment, nothing is deleted and the tab says why.
- The button is off while this window is scraping. Make sure the other tab and daemon mode aren't scraping either.
- It can't be undone. Back up first with `pg_dump` if unsure ([PostgreSQL](postgresql.md#backups)).

## Tools

<details><summary>Screenshot</summary>

<img src="images/Tools-Page.png" width="700" alt="The Tools page on the OnlyFans tab: the Tool list with Check my setup chosen, its description, Also test the login with the site, the Run and Cancel buttons, and the Check my setup report in the Output box with PASS, WARN and SKIP rows">

</details>

The **🧰 Tools** page (3.18.2 and later) runs OF-Scraper's tools for the tab's site. They work on your downloads and databases without scraping. Pick a tool, pick a creator if it needs one, and press **Preview** (or **Run** for tools that only report). The output appears in the box below as it runs.

| Tool | What it does | Second button |
|---|---|---|
| **Check my setup** (`doctor`) | Checks the config, login, CDM keys, FFmpeg, folders and database for this site, and says what to fix. On the Fansly tab the OnlyFans login and CDM keys are skipped. **Also test the login with the site** contacts the site | — |
| **Check downloaded files** (`verify`) | Compares a creator's files with the database: files that are missing or the wrong size. **Compare file contents too** also finds damaged files (slower) | **Mark missing as not downloaded**: the next scrape downloads them again. Files on disk aren't touched |
| **Rename files to the current name format** (`rename_to_format`) | After you change the file or folder format in Configuration, lists the new name of each existing file | **Rename the files**: renames and moves them, updates the database and writes an undo file (the output says where). `user_data.db` files only, not PostgreSQL |
| **Move files after a username change** (`move_creator_files`) | Lists the files in the folder of a creator's old username | **Move the files** to the current name's folder and update the database |
| **Find files that overwrote each other** (`recover_collisions`) | Finds downloads that were saved to the same file name, where one replaced the other | **Mark them for download**: the next scrape gets each one again. Writes an undo file |
| **Show creators' past usernames** (`creator_names`) | Every username each creator account has been seen with | — |
| **Scan downloads for ads** (`scan_ads`, 3.20.0) | Lists a creator's (or all creators') downloaded images that are ads: promo stickers, selling text (with Tesseract OCR) and blurred previews | **Move them to _quarantined_ads**, marked so they aren't downloaded again |
| **Import OF-DL history** (`import_ofdl`, 3.20.0, OnlyFans tab only) | Reports what of OF-DL's download history (from the folder you choose) would be copied | **Import the history** into this profile's databases, so OF-DL's downloads aren't downloaded again |
| **List creators I bought from** (`--list-paid-creators`, 3.19.0, OnlyFans tab only) | Every creator you bought anything from, with their account id and how many posts and messages you bought, expired and deleted accounts included. Reads your purchases from OnlyFans; nothing is downloaded | — |
| **Sync to Stash** (`stash_sync`, 3.19.0) | Fills [Stash](https://stashapp.cc) with the creators, studio, dates, captions, links and tags of the creator's downloads (Fansly posts and messages also get a gallery). Pick a creator or **All creators**. The preview asks Stash what would change. Settings: **Stash address** (as your browser shows it, e.g. `http://localhost:9999`), **API key** (only if Stash has a password), **Path maps** (when Stash sees the folders at other paths, e.g. Stash in Docker: `D:\OnlyFans=/data`, one a line); options: **Have Stash scan the download folders first**, **Mark them as organized**, **Don't add tags**; **Sync after each scrape** (below) | **Write to Stash**: fills empty fields and creates missing performers, studios, tags and galleries. Nothing already set in Stash is changed |

- Tools that change something only report at first. The second button becomes available after a **Preview** of the same tool and creator, and asks you to confirm
- The second button is off while this tab is scraping. Make sure no scrape of that creator is running in the other tab or in daemon mode either
- **Cancel** stops a running tool
- The creator list comes from the profile's `user_data.db` files, or from PostgreSQL when the tab uses it. **Refresh list** reads it again
- Each tool runs as `python -m ofscraper <tool>` (**List creators I bought from**: `python -m ofscraper --list-paid-creators`) with this tab's `config.json` and profile; the command is shown at the top of the output and in the log (`[GUI Tools] …`)
- With Privacy mode on, creator names in the output are masked
- **Sync after each scrape**: with it ticked, Sync to Stash runs by itself after each scrape on this tab, and after each daemon pass, for the creators the scrape finished. It runs only after a scrape that downloaded or updated metadata, never after a dry run. Stash scans their folders first, then the details are written with the saved settings and the **Mark them as organized** and **Don't add tags** choices. You don't need to have the Tools page open: the output shows there, and a sync that fails is a warning in the log. If another tool is running on the Tools page, the sync starts when it ends. A creator scraped for the first time is included once their database exists.
- **Sync to Stash** keeps its settings for the tab. The API key is shown as dots and given to the tool in its environment (`STASH_API_KEY`), never in the command or the log. **Check my setup** with **Also test the login with the site** also checks the saved Stash address. Before the first sync, add the download folder to Stash's library (**Settings → Library**) and scan it. In Docker, `localhost` is the GUI's container: use the Stash container's name or the host's address
- Every option of each tool: OF-Scraper's `reference/cli.md`

## Live

The **🔴 Live** page (3.20.0) records livestreams while the tab is open, **without a browser**: it is OF-Scraper's own recorder (the command line's `--live-watch`). On the OnlyFans tab streams are joined through Agora, on the Fansly tab read from their playlist. Recordings are saved as MP4 (with FFmpeg) under your save location, in `<site>/<creator>/Livestreams`, unless **Configuration** sets the livestream folders (`live_options`).

- **Start watching** checks who is live every **Check every** seconds (plus up to 10 random seconds) and records them, at most **At most at a time** together; the others wait for a free slot. On OnlyFans a creator is also checked as soon as OnlyFans says their stream started. **Check now** checks at once
- **Creators to watch**: **Everyone you follow**, or **Only these** (usernames separated by commas or spaces), and **Except** for creators never to record. These and the interval apply when watching starts again; **At most at a time** and **Also save the chat** apply at once
- **Also save the chat**: OnlyFans comments and the tips' total as subtitles beside the recording (kept 7 days); a `.jsonl` file on Fansly. **Open each recording in VLC** plays each one as it records (VLC has to be installed)
- **Discord**: a message when a recording starts (optionally with **@here**) and when it ends, through the webhook in **Configuration → Advanced**
- **Start watching when the GUI opens** starts watching again at the next start, if it was watching when the GUI closed
- **While watching (OnlyFans)**: **Download new posts and messages of** these creators as they arrive (with your usual options and filters, each as a short scan of its own), and **Mark these chats as read**. **Save lists** writes them to `config.json` (`live_options.download_new` and `live_options.mark_read`); a running watch takes a change within a few seconds
- The table shows the creators being watched, recordings first (on the Fansly tab with **Everyone you follow**, only those who are live: Fansly says only who is live). **Stop recording** ends one creator's recording (the file is finished first), **Record again** records their stream again, **Watch in VLC** shows a recording from about now on, and **Open folder** (or a double-click) opens the creator's recordings
- Scrapes and daemon mode go on beside it. Closing the GUI finishes the recordings first (up to 30 seconds)
- The **Live Stream Monitor** plugin records with a browser; the page warns when its auto-capture is on too, so a stream isn't recorded twice
- The page's settings are kept for the tab in `gui_settings.json` (`live_recording`). Every option: OF-Scraper's `reference/cli.md` (`--live-watch`)

## Running a scrape

The usual flow is **Select Action → Select Content Areas & Filters → Select Models → Scraping page → Start Scraping >>** (with an optional **Confirm scrape** review).

- Models load from the API in the background while you set options on the Areas page; an inline progress indicator shows loading state
- Filters set on the Areas page carry over to the Scraping page sidebar when models are confirmed
- The **Username filter** on the Areas page pre-narrows the model list

### Select Action

<details><summary>Screenshots</summary>

<table>
  <tr>
    <td align="center"><img src="images/Select-Action-OnlyFans.png" width="100%" alt="Select Action on the OnlyFans tab (3.17.1): Download content from a user (with the User Lists box), like/unlike, download + like/unlike, scrape by URL, Update metadata, Download all purchased content, and the Check Modes"><br><em>OnlyFans tab</em></td>
    <td align="center"><img src="images/Select-Action-Fansly.png" width="100%" alt="Select Action on the Fansly tab: Download content from a user with the My Lists box (lists you made on Fansly), Scrape individual posts by URL or Post ID, and the Check Modes for timeline/walls posts, messages and paid content; the OnlyFans-only actions are hidden"><br><em>Fansly tab</em></td>
  </tr>
</table>

</details>

The starting point of every scrape. Choose what you want OF-Scraper to do:

- **Download** — download media files from your subscribed creators
  - **User Lists** — enter one or more list names from your account (comma-separated) to load only the models on those lists. Leave blank to load all subscribed models. If a name isn't one of your lists, or the lists are empty, the GUI says so and names the lists you have; to load only certain creators, start with `ofscraper --gui -u name1,name2` (see [Starting with only some creators](#starting-with-only-some-creators--u)). Equivalent to `-ul` / `--userlist` (also works for [CLI auto-start](#cli-auto-start)); `-ml` / `--ml` / `--my-list` is the same option under Fansly's name. On the Fansly tab the field is called **My Lists** and takes lists you made on fansly.com; the built-in VIP Accounts, Blocked, Muted and DM Allow lists can't be used
- **Like/Unlike** — automate liking or unliking posts. Only posts inside the **Post Date Range** filter are liked or unliked. While it runs the button reads **Liking…** / **Unliking…**, and the **Liked** column updates as each post is done
- **Update metadata** — bring your database up to date without downloading; see [below](#update-metadata-no-downloads)
- **Download all purchased content (all creators)** — everything you've bought, from every creator; see [below](#download-all-purchased-content-all-creators)
- **Check modes** (Post Check, Message Check, Paid Check, Story Check) — browse all content for a creator in a table and pick what to download; see [Check Mode](#check-mode)
- **Scrape individual posts by URL or Post ID** — paste post URLs or IDs, skipping model and area selection; see [below](#scrape-individual-posts-by-url-or-post-id)

On the Fansly tab, only **Download** (with My Lists) and the check modes (without Story Check) are offered; see [Fansly differences](#onlyfans-and-fansly).

After selecting an action, click **Next** to move on. After models load, a **Reload Models** button in the navigation bar re-fetches them without going back to the start.

#### Update metadata (no downloads)

<details><summary>Screenshot</summary>

<img src="images/action-update-metadata.png" width="600" alt="Select Action with Update metadata chosen: Metadata mode Update (recommended), Check or Complete, plus Mark unmatched media as locked and Check file hashes this run (slower)">

</details>

Updates the database for the chosen models and areas **without downloading anything**. Use it after moving or restoring your download folder, or when files you already have show as not downloaded. Equivalent to `ofscraper metadata`.

- **Mode**
  - **Update** (recommended, `-md update`) — files already on disk are marked as downloaded (with their current filenames), then post info is refreshed from the API
  - **Check** (`-md check`) — only refreshes post info; download status and filenames are not changed
  - **Complete** (`-md complete`) — marks **everything** in the chosen areas as downloaded, even media not on disk, so later downloads skip it (asks you to confirm)
- **Mark unmatched media as locked** (`--mark-stray-locked`) — media the API no longer returns for the chosen areas is marked as locked
- **Check file hashes this run** — reads every matching file and stores its hash, for this run only. Slower on large folders

Pick areas and models as usual. The run happens once (no daemon); when it finishes, the table reloads so the Downloaded column shows the new status.

#### Download all purchased content (all creators)

<details><summary>Screenshot</summary>

<img src="images/action-purchased.png" width="600" alt="Select Action with Download all purchased content chosen: Exclude creators box, Pick… button and media types, with the Pick… list open (Privacy mode on, every creator shown as Hidden for Privacy)">

</details>

Downloads everything you have bought (PPV messages and paid posts) from **every** creator, including expired subscriptions and deleted accounts that can't be picked on the Models page.

- **Exclude creators** — usernames to skip, comma-separated (`--excluded-username`). **Pick…** lists the creators OF-Scraper knows about
- **Media types** — Images / Videos / Audios

The Areas and Models pages are skipped; the run starts when you click **Next** (after the usual confirmations). If one creator can't be prepared, the log shows a **WARNING** with that creator's name and the reason, and the others still run. The older **Scrape entire paid page** checkbox on the Areas page is different: it only covers the models you select.

#### Scrape individual posts by URL or Post ID

<details><summary>Screenshots</summary>

<table>
  <tr>
    <td align="center">
      <img src="https://github.com/user-attachments/assets/35f61e72-fab7-46b2-a637-082bfa558cf8" width="100%" alt="Scrape individual posts">
    </td>
    <td align="center">
      <img src="https://github.com/user-attachments/assets/b8df0702-ff0a-4fd5-98fc-3ab3cf141c42" width="100%" alt="Scrape individual posts by URL or Post ID">
    </td>
  </tr>
  <tr>
    <td align="center" colspan="2">
      <img src="images/Scrape-Posts-Fansly.png" width="50%" alt="Scrape by Post URL / ID on the Fansly tab: Fansly post links or post IDs, one per line or comma-separated; the creator is found from each post"><br><em>Fansly tab</em>
    </td>
  </tr>
</table>

</details>

A dedicated action for downloading specific posts without going through model or area selection.

**How to use:**
1. On the **Select Action** page, choose **Scrape individual posts by URL or Post ID** and click **Next**
2. On the URL input page, paste one or more post URLs or post IDs — one per line, or comma-separated
3. Click **▶ Start Scraping**

**Accepted formats on OnlyFans:**
- Full post URL: `https://onlyfans.com/123456789/username`
- Post ID only: `123456789`
- One message: `https://onlyfans.com/my/chats/chat/<creator id>/?firstId=<message id>` (right-click its row in the table → **Copy link for manual download**)
- Profile URL: `https://onlyfans.com/username` (scrapes all accessible posts for that creator)

**On Fansly** (patch v550 and later):
- Post link: `https://fansly.com/post/123456789012345678`
- Post ID only: `123456789012345678`
- Conversation (3.19.0 patch): `https://fansly.com/messages/123456789012345678`, every message with that creator, within the **After**/**Before** dates when you set them
- One message (3.19.0 patch): `https://fansly.com/messages/123456789012345678/123456789012345679`

The creator is found from each post or conversation, so several creators can be mixed in one run. Profile links aren't accepted on Fansly.

**Notes:**
- Model selection and area selection pages are skipped entirely
- Multiple URLs/IDs can be entered at once — separate by newlines or commas
- Lines starting with `#` are treated as comments and ignored
- Equivalent to the TUI command `ofscraper manual --url <url>`

### Select Content Areas & Filters

<details><summary>Screenshot</summary>

<table>
  <tr>
    <td align="center"><img src="images/Theme-Dark-OnlyFans.png" width="100%" alt="Select Content Areas &amp; Filters on the OnlyFans tab: content areas (Profile, Timeline, Pinned, Archived, Highlights, Stories, Messages, Purchased, Streams, Labels), media types, post text, additional, advanced and daemon options; Next: Select Models in the bottom-right corner"><br><em>OnlyFans tab</em></td>
    <td align="center"><img src="images/Theme-Dark-Fansly.png" width="100%" alt="The same page on the Fansly tab: content areas Timeline, Messages, Purchased and Walls"><br><em>Fansly tab</em></td>
  </tr>
</table>

</details>

Choose which types of posts to scrape and apply filters before the scrape begins:

- **Content areas** — Profile, Timeline, Pinned, Archived, Highlights, Stories, Messages, Purchased, Streams, Labels
- **Post Date Range** — filter content by post date using independent **After** and **Before** controls; each side can be enabled or disabled independently:
  - **Fixed date** — pick a specific calendar date with the date picker
  - **Relative** — enter a number + unit (e.g. *7 days ago*); the date is computed fresh at each scrape run so saved relative settings always mean the last N days
  - Equivalent to the `--after` / `--before` CLI flags
- **Media type filter** — limit the scrape to Images, Videos, and/or Audios
- **Post count limit** — cap the number of posts fetched per creator
- **Rescrape everything** — force a full history scan, ignoring the "start after last seen" cache; use this after changing filters or to do a complete rebuild
- **Include Post Text** — saves each post's text as a `.txt` file with the creator's downloads (with the default folder format, in a `Text` folder inside the area's folder, e.g. `Posts/Text`). Text files are written even when a run finds no new media. The Discord run card and the log show *Text files: N saved, N skipped, N failed*
  - **Name text files from post text** — names each `.txt` from the post's caption (cut to **Text Length**) instead of the post ID. An empty caption falls back to the post ID
- **Video quality** — choose **Default**, **240**, **720**, or **source**; equivalent to the `-q` / `--quality` CLI flag
- **Daemon Mode** — set a repeat interval (1–1440 minutes) so the scraper runs automatically on a schedule; optional **Refresh the creator list before each run**, system notification, sound alert, and **@here Discord ping when new content is found**. See [Daemon mode](#daemon-mode-auto-repeat-scraping)
- **Dry run** (3.18.2, Advanced Scrape Options) — see [Dry run](#dry-run)
- **Allow duplicates** — off (the default), media that appears in several posts is downloaded once. On, it is downloaded once for each post, with its own file name (OF-Scraper's `--allow-dupes`). A message that Purchased also lists counts as one post. (3.18.0 and later; the older **Also keep Messages + Purchased copies** sub-option is gone)
- **Username filter** — pre-filter the model list to only show specific creators

Once you're happy with your selections, click **Next** to load and choose your models.

Settings on this page are **not saved automatically**. Use the buttons in the lower-right of the navigation bar to manage persistence:
- **Save Settings** — saves the current selections to `gui_settings.json` so they are restored on the next launch (shows a confirmation dialog before saving)
- **Reset Settings** — clears all saved area settings and restores every option to its default state (shows a confirmation dialog before resetting — defaults to No to prevent accidental clears)

#### Dry run

<details><summary>Screenshot</summary>

<img src="images/dry-run-report.png" width="600" alt="The Dry run window after a dry run of one creator: how many files a download would attempt, per area, with a few example paths, and the Show Details button">

</details>

**Advanced Scrape Options → Dry run** (3.18.2, OF-Scraper's `--dry-run`) shows what a download would do without doing it:

- The scan runs as usual, but **nothing is downloaded and nothing is changed**: the creator databases and the cache are copied for the scan, and the copies are removed afterwards
- When it ends, a **Dry run** window says how many files a download would attempt, per creator and area, with a few example paths. **Show Details** has the whole report; it's in the log too
- Counts are "up to": size limits and a skip script are only decided during a real download
- Download runs only. It doesn't work with PostgreSQL (the run stops and says so) or with daemon mode (ticking one unticks the other), and no Discord summary is sent
- It isn't saved with the other options, and **New Scrape** or **Reset Settings** unticks it

### Select Models

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/2cec0d50-a4a8-4180-8202-bde316003406" width="600" alt="Select Models">

</details>

A searchable, filterable table of all creators you are subscribed to. From here you can:

- **Search** by username, display name, or any column
- **Right-click** any cell to instantly filter the table by that value
- **Sort** by clicking any column header
- **Select** individual creators or use Select All / Select None
- **Click a username** — toggles that model's checkbox (avatar click still opens OnlyFans without changing selection)
- **Show Avatars** — toggle to display each creator's profile picture alongside their name in the table. Clicking an avatar opens that creator's OnlyFans page in your browser
- The footer shows how many rows are displayed vs the total (e.g. `42 / 1200 rows (filtered)`)
- **Ticked models hidden by the search box** stay selected. The count turns orange, e.g. `3 / 17 selected (1 hidden by search)`, and **Next >>** asks whether to scrape all ticked models, only the ones shown, or go back (the default)

  <details><summary>Screenshot</summary>

  <img src="images/models-hidden-search.png" width="600" alt="Select Models with Privacy mode on: the count reads 3 / 17 selected (1 hidden by search) and the Selected Models Hidden by Search dialog offers Scrape all 3, Only the 2 shown, or Go back">

  </details>

- **Reload Models** — a **Reload Models** button appears in the navigation bar after models load, letting you re-fetch the model list without going back to the Select Action page
- The list always shows the creators loaded last: after **Back** to change the user list (or clear it), **Next** lists the new set, and after a scrape **New Scrape** lists every subscription again, not only the creators the last run used

Click **Next >>** when you have selected the creators you want to process. That opens the **Scraping page** (media table), where you review filters and start the job.

### Scraping page

<details><summary>Screenshot</summary>

<table>
  <tr>
    <td align="center"><img src="images/Scraping-Page-OnlyFans.png" width="100%" alt="Scraping page on the OnlyFans tab during a daemon run (Privacy mode on): Cancel and Stop Daemon in the toolbar, the filter sidebar, the media table with Download Cart, Downloaded, Duplicate and Unlocked columns, the log below, and the status strip with Running, Auth, Config and Key chips and the download progress bar; post IDs and the log are blurred"><br><em>OnlyFans tab</em></td>
    <td align="center"><img src="images/Scraping-Page-Fansly.png" width="100%" alt="Scraping page on the Fansly tab during a daemon run (Privacy mode on), with a dot on the Fansly tab while it downloads: the same toolbar, filters, media table, log and status strip; post IDs and the log are blurred"><br><em>Fansly tab</em></td>
  </tr>
</table>

</details>

The main scrape workspace after models are selected. Until you press **Start Scraping >>**, the table may show **Ready to scrape** with guidance to begin fetching media for your selected models and areas.

**Toolbar**
- **Filters** — show/hide the left filter sidebar (collapsible; remembers width)
- **Reset** / **Apply Filters** — clear or apply table filters
- **Start Scraping >>** — begin the scrape for the selected models/areas (may open **Confirm scrape** first — see below)
- **New Scrape** — return to the start of the wizard (asks to cancel first if a run is active)
- **Open Downloads Folder** — opens your configured Save Location in the file manager
- **History** — recent scrape / check runs (Details, Re-run, delete)
- **Export CSV** — export visible (or selected) rows; respects Privacy mode usernames
- Check-mode-only cart actions (**Select All**, **Add Selected**, **>> Send Downloads**) appear only in check modes

**While a scrape runs**
- **Log panel** — streams OF-Scraper output in real time
- **Progress bar** (footer) — overall download progress and a running total of bytes downloaded. The byte count only ever goes up during a run and resets when a new scrape starts
- **Cart counter** (toolbar) — items queued for download (especially useful in check mode)
- **Cancel** — cooperative stop (API pagination, mid-file chunks, and between models); shows **Cancelling…** until the worker exits
- **Per-model badge bar** — live status chips above the table
- **Scrape summary** — at the end of each run, a TUI-style summary in the log: per-model action line plus **GLOBAL RUN TOTALS** (items, data transferred, videos/audios/images, skipped, failed)

**Table**
- **Filter sidebar** — text search (emptying the search box shows all rows again right away), media type, response type, downloaded/unlocked status, post date range, duration, price, IDs, and more. Click **◀ Filters** to hide it and give the table the full width; **▶ Filters** brings it back at the same width
- **Filter presets** — save / save as / rename / delete named filter sets; last-used restored on startup
- **Sort** by clicking a column header; **right-click** a cell to filter by that value
- **Column layout** — remembered width / order / visibility; **sticky columns** keep Number / Download Cart (and optionally UserName) visible while scrolling sideways
- **Click Post ID / Media ID** — opens the post, or a message's conversation, in your browser
- **Copy link for manual download** (right-click a row) — copies the link that `ofscraper manual --url` takes for that post or message
- **Duplicate column** (between **Downloaded** and **Unlocked**) — when the same `media_id` appears more than once (e.g. a post in both Timeline and Archived), every copy after the first shows **Duplicate** in orange; the download pipeline skips it. With **Allow duplicates** off (the default), those rows also show `Downloaded: False`
- The footer shows the row count, filtered vs total (e.g. `42 / 1200 rows (filtered)`)
- An empty-table overlay explains what to do when no rows are visible

<details><summary>Screenshots</summary>

<table>
  <tr>
    <td align="center">
      <img src="https://github.com/user-attachments/assets/a5903ecf-8192-473c-9bc2-ca8125c4000b" width="100%" alt="Duplicate Column">
    </td>
    <td align="center">
      <img src="https://github.com/user-attachments/assets/3d6cdf5a-9208-41e6-9e93-4e08f8514c92" width="100%" alt="Table with sticky columns">
    </td>
  </tr>
  <tr>
    <td align="center">
      <img src="https://github.com/user-attachments/assets/ac4bb037-c9e9-481e-bdcf-377ddc470062" width="100%" alt="History toolbar">
    </td>
    <td align="center">
      <img src="https://github.com/user-attachments/assets/c180f03f-65bd-43eb-873a-8bf4dde20b26" width="100%" alt="Post ID / Media ID link cells opening OnlyFans">
    </td>
  </tr>
  <tr>
    <td align="center">
      <img src="https://github.com/user-attachments/assets/b6611159-7970-4556-898f-84e552e2c05f" width="100%" alt="Export CSV">
    </td>
    <td align="center">
      <img src="https://github.com/user-attachments/assets/b616a244-b630-4654-8980-07a903f28c4a" width="100%" alt="Cancel">
    </td>
  </tr>
</table>

</details>

#### Status strip and health chips

<details><summary>Screenshots (before, during and after a scan)</summary>

**Before scan**

<img src="https://github.com/user-attachments/assets/3f7e2241-1dbc-45f1-93ab-ea735e9a76c5" width="100%" alt="Status Strip Before Scan">

**During scan**

<img src="https://github.com/user-attachments/assets/53770370-5d6c-4830-9e35-cf25294ff74b" width="100%" alt="Status Strip During Scan">

**Scan finished**

<img src="https://github.com/user-attachments/assets/acc32487-ef11-4796-b06a-1d973f9eeb3b" width="100%" alt="Status Strip Scan Finished">

</details>

<details><summary>Screenshot: Failed</summary>

<img src="images/status-failed.png" width="700" alt="The status strip after a run that couldn't reach the site: a red Failed badge and Scrape failed — see the error message and the log, with the error box above">

</details>

- Unified footer: phase badge (Ready / Running / Cancelling / Daemon / Complete / **Failed**), status text, progress, row count. **Failed** (red) means the run stopped with an error, for example the site couldn't be reached; the status text says *Scrape failed — see the error message and the log*
- Live **elapsed timer** while a scrape is running
- Clickable **Auth**, **Config**, and **Key** health chips (green / orange / red) — hover for detail; click to open the matching settings page
- Live **per-model badge bar** above the table during scrapes
- After a run, a **Download failures** dialog lists failed items (filter table / add to cart in check mode). A failed download is retried once with fresh links; items the retry downloaded aren't listed
- Console panel **height is remembered** across relaunch / returning to the scrape page

### Confirm scrape (pre-start review)

<details><summary>Screenshot</summary>

<img src="https://github.com/user-attachments/assets/e66b13cf-45a1-491f-a91c-52cf3a2d3283" width="600" alt="Confirm scrape — Review this scrape before starting">

</details>

Before a larger or high-impact job starts, **Start Scraping >>** opens a **Confirm scrape** dialog titled **Review this scrape before starting**. Use it to double-check the job, then **Start Scraping** or **Cancel**.

The summary includes:
- **Actions** — e.g. download, like/unlike, metadata, or a check mode
- **Models** — count and names (shown as `[Hidden for Privacy]` when Privacy mode is on)
- **Areas** — content areas selected on the Areas page (Timeline, Messages, Labels, …)
- **Media types** — Images / Videos / Audios (or config default)
- **Options** — high-impact flags when enabled, for example:
  - **Dry run** (listed first: nothing is downloaded or changed)
  - Allow duplicates
  - **Rescrape everything** (emphasized)
  - Scrape entire paid page
  - Daemon interval
  - Date filter range
  - Manual URL/ID count (manual scrape)
  - **Delete model DB** / **Delete downloaded files** (emphasized as destructive)
- **Rough ETA** — a low–high minute band (e.g. `~5–60 min (large job — time varies with content volume)`), with a note that ETA is only a guide until the scrape measures real media volume

**When the dialog appears**
- Always for **destructive** options (delete DB / delete downloads)
- Also for high-impact jobs: rescrape everything, allow duplicates, scrape paid page, daemon mode
- Also for multi-model runs (2+ models), many areas (4+), check mode, or large manual URL lists (10+)
- Small single-model jobs with no high-impact flags may start without prompting

**Don't ask again**
- Checkbox: **Don't ask again for typical jobs (still warn for delete DB/files)**
- Saves `skip_scrape_confirm` in `gui_settings.json` and skips typical confirms afterward
- Destructive delete-DB / delete-files jobs **always** confirm, even after opting out

Related prompts on the same page: **disk space** check against Save Location before start, and **Confirm downloads** when a check-mode cart has 25+ items (see [Safer cancel and confirms](#safer-cancel-and-confirms)).

#### Safer cancel and confirms

<details><summary>Screenshot: Confirm downloads</summary>

<img src="images/confirm-downloads.png" width="700" alt="Check mode with 786 items in the cart: the Confirm downloads dialog shows items in cart, models, counts by type and by model (masked in Privacy mode), a rough ETA, and a Don't ask again for large carts option">

</details>

<details><summary>Screenshot: Cancelling…</summary>

<img src="images/cancelling.png" width="700" alt="Scraping page after Cancel: the toolbar buttons read Cancelling… and the status says Cancelling… finishing current work while the current download finishes">

</details>

- **Cancel** shows a Cancelling… state and cooperatively stops API pagination, mid-file chunk downloads, and between models — not only between queued media items
- **Confirm downloads** when the check-mode cart has 25+ items
- **Disk space check** before scrape / Send Downloads against Save Location
- **Config validation** on Save and before scrape (File Format uniqueness tokens, Directory Format under Save Location, FFmpeg path, etc.)

### Check Mode

<details><summary>Screenshot</summary>

<table>
  <tr>
    <td align="center"><img src="images/Check-Mode-Table-Locked-OnlyFans.png" width="100%" alt="Post Check on the OnlyFans tab (Privacy mode on): Cart: 3 items with Select All, Deselect All, Add Selected, Remove Selected and Send Downloads in the toolbar; rows marked [downloaded], three marked [added], and paid media not bought shown greyed as Locked with Downloaded N/A; the check totals line in the log; post IDs blurred"><br><em>OnlyFans tab</em></td>
    <td align="center"><img src="images/Check-Mode-Table-Locked-Fansly.png" width="100%" alt="Post Check on the Fansly tab: the same toolbar and cart, with Locked, [added] and [downloaded] rows and the check totals line; post IDs blurred"><br><em>Fansly tab</em></td>
  </tr>
</table>

</details>

Check modes (**Post Check**, **Message Check**, **Paid Check**, **Story Check**) let you browse every piece of media for a creator before committing to a download. Instead of queuing everything at once, you see a full table first and pick exactly what to save.

- **Locked / paywalled items** are clearly labeled **Locked** in the Download Cart column — grey background, cannot be selected — so you can instantly see what is behind a paywall without trying to download it
- **Toggle rows** for download by clicking the Download Cart cell, then click **Send Downloads** to download only what you selected
- **Filters** work the same as on the main table — narrow by media type, response type, date range, price, and more
- **Progress bar** in the footer tracks each selected download individually: e.g. `3 / 10` as items complete
- Items update in real time as they finish: `[downloaded]`, `[skipped]`, or `[failed]`
- **Did I get everything?** Each check logs one line per creator, for example `Check for creator: 120 items, 110 downloaded, 6 not downloaded, 4 locked; images 70/70, videos 40/50 (4 locked)`. *Not downloaded* items can be added to the cart; *locked* ones haven't been bought. The site's own profile counts can be higher: Fansly, for one, counts reposts and media no longer on any post
- Running a normal scrape after a check in the same window uses your normal settings again (it no longer inherits the check's options and re-downloads everything)

**On Fansly** (3.17.1 and later), Post Check scans the Timeline and, if ticked, Walls (Fansly has no separate pinned, archived or stream lists); Message Check scans the creator's conversation and your purchases from them; Paid Check scans your purchases. Story Check is OnlyFans only.

#### Check options

<details><summary>Screenshot</summary>

<img src="images/check-options.png" width="600" alt="Select Action with Check messages chosen: the message filter (Paid / PPV only, Free messages only, All) and the Check options, Fetch fresh data from OnlyFans and Compare with files on disk">

</details>

When you pick a check mode on **Select Action**, a **Check options** box with two options appears below the check modes:

- **Fetch fresh data from OnlyFans** — check results are kept for 3 days so a repeat check is quick. Tick this to ignore them and fetch everything again (like `--force`). Use it when a creator posted something new in the last 3 days
- **Compare with files on disk** — an item counts as downloaded only if its file is still in your Save Location. Tick this after deleting or moving files to see them as **not downloaded** again, so you can add them to the cart. Without it, "downloaded" comes from the database only

**Check messages** also has a filter: **Paid / PPV only** (the default), **Free messages only**, or **All**. It decides which messages appear in the table.

> **Which check mode to use:**
> - **Post Check** — timeline, pinned, archived, streams, and label posts
> - **Message Check** — direct messages and PPV messages
> - **Paid Check** — explicitly purchased content
> - **Story Check** — stories and highlights

## Automation and notifications

### Daemon mode (auto-repeat scraping)

<img src="images/daemon-options.png" width="500" alt="Daemon Mode options on the Areas page: enable daemon mode, interval in minutes, system notification when a run finishes, system notification and sound alert when scraping starts, @here Discord mention when new content is found">

<img src="images/daemon-toolbar.png" width="700" alt="Between daemon runs: Start shows Daemon waiting…, a Stop Daemon button and Next run in 00:26 (≈ 2:17 PM) in the toolbar; the footer shows the Daemon phase badge, the Last run #1: 195 dl · 267.0 MB chip and the Next run countdown">

- Enable from **Select Content Areas & Filters → Daemon Mode**
- Sets an interval (1–1440 minutes) for repeated scraping runs
- **Refresh the creator list before each run** (3.18.2, OF-Scraper's `--refresh-users`): reads your subscriptions again before each run. If every creator was selected (or the run started with `--username ALL`), new subscriptions are added and ones that ended drop out, through the same filters and user lists as the first run. If you picked certain creators, they stay, minus any you're no longer subscribed to. If the list can't be read (for example the network is down), the last one is kept. The log says *Creator list refreshed: N creator(s)*. In Docker, add `--refresh-users` to `GUI_ARGS`, `ONLYFANS_GUI_ARGS` or `FANSLY_GUI_ARGS`
- While waiting between runs, a **countdown timer** is shown in the table toolbar with wall-clock ETA
- **Last-run chip** between cycles shows downloads / fails / size from the previous cycle
- Optional **system tray notification** when each run starts (all platforms)
- Daemon runs fill the table as they go, like a normal scrape (in Docker the table is filled when the run ends)
- Optional **sound alert** when each run starts (Windows)
- Optional **@here Discord mention** — when enabled, the Discord scrape summary is prefixed with `@here` only when new content was downloaded in that run. No ping is sent for runs that find nothing new. Requires a Discord webhook to be configured
- A **Stop Daemon** button appears in the toolbar; clicking it gracefully stops the loop after the current run

### Notification when a run finishes

**System notification when a run finishes** (Areas page, on by default): one desktop notification when a scrape, like or unlike run ends, also when it's cancelled or stops with an error, e.g. *Fansly: Scrape finished / 644 downloaded, 2 failed*. With both sites in tabs, it starts with the site's name. Works with or without daemon mode (daemon runs report their start instead). Saved with the other Areas page settings.

### Stopping or waking from outside (Linux / macOS)
- `kill <pid>` (SIGTERM) on the GUI cancels the current scrape and quits cleanly; `docker stop` does the same in Docker
- The command-line daemon (`ofscraper --daemon <minutes> …`) also stops cleanly on SIGTERM, the same way as Ctrl+C
- `kill -USR1 <pid>` on the command-line daemon starts the next run right away when it is waiting between runs (ignored while a run is in progress). In Docker: `docker kill --signal=USR1 ofscraper-gui`
- Windows has no equivalent signals; use **Stop Daemon** or Ctrl+C

### Starting with only some creators (`-u`)
- `ofscraper --gui -u creator1` (or several: `-u creator1,creator2`) loads only those creators, looked up one by one, instead of your whole subscription list. That's much quicker with a long list
- Select Models shows just those creators, all ticked. The Areas page says *Models loaded: N (named with -u)*, plus any names that found no creator (*not found: …*)
- **Load All Subscriptions** (next to Reload Models on the Areas page) switches to the whole list for the rest of the session
- A creator's old name works too: OnlyFans answers it with the current one
- `-u ALL` loads every subscription, as without `-u`. With action and area flags too, the scrape starts on its own (see [CLI auto-start](#cli-auto-start))

### Setting GUI options from the command line
`ofscraper --gui` takes the usual scrape options (all of them, with examples: [Command line](command-line.md)) and sets the matching controls when the window opens, e.g. `ofscraper --gui --after 12/1/2026` starts with **After** ticked and set to 12/1/2026. The command line wins over saved settings at launch; anything you change in the GUI afterwards is what a scrape uses.

| Option | Sets |
|---|---|
| `-a` / `--action` | The action on the Action page (`download`, `like`, `unlike`, `like,download`, `unlike,download`) |
| `-ul` / `--user-list` (`-ml` on Fansly) | **User Lists** on the Action page |
| `-o` / `--posts`, `-da` / `--download-area`, `-la` / `--like-area` | The **Content Areas** ticked (only those) |
| `-mt` / `--mediatype` | The **Media Types** ticked (only those) |
| `-af` / `--after`, `-be` / `--before` | **After** / **Before** dates in the filter panel, as a fixed date |
| `-q` / `--quality` | Video quality |
| `-ad` / `--allow-dupes`, `--dry-run`, `-sp` / `--scrape-paid`, `-t` / `--text` | Allow duplicates, Dry run, Scrape paid, Include Post Text |
| `-d` / `--daemon <minutes>`, `--refresh-users`, `-dp` / `--daemon-ping` | Daemon mode, its interval, refreshing the creator list, the Discord ping |
| `-dc` / `--discord <level>` | Discord updates and level (needs a webhook in Configuration) |
| `-ts` / `-es`, `-ro` / `-rf`, `-po` / `-psk`, `-fo` / `-fs`, `-lo` / `-ls` | Select Models filters: Status, Renewal, Promo, Free trial, Last seen |
| `--restricted any` / `only` / `skip` | Select Models filter: Restricted |
| `-cpn` / `--current-price-min`, `-cpm` / `--current-price-max` | Select Models price range |
| `-st` / `--sort`, `-ds` / `--desc` | Select Models sort order |

Other scrape options (for example `--label`, `--size-max`, `--block-ads`, `--media-id`) have no control in the GUI but still apply to every scrape in the session. The Areas page lists them under its title (*Also from the command line: …*), and the log names them when a scrape starts. With Privacy mode on, the page names only the options, not their values.

### CLI auto-start
- If launched with `ofscraper --gui` together with action, area, and username flags, the GUI wizard is skipped and scraping begins automatically — matching the TUI behavior for scripted/automated workflows
- User list auto-start: `ofscraper --gui -ul testing -a download -o all` (the option is `-ul` or `--userlist`; `--ul` with two dashes doesn't exist)
- Fansly My lists auto-start: `ofscraper --gui --site fansly --ml testing -a download -o all` (`--ml` is the same option as `-ul`)
- Unattended CLI / Docker `GUI_ARGS` auto-start skips interactive scrape-confirm / disk / remote-key dialogs so a container can start without a click
- Configuration **warnings** (for example an FFmpeg path that doesn't exist in the container) are written to the log and the auto-started scrape goes ahead; an **error** that makes scraping impossible stops it with *Auto-start stopped* and the reason in the log. Runs you start by clicking still ask
- This is also how the Docker container starts a scrape automatically via the `GUI_ARGS` environment variable (see [Docker](docker.md))

### Discord webhook integration

The GUI includes a Discord webhook toggle that controls whether scraping activity is posted to your configured Discord channel.

**Discord toggle (GUI)**
- A Discord enable/disable toggle is available on the scrape settings pages (all versions)
- When enabled and a webhook URL is set in Configuration → General, notifications are sent during the scrape
- When the `--discord` flag is also passed on the command line, the CLI value takes precedence

**Notification level selector**
- Choose **SUMMARY**, **LOW** or **NORMAL**. Defaults to **LOW**
  - **SUMMARY** (3.18.2): one short message per run (each daemon run too), e.g. *OnlyFans, main_profile: 1 creators, 0 new files (0 bytes), 0 failed. Took 4 s.* Creators that didn't finish are counted too. Nothing else is sent, not even the per-run scrape summary or an @here mention: the quietest choice for a daemon
  - **LOW**: warnings, errors and the run summary
  - **NORMAL**: every progress message

  <details><summary>Screenshot: SUMMARY</summary>

  <img src="images/Discord-summary.png" width="600" alt="A run at the SUMMARY level in Discord: the only message it sends, from OF-Scraper · OnlyFans: OnlyFans, main_profile: 1 creators, 0 new files (0 bytes), 0 failed. Took 4 s.">

  </details>

- On first enable, a one-time prompt asks if you want to save `LOW` as the permanent default in `gui_settings.json`
- In 3.14.3 and 3.12.9, Discord always fires at the `NORMAL` level with no selector

**How runs look in Discord** (3.17.1 and later, LOW and NORMAL)
- Messages post as **OF-Scraper · OnlyFans** or **OF-Scraper · Fansly**, and each run starts with *▶ Scrape started · <site> · N models*
- Lines are sent together, one message per creator, instead of one message per line (this also keeps under Discord's rate limit)
- The Final Stats Summary is in a code block so its columns line up; the run totals are a card, green when nothing failed and red when something did
- **Show model avatars** (next to the level): off by default, so model avatar links are left out and Discord shows no link previews. Tick it to post each model's avatar picture. Saved as `discord_avatars` in `config.json`, so command-line runs use it too. Fansly's avatar links are signed and Discord can't load them, so OF-Scraper downloads each Fansly avatar and uploads it with the message
- Privacy mode doesn't mask Discord messages

**Per-run scrape summary**

After each completed scrape run, a summary is automatically posted to your Discord webhook showing what was downloaded in **that run** alongside the cumulative totals from the database:

```
--- Scrape Results ---
[creator_username] 12 new this run [8 videos, 0 audios, 4 photos] | 12/198 total in DB
```

- Shows each creator's name, new files downloaded this run with type breakdown, and total downloaded vs total in DB
- Per-run counts reset to zero at the start of each run — if nothing new was downloaded, the summary shows `0 new this run`
- Sent at the `LOW` and `NORMAL` levels (`SUMMARY` sends its own one-line message instead)
- Requires a webhook URL configured in Configuration → General

**@here Discord ping** *(daemon mode, all versions)*

When using daemon mode, an optional **@here Discord mention when new content is found** checkbox is available in the Daemon Mode section:

- When enabled, `@here` is prepended to the scrape summary message — notifying your whole Discord server
- The ping is sent **only when new content was downloaded** in that run; runs that find nothing new send the summary quietly with no mention
- The checkbox is only active when daemon mode is enabled
- The preference is saved to `gui_settings.json` and persists across sessions

<details><summary>Screenshot</summary>

<img src="images/Discord.png" width="700" alt="A 3.17.1 run in Discord: messages from OF-Scraper · OnlyFans start with ▶ Scrape started · OnlyFans · 1 model, the progress lines for the creator are sent together, the Final Stats Summary is in a code block, a green Run finished · OnlyFans card shows downloads, data, skipped and failed, and the @here Scrape Results summary follows; the creator name is blurred">

</details>

## Download integrity and security

- **DRM Duration Match %** (default 98%) — reject empty/tiny muxes and files whose playback duration is too short vs expected; failed checks delete the bad file for retry
- Download stall watchdog and stricter `.part` finalize (Content-Range aware resume)
- Media / DRM / license URLs must use allowlisted hosts (`onlyfans.com`, `cloudfront.net`, and `fansly.com` on 3.17.1 and later; extend via Configuration → Advanced → **Media Host Suffixes** or `OFSC_MEDIA_HOST_SUFFIXES`)
- Download paths confined under Save Location (and temp root for `.part` files)
- Remote Key Mode (`cdrm` / `cdrm2` / `keydb`) warnings; new installs default to **manual** CDM; remote helpers never send session cookies
- About / sidebar update check against this GUI's GitHub releases (never PyPI); first-run welcome for `--gui` and plugins
- **API resilience** (Configuration → Advanced) — **API Path**, **Manual Dynamic Rules**, **Dynamic Rules URL**, **API Endpoint Overrides**, and **Media Host Suffixes** so many OnlyFans signing/path/CDN breaks can be handled from config without a code patch (see [Configuration](#configuration))
