//! The Rust window for `ofscraper --gui` (trial).
//!
//! Python (gui/rust_host.py) starts this program with a plan in the
//! environment: the sites, and the command that starts each one's process.
//! Each process connects back to a local port with a one-time token and sends
//! JSON lines describing its page (gui/rust_bridge.py). Those go to the web
//! view as they are; the user's clicks and edits go back the same way.

#![cfg_attr(windows, windows_subsystem = "windows")]

use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use base64::Engine;
use serde::Deserialize;
use serde_json::{json, Value};
use tauri::{AppHandle, Emitter, Manager, State, WebviewUrl, WebviewWindowBuilder, WindowEvent};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};

/// Lines a site writes to its output for this window (site_context.CHANNEL_PREFIX).
const PLAN_ENV: &str = "OFSC_GUI_HOST_PLAN";
const ADDRESS_ENV: &str = "OFSC_GUI_RUST";
/// "The window never opened": Python then uses the PyQt6 one.
const NOT_STARTED: i32 = 97;
/// Names the window for the desktop; rust_host.py writes the matching desktop
/// entry, where Wayland desktops get the icon from.
#[cfg(target_os = "linux")]
const APP_ID: &str = "io.github.cjb900.ofscraper-gui";
/// How long the sites get to stop their scrapes before they are ended.
const QUIT_WAIT: Duration = Duration::from_secs(30);
/// Whether the window was created.
static OPENED: AtomicBool = AtomicBool::new(false);

#[derive(Deserialize, Clone)]
struct Site {
    site: String,
    label: String,
    command: Vec<String>,
    env: HashMap<String, String>,
}

#[derive(Deserialize, Clone)]
struct Start {
    site: String,
    command: Vec<String>,
}

#[derive(Deserialize, Clone)]
struct Plan {
    sites: Vec<Site>,
    start: Vec<Start>,
    theme: String,
    prefix: String,
}

#[derive(Default)]
struct Running {
    child: Option<Child>,
    stdin: Option<ChildStdin>,
    link: Option<TcpStream>,
    busy: bool,
}

struct Shared {
    plan: Plan,
    port: u16,
    token: String,
    sites: Mutex<HashMap<String, Running>>,
    started: AtomicBool,
    closing: AtomicBool,
}

type Core = Arc<Shared>;

impl Shared {
    fn label(&self, site: &str) -> String {
        let found = self.plan.sites.iter().find(|s| s.site == site);
        found.map(|s| s.label.clone()).unwrap_or_else(|| site.to_string())
    }

    fn busy(&self) -> Vec<String> {
        let sites = self.sites.lock().unwrap();
        sites.iter().filter(|(_, r)| r.busy && r.child.is_some()).map(|(s, _)| self.label(s)).collect()
    }

    /// A line on a site's standard input: "quit", or a kind with a payload.
    fn tell(&self, site: &str, line: &str) {
        if let Some(stdin) = self.sites.lock().unwrap().get_mut(site).and_then(|r| r.stdin.as_mut()) {
            let _ = writeln!(stdin, "{line}").and_then(|_| stdin.flush());
        }
    }

    fn any_running(&self) -> bool {
        self.sites.lock().unwrap().values().any(|r| r.child.is_some())
    }
}

fn to_view(app: &AppHandle, site: &str, message: Value) {
    let _ = app.emit("site", json!({ "site": site, "m": message }));
}

fn token() -> Result<String, String> {
    let mut bytes = [0u8; 24];
    getrandom::fill(&mut bytes).map_err(|e| e.to_string())?;
    Ok(base64::engine::general_purpose::URL_SAFE_NO_PAD.encode(bytes))
}

// --- a site's process -----------------------------------------------------------------

fn start(app: &AppHandle, core: &Core, site: &str, command: &[String]) -> Result<(), String> {
    let info = core.plan.sites.iter().find(|s| s.site == site).ok_or("unknown site")?;
    let mut sites = core.sites.lock().unwrap();
    if sites.get(site).is_some_and(|r| r.child.is_some()) || core.closing.load(Ordering::SeqCst) {
        return Ok(());
    }
    let (program, args) = command.split_first().ok_or("no command")?;
    let mut build = Command::new(program);
    build
        .args(args)
        .envs(&info.env)
        .env_remove(PLAN_ENV)
        .env("OFSC_GUI_HOST_PID", std::process::id().to_string())
        .env(ADDRESS_ENV, format!("{}:{}", core.port, core.token))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        build.creation_flags(0x0800_0000); // no console window
    }
    let mut child = build.spawn().map_err(|e| e.to_string())?;
    let stdin = child.stdin.take();
    let stdout = child.stdout.take();
    sites.insert(site.to_string(), Running { child: Some(child), stdin, link: None, busy: false });
    drop(sites);
    to_view(app, site, json!({ "e": "starting" }));

    let (app, core, site) = (app.clone(), core.clone(), site.to_string());
    std::thread::spawn(move || {
        if let Some(out) = stdout {
            let mut reader = BufReader::new(out);
            let mut line = Vec::new();
            while matches!(reader.read_until(b'\n', &mut line), Ok(n) if n > 0) {
                let text = String::from_utf8_lossy(&line).trim_end().to_string();
                line.clear();
                match text.strip_prefix(core.plan.prefix.as_str()) {
                    Some(rest) => channel_line(&app, &core, &site, rest.trim()),
                    None => println!("[{}] {text}", core.label(&site)),
                }
            }
        }
        finished(&app, &core, &site);
    });
    Ok(())
}

/// The site's output ended: wait for its process and tell the view.
fn finished(app: &AppHandle, core: &Core, site: &str) {
    let child = core.sites.lock().unwrap().get_mut(site).and_then(|r| r.child.take());
    let code = child.and_then(|mut c| c.wait().ok()).and_then(|s| s.code());
    core.sites.lock().unwrap().remove(site);
    to_view(app, site, json!({ "e": "stopped", "code": code }));
    if core.closing.load(Ordering::SeqCst) && !core.any_running() {
        app.exit(0);
    }
}

/// What a site tells its tab window (site_context.send).
fn channel_line(app: &AppHandle, core: &Core, site: &str, line: &str) {
    let (kind, data) = line.split_once(' ').unwrap_or((line, ""));
    let payload: Value = base64::engine::general_purpose::STANDARD
        .decode(data.trim())
        .ok()
        .and_then(|b| serde_json::from_slice(&b).ok())
        .unwrap_or(Value::Null);
    match kind {
        "busy" | "idle" => {
            if let Some(r) = core.sites.lock().unwrap().get_mut(site) {
                r.busy = kind == "busy";
            }
            to_view(app, site, json!({ "e": kind }));
        }
        "notify" => to_view(app, site, json!({ "e": "notify", "p": payload })),
        // privacy, theme or text size changed in one tab: the others follow
        "shared_setting" => {
            let others: Vec<String> =
                core.sites.lock().unwrap().keys().filter(|s| *s != site).cloned().collect();
            for other in others {
                core.tell(&other, &format!("shared_setting {data}"));
            }
        }
        "close_all" => request_close(app, core),
        _ => {}
    }
}

// --- the sites' connections -------------------------------------------------------------

fn listen(app: AppHandle, core: Core, listener: TcpListener) {
    for stream in listener.incoming().flatten() {
        let (app, core) = (app.clone(), core.clone());
        std::thread::spawn(move || serve(app, core, stream));
    }
}

fn serve(app: AppHandle, core: Core, stream: TcpStream) {
    let Ok(read_half) = stream.try_clone() else { return };
    let _ = read_half.set_read_timeout(Some(Duration::from_secs(10)));
    let mut lines = BufReader::new(read_half).lines();
    let hello: Value = match lines.next() {
        Some(Ok(line)) => serde_json::from_str(&line).unwrap_or(Value::Null),
        _ => return,
    };
    let site = hello["site"].as_str().unwrap_or("").to_string();
    if hello["token"].as_str() != Some(core.token.as_str()) {
        return;
    }
    let _ = stream.set_read_timeout(None);
    match core.sites.lock().unwrap().get_mut(&site) {
        Some(running) => running.link = Some(stream),
        None => return,
    }
    to_view(&app, &site, json!({ "e": "connected" }));
    while let Some(Ok(line)) = lines.next() {
        let Ok(message) = serde_json::from_str::<Value>(&line) else { continue };
        match message["e"].as_str() {
            Some("pick") => pick(&app, &core, &site, &message),
            Some("open") => {
                let target = message["target"].as_str().unwrap_or("").to_string();
                if let Err(e) = open::that_detached(&target) {
                    let text = format!("Couldn't open {target}: {e}");
                    to_view(&app, &site, json!({ "e": "notify", "p": { "title": "", "message": text } }));
                }
            }
            Some("copy") => copy(&app, message["text"].as_str().unwrap_or("").to_string()),
            _ => to_view(&app, &site, message),
        }
    }
}

/// Text a page's button copied: the hidden GUI has no clipboard of its own.
#[cfg(target_os = "linux")]
fn copy(app: &AppHandle, text: String) {
    let _ = app.run_on_main_thread(move || {
        let clipboard = gtk::Clipboard::get(&gtk::gdk::SELECTION_CLIPBOARD);
        clipboard.set_text(&text);
        clipboard.store();
    });
}

#[cfg(not(target_os = "linux"))]
fn copy(_app: &AppHandle, _text: String) {}

fn write_link(core: &Core, site: &str, message: &Value) -> Result<(), String> {
    // a copy of the socket, so a slow write never holds the lock
    let link = core.sites.lock().unwrap().get(site).and_then(|r| r.link.as_ref()?.try_clone().ok());
    let mut link = link.ok_or("not connected")?;
    link.write_all(format!("{message}\n").as_bytes()).map_err(|e| e.to_string())
}

/// A file or folder chooser a page asked for.
fn pick(app: &AppHandle, core: &Core, site: &str, message: &Value) {
    let text = |key: &str| message[key].as_str().unwrap_or("").to_string();
    let mut dialog = app.dialog().file();
    if !text("title").is_empty() {
        dialog = dialog.set_title(text("title"));
    }
    let start = std::path::PathBuf::from(text("start"));
    if start.is_dir() {
        dialog = dialog.set_directory(&start);
    } else if let Some(name) = start.file_name() {
        dialog = dialog.set_file_name(name.to_string_lossy());
        if let Some(folder) = start.parent().filter(|p| p.is_dir()) {
            dialog = dialog.set_directory(folder);
        }
    }
    // Qt's "JSON (*.json);;All files (*)"
    for filter in text("filters").split(";;") {
        let Some((name, rest)) = filter.split_once('(') else { continue };
        let kinds: Vec<&str> =
            rest.trim_end_matches(')').split_whitespace().filter_map(|k| k.strip_prefix("*.")).collect();
        if !kinds.is_empty() {
            dialog = dialog.add_filter(name.trim(), &kinds);
        }
    }
    let (core, site, number) = (core.clone(), site.to_string(), message["n"].clone());
    let answer = move |path: Option<tauri_plugin_dialog::FilePath>| {
        let paths: Vec<String> = path.into_iter().map(|p| p.to_string()).collect();
        let _ = write_link(&core, &site, &json!({ "c": "picked", "n": number, "paths": paths }));
    };
    match text("mode").as_str() {
        "folder" => dialog.pick_folder(answer),
        "save" => dialog.save_file(answer),
        _ => dialog.pick_file(answer),
    }
}

// --- closing ------------------------------------------------------------------------------

/// The close button: ask first when a site is downloading.
fn request_close(app: &AppHandle, core: &Core) {
    if core.closing.load(Ordering::SeqCst) {
        return;
    }
    let busy = core.busy();
    if busy.is_empty() {
        return shut_down(app, core);
    }
    let (app2, core2) = (app.clone(), core.clone());
    let are = if busy.len() == 1 { "is" } else { "are" };
    app.dialog()
        .message(format!("{} {are} still downloading. Stop and close?", busy.join(" and ")))
        .title("Stop downloads?")
        .kind(MessageDialogKind::Warning)
        .buttons(MessageDialogButtons::OkCancelCustom("Stop and close".into(), "Keep running".into()))
        .show(move |yes| {
            if yes {
                shut_down(&app2, &core2);
            }
        });
}

/// Ask every site to stop, wait for them, then exit.
fn shut_down(app: &AppHandle, core: &Core) {
    if core.closing.swap(true, Ordering::SeqCst) {
        return;
    }
    let running: Vec<String> = core.sites.lock().unwrap().keys().cloned().collect();
    if running.is_empty() {
        return app.exit(0);
    }
    let _ = app.emit("closing", ());
    for site in &running {
        core.tell(site, "quit");
    }
    let (app, core) = (app.clone(), core.clone());
    std::thread::spawn(move || {
        let start = Instant::now();
        while core.any_running() && start.elapsed() < QUIT_WAIT {
            std::thread::sleep(Duration::from_millis(200));
        }
        for running in core.sites.lock().unwrap().values_mut() {
            if let Some(child) = running.child.as_mut() {
                let _ = child.kill();
            }
        }
        app.exit(0);
    });
}

// --- calls from the view --------------------------------------------------------------------

/// The view is ready (also after a reload): what to show, and start the sites.
#[tauri::command]
fn ready(app: AppHandle, core: State<'_, Core>) -> Value {
    let core = core.inner().clone();
    if !core.started.swap(true, Ordering::SeqCst) {
        for item in &core.plan.start {
            if let Err(e) = start(&app, &core, &item.site, &item.command) {
                to_view(&app, &item.site, json!({ "e": "stopped", "code": null, "error": e }));
            }
        }
    }
    let running: Vec<String> = core.sites.lock().unwrap().keys().cloned().collect();
    for site in &running {
        let _ = write_link(&core, site, &json!({ "c": "sync" }));
    }
    json!({
        "sites": core.plan.sites.iter().map(|s| json!({ "site": s.site, "label": s.label })).collect::<Vec<_>>(),
        "first": core.plan.start.first().map(|s| s.site.clone()),
        "running": running,
        "theme": core.plan.theme,
    })
}

#[tauri::command]
fn start_site(app: AppHandle, core: State<'_, Core>, site: String) -> Result<(), String> {
    let found = core.plan.sites.iter().find(|s| s.site == site).ok_or("unknown site")?;
    start(&app, core.inner(), &site, &found.command.clone())
}

#[tauri::command]
fn send(core: State<'_, Core>, site: String, message: Value) -> Result<(), String> {
    write_link(core.inner(), &site, &message)
}

/// Test control's screenshot (testing installs): the window as drawn, sent to
/// the site that asked. The view calls this once it shows that site.
#[tauri::command]
fn picture(window: tauri::WebviewWindow, core: State<'_, Core>, site: String, number: Value) -> Result<(), String> {
    let core = core.inner().clone();
    let answer = move |result: Result<Vec<u8>, String>| {
        let message = match result {
            Ok(png) => json!({ "c": "picture", "n": number,
                "png": base64::engine::general_purpose::STANDARD.encode(png) }),
            Err(e) => json!({ "c": "picture", "n": number, "error": e }),
        };
        std::thread::spawn(move || write_link(&core, &site, &message));
    };
    #[cfg(target_os = "linux")]
    return window
        .with_webview(move |view| {
            use webkit2gtk::{SnapshotOptions, SnapshotRegion, WebViewExt};
            let done = move |result: Result<cairo::Surface, gtk::glib::Error>| {
                let mut png = Vec::new();
                answer(match result {
                    Ok(s) => s.write_to_png(&mut png).map(|_| png).map_err(|e| e.to_string()),
                    Err(e) => Err(e.to_string()),
                });
            };
            let none = None::<&gtk::gio::Cancellable>;
            view.inner().snapshot(SnapshotRegion::Visible, SnapshotOptions::NONE, none, done);
        })
        .map_err(|e| e.to_string());
    #[cfg(not(target_os = "linux"))]
    {
        let _ = window;
        answer(Err("pictures aren't available on this system yet".into()));
        Ok(())
    }
}

fn run() -> Result<(), String> {
    let plan = std::env::var(PLAN_ENV)
        .map_err(|_| "This program is started by: ofscraper --gui".to_string())?;
    let plan: Plan = serde_json::from_str(&plan).map_err(|e| e.to_string())?;
    let listener = TcpListener::bind(("127.0.0.1", 0)).map_err(|e| e.to_string())?;
    let core: Core = Arc::new(Shared {
        plan,
        port: listener.local_addr().map_err(|e| e.to_string())?.port(),
        token: token()?,
        sites: Mutex::default(),
        started: AtomicBool::new(false),
        closing: AtomicBool::new(false),
    });
    let for_window = core.clone();
    #[cfg(target_os = "linux")]
    gtk::glib::set_prgname(Some(APP_ID));
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(core.clone())
        .invoke_handler(tauri::generate_handler![ready, start_site, send, picture])
        .setup(move |app| {
            WebviewWindowBuilder::new(app, "main", WebviewUrl::default())
                .title("OF-Scraper")
                .inner_size(1360.0, 860.0)
                .min_inner_size(900.0, 600.0)
                .build()?;
            OPENED.store(true, Ordering::SeqCst);
            let handle = app.handle().clone();
            let (for_listener, for_signal) = (core.clone(), core.clone());
            let signalled = handle.clone();
            std::thread::spawn(move || listen(handle, for_listener, listener));
            // Ctrl+C, docker stop, the patch script: no question, a clean stop
            let _ = ctrlc::set_handler(move || shut_down(&signalled, &for_signal));
            Ok(())
        })
        .on_window_event(move |window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                request_close(window.app_handle(), &for_window);
            }
        })
        .run(tauri::generate_context!())
        .map_err(|e| e.to_string())
}

fn main() {
    // no display, or a system library that fails: the toolkit panics
    let report = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        report(info);
        if !OPENED.load(Ordering::SeqCst) {
            std::process::exit(NOT_STARTED);
        }
    }));
    if let Err(e) = run() {
        eprintln!("{e}");
        std::process::exit(NOT_STARTED);
    }
}
