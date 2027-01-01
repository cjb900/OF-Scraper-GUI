# The Rust window (trial)

`ofscraper --gui` opens a window written in Rust (Tauri) in place of the PyQt6 one.

- `ofscraper/gui/rust_host.py` starts the Rust program and tells it how to start each site.
- `src/main.rs` opens the window, starts one GUI process per site, and passes messages both ways.
- `ui/` is the interface. It draws what the site's process describes.
- `ofscraper/gui/rust_bridge.py` runs in each site's process. The normal GUI is created there without a visible
  window; the bridge describes its current page and applies clicks and edits to it. Settings, checks, warnings,
  plugins and the scrape itself are therefore the same code as in the PyQt6 GUI.

PyQt6 is still needed. To use the PyQt6 windows, set `OFSC_GUI_FRONTEND=qt`. They are also used when the Rust program
isn't there for this system, or can't open a window.

## Building (Linux)

Needs Rust and the development packages `libwebkit2gtk-4.1-dev` and `librsvg2-dev`, either installed or unpacked into
`.rust-sysroot/` at the top of the repository.

    ./build.sh          # about 4 minutes; copied to ofscraper/gui/rust_bin/
    ./build.sh debug    # seconds, for working on it
    cd .. && python rebuild_patch_zip.py --patch-id <ID> --sync-root

To run it, a computer needs the WebKitGTK library (`libwebkit2gtk-4.1-0`).

## Not done in the trial

- Windows, macOS, ARM and Docker builds.
- The browser-window login (a web page inside the PyQt6 window). Log in with `OFSC_GUI_FRONTEND=qt`.
- In the results table: sorting, filtering by a cell, the right-click and column menus, and adding single rows to the cart.
- Creator pictures and notices outside the window.
- One test control server for both tabs: each site has its own (8765 and 8766).
- Pages other than the scrape and Configuration are shown as described, without a design of their own.
