[🏠 README](../README.md) · [Install](install.md) · [GUI guide](gui-guide.md) · [GUI reference](gui-reference.md) · [Command line](command-line.md) · [Docker](docker.md) · [PostgreSQL](postgresql.md) · [Plugins](plugins.md) · [Versions](versions.md) · [Troubleshooting](troubleshooting.md)

---

# Testing tools (developer install)

For testing the GUI. A normal install doesn't have any of this.

## Installing them

Run the patch with `--testing`:

```bash
python patch_ofscraper_3.20.3_gui.py --testing
```

This adds the developer tools on top of the normal patch: a **Test control** button at the top right of the window, beside the OnlyFans and Fansly tabs, and the test control server. Nothing extra is installed from the internet: the server uses only Python's standard library.

- **Update now** keeps them: it runs the next patch with `--testing` again.
- Running the patch **without** `--testing` removes them (a copy goes in that run's backup folder).

## Test control (MCP)

Test control is an [MCP](https://modelcontextprotocol.io) server that lets a client such as Claude Code see and use the GUI window: switch between the OnlyFans and Fansly tabs, read either site's controls, tables and log, click, type, tick, choose, change page, and wait for something to show.

It's **off** until you turn it on:

1. Click **Test control: off** at the top right of the window, beside the tabs.
2. Tick **Allow test control while the GUI runs** and click **Save**.
3. Copy the command under **Add it to Claude Code** and run it once in a terminal, e.g.
   ```bash
   claude mcp add --transport http ofscraper-gui http://127.0.0.1:8764/mcp --header "Authorization: Bearer <token>"
   ```

The button then shows **Test control: on**, and **connected** while a client is using it. Every request is written to the log (the tool and which arguments, never typed text).

**One server for both tabs** (since v529). The window's server, on port **8764** (changeable in the panel), is the only one a client adds. Turning it on, or changing what it allows, does the same for both sites; each tab's own sidebar button reads **Test control: on (window)** and points to the window's panel. The window gives each site's own server a token only the window knows, so a client can't use a site's server directly. The first time, test control is on if it was on for either site before; settings are kept in `gui_test_control.json` in the config folder (readable only by you).

Each tool takes an optional `site` (`onlyfans` or `fansly`). Without it, the call goes to the tab that is showing.

**Keeping it out of screenshots** (since v530). Pictures taken with test control's `screenshot` never show the Test control buttons. For pictures you take yourself (for example for the docs), tick **Hide the Test control buttons** in the panel: both buttons disappear and test control keeps working. **Ctrl+Alt+D** in either tab opens the panel again (Ctrl+Alt+T before v575).

**Before v529** (or when each site opens in its own window, on macOS or Wayland without XWayland), each site has its own server: OnlyFans on **8765**, Fansly on **8766**, turned on from that site's sidebar button. If you added those to Claude Code before, remove them (`claude mcp remove ofscraper-gui-onlyfans`, `claude mcp remove ofscraper-gui-fansly`) and add `ofscraper-gui` instead.

**In the new (Rust) window** (since v575). Each site has its own server, as above: OnlyFans on **8765**, Fansly on **8766**, turned on from that site's **Test control** button at the bottom of the sidebar (or **Ctrl+Alt+D**). Add `ofscraper-gui-onlyfans` and `ofscraper-gui-fansly` to Claude Code with the command in each panel. `list_tabs`, `switch_tab` and `start_site` aren't there. `screenshot` shows the Rust window, switching to that site's tab first, with any dialog over the page.

### What a client can and can't do

| | |
|---|---|
| Where it listens | `127.0.0.1` only: other computers can't connect |
| Access | the panel's token (`Authorization: Bearer …`); **New token** stops old clients |
| Web pages | refused (a request with a non-local `Origin`), so a site open in a browser can't use it |
| Screenshots | **off** until **Allow screenshots** is ticked. A screenshot is sent to the client, and from there to its AI service, with whatever the window shows. Privacy mode hides names in the window, not in pictures. None is taken while a site shows its Authentication page or a login window |
| Like / Unlike | refused until **Allow Like / Unlike** is ticked: they act on your account |
| Typed text | never logged (it can be a password or a cookie) |

### Tools

| Tool | Does |
|---|---|
| `list_tabs` | each site: started, ready, downloading (the ● on its tab), and which tab is showing |
| `switch_tab` | show a site's tab |
| `start_site` | start a site that isn't running (its **Start** button); wait until `list_tabs` says ready |
| `gui_status` | the tabs, and the site's patch, current page and the page ids, status bar, whether a scrape or model load runs, open windows and dialogs |
| `list_controls` | the visible controls (a modal dialog first) with a handle (`c12`), text and state; filter by kind or text |
| `read` | a table's visible rows, a text box's last lines, a list's items, any control's state |
| `read_log` | the Scraper page's log panel |
| `click`, `set_checked`, `set_text`, `select`, `press_key` | use a control, by handle or by its text |
| `navigate` | open a sidebar page by id (`scraper`, `auth`, `config`, `merge`, ...) |
| `wait_for` | wait until text shows, goes, or the GUI is idle |
| `screenshot` | a PNG of the whole window, tab bar included, so it shows which tab it is; the result also says so in words ("Tab showing: Fansly"). `site` switches to that tab first. A dialog open in the site comes as a second picture. With `window`, only that site's window of that title (when allowed) |

Actions are queued in the GUI and the call returns at once, so a click that opens a dialog doesn't hold it: check the result with `list_controls`, `read` or `wait_for`.
