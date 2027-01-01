# Native window (trial)

The same window as `rust_gui/`, drawn with [egui](https://github.com/emilk/egui)
instead of a web page: no WebKitGTK on Linux and no WebView2 on Windows. It
talks to `ofscraper/gui/rust_bridge.py` in the same way, so the Python side is
shared.

- `src/sites.rs`: the site processes and their connections
- `src/ui.rs`: draws the pages the bridge describes
- `src/html.rs`: formatted text (labels, Help)
- `src/look.rs`: colours, fonts, check boxes
- `src/main.rs`: the window, the results table, the log and dialogs

Build with `./build.sh` and `./build.sh windows`, then rebuild the patch.
