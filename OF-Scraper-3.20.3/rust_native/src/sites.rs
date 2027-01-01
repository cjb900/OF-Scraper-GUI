//! The sites' processes and their connections.
//!
//! Python (gui/rust_host.py) starts this program with a plan in the
//! environment: the sites, and the command that starts each one's process.
//! Each process connects back to a local port with a one-time token and sends
//! JSON lines describing its page (gui/rust_bridge.py); the user's clicks and
//! edits go back the same way. Nothing here draws: see ui.rs and main.rs.

use std::collections::HashMap;
use std::io::{BufRead, BufReader, ErrorKind, Write};
use std::net::{TcpListener, TcpStream};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::Sender;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use base64::Engine;
use eframe::egui;
use serde::Deserialize;
use serde_json::{json, Value};

/// Where messages for the window go: (site, message). It wakes the window too.
#[derive(Clone)]
pub struct View {
    pub out: Sender<(String, Value)>,
    pub ctx: egui::Context,
}

/// Lines a site writes to its output for this window (site_context.CHANNEL_PREFIX).
pub const PLAN_ENV: &str = "OFSC_GUI_HOST_PLAN";
const ADDRESS_ENV: &str = "OFSC_GUI_RUST";
/// "The window never opened": Python then uses the PyQt6 one.
pub const NOT_STARTED: i32 = 97;
/// How long the sites get to stop their scrapes before they are ended.
const QUIT_WAIT: Duration = Duration::from_secs(30);

#[derive(Deserialize, Clone)]
pub struct Site {
    pub site: String,
    pub label: String,
    pub command: Vec<String>,
    pub env: HashMap<String, String>,
}

#[derive(Deserialize, Clone)]
pub struct Start {
    pub site: String,
    pub command: Vec<String>,
}

#[derive(Deserialize, Clone)]
pub struct Plan {
    pub sites: Vec<Site>,
    pub start: Vec<Start>,
    pub theme: String,
    pub prefix: String,
}

#[derive(Default)]
pub struct Running {
    child: Option<Child>,
    stdin: Option<ChildStdin>,
    link: Option<TcpStream>,
    busy: bool,
}

pub struct Shared {
    pub plan: Plan,
    pub port: u16,
    pub token: String,
    pub sites: Mutex<HashMap<String, Running>>,
    pub closing: AtomicBool,
}

pub type Core = Arc<Shared>;

impl Shared {
    fn label(&self, site: &str) -> String {
        let found = self.plan.sites.iter().find(|s| s.site == site);
        found.map(|s| s.label.clone()).unwrap_or_else(|| site.to_string())
    }

    pub fn busy(&self) -> Vec<String> {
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

pub fn to_view(app: &View, site: &str, message: Value) {
    let _ = app.out.send((site.to_string(), message));
    app.ctx.request_repaint();
}

pub fn token() -> Result<String, String> {
    let mut bytes = [0u8; 24];
    getrandom::fill(&mut bytes).map_err(|e| e.to_string())?;
    Ok(base64::engine::general_purpose::URL_SAFE_NO_PAD.encode(bytes))
}

// --- a site's process -----------------------------------------------------------------

pub fn start(app: &View, core: &Core, site: &str, command: &[String]) -> Result<(), String> {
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
                    // not println!, which panics when the terminal has gone
                    None => {
                        let _ = writeln!(std::io::stdout(), "[{}] {text}", core.label(&site));
                    }
                }
            }
        }
        finished(&app, &core, &site);
    });
    Ok(())
}

/// The site's output ended: wait for its process and tell the view.
fn finished(app: &View, core: &Core, site: &str) {
    let child = core.sites.lock().unwrap().get_mut(site).and_then(|r| r.child.take());
    let code = child.and_then(|mut c| c.wait().ok()).and_then(|s| s.code());
    core.sites.lock().unwrap().remove(site);
    to_view(app, site, json!({ "e": "stopped", "code": code }));
    if core.closing.load(Ordering::SeqCst) && !core.any_running() {
        std::process::exit(0);
    }
}

/// What a site tells its tab window (site_context.send).
fn channel_line(app: &View, core: &Core, site: &str, line: &str) {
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
        "close_all" => to_view(app, site, json!({ "e": "close_all" })),
        _ => {}
    }
}

// --- the sites' connections -------------------------------------------------------------

pub fn listen(app: View, core: Core, listener: TcpListener) {
    for stream in listener.incoming().flatten() {
        let (app, core) = (app.clone(), core.clone());
        std::thread::spawn(move || serve(app, core, stream));
    }
}

/// The next line, or None when the connection ended. A quiet connection isn't
/// an ended one: a time limit that passes only means nothing was sent.
fn next_line(reader: &mut impl BufRead) -> Option<String> {
    let mut line = Vec::new();
    loop {
        match reader.read_until(b'\n', &mut line) {
            Ok(0) if line.is_empty() => return None,
            Ok(_) => return Some(String::from_utf8_lossy(&line).trim_end().to_string()),
            Err(e) if matches!(e.kind(), ErrorKind::WouldBlock | ErrorKind::TimedOut | ErrorKind::Interrupted) => {}
            Err(_) => return None,
        }
    }
}

fn serve(app: View, core: Core, stream: TcpStream) {
    let Ok(read_half) = stream.try_clone() else { return };
    let _ = read_half.set_read_timeout(Some(Duration::from_secs(10)));
    let mut reader = BufReader::new(read_half);
    let mut line = String::new();
    if reader.read_line(&mut line).is_err() {
        return;
    }
    let hello: Value = serde_json::from_str(&line).unwrap_or(Value::Null);
    let site = hello["site"].as_str().unwrap_or("").to_string();
    if hello["token"].as_str() != Some(core.token.as_str()) {
        return;
    }
    // on the copy that reads: on Windows each copy of a socket has its own limit
    let _ = reader.get_ref().set_read_timeout(None);
    match core.sites.lock().unwrap().get_mut(&site) {
        Some(running) => running.link = Some(stream),
        None => return,
    }
    to_view(&app, &site, json!({ "e": "connected" }));
    while let Some(line) = next_line(&mut reader) {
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
            Some("copy") => app.ctx.copy_text(message["text"].as_str().unwrap_or("").to_string()),
            _ => to_view(&app, &site, message),
        }
    }
}

pub fn write_link(core: &Core, site: &str, message: &Value) -> Result<(), String> {
    // a copy of the socket, so a slow write never holds the lock
    let link = core.sites.lock().unwrap().get(site).and_then(|r| r.link.as_ref()?.try_clone().ok());
    let mut link = link.ok_or("not connected")?;
    link.write_all(format!("{message}\n").as_bytes()).map_err(|e| e.to_string())
}

/// A file or folder chooser a page asked for.
fn pick(app: &View, core: &Core, site: &str, message: &Value) {
    let text = |key: &str| message[key].as_str().unwrap_or("").to_string();
    let _ = app;
    let mut dialog = rfd::FileDialog::new();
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
    let (core, site, number, mode) = (core.clone(), site.to_string(), message["n"].clone(), text("mode"));
    std::thread::spawn(move || {
        let path = match mode.as_str() {
            "folder" => dialog.pick_folder(),
            "save" => dialog.save_file(),
            _ => dialog.pick_file(),
        };
        let paths: Vec<String> = path.into_iter().map(|p| p.to_string_lossy().into_owned()).collect();
        let _ = write_link(&core, &site, &json!({ "c": "picked", "n": number, "paths": paths }));
    });
}

// --- closing ------------------------------------------------------------------------------

/// Ask every site to stop, wait for them, then exit.
pub fn shut_down(app: &View, core: &Core) {
    if core.closing.swap(true, Ordering::SeqCst) {
        return;
    }
    let running: Vec<String> = core.sites.lock().unwrap().keys().cloned().collect();
    if running.is_empty() {
        std::process::exit(0);
    }
    to_view(app, "", json!({ "e": "closing" }));
    for site in &running {
        core.tell(site, "quit");
    }
    let core = core.clone();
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
        std::process::exit(0);
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_quiet_connection_is_not_an_ended_one() {
        let listener = TcpListener::bind(("127.0.0.1", 0)).unwrap();
        let mut site = TcpStream::connect(listener.local_addr().unwrap()).unwrap();
        let (stream, _) = listener.accept().unwrap();
        stream.set_read_timeout(Some(Duration::from_millis(20))).unwrap();
        let sender = std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(150));
            site.write_all(b"{\"e\":").unwrap();
            std::thread::sleep(Duration::from_millis(150)); // in the middle of a line too
            site.write_all("\"é\"}\nlast\n".as_bytes()).unwrap();
        });
        let mut reader = BufReader::new(stream);
        assert_eq!(next_line(&mut reader).as_deref(), Some("{\"e\":\"é\"}"));
        assert_eq!(next_line(&mut reader).as_deref(), Some("last"));
        sender.join().unwrap();
        assert_eq!(next_line(&mut reader), None);
    }
}
