//! Draws a page as gui/rust_bridge.py describes it: nested nodes, each with a
//! kind in "t". What the user does is collected in `out` and sent to the site.

use std::collections::HashMap;
use std::hash::{DefaultHasher, Hash, Hasher};
use std::time::{Duration, Instant};

use eframe::egui::{
    self, vec2, Align, Color32, CornerRadius, FontId, Id, Key, Layout, Margin, Response, RichText, ScrollArea,
    Sense, Stroke, StrokeKind, TextEdit, Ui,
};
use egui_extras::{Column, TableBuilder};
use serde_json::{json, Value};

use crate::html::{plain, Jump, Page};
use crate::look::{self, bold, Pal};

/// A field's text goes out this long after the last key.
const TYPING: Duration = Duration::from_millis(200);
/// How long a field keeps what was typed while the site catches up.
const SETTLE: Duration = Duration::from_millis(900);
const GAP: f32 = 10.0;

pub fn s<'a>(v: &'a Value, key: &str) -> &'a str {
    v[key].as_str().unwrap_or("")
}
pub fn on(v: &Value, key: &str) -> bool {
    v[key].as_bool().unwrap_or_else(|| v[key].as_f64().is_some_and(|n| n != 0.0))
}
pub fn num(v: &Value, key: &str) -> f64 {
    v[key].as_f64().unwrap_or(0.0)
}
pub fn list<'a>(v: &'a Value, key: &str) -> &'a [Value] {
    v[key].as_array().map_or(&[], |a| a.as_slice())
}

/// Text being typed: kept here until the site shows it too.
pub struct Edit {
    text: String,
    unsent: Option<Instant>,
    /// Typed in since it got the keyboard, whether or not that was sent.
    touched: bool,
    keep: Instant,
}

#[derive(Default)]
pub struct Memory {
    edits: HashMap<(u64, usize, usize), Edit>,
    pages: HashMap<u64, Page>,
    /// Where a page (by its id) has to go when it is drawn next.
    pub jumps: HashMap<u64, Jump>,
    /// The text box that gets the keyboard when it is drawn next.
    pub focus: Option<u64>,
    /// The creators' pictures by name, and the Help pages' by address.
    pub faces: HashMap<String, egui::TextureHandle>,
}

pub struct Draw<'a> {
    pub out: &'a mut Vec<Value>,
    pub mem: &'a mut Memory,
    pub p: Pal,
}

struct Typed {
    changed: bool,
    done: bool,
    enter: bool,
    shift: bool,
    text: String,
}

fn hash(text: &str) -> u64 {
    let mut h = DefaultHasher::new();
    text.hash(&mut h);
    h.finish()
}

fn tip(r: Response, n: &Value) -> Response {
    match s(n, "tip") {
        "" => r,
        text => r.on_hover_text(plain(text)).on_disabled_hover_text(plain(text)),
    }
}

/// Takes the width it is given, rather than its own.
fn flexible(n: &Value) -> bool {
    match s(n, "t") {
        "col" => !list(n, "c").iter().all(|c| matches!(s(c, "t"), "button" | "space")),
        "row" | "flow" => list(n, "c").iter().any(flexible),
        "form" | "group" | "tabs" | "table" | "creators" | "html" | "text" | "list" | "progress" | "grid" | "missing" | "rule" => true,
        "label" => s(n, "text").len() > 90,
        _ => false,
    }
}

fn has_main(n: &Value) -> bool {
    s(n, "t") == "row" && list(n, "c").iter().any(|c| on(c, "main"))
}

/// The bottom row with the page's main button (Next, Save), which stays in view.
pub fn split_footer(body: &Value) -> (Option<Value>, Option<Value>) {
    let kids = list(body, "c");
    if s(body, "t") == "col" && kids.len() > 1 && kids.last().is_some_and(has_main) {
        let rest = json!({ "t": "col", "c": kids[..kids.len() - 1] });
        return (Some(rest), kids.last().cloned());
    }
    (None, None)
}

/// A page of text with a list beside it (Help): what is above them, and their
/// row. The text scrolls on its own, and the rest stays in view.
pub fn split_reader(body: &Value) -> Option<(Value, Value)> {
    let kids = list(body, "c");
    let (row, above) = kids.split_last()?;
    let found = s(body, "t") == "col" && s(row, "t") == "row" && list(row, "c").iter().any(|c| s(c, "t") == "html");
    found.then(|| (json!({ "t": "col", "c": above }), row.clone()))
}

/// The keys held when this one was pressed just now: by the time a frame is
/// drawn they may have been let go of.
pub fn held(ctx: &egui::Context, wanted: Key) -> Option<egui::Modifiers> {
    ctx.input(|i| {
        i.events.iter().find_map(|e| match e {
            egui::Event::Key { key, pressed: true, modifiers, .. } if *key == wanted => Some(*modifiers),
            _ => None,
        })
    })
}

/// The first text box in a node.
pub fn first_line(n: &Value) -> Option<u64> {
    if s(n, "t") == "line" { n["id"].as_u64() } else { list(n, "c").iter().find_map(first_line) }
}

impl Draw<'_> {
    pub fn reader(&mut self, ui: &mut Ui, row: &Value) {
        ui.with_layout(Layout::left_to_right(Align::Min), |ui| {
            for c in list(row, "c") {
                if s(c, "t") != "html" {
                    self.part(ui, 200.0, c);
                    continue;
                }
                ScrollArea::vertical().id_salt(("reader", c["id"].as_u64())).auto_shrink([false, false]).show(ui, |ui| {
                    ui.set_width(ui.available_width() - 14.0);
                    self.node(ui, c);
                    ui.add_space(18.0);
                });
            }
        });
    }

    pub fn send(&mut self, v: Value) {
        self.out.push(v);
    }
    fn set(&mut self, n: &Value, v: Value) {
        self.send(json!({ "c": "set", "id": n["id"], "v": v }));
    }

    pub fn text_width(&self, ui: &Ui, text: &str) -> f32 {
        ui.painter().layout_no_wrap(text.to_owned(), FontId::proportional(14.0), Color32::WHITE).size().x
    }

    /// About how wide a node is when it can choose.
    fn natural(&self, ui: &Ui, n: &Value) -> f32 {
        let kids = list(n, "c");
        match s(n, "t") {
            "label" if on(n, "html") => 420.0,
            "label" => {
                let size = if s(n, "look") == "heading" { 1.7 } else { 1.0 };
                s(n, "text").lines().map(|l| self.text_width(ui, l)).fold(0.0, f32::max).min(520.0) * size + 2.0
            }
            "button" if s(n, "text") == "?" => 26.0,
            "button" => self.text_width(ui, s(n, "text")) + 32.0,
            "check" => self.text_width(ui, s(n, "text")) + 32.0,
            "radio" => self.text_width(ui, s(n, "text")) + 62.0,
            "combo" => list(n, "items").iter().take(60).map(|t| self.text_width(ui, t.as_str().unwrap_or(""))).fold(50.0, f32::max).min(260.0) + 50.0,
            "spin" => 176.0 + self.text_width(ui, self.unit(n)),
            "date" => 190.0,
            "slider" => 180.0,
            "line" => 300.0,
            "row" | "flow" => kids.iter().map(|k| self.natural(ui, k) + GAP).sum::<f32>() - GAP,
            "col" => kids.iter().map(|k| self.natural(ui, k)).fold(0.0, f32::max),
            "group" => kids.iter().map(|k| self.natural(ui, k)).fold(160.0, f32::max) + 34.0,
            "form" => 180.0 + GAP + list(n, "rows").iter().map(|r| self.natural(ui, &r[1])).fold(120.0, f32::max),
            "grid" => self.columns(ui, n).iter().map(|w| w + GAP).sum(),
            "list" => 220.0,
            "space" => 0.0,
            "rule" => 40.0,
            "creators" => 760.0,
            _ => 560.0,
        }
    }

    fn columns(&self, ui: &Ui, n: &Value) -> Vec<f32> {
        let mut widths: Vec<f32> = Vec::new();
        for cell in list(n, "cells") {
            let (at, span) = (cell[1].as_u64().unwrap_or(0) as usize, cell[3].as_u64().unwrap_or(1).max(1) as usize);
            if widths.len() < at + span {
                widths.resize(at + span, 0.0);
            }
            if span == 1 {
                widths[at] = widths[at].max(self.natural(ui, &cell[4]));
            }
        }
        widths
    }

    fn unit<'b>(&self, n: &'b Value) -> &'b str {
        let special = s(n, "special");
        if !special.is_empty() && num(n, "value") == num(n, "min") { special } else { s(n, "unit") }
    }

    fn part(&mut self, ui: &mut Ui, width: f32, n: &Value) {
        ui.allocate_ui_with_layout(vec2(width, 0.0), Layout::top_down(Align::Min), |ui| {
            ui.set_width(width);
            self.node(ui, n);
        });
    }

    pub fn node(&mut self, ui: &mut Ui, n: &Value) {
        let kind = s(n, "t");
        match kind {
            "col" => {
                let buttons = !flexible(n);
                for c in list(n, "c") {
                    if buttons {
                        let size = vec2(ui.available_width().min(200.0), 34.0);
                        ui.allocate_ui_with_layout(size, Layout::top_down_justified(Align::Center), |ui| self.node(ui, c));
                    } else {
                        self.node(ui, c);
                    }
                }
            }
            "row" => self.row(ui, n),
            "flow" => self.wrapped(ui, list(n, "c")),
            "space" => {}
            "rule" => {
                ui.separator();
            }
            "grid" => self.grid(ui, n),
            "form" => self.form(ui, n),
            "group" => self.group(ui, n),
            "tabs" => self.tabs(ui, n),
            "label" => self.label(ui, n),
            "html" => self.rich(ui, n, s(n, "html")),
            "check" | "radio" => {
                let was = on(n, "on");
                let round = kind == "radio";
                let r = ui.add_enabled_ui(!on(n, "off"), |ui| look::tick(ui, was, round, s(n, "text"), round, self.p)).inner;
                if tip(r, n).clicked() {
                    self.set(n, json!(round || !was));
                }
            }
            "button" => {
                if self.button(ui, n, false).clicked() {
                    self.send(json!({ "c": "click", "id": n["id"] }));
                }
            }
            "combo" => self.combo(ui, n),
            "spin" => self.spin(ui, n),
            "date" => {
                let typed = self.field(ui, n, (0, 0), s(n, "value"), 170.0, false);
                if typed.done || typed.enter {
                    self.set(n, json!(typed.text.trim().replace(' ', "T")));
                }
            }
            "slider" => {
                let mut value = num(n, "value");
                let r = ui.add(egui::Slider::new(&mut value, num(n, "min")..=num(n, "max")).integer());
                if r.changed() {
                    self.set(n, json!(value as i64));
                }
            }
            "progress" => {
                let (low, high) = (num(n, "min"), num(n, "max"));
                look::bar(ui, (high > low).then(|| ((num(n, "value") - low) / (high - low)) as f32), self.p);
            }
            "line" => {
                let width = ui.available_width().min(320.0);
                self.line(ui, n, width);
            }
            "text" => self.text(ui, n),
            "list" => self.list(ui, n),
            "table" => self.table(ui, n),
            "creators" => self.creators(ui, n),
            "missing" => {
                look::card(self.p).show(ui, |ui| ui.label(RichText::new(s(n, "what")).color(self.p.soft)));
            }
            _ => {}
        }
    }

    fn row(&mut self, ui: &mut Ui, n: &Value) {
        let kids = list(n, "c");
        let avail = ui.available_width();
        if kids.iter().any(flexible) {
            let kids: Vec<&Value> = kids.iter().filter(|c| s(c, "t") != "space").collect();
            let natural: Vec<f32> = kids.iter().map(|c| self.natural(ui, c)).collect();
            let gaps = GAP * (kids.len() - 1) as f32;
            let fixed: f32 = kids.iter().zip(&natural).filter(|(c, _)| !flexible(c)).map(|(_, w)| *w).sum();
            let wish: f32 = kids.iter().zip(&natural).filter(|(c, _)| flexible(c)).map(|(_, w)| w.max(80.0)).sum();
            let least: f32 = kids.iter().zip(&natural).filter(|(c, _)| flexible(c)).map(|(_, w)| w.clamp(80.0, 260.0)).sum();
            let free = avail - fixed - gaps;
            if free < least {
                kids.iter().for_each(|c| self.node(ui, c));
                return;
            }
            ui.with_layout(Layout::left_to_right(Align::Min), |ui| {
                for (c, w) in kids.iter().zip(&natural) {
                    self.part(ui, if flexible(c) { free * w.max(80.0) / wish } else { w + 1.0 }, c);
                }
            });
            return;
        }
        let gap = kids.iter().position(|c| s(c, "t") == "space");
        match gap.filter(|at| *at + 1 < kids.len() && self.natural(ui, n) <= avail) {
            Some(at) => {
                ui.horizontal(|ui| {
                    kids[..at].iter().for_each(|c| self.node(ui, c));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        kids[at + 1..].iter().rev().for_each(|c| self.node(ui, c));
                    });
                });
            }
            None if kids.iter().any(|c| s(c, "t") == "line") && self.natural(ui, n) > avail => self.wide(ui, n),
            None => self.wrapped(ui, kids),
        }
    }

    /// Side by side, going on to a new line when the next one doesn't fit.
    pub fn wrapped(&mut self, ui: &mut Ui, kids: &[Value]) {
        ui.horizontal_wrapped(|ui| {
            for (k, c) in kids.iter().enumerate() {
                if k > 0 && self.natural(ui, c) > ui.available_size_before_wrap().x {
                    ui.end_row();
                }
                self.node(ui, c);
            }
        });
    }

    fn grid(&mut self, ui: &mut Ui, n: &Value) {
        let mut widths = self.columns(ui, n);
        let avail = ui.available_width() - GAP * widths.len().saturating_sub(1) as f32;
        let total: f32 = widths.iter().sum();
        if total > avail && total > 0.0 {
            widths.iter_mut().for_each(|w| *w *= avail / total);
        }
        let mut cells: Vec<&Value> = list(n, "cells").iter().collect();
        cells.sort_by_key(|c| (c[0].as_u64(), c[1].as_u64()));
        for row in cells.chunk_by(|a, b| a[0] == b[0]) {
            ui.with_layout(Layout::left_to_right(Align::Min), |ui| {
                let left = ui.cursor().left();
                for cell in row {
                    let (at, span) = (cell[1].as_u64().unwrap_or(0) as usize, cell[3].as_u64().unwrap_or(1).max(1) as usize);
                    let x = left + widths[..at].iter().map(|w| w + GAP).sum::<f32>();
                    ui.add_space((x - ui.cursor().left()).max(0.0));
                    let mut width = widths[at..at + span].iter().sum::<f32>() + GAP * (span - 1) as f32;
                    if at + span == widths.len() {
                        width = width.max(ui.available_width());
                    }
                    let one = &cell[4];
                    if matches!(s(one, "t"), "label" | "button" | "check") && !flexible(one) {
                        // in the middle of its row, as the fields beside it are
                        ui.allocate_ui_with_layout(vec2(width, 34.0), Layout::left_to_right(Align::Center), |ui| {
                            ui.set_min_size(vec2(width, 34.0));
                            ui.spacing_mut().interact_size.y = 18.0;
                            self.node(ui, one);
                        });
                    } else {
                        self.part(ui, width, one);
                    }
                }
            });
        }
    }

    fn form(&mut self, ui: &mut Ui, n: &Value) {
        let avail = ui.available_width();
        let narrow = avail < 360.0;
        let widest = list(n, "rows").iter().map(|r| self.natural(ui, &r[0])).fold(0.0, f32::max);
        let name = widest.clamp(110.0, 230.0).min(avail * 0.45);
        for row in list(n, "rows") {
            let field = &row[1];
            if row[0].is_null() {
                self.wide(ui, field);
            } else if narrow {
                self.node(ui, &row[0]);
                self.wide(ui, field);
            } else {
                ui.with_layout(Layout::left_to_right(Align::Min), |ui| {
                    ui.allocate_ui_with_layout(vec2(name, 32.0), Layout::left_to_right(Align::Center), |ui| {
                        ui.set_width(name);
                        ui.set_min_height(32.0);
                        ui.visuals_mut().override_text_color = Some(self.p.soft);
                        ui.spacing_mut().interact_size.y = 18.0;
                        self.label(ui, &row[0]);
                    });
                    let width = ui.available_width();
                    ui.allocate_ui_with_layout(vec2(width, 0.0), Layout::top_down(Align::Min), |ui| {
                        ui.set_width(width);
                        self.wide(ui, field);
                    });
                });
            }
        }
    }

    /// A field of a form: a text field takes the room there is.
    fn wide(&mut self, ui: &mut Ui, n: &Value) {
        let kids = list(n, "c");
        if s(n, "t") == "line" {
            let width = ui.available_width().min(680.0);
            self.line(ui, n, width);
        } else if s(n, "t") == "row" && kids.iter().any(|c| s(c, "t") == "line") && !kids.iter().any(flexible) {
            let lines = kids.iter().filter(|c| s(c, "t") == "line").count() as f32;
            let others: f32 = kids.iter().filter(|c| s(c, "t") != "line").map(|c| self.natural(ui, c) + GAP).sum();
            let width = ((ui.available_width().min(760.0) - others - GAP * (lines - 1.0)) / lines).max(140.0);
            ui.horizontal_wrapped(|ui| {
                for c in kids {
                    if s(c, "t") == "line" { self.line(ui, c, width) } else { self.node(ui, c) }
                }
            });
        } else {
            self.node(ui, n);
        }
    }

    fn group(&mut self, ui: &mut Ui, n: &Value) {
        look::card(self.p).show(ui, |ui| {
            ui.set_width(ui.available_width());
            let title = s(n, "title");
            if n["on"].is_boolean() {
                let was = on(n, "on");
                if look::tick(ui, was, false, title, false, self.p).clicked() {
                    self.set(n, json!(!was));
                }
            } else if !title.is_empty() {
                ui.label(RichText::new(title).font(bold(14.0)));
            }
            list(n, "c").iter().for_each(|c| self.node(ui, c));
        });
    }

    fn tabs(&mut self, ui: &mut Ui, n: &Value) {
        let at = num(n, "at") as usize;
        ui.horizontal_wrapped(|ui| {
            ui.spacing_mut().item_spacing = vec2(0.0, 2.0);
            for (i, name) in list(n, "names").iter().enumerate() {
                let (font, color) = if i == at { (bold(14.0), self.p.text) } else { (FontId::proportional(14.0), self.p.soft) };
                let words = ui.painter().layout_no_wrap(name.as_str().unwrap_or("").into(), font, color);
                let (rect, r) = ui.allocate_exact_size(words.size() + vec2(20.0, 18.0), Sense::click());
                let color = if r.hovered() { self.p.text } else { color };
                ui.painter().galley_with_override_text_color(rect.center() - words.size() / 2.0, words, color);
                if i == at || r.has_focus() {
                    ui.painter().hline(rect.x_range(), rect.bottom() - 1.0, Stroke::new(2.0, self.p.accent));
                }
                if r.on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {
                    self.set(n, json!(i));
                }
            }
        });
        ui.separator();
        ui.push_id((n["id"].as_u64(), at), |ui| list(n, "c").iter().for_each(|c| self.node(ui, c)));
    }

    fn rich(&mut self, ui: &mut Ui, n: &Value, html: &str) {
        let (id, key) = (n["id"].as_u64().unwrap_or(0), hash(html));
        let mut page = match self.mem.pages.remove(&id) {
            Some(page) if page.key == key => page,
            old => Page::new(key, html, s(n, "doc"), old),
        };
        if let Some(jump) = self.mem.jumps.remove(&id) {
            page.jump = Some(jump);
        }
        let mut ask = Vec::new();
        let href = ui.vertical(|ui| page.show(ui, self.p, &n["pics"], &mut self.mem.faces, &mut ask)).inner;
        for (src, width) in ask {
            self.send(json!({ "c": "help_picture", "id": id, "src": src, "w": width }));
        }
        if let Some(href) = href {
            self.send(json!({ "c": "link", "id": id, "href": href }));
        }
        self.mem.pages.insert(id, page);
    }

    fn label(&mut self, ui: &mut Ui, n: &Value) {
        if s(n, "t") != "label" {
            return self.node(ui, n);
        }
        if on(n, "html") {
            return self.rich(ui, n, s(n, "text"));
        }
        let text = RichText::new(s(n, "text"));
        let text = match s(n, "look") {
            "heading" => text.font(bold(22.0)),
            "subheading" | "muted" => text.color(self.p.soft),
            _ => text,
        };
        tip(ui.add(egui::Label::new(text).wrap()), n);
    }

    pub fn button(&mut self, ui: &mut Ui, n: &Value, stop: bool) -> Response {
        let (p, text) = (self.p, s(n, "text"));
        let r = ui.add_enabled_ui(!on(n, "off"), |ui| {
            if text == "?" {
                let (rect, r) = ui.allocate_exact_size(vec2(24.0, 24.0), Sense::click());
                let line = if r.hovered() || r.has_focus() { p.accent } else { p.line };
                ui.painter().circle(rect.center(), 11.5, p.raised, Stroke::new(1.0, line));
                ui.painter().text(rect.center(), egui::Align2::CENTER_CENTER, "?", FontId::proportional(12.0), p.soft);
                return r;
            }
            let mut words = RichText::new(text);
            let mut fill = p.raised;
            let mut line = None;
            if on(n, "main") {
                words = words.font(bold(14.0)).color(p.on_accent);
                fill = p.accent;
            } else if stop {
                words = words.color(p.bad);
                fill = p.panel;
                line = Some(p.bad);
            } else if on(n, "on") {
                words = words.color(p.accent);
                line = Some(p.accent);
            }
            let mut made = egui::Button::new(words).fill(fill).min_size(vec2(0.0, 34.0));
            if let Some(color) = line {
                made = made.stroke(Stroke::new(1.0, color));
            }
            let r = ui.add(made);
            if r.has_focus() {
                ui.painter().rect_stroke(r.rect.expand(2.0), 9, Stroke::new(1.5, p.accent), StrokeKind::Outside);
            }
            r.on_hover_cursor(egui::CursorIcon::PointingHand)
        });
        tip(r.inner, n)
    }

    fn combo(&mut self, ui: &mut Ui, n: &Value) {
        let width = (self.natural(ui, n)).min(ui.available_width().max(90.0));
        let (id, at, items) = (n["id"].as_u64(), n["at"].as_i64().unwrap_or(-1), list(n, "items"));
        let mut picked = None;
        let mut choices = |ui: &mut Ui| {
            for (i, item) in items.iter().enumerate() {
                if ui.selectable_label(i as i64 == at, item.as_str().unwrap_or("")).clicked() {
                    picked = Some(i);
                }
            }
        };
        if on(n, "edit") {
            let typed = ui.horizontal(|ui| {
                let typed = self.field(ui, n, (0, 0), s(n, "value"), width.max(220.0) - 40.0, false);
                egui::ComboBox::from_id_salt(("pick", id)).width(20.0).selected_text("").show_ui(ui, |ui| choices(ui));
                typed
            });
            if typed.inner.done || typed.inner.enter {
                self.set(n, json!(typed.inner.text));
            }
        } else {
            let r = ui.add_enabled_ui(!on(n, "off"), |ui| {
                egui::ComboBox::from_id_salt(("combo", id)).width(width - 20.0).truncate().selected_text(s(n, "value")).show_ui(ui, |ui| choices(ui))
            });
            tip(r.inner.response, n);
        }
        if let Some(i) = picked {
            self.mem.edits.remove(&(id.unwrap_or(0), 0, 0));
            self.set(n, json!(i));
        }
    }

    fn spin(&mut self, ui: &mut Ui, n: &Value) {
        let places = num(n, "places") as usize;
        let value = num(n, "value");
        ui.horizontal(|ui| {
            let typed = self.field(ui, n, (0, 0), &format!("{value:.places$}"), 84.0, false);
            let mut next = if typed.done || typed.enter { typed.text.trim().replace(',', ".").parse::<f64>().ok() } else { None };
            ui.add_enabled_ui(!on(n, "off"), |ui| {
                ui.spacing_mut().item_spacing.x = 4.0;
                for (sign, by) in [("−", -1.0), ("+", 1.0)] {
                    if ui.add(egui::Button::new(sign).min_size(vec2(28.0, 32.0)).corner_radius(CornerRadius::same(7))).clicked() {
                        // from the number in the box, which may not have come back yet
                        let shown = typed.text.trim().replace(',', ".").parse().unwrap_or(value);
                        self.mem.edits.remove(&(n["id"].as_u64().unwrap_or(0), 0, 0));
                        next = Some(next.unwrap_or(shown) + by * num(n, "step").max(0.01));
                    }
                }
            });
            if let Some(x) = next.filter(|x| x.is_finite()) {
                let x = x.clamp(num(n, "min"), num(n, "max"));
                if x != value {
                    self.set(n, json!(x));
                }
            }
            let unit = self.unit(n);
            if !unit.is_empty() {
                ui.label(RichText::new(unit).color(self.p.soft).size(13.0));
            }
        });
    }

    /// A one-line text field that keeps what is typed while the site catches up.
    fn field(&mut self, ui: &mut Ui, n: &Value, cell: (usize, usize), shown: &str, width: f32, multi: bool) -> Typed {
        let key = (n["id"].as_u64().unwrap_or(0), cell.0, cell.1);
        let id = Id::unique(("field", key));
        let now = Instant::now();
        let focused = ui.memory(|m| m.has_focus(id));
        let mut edit = match self.mem.edits.remove(&key) {
            Some(e) if focused || e.unsent.is_some() || now < e.keep => e,
            _ => Edit { text: shown.to_owned(), unsent: None, touched: false, keep: now },
        };
        let fixed = on(n, "fixed");
        let before = edit.text.clone();
        let area = if multi {
            TextEdit::multiline(&mut edit.text).font(FontId::monospace(12.5)).desired_rows(4)
        } else {
            TextEdit::singleline(&mut edit.text).password(on(n, "secret"))
        };
        let room = (width - 22.0).max(40.0);
        let area = area.id(id).desired_width(room).margin(Margin::symmetric(10, 7)).hint_text(s(n, "hint").to_owned());
        let r = tip(ui.add_enabled(!on(n, "off"), area), n);
        if fixed {
            edit.text = before;
        }
        if self.mem.focus == Some(key.0) {
            // as Qt does: ready to type, over what is there
            self.mem.focus = None;
            r.request_focus();
            let mut state = egui::text_edit::TextEditState::load(ui.ctx(), id).unwrap_or_default();
            let all = egui::text::CCursorRange::two(egui::text::CCursor::new(0), egui::text::CCursor::new(edit.text.chars().count()));
            state.cursor.set_char_range(Some(all));
            state.store(ui.ctx(), id);
        }
        let changed = r.changed() && !fixed;
        if changed {
            edit.unsent = Some(now);
            edit.touched = true;
        }
        let enter = r.lost_focus() && !multi && ui.input(|i| i.key_pressed(Key::Enter));
        if enter && on(n, "stay") {
            r.request_focus();
        }
        let shift = held(ui.ctx(), Key::Enter).is_some_and(|m| m.shift);
        // not "unsent": a pause in the typing may have sent it already, but the
        // number, date and table boxes only use it once it is finished
        let done = r.lost_focus() && std::mem::take(&mut edit.touched);
        let due = edit.unsent.is_some_and(|t| now.duration_since(t) >= TYPING);
        let typed = Typed { changed: due || (done && edit.unsent.is_some()), done: done || enter, enter, shift, text: edit.text.clone() };
        if typed.changed || typed.done {
            edit.unsent = None;
            edit.keep = now + SETTLE;
        }
        if edit.unsent.is_some() {
            ui.ctx().request_repaint_after(TYPING);
        }
        if r.has_focus() || edit.unsent.is_some() || now < edit.keep {
            if now < edit.keep {
                ui.ctx().request_repaint_after(SETTLE);
            }
            self.mem.edits.insert(key, edit);
        }
        typed
    }

    fn line(&mut self, ui: &mut Ui, n: &Value, width: f32) {
        let typed = self.field(ui, n, (0, 0), s(n, "value"), width, false);
        if typed.changed || typed.done {
            self.send(json!({ "c": "set", "id": n["id"], "v": typed.text, "done": typed.done, "enter": typed.enter, "shift": typed.shift }));
        }
    }

    fn text(&mut self, ui: &mut Ui, n: &Value) {
        let width = ui.available_width();
        ScrollArea::vertical().id_salt(("text", n["id"].as_u64())).max_height(420.0).min_scrolled_height(90.0).show(ui, |ui| {
            let typed = self.field(ui, n, (0, 0), s(n, "value"), width - 12.0, true);
            if typed.changed {
                self.set(n, json!(typed.text));
            }
        });
    }

    fn list(&mut self, ui: &mut Ui, n: &Value) {
        let p = self.p;
        let items = list(n, "items");
        // beside other things it is given no height of its own
        let low = (items.len() as f32 * 32.0).min(420.0);
        egui::Frame::new().stroke(Stroke::new(1.0, p.line)).corner_radius(10).inner_margin(5).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.spacing_mut().item_spacing.y = 0.0;
            ScrollArea::vertical().id_salt(("list", n["id"].as_u64())).max_height(420.0).min_scrolled_height(low).auto_shrink([false, true]).show_rows(ui, 32.0, items.len(), |ui, rows| {
                for it in &items[rows] {
                    let chosen = on(it, "sel");
                    let (rect, r) = ui.allocate_exact_size(vec2(ui.available_width(), 32.0), Sense::click());
                    if chosen || r.hovered() {
                        ui.painter().rect_filled(rect, 6, if chosen { p.accent_soft } else { p.raised });
                    }
                    let mut x = rect.left() + 9.0;
                    let ticked = it["on"].as_bool();
                    if let Some(ticked) = ticked {
                        let mark = egui::Rect::from_center_size(egui::pos2(x + 9.0, rect.center().y), vec2(18.0, 18.0));
                        look::box_mark(ui, mark, ticked, false, p);
                        x += 29.0;
                    }
                    let words = ui.painter().layout_no_wrap(s(it, "text").into(), FontId::proportional(14.0), if chosen { p.accent } else { p.text });
                    ui.painter().with_clip_rect(rect.intersect(ui.clip_rect())).galley(egui::pos2(x, rect.center().y - words.size().y / 2.0), words, p.text);
                    if r.clicked() {
                        self.send(json!({ "c": "set", "id": n["id"], "v": !ticked.unwrap_or(chosen), "rows": [it["i"]] }));
                    }
                }
            });
        });
    }

    fn table(&mut self, ui: &mut Ui, n: &Value) {
        let (rows, heads) = (list(n, "rows"), list(n, "heads"));
        if heads.is_empty() {
            return;
        }
        let p = self.p;
        egui::Frame::new().stroke(Stroke::new(1.0, p.line)).corner_radius(10).inner_margin(4).show(ui, |ui| {
            ui.push_id(("table", n["id"].as_u64()), |ui| {
                ui.spacing_mut().item_spacing = vec2(8.0, 4.0);
                let width = ui.available_width();
                let each = (width / heads.len() as f32 - 8.0).max(90.0);
                ScrollArea::horizontal().show(ui, |ui| {
                    TableBuilder::new(ui)
                        .columns(Column::initial(each).clip(true).resizable(true), heads.len())
                        .cell_layout(Layout::left_to_right(Align::Center))
                        .sense(Sense::click())
                        .max_scroll_height(420.0)
                        .min_scrolled_height((rows.len() as f32 * 42.0).min(420.0))
                        .auto_shrink([false, true])
                        .header(30.0, |mut row| {
                            for h in heads {
                                row.col(|ui| {
                                    ui.label(RichText::new(h.as_str().unwrap_or("")).font(bold(13.0)).color(p.soft));
                                });
                            }
                        })
                        .body(|body| {
                            body.rows(38.0, rows.len(), |mut row| {
                                let it = &rows[row.index()];
                                row.set_selected(it["i"] == n["at"]);
                                for (k, cell) in list(it, "cells").iter().enumerate() {
                                    row.col(|ui| self.cell(ui, n, it, k, cell));
                                }
                                if row.response().clicked() {
                                    self.send(json!({ "c": "set", "id": n["id"], "row": it["i"] }));
                                }
                            });
                        });
                });
            });
            if on(n, "more") {
                ui.label(RichText::new(format!("{} more rows aren't shown.", num(n, "more"))).color(p.soft));
            }
        });
    }

    fn cell(&mut self, ui: &mut Ui, n: &Value, row: &Value, k: usize, cell: &Value) {
        if cell.is_object() {
            return self.node(ui, cell);
        }
        let text = cell.as_str().unwrap_or("");
        if !on(n, "edit") {
            ui.add(egui::Label::new(text).truncate());
            return;
        }
        let change = |v: &str| json!({ "c": "set", "id": n["id"], "row": row["i"], "col": n["cols"][k], "v": v });
        let at = row["i"].as_u64().unwrap_or(0) as usize;
        let options = list(&n["choices"], &k.to_string());
        if options.is_empty() {
            let width = ui.available_width();
            let typed = self.field(ui, n, (at + 1, k), text, width, false);
            if typed.done {
                self.send(change(&typed.text));
            }
        } else {
            let salt = ("cell", n["id"].as_u64(), at, k);
            egui::ComboBox::from_id_salt(salt).width(ui.available_width() - 16.0).selected_text(text).show_ui(ui, |ui| {
                for o in options.iter().filter_map(Value::as_str) {
                    if ui.selectable_label(o == text, o).clicked() {
                        self.send(change(o));
                    }
                }
            });
        }
    }

    fn creators(&mut self, ui: &mut Ui, n: &Value) {
        let (items, p) = (list(n, "items"), self.p);
        if items.is_empty() {
            return self.node(ui, &json!({ "t": "missing", "what": "No creators to show." }));
        }
        let (avail, gap, high) = (ui.available_width(), 8.0, 60.0);
        let across = ((avail + gap) / (230.0 + gap)).floor().max(1.0);
        let wide = (avail - gap * (across - 1.0)) / across;
        let down = (items.len() as f32 / across).ceil();
        let (all, _) = ui.allocate_exact_size(vec2(avail, down * (high + gap) - gap), Sense::hover());
        // only the cards in view are drawn
        for (k, item) in items.iter().enumerate() {
            let (x, y) = (k as f32 % across, (k as f32 / across).floor());
            let rect = egui::Rect::from_min_size(all.min + vec2(x * (wide + gap), y * (high + gap)), vec2(wide, high));
            if !ui.is_rect_visible(rect) {
                continue;
            }
            let name = item[1].as_str().unwrap_or("");
            let ticked = item[4].as_bool().unwrap_or(false);
            let r = ui.interact(rect, Id::unique(("creator", n["id"].as_u64(), item[0].as_u64())), Sense::click());
            let line = if ticked || r.has_focus() { p.accent } else if r.hovered() { p.faint } else { p.line };
            let paint = ui.painter().with_clip_rect(rect.intersect(ui.clip_rect()));
            paint.rect(rect, 10, if ticked { p.accent_soft } else { p.bg }, Stroke::new(1.0, line), StrokeKind::Inside);
            let middle = rect.center().y;
            look::box_mark(ui, egui::Rect::from_center_size(egui::pos2(rect.left() + 21.0, middle), vec2(18.0, 18.0)), ticked, false, p);
            let face = egui::pos2(rect.left() + 58.0, middle);
            let picture = if on(n, "faces") { self.mem.faces.get(name).cloned() } else { None };
            if let Some(picture) = &picture {
                let round = egui::Rect::from_center_size(face, vec2(36.0, 36.0));
                // the middle square of a picture that isn't square
                let [w, h] = picture.resolution().map(|x| x as f32);
                let part = vec2((h / w).min(1.0), (w / h).min(1.0));
                let uv = egui::Rect::from_center_size(egui::pos2(0.5, 0.5), part);
                let image = egui::Image::new((picture.id(), round.size())).uv(uv).corner_radius(18);
                image.paint_at(ui, round);
                let link = ui.interact(round, Id::unique(("face", n["id"].as_u64(), item[0].as_u64())), Sense::click());
                if link.on_hover_cursor(egui::CursorIcon::PointingHand).on_hover_text("Open their page").clicked() {
                    self.send(json!({ "c": "face", "id": n["id"], "row": item[0] }));
                }
            } else {
                paint.circle_filled(face, 17.0, p.raised);
            }
            let first = if name.starts_with('[') { "•".into() } else { name.chars().take(1).flat_map(char::to_uppercase).collect::<String>() };
            if picture.is_none() {
                paint.text(face, egui::Align2::CENTER_CENTER, first, bold(14.0), p.soft);
            }
            let left = rect.left() + 86.0;
            paint.text(egui::pos2(left, middle - 10.0), egui::Align2::LEFT_CENTER, name, bold(14.0), p.text);
            let (since, price) = (item[2].as_str().unwrap_or(""), item[3].as_str().unwrap_or("0"));
            let price = if price.parse::<f64>().is_ok_and(|x| x == 0.0) { "free".into() } else { format!("${price}") };
            let more = if since.is_empty() || since == "N/A" { price } else { format!("since {since} · {price}") };
            paint.text(egui::pos2(left, middle + 11.0), egui::Align2::LEFT_CENTER, more, FontId::proportional(12.5), p.faint);
            if r.on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {
                self.send(json!({ "c": "set", "id": n["id"], "v": !ticked, "rows": [item[0]] }));
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use egui::{Event, Modifiers, PointerButton, RawInput};

    /// Click in a box, replace its text, wait, click elsewhere: what is sent.
    fn type_in(node: &Value, text: &str, pause: Duration) -> Vec<Value> {
        let ctx = egui::Context::default();
        crate::look::fonts(&ctx);
        let (mut mem, mut out) = (Memory::default(), Vec::new());
        let p = crate::look::palette(true);
        let mut frame = |events: Vec<Event>| {
            let screen = egui::Rect::from_min_size(egui::pos2(0.0, 0.0), vec2(600.0, 400.0));
            let input = RawInput { events, screen_rect: Some(screen), ..Default::default() };
            let mut drawn = ctx.run_ui(input, |ui| {
                Draw { out: &mut out, mem: &mut mem, p }.node(ui, node);
            });
            drawn.textures_delta.clear();
        };
        let button = |x: f32, y: f32, pressed: bool| Event::PointerButton {
            pos: egui::pos2(x, y), button: PointerButton::Primary, pressed, modifiers: Modifiers::NONE,
        };
        frame(vec![]);
        frame(vec![Event::PointerMoved(egui::pos2(20.0, 15.0))]);
        frame(vec![button(20.0, 15.0, true)]);
        frame(vec![button(20.0, 15.0, false)]);
        for _ in 0..8 {
            for key in [Key::Backspace, Key::Delete] {
                frame(vec![Event::Key { key, physical_key: None, pressed: true, repeat: false, modifiers: Modifiers::NONE }]);
            }
        }
        frame(vec![Event::Text(text.into())]);
        std::thread::sleep(pause);
        frame(vec![]);
        frame(vec![Event::PointerMoved(egui::pos2(500.0, 350.0))]);
        frame(vec![button(500.0, 350.0, true)]);
        frame(vec![button(500.0, 350.0, false)]);
        out
    }

    #[test]
    fn a_number_typed_with_a_pause_is_sent() {
        let node = json!({ "t": "spin", "id": 7, "value": 1, "min": 0, "max": 999999, "step": 1, "unit": "" });
        for pause in [Duration::ZERO, TYPING * 2] {
            let sent = type_in(&node, "30", pause);
            assert_eq!(sent.len(), 1, "{sent:?}");
            assert_eq!((sent[0]["id"].as_u64(), sent[0]["v"].as_f64()), (Some(7), Some(30.0)));
        }
        assert!(type_in(&node, "abc", TYPING * 2).is_empty());
    }

    #[test]
    fn a_box_that_gets_the_keyboard_can_be_typed_in_at_once() {
        let node = json!({ "t": "line", "id": 9, "value": "old", "hint": "", "stay": 1 });
        let ctx = egui::Context::default();
        crate::look::fonts(&ctx);
        let (mut mem, mut out) = (Memory { focus: Some(9), ..Default::default() }, Vec::new());
        let enter = |modifiers| Event::Key { key: Key::Enter, physical_key: None, pressed: true, repeat: false, modifiers };
        let steps = [vec![], vec![Event::Text("new".into())], vec![enter(Modifiers::NONE)], vec![], vec![enter(Modifiers::SHIFT)], vec![]];
        for events in steps {
            let mut drawn = ctx.run_ui(RawInput { events, ..Default::default() }, |ui| {
                Draw { out: &mut out, mem: &mut mem, p: crate::look::palette(true) }.node(ui, &node);
            });
            drawn.textures_delta.clear();
        }
        let sent: Vec<_> = out.iter().filter(|m| on(m, "enter")).map(|m| (s(m, "v"), on(m, "shift"))).collect();
        assert_eq!(sent, [("new", false), ("new", true)], "{out:?}");
    }

    #[test]
    fn help_keeps_its_buttons_in_view() {
        let row = json!({ "t": "row", "c": [{ "t": "list", "id": 2 }, { "t": "html", "id": 3 }] });
        let above = json!({ "t": "row", "c": [{ "t": "button", "id": 4 }, { "t": "line", "id": 5 }] });
        let (top, rest) = split_reader(&json!({ "t": "col", "c": [above, row] })).unwrap();
        assert_eq!((first_line(&top), rest), (Some(5), row));
        assert!(split_reader(&json!({ "t": "col", "c": [above] })).is_none());
    }

    #[test]
    fn a_text_box_says_when_typing_is_finished() {
        let node = json!({ "t": "line", "id": 8, "value": "old", "hint": "" });
        let sent = type_in(&node, "new", TYPING * 2);
        let last = sent.last().unwrap();
        assert_eq!((last["v"].as_str(), last["done"].as_bool()), (Some("new"), Some(true)));
    }
}
