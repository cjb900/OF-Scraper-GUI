[🏠 README](../README.md) · [Install](install.md) · [GUI guide](gui-guide.md) · [GUI reference](gui-reference.md) · [Command line](command-line.md) · [Docker](docker.md) · [PostgreSQL](postgresql.md) · [Plugins](plugins.md) · [Versions](versions.md) · [Troubleshooting](troubleshooting.md)

---

# Troubleshooting

The in-app **Help / README** page has the most detailed troubleshooting (especially **Auth Issues**). This page covers the common problems and where to look. For Docker-specific problems, see [Troubleshooting Docker](docker.md#troubleshooting-docker).

When reporting a problem, include your **GUI patch id** (sidebar version button → **About**, e.g. `20261214_gui_3_19_0_v552`) and the relevant log lines.

## The patch or the GUI won't install or start

- **Python:** 3.11 and 3.12 are supported, and newer versions also work. **If you run into issues with a newer Python version, use Python [3.11.6](https://www.python.org/downloads/release/python-3116/).** See [Install → Python version](install.md#python-version)
- **Linux: the GUI aborts at start** with `xcb-cursor0 or libxcb-cursor0 is needed to load the Qt xcb platform plugin` or `libGL.so.1: cannot open shared object file`: system libraries Qt needs are missing. Run the patch script again (3.17.1 `v490` or 3.14.7 `v491` and newer install them) or install them yourself. Qt names `xcb-cursor0` whichever X11 library is missing, so installing only that one may not be enough. See [Install → Linux system libraries](install.md#linux-system-libraries)
- **OF-Scraper not found:** the script asks how to install it, or use `--target /path/to/site-packages/ofscraper`. See [Install](install.md#if-of-scraper-is-not-detected)
- **Broken or corrupt install** (e.g. after an interrupted install, or `ofscraper` / the GUI fails to start with import errors): run the patch script for your version with `--force`, e.g. `python patch_ofscraper_3.18.2_gui.py --force`. It reinstalls OF-Scraper (3.18.2 here) and all GUI dependencies from scratch, then patches. See [Install → Repairing a broken install](install.md#repairing-a-broken-install---force)
- **`ofscraper --gui` runs the wrong copy:** if you are inside a source folder such as `OF-Scraper-3.19.0/`, run it from another folder (e.g. your home folder)
- **Undo the patch:** `python patch_ofscraper_3.19.0_gui.py --restore /path/to/backup` (the backup path is printed when you patch)

## Login and authentication

- If the model list won't load, the GUI offers **Retry**, **Go to Authentication**, **Dynamic Mode** and **SSL Verify**. See [Auth failure handling](gui-guide.md#auth-failure-handling)
- Credentials look right but loading still fails: try another **Dynamic Mode** (Configuration → Advanced). Behind a proxy or antivirus that inspects TLS, try **SSL Verify** = `false` (less secure)
- **"Network or server problem"** in Test Credentials or the model list means OnlyFans or the dynamic rules couldn't be reached, not that your login is wrong. Check your connection, VPN or proxy, and try again
- **Age verification (code 117)**: finish the verification in your browser, then copy the auth by hand (DevTools) from a request made after it, Save, and run **Test Credentials** again. Import Cookies and the browser login don't pick up the verified session. Steps: in-app **Help → Auth Issues → Age verification**
- **A scrape ends with "… rejected the login" or "Couldn't check the auth: …"** (3.18.1 and later): the run stopped instead of carrying on with a login that doesn't work; the status bar says **Failed**. *Rejected* means the site refused the saved login: update it on the Authentication page. *Couldn't check* means the site couldn't be reached (offline, VPN, firewall); your login may be fine. In daemon mode the next run starts on schedule
- **Check my setup** on the **Tools** page (3.18.2) checks the config, login, keys, FFmpeg and folders in one go and says what to fix. Tick **Also test the login with the site** to test the login too
- The in-app **Help → Auth Issues** walks through every capture method, including copying headers by hand from DevTools

## DRM videos are skipped or fail

- **"Key Mode is manual but the CDM files can't be used (…)"**: `client-id` or `private-key` under Configuration → CDM is blank or points to a missing file. The message is logged **once**, and DRM videos are skipped right away, without downloading or retrying. Photos and non-DRM videos still download. Fix the paths, or create keys with **DRM Key Creation**
- **DRM videos still download with a blank key path:** that's expected. Keys saved by earlier runs are reused, so videos you've downloaded before don't need the key files. To test without saved keys, run once with `OFSC_USE_WIV_CACHE_KEY=false` (this doesn't delete them)
- **Remote key modes** (`cdrm`, `cdrm2`, `keydb`) depend on outside services and may fail; **KeyDB** is currently not working. Prefer **manual**
- **Videos stuck as `.part`, or rejected after merging:** check the FFmpeg path in Configuration → Download (see below)

## "[WinError 3] The system cannot find the path specified" (Windows)

- The download finished, but the file's full path was too long for Windows (260 characters by default). This usually happens with long post text in file names
- Update to **v424** or later: OF-Scraper now shortens long file names to fit, and a rescrape picks up the items that failed
- To keep full-length names, turn on Windows long paths in an admin PowerShell, then restart:
  `New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force`
- You can also use a shorter Save Location or folder format, or set **Text Length** (Configuration → File Options)

## Photos fail with "the server sent an empty reply (200)"

- OnlyFans answered with an empty file. On some old OnlyFans posts (2017–2018 especially) the post lists a photo **twice**, under two media IDs with the same file name: one copy is the real photo, the other is empty. On the website the empty copy shows as *"The image could not be loaded"* in the post's gallery
- The real copy downloads normally, so the photo isn't missing. From **v540** (3.18.2) the empty copy counts as **skipped**, not failed, when its twin in the same post is downloaded; the log says *"OnlyFans lists this photo twice and this copy is empty"*. It's saved as a permanent skip, so later runs leave it out (`--retry-permanent-skips` tries it again)
- An empty reply **without** a downloaded twin still counts as failed: OnlyFans no longer has that photo's full-size file. OnlyFans usually still has a smaller **preview** of it (about 760 px wide). From **v541**, turn on **Configuration → Download → Save Preview When Photo Is Gone** to save that preview instead; the file name ends in `_preview`, and the log says *"saved its preview instead"*. It's off by default

## Downloads are very slow

- Check **Configuration → Performance → Download Speed Limit**. The limit only started working in v420. GUI versions before v420 saved it in the wrong unit, so `500` (meant as 500 KB/s) is now about 1 KB/s. The log warns once when the limit is this low. Set it again and save, or use `0` for unlimited

## FFmpeg

- FFmpeg **6 or newer** works, including FFmpeg 8
- **If you run into issues with a version above 7.1.1, use FFmpeg 7.1.1**
- Set the path in **Configuration → Download → FFmpeg Path**. The **Config** health chip in the footer flags a path that doesn't exist, and the startup check reminds you when none is set
- In Docker, use the FFmpeg that comes with the image

## Files lost to old filename collisions

Older versions (and a File Format with no unique token, e.g. `{date}-{time}_{count}`) could give two **different** media the same file name. Only one file was kept, but **both** were recorded as downloaded, so the lost one was never retried.

`recover_collisions` finds those media in a model's database and marks them **not downloaded**, so the next normal scrape fetches them again. It never touches your files, and it can only bring back media the site **still offers**.

**With the 3.18.2 or 3.19.0 patch, use the Tools page:** **🧰 Tools → Find files that overwrote each other**, pick the creator, **Preview**, then **Mark them for download** (an undo file is written; the output says where). It works with PostgreSQL too. The steps below are for the command line and older patches.

1. **Close OF-Scraper** (GUI and CLI).
2. Find the model's database: `<config>/<profile>/.data/<model_id>/user_data.db` (e.g. `~/.config/ofscraper/main_profile/.data/123456/user_data.db`; Windows: `%USERPROFILE%\.config\ofscraper\...`).
3. **Preview** (read-only):
   `python -m ofscraper.commands.recover_collisions "<path to user_data.db>"`
   On 3.18.2 and 3.19.0 the command is `python -m ofscraper recover_collisions "<path to user_data.db>"` (the `ofscraper.commands.…` form stops with an import error there; use this form in steps 4 and the undo too).
   Use the same Python that OF-Scraper is installed with (e.g. `~/.local/share/pipx/venvs/ofscraper/bin/python` for pipx on Linux).
4. **Apply** (saves an undo file next to the database first):
   `python -m ofscraper.commands.recover_collisions "<path to user_data.db>" --apply`
5. Run a normal scrape of that model. Your File Format must now give these media **different** names (e.g. include `{filename}` or `{media_id}`).

**Undo:** `python -m ofscraper.commands.recover_collisions "<db>" --undo "<db>.collision-undo-<id>.json"` previews; add `--apply` to restore.

Check the preview first: the same picture re-posted under a new media id shares a name with **identical content** (nothing was lost), and if you de-duplicated your library with **hard links**, different media really do share one file. The in-app Help (**Troubleshooting → Recovering files lost to old filename collisions**) has the full details.

## Downloaded files are missing, or named the old way

With the 3.18.2 or 3.19.0 patch, the **Tools** page fixes these without a full rescrape ([GUI guide → Tools](gui-guide.md#tools)):

- **Files deleted or moved by hand, but the GUI says they're downloaded:** **Check downloaded files** → Preview lists the missing ones; **Mark missing as not downloaded** makes the next scrape get them again. (Check mode's **Compare with files on disk** shows the same in the table.)
- **Changed the file or folder format and want old files to match:** **Rename files to the current name format** → Preview shows the new names; **Rename the files** renames them and writes an undo file
- **A creator changed username and their files are in the old folder:** **Move files after a username change**

## The GUI crashed or froze

Diagnostic files are written under your OF-Scraper config folder:

- `~/.config/ofscraper/gui_crash_logs/model_fetch_breadcrumbs.log`: recent UI and scrape steps (including whether a model fetch or scrape was running). Each line says which process wrote it (`host` for the tab window, `gui-onlyfans` or `gui-fansly`) and its PID. A `heartbeat` line every 30 seconds shows the window was still responding, and the host writes `child_exit` with the exit code when a site's window ends. Past 5 MB it's moved to `model_fetch_breadcrumbs.log.1`.
- `~/.config/ofscraper/gui_crash_logs/faulthandler.log`: native crash dumps when available

When reporting a problem, include the last ~30 breadcrumb lines and your GUI patch id. In Docker these files are on the mounted config volume.

Log files hide your login cookies, signed links and Discord webhook token. A webhook shows as `discord.com/api/webhooks/1234.../{hidden}`: enough to tell which one was used. Logs written before GUI patch v505 can still hold the full webhook address. If you shared one, make a new webhook in Discord and paste it into Configuration.

**Verbose Log** (bottom of the sidebar) shows every log level in the app and writes a separate verbose log file, which helps with harder problems.

## The window flashes or draws badly

On Windows and Linux the GUI turns on Qt's newer widget renderer (`QT_WIDGETS_RHI=1`) so opening the App Browser login doesn't make the whole window flash. If you see drawing problems instead, start the GUI with `QT_WIDGETS_RHI=0`, e.g. `QT_WIDGETS_RHI=0 ofscraper --gui`.

## Plugins

- Plugins aren't installed by the patch; get them from [`Available Plugins/`](../Available%20Plugins). See [Plugins → Getting the plugins](plugins.md#getting-the-plugins)
- A plugin with missing packages shows a one-click install dialog. If that fails, install the packages into the same environment as OF-Scraper (e.g. `pipx inject ofscraper <package>`)
