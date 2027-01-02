//! The native Rust window for `ofscraper --gui` (trial): drawn with egui, so
//! it needs no WebKitGTK or WebView2.

#![cfg_attr(windows, windows_subsystem = "windows")]

mod html;
mod look;
mod sites;
mod ui;

use std::collections::{BTreeSet, VecDeque};
use std::net::TcpListener;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{channel, Receiver};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use base64::Engine;
use eframe::egui::{
    self, vec2, Align, CentralPanel, Color32, FontFamily, FontId, Id, Key, Layout, Margin, Modal, Panel, RichText, ScrollArea,
    Sense, Stroke, StrokeKind, Ui, ViewportCommand,
};
use egui_extras::{Column, TableBuilder};
use serde_json::{json, Value};

use html::Jump;
use look::{bold, Pal};
use sites::{Core, Plan, Shared, View};
use ui::{list, on, s, Draw, Memory};

/// Names the window for the desktop; rust_host.py writes the matching desktop
/// entry, where Wayland desktops get the icon from.
const APP_ID: &str = "io.github.cjb900.ofscraper-gui";
const LOG_LIMIT: usize = 3000;
static OPENED: AtomicBool = AtomicBool::new(false);

#[derive(Clone, Copy, PartialEq)]
enum State {
    Stopped,
    Starting,
    On,
}

struct Site {
    id: String,
    label: String,
    state: State,
    /// Why it stopped, when that wasn't asked for.
    why: String,
    frame: Arc<Value>,
    body: Arc<Value>,
    dialogs: Arc<Value>,
    rows: Vec<Vec<String>>,
    /// The selected rows of the results, and where a Shift click starts from.
    picked: BTreeSet<usize>,
    anchor: usize,
    /// The log's height while it is dragged, or not yet sent back by the site.
    log_height: Option<f32>,
    /// Where the last right click was: its menu opens there.
    menu_at: Option<egui::Pos2>,
    log: VecDeque<(String, String)>,
    busy: bool,
    progress: (f64, f64),
    bytes: f64,
    speed: f64,
    phase: String,
    /// How long the run has taken, as the status strip says it.
    elapsed: String,
    filters: bool,
    memory: Memory,
}

impl Site {
    fn new(id: &str, label: &str) -> Self {
        let none = Arc::new(Value::Null);
        Site {
            id: id.into(),
            label: label.into(),
            state: State::Stopped,
            why: String::new(),
            frame: none.clone(),
            body: none.clone(),
            dialogs: none,
            rows: Vec::new(),
            picked: BTreeSet::new(),
            anchor: 0,
            log_height: None,
            menu_at: None,
            log: VecDeque::new(),
            busy: false,
            progress: (0.0, 0.0),
            bytes: 0.0,
            speed: 0.0,
            phase: String::new(),
            elapsed: String::new(),
            filters: false,
            memory: Memory::default(),
        }
    }

    fn event(&mut self, name: &str, args: &[Value]) {
        let text = |i: usize| args.get(i).and_then(Value::as_str).unwrap_or("").to_string();
        let number = |i: usize| args.get(i).and_then(Value::as_f64).unwrap_or(0.0);
        match name {
            "log" => {
                for line in args {
                    let get = |i: usize| line[i].as_str().unwrap_or("").to_string();
                    // one row of the log per line, so only those in view are drawn
                    for part in get(1).lines() {
                        self.log.push_back((get(0), part.to_string()));
                    }
                }
                while self.log.len() > LOG_LIMIT {
                    self.log.pop_front();
                }
            }
            "log_clear" => self.log.clear(),
            "scrape_started" => {
                self.busy = true;
                self.progress = (0.0, 0.0);
                (self.bytes, self.speed) = (0.0, 0.0);
            }
            "scraping_finished" => (self.busy, self.speed) = (false, 0.0),
            "overall_progress_updated" => self.progress = (number(0), number(1)),
            "total_bytes_updated" => self.bytes = number(0),
            "download_speed_updated" => self.speed = number(0),
            "scrape_phase_changed" => self.phase = text(0).replace('_', " "),
            "status_message" => self.phase = text(0),
            "elapsed" => self.elapsed = text(0),
            _ => {}
        }
    }
}

struct Toast {
    title: String,
    text: String,
    until: Instant,
}

struct App {
    core: Core,
    view: View,
    inbox: Receiver<(String, Value)>,
    sites: Vec<Site>,
    current: usize,
    dark: bool,
    toasts: Vec<Toast>,
    /// Asking whether to stop the downloads and close.
    closing_question: bool,
    closing: bool,
    /// Test control's picture: (site, number, frames to wait).
    picture: Option<(usize, Value, u8)>,
    top_dialog: Option<u64>,
}

fn size(bytes: f64) -> String {
    let units = ["B", "KB", "MB", "GB", "TB"];
    if bytes < 1.0 {
        return "0 MB".into();
    }
    let i = ((bytes.log10() / 3.0) as usize).min(4);
    let places = [0, 0, 1, 2, 2][i];
    format!("{:.places$} {}", bytes / 1000f64.powi(i as i32), units[i])
}

fn cell_color(head: &str, value: &str, p: Pal) -> Option<Color32> {
    Some(match (head, value) {
        ("download_cart", "[downloaded]") | ("downloaded" | "unlocked", "True") | ("unlocked", "Included") | ("liked", "Liked") => p.good,
        ("download_cart", "[failed]") | ("downloaded" | "unlocked", "False") | ("liked", "Failed") => p.bad,
        ("download_cart", "[downloading]") | ("duplicate", "Duplicate") | ("liked", "Unliked") => p.warn,
        ("download_cart", "[added]") | ("unlocked", "Preview") => p.info,
        ("download_cart" | "unlocked", "Locked") | ("downloaded", "N/A") => p.faint,
        _ => return None,
    })
}

/// Row numbers as [first, last] pairs.
fn ranges(rows: &BTreeSet<usize>) -> Vec<[usize; 2]> {
    let mut out: Vec<[usize; 2]> = Vec::new();
    for &row in rows {
        match out.last_mut() {
            Some(last) if last[1] + 1 == row => last[1] = row,
            _ => out.push([row, row]),
        }
    }
    out
}

fn cell_width(head: &str) -> f32 {
    match head {
        "number" => 64.0,
        "price" => 72.0,
        "liked" => 78.0,
        "length" => 84.0,
        "unlocked" | "mediatype" => 92.0,
        "duplicate" => 96.0,
        "downloaded" => 104.0,
        "responsetype" => 124.0,
        "download_cart" => 126.0,
        "username" | "post_date" => 150.0,
        "text" => 380.0,
        _ => 130.0,
    }
}

impl App {
    fn new(cc: &eframe::CreationContext<'_>, core: Core, listener: TcpListener) -> Self {
        look::fonts(&cc.egui_ctx);
        let (out, inbox) = channel();
        let view = View { out, ctx: cc.egui_ctx.clone() };
        let dark = core.plan.theme != "light";
        look::style(&cc.egui_ctx, look::palette(dark));
        let sites: Vec<Site> = core.plan.sites.iter().map(|x| Site::new(&x.site, &x.label)).collect();
        let first = core.plan.start.first().map(|x| x.site.clone()).unwrap_or_default();
        let current = sites.iter().position(|x| x.id == first).unwrap_or(0);
        let (v, c) = (view.clone(), core.clone());
        std::thread::spawn(move || sites::listen(v, c, listener));
        for item in &core.plan.start {
            if let Err(e) = sites::start(&view, &core, &item.site, &item.command) {
                sites::to_view(&view, &item.site, json!({ "e": "stopped", "error": e }));
            }
        }
        // Ctrl+C, docker stop, the patch script: no question, a clean stop
        let (v, c) = (view.clone(), core.clone());
        let _ = ctrlc::set_handler(move || sites::shut_down(&v, &c));
        OPENED.store(true, Ordering::SeqCst);
        App {
            core,
            view,
            inbox,
            sites,
            current,
            dark,
            toasts: Vec::new(),
            closing_question: false,
            closing: false,
            picture: None,
            top_dialog: None,
        }
    }

    fn send(&self, site: usize, message: Value) {
        let _ = sites::write_link(&self.core, &self.sites[site].id, &message);
    }

    fn toast(&mut self, title: String, text: String) {
        self.toasts.push(Toast { title, text, until: Instant::now() + Duration::from_secs(7) });
    }

    fn start_site(&mut self, at: usize) {
        let site = &mut self.sites[at];
        let fresh = Site { state: State::Starting, ..Site::new(&site.id, &site.label) };
        *site = fresh;
        let id = site.id.clone();
        let Some(command) = self.core.plan.sites.iter().find(|x| x.site == id).map(|x| x.command.clone()) else { return };
        if let Err(e) = sites::start(&self.view, &self.core, &id, &command) {
            sites::to_view(&self.view, &id, json!({ "e": "stopped", "error": e }));
        }
    }

    fn show(&mut self, at: usize) {
        self.current = at;
        match self.sites[at].state {
            State::On => self.send(at, json!({ "c": "shown" })),
            State::Stopped if self.sites[at].why.is_empty() => self.start_site(at),
            _ => {}
        }
    }

    fn ask_close(&mut self) {
        if self.core.busy().is_empty() {
            sites::shut_down(&self.view, &self.core);
        } else {
            self.closing_question = true;
        }
    }

    fn receive(&mut self, id: &str, m: Value) {
        if s(&m, "e") == "closing" {
            self.closing = true;
            return;
        }
        let Some(at) = self.sites.iter().position(|x| x.id == id) else { return };
        let site = &mut self.sites[at];
        match s(&m, "e") {
            "starting" => site.state = State::Starting,
            "connected" => {
                site.state = State::On;
                site.why.clear();
                if at == self.current {
                    self.send(at, json!({ "c": "shown" }));
                }
            }
            "stopped" => {
                let why = match (&m["error"], m["code"].as_i64()) {
                    (Value::String(e), _) => e.clone(),
                    (_, Some(0)) => "It was closed.".into(),
                    (_, code) => {
                        let code = code.map_or("unknown".into(), |c| c.to_string());
                        format!("It stopped unexpectedly (code {code}); the terminal has the details.")
                    }
                };
                *site = Site { why, ..Site::new(&site.id, &site.label) };
            }
            "view" => {
                site.state = State::On;
                let Value::Object(mut map) = m else { return };
                for (key, slot) in [("frame", &mut site.frame), ("body", &mut site.body), ("dialogs", &mut site.dialogs)] {
                    if let Some(v) = map.remove(key) {
                        *slot = Arc::new(v);
                    }
                }
                let dark = on(&site.frame, "dark");
                if at == self.current && dark != self.dark && site.frame.is_object() {
                    self.dark = dark;
                    look::style(&self.view.ctx, look::palette(dark));
                }
            }
            "busy" | "idle" => site.busy = s(&m, "e") == "busy",
            "picture" => {
                self.show(at);
                self.picture = Some((at, m["n"].clone(), 3));
            }
            "notify" => {
                let title = format!("{}: {}", site.label, s(&m["p"], "title"));
                self.toast(title.trim_end_matches([':', ' ']).into(), s(&m["p"], "message").into());
            }
            "close_all" => self.ask_close(),
            "rows" => {
                if on(&m, "reset") {
                    site.rows.clear();
                    site.picked.clear();
                }
                site.rows.extend(list(&m, "rows").iter().map(|r| {
                    r.as_array().into_iter().flatten().map(|c| c.as_str().unwrap_or("").to_string()).collect()
                }));
            }
            "faces" => {
                for face in list(&m, "faces") {
                    let size = [1, 2].map(|k| face[k].as_u64().unwrap_or(0) as usize);
                    let data = base64::engine::general_purpose::STANDARD.decode(face[3].as_str().unwrap_or("")).unwrap_or_default();
                    if size[0] * size[1] == 0 || data.len() != size[0] * size[1] * 4 {
                        continue;
                    }
                    let name = face[0].as_str().unwrap_or("").to_string();
                    let image = egui::ColorImage::from_rgba_unmultiplied(size, &data);
                    let texture = self.view.ctx.load_texture(format!("face {name}"), image, egui::TextureOptions::LINEAR);
                    site.memory.faces.insert(name, texture);
                }
            }
            "jump" => {
                let to = if m["text"].is_string() { Jump::Text(s(&m, "text").into(), m["nth"].as_u64().unwrap_or(0) as usize) } else { Jump::Anchor(s(&m, "name").into()) };
                site.memory.jumps.insert(m["id"].as_u64().unwrap_or(0), to);
            }
            "cells" => {
                for change in list(&m, "cells") {
                    let (r, c) = (change[0].as_u64().unwrap_or(0) as usize, change[1].as_u64().unwrap_or(0) as usize);
                    if let Some(cell) = site.rows.get_mut(r).and_then(|row| row.get_mut(c)) {
                        *cell = change[2].as_str().unwrap_or("").to_string();
                    }
                }
            }
            "events" => {
                for event in list(&m, "list") {
                    let args = event[1].as_array().map_or(&[][..], |a| a);
                    site.event(event[0].as_str().unwrap_or(""), args);
                }
                for (name, args) in m["latest"].as_object().into_iter().flatten() {
                    site.event(name, args.as_array().map_or(&[][..], |a| a));
                }
            }
            _ => {}
        }
    }

    // --- drawing

    fn site_tabs(&mut self, ui: &mut Ui, p: Pal) {
        let mut chosen = None;
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = 4.0;
            for (i, site) in self.sites.iter().enumerate() {
                let here = i == self.current;
                let color = if here { p.text } else { p.soft };
                let words = ui.painter().layout_no_wrap(site.label.clone(), bold(14.0), color);
                let (rect, r) = ui.allocate_exact_size(vec2(words.size().x + 52.0, 37.0), Sense::click());
                if here {
                    let round = egui::CornerRadius { nw: 10, ne: 10, sw: 0, se: 0 };
                    ui.painter().rect_filled(rect, round, p.panel);
                }
                let dot = if site.busy { p.accent } else if site.state == State::On { p.good } else { p.faint };
                ui.painter().circle_filled(egui::pos2(rect.left() + 22.0, rect.center().y), 4.0, dot);
                let at = egui::pos2(rect.left() + 34.0, rect.center().y - words.size().y / 2.0);
                ui.painter().galley(at, words, color);
                if r.has_focus() {
                    ui.painter().rect_stroke(rect.shrink(2.0), 8, Stroke::new(1.5, p.accent), StrokeKind::Inside);
                }
                if r.on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {
                    chosen = Some(i);
                }
            }
        });
        if let Some(i) = chosen {
            self.show(i);
        }
    }

    fn nav(&mut self, ui: &mut Ui, frame: &Value, out: &mut Vec<Value>, p: Pal) {
        let hide_developer = self.picture.is_some();
        ui.spacing_mut().item_spacing.y = 2.0;
        let mut tools: Vec<&Value> = list(frame, "tools").iter().collect();
        if frame["developer"].is_object() && !hide_developer {
            tools.push(&frame["developer"]);
        }
        let low = tools.len() as f32 * 31.0 + 8.0;
        ScrollArea::vertical().max_height((ui.available_height() - low).max(120.0)).auto_shrink([false, false]).show(ui, |ui| {
            for item in list(frame, "nav") {
                let (id, text) = (item[0].as_str().unwrap_or(""), item[1].as_str().unwrap_or(""));
                let here = id == s(frame, "page");
                let (rect, r) = ui.allocate_exact_size(vec2(ui.available_width(), 38.0), Sense::click());
                if here || r.hovered() {
                    ui.painter().rect_filled(rect, 8, if here { p.accent_soft } else { p.raised });
                }
                let color = if here { p.accent } else if r.hovered() { p.text } else { p.soft };
                let font = if here { bold(14.0) } else { FontId::proportional(14.0) };
                // the icon in the normal font: the bold one has no colour icons
                let (icon, name) = text.split_once(' ').filter(|(i, _)| !i.is_ascii()).unwrap_or(("", text));
                let at = rect.left_center() + vec2(12.0, 0.0);
                ui.painter().text(at, egui::Align2::LEFT_CENTER, icon, FontId::proportional(14.0), color);
                let at = at + vec2(if icon.is_empty() { 0.0 } else { 23.0 }, 0.0);
                ui.painter().text(at, egui::Align2::LEFT_CENTER, name.trim_start(), font, color);
                if r.has_focus() {
                    ui.painter().rect_stroke(rect, 8, Stroke::new(1.5, p.accent), StrokeKind::Inside);
                }
                if r.on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {
                    out.push(json!({ "c": "nav", "page": id }));
                }
            }
        });
        for n in tools {
            let (rect, r) = ui.allocate_exact_size(vec2(ui.available_width(), 29.0), Sense::click());
            if r.hovered() {
                ui.painter().rect_filled(rect, 8, p.raised);
            }
            let color = if r.hovered() { p.text } else { p.faint };
            ui.painter().text(rect.left_center() + vec2(12.0, 0.0), egui::Align2::LEFT_CENTER, s(n, "text"), FontId::proportional(12.5), color);
            if r.on_hover_cursor(egui::CursorIcon::PointingHand).clicked() && !on(n, "off") {
                out.push(json!({ "c": "click", "id": n["id"] }));
            }
        }
    }

    fn waiting(&mut self, ui: &mut Ui, p: Pal) {
        let site = &self.sites[self.current];
        let (label, why, starting) = (site.label.clone(), site.why.clone(), site.state == State::Starting || site.state == State::On);
        let mut start = false;
        ui.vertical_centered(|ui| {
            ui.add_space(ui.available_height() * 0.36);
            if starting {
                ui.add(egui::Spinner::new().size(30.0).color(p.accent));
                ui.label(RichText::new(format!("Starting {label}…")).color(p.soft));
            } else {
                ui.label(RichText::new(&label).font(bold(22.0)));
                ui.label(RichText::new(format!("{label} isn't running. {why}")).color(p.soft));
                let n = json!({ "t": "button", "text": format!("Start {label}"), "main": 1 });
                start = Draw { out: &mut Vec::new(), mem: &mut Memory::default(), p }.button(ui, &n, false).clicked();
            }
        });
        if start {
            self.start_site(self.current);
        }
    }

    fn run_page(site: &mut Site, ui: &mut Ui, n: &Value, out: &mut Vec<Value>, p: Pal) {
        let mut memory = std::mem::take(&mut site.memory);
        let mut d = Draw { out, mem: &mut memory, p };
        let mut buttons: Vec<Value> = list(n, "buttons").to_vec();
        if n["filters"].is_object() {
            buttons.push(json!({ "text": "Filters", "on": site.filters }));
        }
        let widths: Vec<f32> = buttons.iter().map(|b| d.text_width(ui, s(b, "text")) + 40.0).collect();
        let mut show = |ui: &mut Ui, b: &Value| {
            let text = s(b, "text");
            if d.button(ui, b, text.starts_with("Cancel") || text.starts_with("Stop")).clicked() {
                match b["id"].as_u64() {
                    Some(id) => d.send(json!({ "c": "click", "id": id })),
                    None => site.filters = !site.filters,
                }
            }
        };
        let heading = || RichText::new("Scrape").font(bold(22.0));
        if widths.iter().sum::<f32>() + 110.0 <= ui.available_width() {
            ui.horizontal(|ui| {
                ui.label(heading());
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| buttons.iter().rev().for_each(|b| show(ui, b)));
            });
        } else {
            ui.label(heading());
            let room = ui.available_width();
            let mut first = 0;
            while first < buttons.len() {
                // as many as fit in this row, and at least one
                let (mut end, mut used) = (first + 1, widths[first]);
                while end < buttons.len() && used + widths[end] <= room {
                    used += widths[end];
                    end += 1;
                }
                ui.horizontal(|ui| buttons[first..end].iter().for_each(|b| show(ui, b)));
                first = end;
            }
        }
        if list(n, "cart").len() > 1 {
            d.wrapped(ui, list(n, "cart"));
        }
        Self::badges(ui, list(n, "badges"), p);
        let room = ui.available_size();
        ui.allocate_ui_with_layout(room, Layout::left_to_right(Align::Min), |ui| {
            if site.filters && n["filters"].is_object() {
                ui.allocate_ui_with_layout(vec2(320.0, room.y), Layout::top_down(Align::Min), |ui| {
                    look::card(p).show(ui, |ui| {
                        ScrollArea::vertical().id_salt("filters").auto_shrink([false, false]).show(ui, |ui| {
                            d.wrapped(ui, list(n, "apply"));
                            d.node(ui, &n["filters"]);
                        });
                    });
                });
            }
            ui.allocate_ui_with_layout(ui.available_size(), Layout::top_down(Align::Min), |ui| {
                let high = ui.available_height() - 12.0;
                let kept = site.log_height.unwrap_or(n["log"].as_f64().unwrap_or(0.0) as f32);
                let most = (high - 130.0).max(72.0);
                let log = if kept > 0.0 { kept } else { high * 0.32 }.clamp(72.0, most);
                Self::results(site, ui, n, (high - log).max(90.0), &mut d);
                Self::divider(site, ui, log, most, &mut d);
                Self::log(site, ui, log, p);
            });
        });
        site.memory = memory;
    }

    /// The creators of the run; two lines of them at most, then it scrolls.
    fn badges(ui: &mut Ui, badges: &[Value], p: Pal) {
        if badges.is_empty() {
            return;
        }
        ScrollArea::vertical().id_salt("badges").max_height(54.0).show(ui, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.spacing_mut().item_spacing = vec2(6.0, 6.0);
                for badge in badges {
                    let (fill, color) = match badge[1].as_str().unwrap_or("") {
                        "running" => (p.accent_soft, p.accent),
                        "ok" => (p.raised, p.good),
                        "fail" => (p.raised, p.bad),
                        _ => (p.raised, p.soft),
                    };
                    let words = ui.painter().layout_no_wrap(badge[0].as_str().unwrap_or("").into(), FontId::proportional(12.5), color);
                    let (rect, r) = ui.allocate_exact_size(words.size() + vec2(20.0, 6.0), Sense::hover());
                    ui.painter().rect_filled(rect, 12, fill);
                    ui.painter().galley(rect.min + vec2(10.0, 3.0), words, color);
                    if let Some(e) = badge[2].as_str().filter(|e| !e.is_empty()) {
                        r.on_hover_text(e);
                    }
                }
            });
        });
    }

    /// The run's progress, in one row at the bottom of the window.
    fn progress(site: &Site, ui: &mut Ui, n: &Value, status: &str, p: Pal) {
        let (done, total) = site.progress;
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = 18.0;
            let big = if total > 0.0 { format!("{done} / {total}") } else if site.busy { "Working…".into() } else { "Ready".into() };
            ui.label(RichText::new(big).font(bold(15.0)));
            let wide = ui.available_width() * 0.3;
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(RichText::new(s(n, "count")).color(p.soft));
                let phase = match s(n, "daemon") {
                    "" if site.busy => site.phase.as_str(),
                    "" if status != "Ready" => status,
                    text => text,
                };
                if !phase.is_empty() {
                    ui.scope(|ui| {
                        ui.set_max_width(wide);
                        ui.add(egui::Label::new(RichText::new(phase).color(p.soft).size(13.0)).truncate()).on_hover_text(phase);
                    });
                }
                if site.busy && site.speed > 0.0 {
                    ui.label(RichText::new(format!("{}/s", size(site.speed))).color(p.soft));
                }
                ui.label(RichText::new(size(site.bytes)).color(p.soft));
                if !site.elapsed.is_empty() {
                    ui.label(RichText::new(format!("Time {}", site.elapsed)).color(p.text)).on_hover_text("Elapsed scrape time");
                }
                look::bar(ui, if total > 0.0 { Some((done / total) as f32) } else if site.busy { None } else { Some(0.0) }, p);
            });
        });
    }

    /// The line between the results and the log: drag it, or double-click it
    /// for the usual height.
    fn divider(site: &mut Site, ui: &mut Ui, log: f32, most: f32, d: &mut Draw) {
        let gap = ui.spacing().item_spacing.y;
        let top = ui.cursor().top() - gap;
        let area = egui::Rect::from_min_size(egui::pos2(ui.cursor().left(), top), vec2(ui.available_width(), gap)).expand2(vec2(0.0, 2.0));
        let r = ui.interact(area, Id::unique(("divider", &site.id)), Sense::click_and_drag()).on_hover_cursor(egui::CursorIcon::ResizeVertical);
        if r.hovered() || r.dragged() {
            ui.painter().hline(area.x_range(), area.center().y, Stroke::new(2.0, d.p.accent));
        }
        if r.double_clicked() {
            site.log_height = Some(0.0);
            d.send(json!({ "c": "log_height", "v": 0 }));
        } else if r.dragged() {
            site.log_height = Some((log - r.drag_delta().y).clamp(72.0, most));
        } else if r.drag_stopped() {
            d.send(json!({ "c": "log_height", "v": log.round() as i64 }));
        }
        r.on_hover_text("Drag to resize the log. Double-click for the usual height.");
    }

    fn results(site: &mut Site, ui: &mut Ui, page: &Value, high: f32, d: &mut Draw) {
        #[derive(PartialEq)]
        enum Click {
            Left,
            Right,
        }
        let (n, p) = (&page["media"], d.p);
        let hidden: Vec<usize> = list(n, "hidden").iter().filter_map(|x| x.as_u64().map(|x| x as usize)).collect();
        let heads: Vec<(usize, String)> = list(n, "heads")
            .iter()
            .enumerate()
            .filter(|(i, _)| !hidden.contains(i))
            .map(|(i, h)| (i, h.as_str().unwrap_or("").to_lowercase()))
            .collect();
        let names = list(n, "heads");
        let media = names.iter().position(|h| h == "Media_ID").unwrap_or(0);
        let sorted = n["sort"][0].as_u64().map(|c| (c as usize, n["sort"][1] == true));
        let (mut on_head, mut on_cell) = (None, None);
        let frame = egui::Frame::new().stroke(Stroke::new(1.0, p.line)).corner_radius(10).inner_margin(6);
        let shown = frame.show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.set_height(high - 12.0);
            if heads.is_empty() {
                return;
            }
            ui.spacing_mut().item_spacing = vec2(10.0, 0.0);
            ScrollArea::horizontal().id_salt("results").auto_shrink([false, false]).show(ui, |ui| {
                let mut table = TableBuilder::new(ui).id_salt("media").striped(false).sense(Sense::click()).auto_shrink([false, false]);
                table = table.min_scrolled_height(0.0).max_scroll_height(f32::INFINITY).cell_layout(Layout::left_to_right(Align::Center));
                for (_, h) in &heads {
                    table = table.column(Column::initial(cell_width(h)).at_least(40.0).clip(true).resizable(true));
                }
                table
                    .header(32.0, |mut row| {
                        for (i, _) in &heads {
                            let (_, r) = row.col(|ui| {
                                let mut name = names[*i].as_str().unwrap_or("").replace('_', " ");
                                let mut color = p.soft;
                                if let Some((_, down)) = sorted.filter(|(c, _)| c == i) {
                                    name = format!("{} {name}", if down { "⏷" } else { "⏶" });
                                    color = p.accent;
                                }
                                ui.add(egui::Label::new(RichText::new(name).font(bold(13.0)).color(color)).truncate().selectable(false));
                            });
                            let r = r.on_hover_cursor(egui::CursorIcon::PointingHand);
                            if r.clicked() {
                                on_head = Some((*i, Click::Left));
                            } else if r.secondary_clicked() {
                                on_head = Some((*i, Click::Right));
                            }
                        }
                    })
                    .body(|body| {
                        body.rows(30.0, site.rows.len(), |mut row| {
                            let at = row.index();
                            row.set_selected(site.picked.contains(&at));
                            let cells = &site.rows[at];
                            for (i, h) in &heads {
                                let text = cells.get(*i).map_or("", String::as_str);
                                let color = cell_color(h, text, p).unwrap_or(p.text);
                                // a long post text would be laid out whole each time
                                let short: String = text.chars().take(160).map(|c| if c == '\n' { ' ' } else { c }).collect();
                                let (_, r) = row.col(|ui| {
                                    ui.add(egui::Label::new(RichText::new(short).size(13.0).color(color)).truncate().selectable(false));
                                });
                                let (active, hint) = match h.as_str() {
                                    "download_cart" => (text.starts_with('[') && text != "[downloading]", "Click to add to or take out of the cart"),
                                    "post_id" | "media_id" => (true, "Click to open the post"),
                                    _ => (false, text),
                                };
                                let r = if active { r.on_hover_cursor(egui::CursorIcon::PointingHand) } else { r };
                                let r = if hint.is_empty() { r } else { r.on_hover_text(hint) };
                                if r.clicked() {
                                    on_cell = Some((at, *i, Click::Left));
                                } else if r.secondary_clicked() {
                                    on_cell = Some((at, *i, Click::Right));
                                }
                            }
                        });
                    });
            });
            if site.rows.is_empty() {
                let text = if site.busy { "Results appear here as each creator is read." } else { "No results yet." };
                ui.painter().text(ui.min_rect().center(), egui::Align2::CENTER_CENTER, text, FontId::proportional(14.0), p.faint);
            }
        });
        let pointer = ui.input(|i| i.pointer.interact_pos());
        if let Some((column, click)) = on_head {
            if click == Click::Right {
                site.menu_at = pointer;
            }
            let what = if click == Click::Left { "sort" } else { "columns" };
            d.send(json!({ "c": "table", "id": n["id"], "do": what, "col": column }));
        }
        let mut act = None;
        if let Some((row, column, click)) = on_cell {
            let keys = ui.input(|i| i.modifiers);
            if click == Click::Right {
                site.menu_at = pointer;
                if !site.picked.contains(&row) {
                    (site.picked, site.anchor) = (BTreeSet::from([row]), row);
                }
                act = Some((row, column, "menu"));
            } else if keys.shift {
                let from = site.anchor.min(site.rows.len() - 1);
                site.picked = (from.min(row)..=from.max(row)).collect();
            } else if keys.command {
                if !site.picked.remove(&row) {
                    site.picked.insert(row);
                }
                site.anchor = row;
            } else {
                (site.picked, site.anchor) = (BTreeSet::from([row]), row);
                act = Some((row, column, "click"));
            }
        }
        // Ctrl+A and Space, unless something else has the keyboard
        let free = ui.memory(|m| m.focused().is_none()) && site.dialogs.as_array().is_none_or(|a| a.is_empty());
        if free && shown.response.contains_pointer() && !site.rows.is_empty() {
            if ui.input(|i| i.modifiers.command && i.key_pressed(Key::A)) {
                site.picked = (0..site.rows.len()).collect();
            }
            if let Some(first) = site.picked.first().copied().filter(|_| ui.input(|i| i.key_pressed(Key::Space))) {
                act = Some((first, 0, "toggle"));
            }
        }
        if let Some((row, column, what)) = act {
            let id = site.rows[row].get(media).cloned().unwrap_or_default();
            d.send(json!({ "c": "table", "id": n["id"], "do": what, "row": row, "col": column, "media": id, "rows": ranges(&site.picked) }));
        }
    }

    fn log(site: &Site, ui: &mut Ui, high: f32, p: Pal) {
        egui::Frame::new().fill(p.bg).stroke(Stroke::new(1.0, p.line)).corner_radius(10).inner_margin(Margin::symmetric(12, 8)).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.set_height(high - 16.0);
            ui.spacing_mut().item_spacing.y = 2.0;
            let font = FontId::new(12.5, FontFamily::Monospace);
            let row = ui.painter().layout_no_wrap("X".into(), font.clone(), p.text).size().y;
            let area = ScrollArea::both().id_salt(("log", &site.id)).stick_to_bottom(true).auto_shrink([false, false]);
            area.show_rows(ui, row, site.log.len(), |ui, rows| {
                for (level, text) in site.log.range(rows) {
                    let color = match level.as_str() {
                        "ERROR" | "CRITICAL" => p.bad,
                        "WARNING" => p.warn,
                        "DEBUG" => p.faint,
                        _ => p.text,
                    };
                    ui.add(egui::Label::new(RichText::new(text).font(font.clone()).color(color)).extend());
                }
            });
        });
    }

    fn dialogs(&mut self, ctx: &egui::Context, out: &mut Vec<Value>, p: Pal) {
        let site = &mut self.sites[self.current];
        let all = site.dialogs.clone();
        let shown = all.as_array().map_or(&[][..], |a| a);
        let top = if site.state == State::On { shown.last().and_then(|d| d["id"].as_u64()) } else { None };
        let opened = top.is_some() && top != self.top_dialog;
        self.top_dialog = top;
        if site.state != State::On {
            return;
        }
        let screen = ctx.content_rect().size();
        if let Some(n) = shown.last().filter(|_| opened) {
            site.memory.focus = n["focus"].as_u64();
        }
        let mut d = Draw { out, mem: &mut site.memory, p };
        for n in shown {
            let id = n["id"].as_u64();
            let (message, menu) = (s(n, "t") == "message", s(n, "t") == "menu");
            let width = (if menu { 270.0 } else if message { 560.0 } else { 980.0f32 }).min(screen.x - 60.0);
            let frame = egui::Frame::new().fill(p.panel).stroke(Stroke::new(1.0, p.line)).corner_radius(14).inner_margin(Margin::symmetric(20, 16));
            let shade = Color32::from_black_alpha(if p.dark { 140 } else { 90 });
            let name = Id::unique(("dialog", id));
            let mut modal = Modal::new(name).frame(frame).backdrop_color(shade);
            if let Some(at) = menu.then_some(site.menu_at).flatten() {
                // at the mouse, and the page behind it stays as bright
                let area = egui::Area::new(name).kind(egui::UiKind::Modal).sense(Sense::hover()).order(egui::Order::Foreground);
                let frame = egui::Frame::new().fill(p.panel).stroke(Stroke::new(1.0, p.line)).corner_radius(10).inner_margin(6);
                modal = Modal::new(name).area(area.fixed_pos(at).constrain(true)).frame(frame).backdrop_color(Color32::TRANSPARENT);
            }
            let mut close = false;
            let answer = modal.show(ctx, |ui| {
                ui.set_width(width);
                if menu {
                    ui.spacing_mut().item_spacing.y = 1.0;
                    for it in list(n, "items") {
                        if on(it, "line") {
                            ui.separator();
                        } else if on(it, "head") {
                            ui.label(RichText::new(s(it, "text")).color(p.faint).size(12.5));
                        } else {
                            ui.with_layout(Layout::top_down_justified(Align::Min), |ui| {
                                let mark = if on(it, "on") { "✔ " } else if on(it, "sub") { "    " } else { "" };
                                let words = RichText::new(format!("{mark}{}", s(it, "text").replace('\n', " ")));
                                let b = egui::Button::new(words).frame_when_inactive(false).truncate().min_size(vec2(0.0, 30.0));
                                if ui.add_enabled(!on(it, "off"), b).clicked() {
                                    d.send(json!({ "c": "menu", "id": id, "i": it["i"] }));
                                }
                            });
                        }
                    }
                    return;
                }
                ui.horizontal(|ui| {
                    let color = match s(n, "icon") {
                        "Warning" => p.warn,
                        "Critical" => p.bad,
                        "Information" | "Question" => p.info,
                        _ => p.text,
                    };
                    ui.label(RichText::new(s(n, "title")).font(bold(17.0)).color(color));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        let x = egui::Button::new("✕").min_size(vec2(26.0, 26.0)).corner_radius(13);
                        ui.spacing_mut().button_padding = vec2(6.0, 2.0);
                        close = ui.add(x).on_hover_text("Close").clicked();
                    });
                });
                let footer = if message { 64.0 } else { 0.0 };
                ScrollArea::vertical().id_salt(("dialog body", id)).max_height(screen.y * 0.82 - 60.0 - footer).auto_shrink([false, true]).show(ui, |ui| {
                    if !message {
                        d.node(ui, &n["body"]);
                        return;
                    }
                    let part = |text: &str, html: bool, k: u64, look: &str| {
                        // its own id, so the two texts don't share a page
                        json!({ "t": "label", "id": id.unwrap_or(0) + k, "text": text, "html": html, "look": look })
                    };
                    d.node(ui, &part(s(n, "text"), on(n, "html"), 1 << 40, ""));
                    let info = s(n, "info");
                    if !info.is_empty() {
                        d.node(ui, &part(info, info.contains("</") || info.contains("<br"), 1 << 41, "muted"));
                    }
                    if !s(n, "details").is_empty() {
                        ui.collapsing("Details", |ui| ui.label(RichText::new(s(n, "details")).monospace()));
                    }
                    if n["check"].is_object() {
                        d.node(ui, &n["check"]);
                    }
                });
                if message {
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        for b in list(n, "buttons").iter().rev() {
                            let r = d.button(ui, b, false);
                            if opened && id == top && on(b, "main") {
                                r.request_focus();
                            }
                            if r.clicked() {
                                d.send(json!({ "c": "click", "id": b["id"] }));
                            }
                        }
                    });
                }
            });
            let escape = id == top && !answer.any_popup_open && ctx.input(|i| i.key_pressed(Key::Escape));
            if menu && (escape || answer.backdrop_response.clicked()) {
                d.send(json!({ "c": "menu", "id": id, "i": -1 }));
            } else if !menu && (close || escape) {
                d.send(json!({ "c": "close", "id": id }));
            }
        }
    }

    fn overlays(&mut self, ctx: &egui::Context, p: Pal) {
        if self.closing_question {
            let busy = self.core.busy();
            let frame = egui::Frame::new().fill(p.panel).stroke(Stroke::new(1.0, p.line)).corner_radius(14).inner_margin(20);
            let mut answer = busy.is_empty().then_some(false);
            Modal::new(Id::unique("closing")).frame(frame).show(ctx, |ui| {
                ui.set_width(420.0);
                ui.label(RichText::new("Stop downloads?").font(bold(17.0)).color(p.warn));
                let are = if busy.len() == 1 { "is" } else { "are" };
                ui.label(format!("{} {are} still downloading. Stop and close?", busy.join(" and ")));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    let (mut out, mut mem) = (Vec::new(), Memory::default());
                    let mut d = Draw { out: &mut out, mem: &mut mem, p };
                    if d.button(ui, &json!({ "text": "Keep running", "main": 1 }), false).clicked() {
                        answer = Some(false);
                    }
                    if d.button(ui, &json!({ "text": "Stop and close" }), true).clicked() {
                        answer = Some(true);
                    }
                });
            });
            if let Some(stop) = answer {
                self.closing_question = false;
                if stop {
                    sites::shut_down(&self.view, &self.core);
                }
            }
        }
        if self.closing {
            Modal::new(Id::unique("waiting")).show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.add(egui::Spinner::new().color(p.accent));
                    ui.label("Closing: waiting for the sites to stop…");
                });
            });
        }
        let now = Instant::now();
        self.toasts.retain(|t| t.until > now);
        if self.toasts.is_empty() || self.picture.is_some() {
            return;
        }
        ctx.request_repaint_after(Duration::from_millis(500));
        egui::Area::new(Id::unique("toasts")).interactable(false).order(egui::Order::Tooltip).anchor(egui::Align2::RIGHT_BOTTOM, vec2(-18.0, -44.0)).show(ctx, |ui| {
            for t in &self.toasts {
                egui::Frame::new().fill(p.raised).stroke(Stroke::new(1.0, p.line)).corner_radius(10).inner_margin(Margin::symmetric(16, 12)).show(ui, |ui| {
                    ui.set_width(308.0);
                    ui.spacing_mut().item_spacing.y = 2.0;
                    ui.label(RichText::new(&t.title).font(bold(14.0)));
                    ui.label(&t.text);
                });
            }
        });
    }

    /// Test control's picture of the window, once it shows that site's page.
    fn take_picture(&mut self, ctx: &egui::Context) {
        let Some((at, number, wait)) = self.picture.take() else { return };
        if wait > 0 {
            self.picture = Some((at, number, wait - 1));
            ctx.request_repaint();
            return;
        }
        let (core, id) = (self.core.clone(), self.sites[at].id.clone());
        let done = egui::ScreenshotCallback::new(move |image| {
            std::thread::spawn(move || {
                let [w, h] = image.resolution();
                let raw: Vec<u8> = image.pixels().iter().flat_map(|c| [c.r(), c.g(), c.b()]).collect();
                let mut png = Vec::new();
                let made = (|| {
                    let mut e = png::Encoder::new(&mut png, w as u32, h as u32);
                    e.set_color(png::ColorType::Rgb);
                    e.write_header()?.write_image_data(&raw)
                })();
                let message = match made {
                    Ok(()) => json!({ "c": "picture", "n": number, "png": base64::engine::general_purpose::STANDARD.encode(png) }),
                    Err(e) => json!({ "c": "picture", "n": number, "error": e.to_string() }),
                };
                let _ = sites::write_link(&core, &id, &message);
            });
        });
        ctx.send_viewport_cmd(ViewportCommand::Screenshot(done));
        ctx.request_repaint();
    }
}

impl eframe::App for App {
    fn logic(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        while let Ok((site, message)) = self.inbox.try_recv() {
            self.receive(&site, message);
        }
        if ctx.input(|i| i.viewport().close_requested()) {
            ctx.send_viewport_cmd(ViewportCommand::CancelClose);
            self.ask_close();
        }
        if ctx.input(|i| i.modifiers.ctrl && i.modifiers.alt && i.key_pressed(Key::D)) {
            self.send(self.current, json!({ "c": "developer" }));
        }
    }

    fn ui(&mut self, ui: &mut Ui, _: &mut eframe::Frame) {
        let p = look::palette(self.dark);
        let ctx = ui.ctx().clone();
        let mut out = Vec::new();
        let plain = |fill: Color32, margin: Margin| egui::Frame::new().fill(fill).inner_margin(margin);
        let edges = |l, r, t, b| Margin { left: l, right: r, top: t, bottom: b };
        Panel::top("sites").frame(plain(p.bg, edges(12, 12, 8, 0))).show_separator_line(false).show(ui, |ui| self.site_tabs(ui, p));
        let at = self.current;
        let (frame, body) = (self.sites[at].frame.clone(), self.sites[at].body.clone());
        let ready = self.sites[at].state == State::On && frame.is_object();
        let run = s(&body, "t") == "run";
        if ready && run {
            Panel::bottom("progress").frame(plain(p.panel, Margin::symmetric(16, 8))).show(ui, |ui| {
                Self::progress(&self.sites[at], ui, &body, s(&frame, "status"), p);
            });
        } else {
            Panel::bottom("status").frame(plain(p.panel, Margin::symmetric(16, 5))).show(ui, |ui| {
                ui.label(RichText::new(if ready { s(&frame, "status") } else { "" }).color(p.soft).size(12.5));
            });
        }
        if ready {
            Panel::left("nav").exact_size(212.0).resizable(false).frame(plain(p.panel, Margin::symmetric(10, 14))).show(ui, |ui| self.nav(ui, &frame, &mut out, p));
        }
        let reader = if ready && !run { ui::split_reader(&body) } else { None };
        if let Some((above, _)) = &reader {
            let free = self.sites[at].dialogs.as_array().is_none_or(|a| a.is_empty());
            if free && ui::held(&ctx, Key::F).is_some_and(|m| m.command && !m.alt) {
                self.sites[at].memory.focus = ui::first_line(above);
            }
        }
        let (rest, footer) = if ready && !run { ui::split_footer(&body) } else { (None, None) };
        if let Some(row) = &footer {
            Panel::bottom("footer").frame(plain(p.panel, Margin::symmetric(28, 12))).show(ui, |ui| {
                Draw { out: &mut out, mem: &mut self.sites[at].memory, p }.node(ui, row);
            });
        }
        CentralPanel::default().frame(plain(p.panel, if run { edges(28, 28, 20, 10) } else { edges(28, 10, 20, 0) })).show(ui, |ui| {
            if !ready {
                self.waiting(ui, p);
            } else if run {
                Self::run_page(&mut self.sites[at], ui, &body, &mut out, p);
            } else if let Some((above, row)) = &reader {
                ui.set_width(ui.available_width() - 4.0);
                let mut d = Draw { out: &mut out, mem: &mut self.sites[at].memory, p };
                d.node(ui, above);
                d.reader(ui, row);
            } else {
                // each page and step keeps its own place
                let place = (at, s(&frame, "page"), s(&frame, "step"));
                ScrollArea::vertical().id_salt(place).auto_shrink([false, false]).show(ui, |ui| {
                    ui.set_width(ui.available_width() - 14.0);
                    let page = rest.as_ref().unwrap_or(&body);
                    Draw { out: &mut out, mem: &mut self.sites[at].memory, p }.node(ui, page);
                    ui.add_space(18.0);
                });
            }
        });
        self.dialogs(&ctx, &mut out, p);
        self.overlays(&ctx, p);
        // a value typed just before a click (Save) goes ahead of the click
        out.sort_by_key(|m| m["c"] != "set");
        for message in out {
            self.send(at, message);
        }
        self.take_picture(&ctx);
    }
}

/// The C library's own atan2f would tie the program to glibc 2.43, newer than
/// most systems have.
#[cfg(target_os = "linux")]
#[no_mangle]
extern "C" fn atan2f(y: f32, x: f32) -> f32 {
    (y as f64).atan2(x as f64) as f32
}

fn run() -> Result<(), String> {
    let plan = std::env::var(sites::PLAN_ENV).map_err(|_| "This program is started by: ofscraper --gui".to_string())?;
    let plan: Plan = serde_json::from_str(&plan).map_err(|e| e.to_string())?;
    let listener = TcpListener::bind(("127.0.0.1", 0)).map_err(|e| e.to_string())?;
    let core: Core = Arc::new(Shared {
        plan,
        port: listener.local_addr().map_err(|e| e.to_string())?.port(),
        token: sites::token()?,
        sites: Mutex::default(),
        closing: AtomicBool::new(false),
    });
    let mut viewport = egui::ViewportBuilder::default()
        .with_title("OF-Scraper")
        .with_app_id(APP_ID)
        .with_inner_size([1360.0, 860.0])
        .with_min_inner_size([900.0, 600.0]);
    if let Ok(icon) = eframe::icon_data::from_png_bytes(include_bytes!("../icons/icon.png")) {
        viewport = viewport.with_icon(icon);
    }
    let options = eframe::NativeOptions { viewport, ..Default::default() };
    eframe::run_native("OF-Scraper", options, Box::new(move |cc| Ok(Box::new(App::new(cc, core, listener))))).map_err(|e| e.to_string())
}

fn main() {
    // no display, or a graphics library that fails: the toolkit may panic
    let report = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        report(info);
        if !OPENED.load(Ordering::SeqCst) {
            std::process::exit(sites::NOT_STARTED);
        }
    }));
    if let Err(e) = run() {
        eprintln!("{e}");
        if !OPENED.load(Ordering::SeqCst) {
            std::process::exit(sites::NOT_STARTED);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn selected_rows_are_sent_as_ranges() {
        assert_eq!(ranges(&BTreeSet::from([0, 1, 2, 5, 7, 8])), vec![[0, 2], [5, 5], [7, 8]]);
        assert!(ranges(&BTreeSet::new()).is_empty());
    }
}
