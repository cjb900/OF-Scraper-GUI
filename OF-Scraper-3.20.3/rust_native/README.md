# The Rust window (trial)

`ofscraper --gui` opens a window written in Rust, drawn with [egui](https://github.com/emilk/egui), in place of the
PyQt6 one. It needs no browser engine (no WebView2, no WebKitGTK).

- `ofscraper/gui/rust_host.py` starts the Rust program and tells it how to start each site.
- `src/sites.rs`: the site processes (one GUI process per site) and their connections
- `src/main.rs`: the window, the results table, the log and dialogs
- `src/ui.rs`: draws the pages the bridge describes
- `src/html.rs`: formatted text and pictures (labels, Help)
- `src/look.rs`: colours, fonts, check boxes
- `ofscraper/gui/rust_bridge.py` runs in each site's process. The normal GUI is created there without a visible
  window; the bridge describes its current page and applies clicks and edits to it. Settings, checks, warnings,
  plugins and the scrape itself are therefore the same code as in the PyQt6 GUI.

PyQt6 is still needed. To use the PyQt6 windows, set `OFSC_GUI_FRONTEND=qt`. They are also used in Docker, and when the
Rust program isn't there for this system or can't open a window.

## Building (on Linux)

    ./build.sh            # the Linux program; copied to ofscraper/gui/rust_bin/
    ./build.sh windows    # the Windows program (needs MinGW-w64)
    cd .. && python rebuild_patch_zip.py --patch-id <ID> --sync-root

The Linux program runs on glibc 2.39 or later.

## Not done yet

- macOS, ARM and Docker.
- The browser-window login (a web page inside the PyQt6 window). Log in with `OFSC_GUI_FRONTEND=qt`.
- Sticky columns in the results table.
- One test control server for both tabs: each site has its own (8765 and 8766).
