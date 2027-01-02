//! The formatted text of Qt labels and help pages, as far as the window shows
//! it: headings, bold, code, links, lists and tables.

use std::collections::{HashMap, HashSet};
use std::rc::Rc;

use eframe::egui::{self, vec2, FontFamily, FontId, RichText, Sense, Ui};
use serde_json::Value;

use crate::look::{bold, Pal};

#[derive(Clone, Default, Debug, PartialEq)]
pub struct Span {
    pub text: String,
    pub bold: bool,
    pub italic: bool,
    pub code: bool,
    pub link: Option<String>,
    /// A picture in place of text: where it is, and how wide (0: as it is).
    pub picture: Option<(String, f32)>,
}

#[derive(Default, Debug, PartialEq)]
pub struct Block {
    pub heading: u8,
    pub bullet: bool,
    pub rule: bool,
    pub spans: Vec<Span>,
    pub anchors: Vec<String>,
    /// A row of a table, in place of the text.
    pub row: Option<Row>,
}

#[derive(Debug, PartialEq)]
pub struct Row {
    cells: Vec<Vec<Block>>,
    /// Per column of the table: how narrow it can be, and its width on one line.
    columns: Rc<Vec<(f32, f32)>>,
}

const CELL_PAD: f32 = 8.0;

impl Block {
    fn spans(&self) -> Vec<&Span> {
        let cells = self.row.iter().flat_map(|r| r.cells.iter().flatten().flat_map(|b| b.spans()));
        self.spans.iter().chain(cells).collect()
    }

    fn pictures(&self) -> impl Iterator<Item = &String> {
        self.spans().into_iter().filter_map(|s| s.picture.as_ref().map(|(src, _)| src))
    }

    fn text(&self) -> String {
        match &self.row {
            Some(row) => row.cells.iter().map(|c| c.iter().map(Block::text).collect::<Vec<_>>().join(" ")).collect::<Vec<_>>().join("    "),
            None => self.spans.iter().map(|s| s.text.as_str()).collect(),
        }
    }

    /// How many paragraphs have this text (see `words`): a cell's are its own.
    fn count(&self, text: &str) -> usize {
        match &self.row {
            Some(row) => row.cells.iter().flatten().map(|b| b.count(text)).sum(),
            None => (words(&self.text()) == text) as usize,
        }
    }
}

/// The table that `html` starts in (after its `<table>`): each row's cells, with
/// whether they are headings, and what follows the table.
fn split_table(html: &str) -> (Vec<Vec<(bool, &str)>>, &str) {
    let (mut rows, mut depth, mut from): (Vec<Vec<(bool, &str)>>, _, Option<(bool, usize)>) = (Vec::new(), 1, None);
    let mut at = 0;
    while let Some(open) = html[at..].find('<').map(|k| at + k) {
        let Some(end) = html[open..].find('>').map(|k| open + k + 1) else { break };
        at = end;
        let tag = html[open + 1..end - 1].to_ascii_lowercase();
        let name: String = tag.chars().take_while(|c| c.is_ascii_alphanumeric() || *c == '/').collect();
        if name == "table" {
            depth += 1;
        } else if name == "/table" {
            depth -= 1;
        }
        let ends = depth == 0 || (depth == 1 && matches!(name.as_str(), "td" | "th" | "tr" | "/td" | "/th" | "/tr"));
        if let Some((head, start)) = from.filter(|_| ends) {
            if rows.is_empty() {
                rows.push(Vec::new());
            }
            rows.last_mut().unwrap().push((head, &html[start..open]));
            from = None;
        }
        match name.as_str() {
            _ if depth == 0 => return (rows, &html[end..]),
            "tr" if depth == 1 => rows.push(Vec::new()),
            "td" | "th" if depth == 1 => from = Some((name == "th", end)),
            _ => {}
        }
    }
    (rows, "")
}

fn table(rows: Vec<Vec<(bool, &str)>>) -> Vec<Block> {
    let mut columns: Vec<(f32, f32)> = Vec::new();
    let mut made = Vec::new();
    for row in rows {
        let mut cells = Vec::new();
        for (k, (head, html)) in row.into_iter().enumerate() {
            let mut cell = parse(html);
            if columns.len() <= k {
                columns.push((30.0, 30.0));
            }
            for block in &mut cell {
                block.spans.iter_mut().for_each(|s| s.bold |= head);
                let text = block.text();
                // about: it only has to share out the width
                let long = |chars: usize| chars as f32 * 7.8 + 2.0 * CELL_PAD + 4.0;
                let picture = block.spans().iter().filter_map(|s| s.picture.as_ref()).map(|(_, w)| if *w > 0.0 { *w } else { 400.0 }).fold(0.0, f32::max);
                let word = text.split_whitespace().map(|w| w.chars().count()).max().unwrap_or(0);
                let line = text.lines().map(|l| l.chars().count()).max().unwrap_or(0);
                columns[k].0 = columns[k].0.max(long(word).min(220.0)).max(picture.min(140.0));
                columns[k].1 = columns[k].1.max(long(line)).max(picture + 2.0 * CELL_PAD);
            }
            cells.push(cell);
        }
        made.push(cells);
    }
    let columns = Rc::new(columns);
    let anchors = |cells: &mut Vec<Vec<Block>>| cells.iter_mut().flatten().flat_map(|b| std::mem::take(&mut b.anchors)).collect();
    made.into_iter().filter(|cells| cells.iter().any(|c| !c.is_empty()))
        .map(|mut cells| Block { anchors: anchors(&mut cells), row: Some(Row { cells, columns: columns.clone() }), ..Default::default() })
        .collect()
}

/// On one line where there is room; otherwise the longer columns give way.
fn column_widths(columns: &[(f32, f32)], room: f32) -> Vec<f32> {
    let (least, wish): (f32, f32) = columns.iter().fold((0.0, 0.0), |(a, b), (l, w)| (a + l, b + w));
    if wish <= room {
        return columns.iter().map(|(_, w)| *w).collect();
    }
    if least >= room {
        return columns.iter().map(|(l, _)| l * room / least).collect();
    }
    columns.iter().map(|(l, w)| l + (w - l) * (room - least) / (wish - least)).collect()
}

/// Where to go in a page.
#[derive(Clone, Debug, PartialEq)]
pub enum Jump {
    Top,
    Anchor(String),
    /// A search's find: the text of the paragraph it is in, and how many before
    /// it have the same. No text: nothing was found.
    Text(String, usize),
    /// Where the page was before it changed: an anchor and the distance from it.
    Kept(String, f32),
}

pub struct Page {
    pub key: u64,
    pub doc: String,
    pub jump: Option<Jump>,
    /// The last anchor above the top of the view, and how far above.
    top: Option<(String, f32)>,
    found: Option<usize>,
    asked: HashSet<String>,
    blocks: Vec<Block>,
    heights: Vec<f32>,
    width: f32,
}

fn entity(name: &str) -> Option<String> {
    Some(match name {
        "amp" => "&".into(),
        "lt" => "<".into(),
        "gt" => ">".into(),
        "quot" => "\"".into(),
        "apos" => "'".into(),
        "nbsp" => " ".into(),
        _ => {
            let digits = name.strip_prefix('#')?;
            let code = match digits.strip_prefix(['x', 'X']) {
                Some(hex) => u32::from_str_radix(hex, 16).ok()?,
                None => digits.parse().ok()?,
            };
            char::from_u32(code)?.to_string()
        }
    })
}

fn decode(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut rest = text;
    while let Some(at) = rest.find('&') {
        out.push_str(&rest[..at]);
        rest = &rest[at..];
        let found = rest.char_indices().take(10).find(|(_, c)| *c == ';').map(|(i, _)| i);
        match found.and_then(|end| entity(&rest[1..end]).map(|s| (s, end))) {
            Some((s, end)) => {
                out.push_str(&s);
                rest = &rest[end + 1..];
            }
            None => {
                out.push('&');
                rest = &rest[1..];
            }
        }
    }
    out + rest
}

fn attribute(tag: &str, name: &str) -> Option<String> {
    let at = tag.to_ascii_lowercase().find(&format!("{name}="))? + name.len() + 1;
    let rest = tag.get(at..)?;
    let quote = rest.chars().next()?;
    if quote == '"' || quote == '\'' {
        Some(decode(rest[1..].split(quote).next()?))
    } else {
        Some(decode(rest.split_whitespace().next()?))
    }
}

pub fn parse(html: &str) -> Vec<Block> {
    let mut blocks = vec![Block::default()];
    let mut styles: Vec<(String, Span)> = Vec::new();
    let mut now = Span::default();
    let mut skip: Option<String> = None;
    let mut rest = html;
    while !rest.is_empty() {
        let at = rest.find('<').unwrap_or(rest.len());
        if at > 0 && skip.is_none() {
            let raw = decode(&rest[..at]);
            let last = blocks.last_mut().unwrap();
            let mut text = String::new();
            let mut space = last.spans.is_empty() || last.spans.last().is_some_and(|s| s.text.ends_with([' ', '\n']));
            for c in raw.chars() {
                if c.is_whitespace() && c != '\u{a0}' {
                    if !space {
                        text.push(' ');
                    }
                    space = true;
                } else {
                    text.push(if c == '\u{a0}' { ' ' } else { c });
                    space = false;
                }
            }
            if !text.is_empty() {
                last.spans.push(Span { text, ..now.clone() });
            }
        }
        rest = &rest[at..];
        if rest.is_empty() {
            break;
        }
        if let Some(comment) = rest.strip_prefix("<!--") {
            rest = comment.split_once("-->").map_or("", |(_, r)| r);
            continue;
        }
        let Some(end) = rest.find('>') else { break };
        let tag = &rest[1..end];
        rest = &rest[end + 1..];
        let closing = tag.starts_with('/');
        let name: String = tag.trim_start_matches('/').chars().take_while(|c| c.is_ascii_alphanumeric()).collect::<String>().to_ascii_lowercase();
        if let Some(hidden) = &skip {
            if closing && *hidden == name {
                skip = None;
            }
            continue;
        }
        let fresh = |blocks: &mut Vec<Block>| {
            if blocks.last().is_some_and(|b| !b.spans.is_empty() || b.rule || b.row.is_some()) {
                blocks.push(Block::default());
            }
        };
        match name.as_str() {
            "script" | "style" | "head" | "title" if !closing => skip = Some(name),
            "br" => {
                let last = blocks.last_mut().unwrap();
                last.spans.push(Span { text: "\n".into(), ..Default::default() });
            }
            "hr" => {
                fresh(&mut blocks);
                blocks.last_mut().unwrap().rule = true;
                blocks.push(Block::default());
            }
            "table" if !closing => {
                fresh(&mut blocks);
                let (rows, after) = split_table(rest);
                rest = after;
                blocks.extend(table(rows));
                blocks.push(Block::default());
            }
            "p" | "div" | "ul" | "ol" | "table" | "tr" | "pre" | "blockquote" => fresh(&mut blocks),
            "li" => {
                fresh(&mut blocks);
                blocks.last_mut().unwrap().bullet = !closing;
            }
            "td" | "th" if closing => {
                let last = blocks.last_mut().unwrap();
                last.spans.push(Span { text: "    ".into(), ..Default::default() });
            }
            "h1" | "h2" | "h3" | "h4" | "h5" => {
                fresh(&mut blocks);
                blocks.last_mut().unwrap().heading = if closing { 0 } else { name.as_bytes()[1] - b'0' };
            }
            "img" if !closing => {
                let src = attribute(tag, "src").unwrap_or_default();
                let width = attribute(tag, "width").and_then(|w| w.parse().ok()).unwrap_or(0.0);
                if src.starts_with("file:") {
                    blocks.last_mut().unwrap().spans.push(Span { picture: Some((src, width)), link: now.link.clone(), ..Default::default() });
                }
            }
            "b" | "strong" | "i" | "em" | "code" | "tt" | "a" | "span" => {
                if closing {
                    if let Some(k) = styles.iter().rposition(|(n, _)| *n == name) {
                        now = styles[k].1.clone();
                        styles.truncate(k);
                    }
                    continue;
                }
                styles.push((name.clone(), now.clone()));
                if let (true, Some(anchor)) = (name == "a", attribute(tag, "name")) {
                    blocks.last_mut().unwrap().anchors.push(anchor);
                }
                let css = attribute(tag, "style").unwrap_or_default().replace(' ', "");
                match name.as_str() {
                    "b" | "strong" => now.bold = true,
                    "i" | "em" => now.italic = true,
                    "code" | "tt" => now.code = true,
                    "a" => now.link = attribute(tag, "href"),
                    _ => {
                        now.bold |= css.contains("font-weight:600") || css.contains("font-weight:700") || css.contains("font-weight:bold");
                        now.italic |= css.contains("font-style:italic");
                        now.code |= css.contains("monospace");
                    }
                }
            }
            _ => {}
        }
    }
    let seen = |s: &Span| s.picture.is_some() || !s.text.trim().is_empty();
    let mut waiting = Vec::new(); // anchors of a block that isn't drawn go to the next one
    blocks.retain_mut(|b| {
        waiting.append(&mut b.anchors);
        let kept = b.rule || b.row.is_some() || b.spans.iter().any(seen);
        if kept {
            b.anchors = std::mem::take(&mut waiting);
        }
        kept
    });
    if let Some(last) = blocks.last_mut() {
        last.anchors.append(&mut waiting);
    }
    for b in &mut blocks {
        while b.spans.last().is_some_and(|s| !seen(s)) {
            b.spans.pop();
        }
    }
    blocks
}

/// The text alone (tooltips).
pub fn plain(text: &str) -> String {
    if !text.contains('<') {
        return text.to_owned();
    }
    let lines: Vec<String> = parse(text).iter().map(Block::text).collect();
    lines.join("\n")
}

/// Words only, to compare a paragraph with the one a search found.
fn words(text: &str) -> String {
    text.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn picture(ui: &mut Ui, p: Pal, width: f32, size: Option<(f32, f32)>, shown: Option<&egui::TextureHandle>) -> egui::Response {
    let (w, h) = size.unwrap_or((16.0, 9.0));
    let width = if width > 0.0 { width } else { w }.min(ui.available_width()).max(8.0);
    let (rect, r) = ui.allocate_exact_size(vec2(width, width * h / w), Sense::click());
    match shown {
        Some(texture) => {
            let all = egui::Rect::from_min_max(egui::pos2(0.0, 0.0), egui::pos2(1.0, 1.0));
            ui.painter().image(texture.id(), rect, all, egui::Color32::WHITE);
        }
        None => {
            ui.painter().rect_filled(rect, 6.0, p.raised);
        }
    }
    r
}

/// What drawing a paragraph needs, in the page or in a table's cell.
struct Pen<'a> {
    p: Pal,
    sizes: &'a Value,
    pictures: &'a HashMap<String, egui::TextureHandle>,
    asked: &'a mut HashSet<String>,
    ask: &'a mut Vec<(String, u32)>,
    clicked: Option<String>,
}

impl Pen<'_> {
    fn row(&mut self, ui: &mut Ui, row: &Row) {
        let widths = column_widths(&row.columns, ui.available_width());
        let area = ui.with_layout(egui::Layout::left_to_right(egui::Align::Min), |ui| {
            ui.spacing_mut().item_spacing.x = 0.0;
            for (cell, width) in row.cells.iter().zip(&widths) {
                ui.allocate_ui_with_layout(vec2(*width, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
                    ui.set_width(*width);
                    egui::Frame::new().inner_margin(egui::Margin::symmetric(CELL_PAD as i8, 4)).show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        cell.iter().for_each(|block| self.block(ui, block));
                    });
                });
            }
        });
        let (left, y) = (area.response.rect.left(), area.response.rect.bottom() + 1.0);
        let right = left + widths.iter().sum::<f32>();
        ui.painter().hline(left..=right, y, egui::Stroke::new(1.0, self.p.line));
    }

    fn block(&mut self, ui: &mut Ui, block: &Block) {
        let p = self.p;
        if let Some(row) = &block.row {
            self.row(ui, row);
            return;
        }
        if block.rule {
            ui.separator();
            return;
        }
        let size = match block.heading {
            1 => 24.0,
            2 => 19.0,
            3 => 16.5,
            4 | 5 => 15.0,
            _ => 14.0,
        };
        if block.heading > 0 {
            ui.add_space(6.0);
        }
        ui.horizontal_wrapped(|ui| {
            ui.spacing_mut().item_spacing = vec2(0.0, 3.0);
            ui.spacing_mut().interact_size.y = size + 6.0;
            if block.bullet {
                ui.label(RichText::new("   •  ").color(p.soft));
            }
            for span in &block.spans {
                if let Some((src, width)) = &span.picture {
                    let size = &self.sizes[src];
                    let size = size[0].as_f64().zip(size[1].as_f64()).filter(|(w, h)| *w > 0.0 && *h > 0.0).map(|(w, h)| (w as f32, h as f32));
                    let r = picture(ui, p, *width, size, self.pictures.get(src));
                    if !self.pictures.contains_key(src) && ui.is_rect_visible(r.rect) && self.asked.insert(src.clone()) {
                        self.ask.push((src.clone(), (r.rect.width() * ui.ctx().pixels_per_point()).round() as u32));
                    }
                    if let Some(href) = &span.link {
                        if r.on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {
                            self.clicked = Some(href.clone());
                        }
                    }
                    continue;
                }
                if span.text == "\n" {
                    ui.end_row();
                    continue;
                }
                let font = if span.code {
                    FontId::new(size - 1.0, FontFamily::Monospace)
                } else if span.bold || block.heading > 0 {
                    bold(size)
                } else {
                    FontId::proportional(size)
                };
                let mut text = RichText::new(&span.text).font(font);
                if span.italic {
                    text = text.italics();
                }
                if span.code {
                    text = text.background_color(p.raised);
                }
                if let Some(href) = &span.link {
                    if ui.link(text.color(p.accent)).clicked() {
                        self.clicked = Some(href.clone());
                    }
                } else {
                    ui.label(text);
                }
            }
        });
    }
}

impl Page {
    /// `old` is what was shown in the same place: the view stays where it was
    /// when only the pictures or an opened section changed.
    pub fn new(key: u64, html: &str, doc: &str, old: Option<Page>) -> Self {
        let blocks = parse(html);
        let jump = old.and_then(|old| match (old.doc == doc, old.jump, old.top) {
            (_, Some(jump), _) => Some(jump),
            (false, _, _) => Some(Jump::Top),
            (true, _, Some((name, by))) => Some(Jump::Kept(name, by)),
            _ => None,
        });
        let heights = vec![0.0; blocks.len()];
        Page { key, doc: doc.into(), jump, top: None, found: None, asked: HashSet::new(), heights, blocks, width: 0.0 }
    }

    /// The block that the `nth` paragraph with this text is in.
    fn paragraph(&self, text: &str, nth: usize) -> Option<usize> {
        let text = words(text);
        if text.is_empty() {
            return None;
        }
        let (mut seen, mut last) = (0, None);
        for (at, block) in self.blocks.iter().enumerate() {
            let here = block.count(&text);
            if here > 0 {
                seen += here;
                last = Some(at);
                if seen > nth {
                    break;
                }
            }
        }
        last.or_else(|| self.blocks.iter().position(|b| words(&b.text()).contains(&text)))
    }

    /// Draws it; returns a link that was clicked. Blocks out of view only keep
    /// their place.
    /// `sizes` are the pictures' own sizes; `ask` gets the pictures that are
    /// needed now, with the width in screen pixels.
    pub fn show(
        &mut self, ui: &mut Ui, p: Pal, sizes: &Value, pictures: &mut HashMap<String, egui::TextureHandle>, ask: &mut Vec<(String, u32)>,
    ) -> Option<String> {
        let width = ui.available_width();
        if (width - self.width).abs() > 0.5 {
            self.width = width;
            self.heights.fill(0.0);
        }
        let view = ui.clip_rect();
        let start = ui.cursor().min;
        let jump = self.jump.take();
        let target = match &jump {
            Some(Jump::Anchor(name) | Jump::Kept(name, _)) => self.blocks.iter().position(|b| b.anchors.contains(name)),
            Some(Jump::Text(text, nth)) => {
                self.found = self.paragraph(text, *nth);
                self.found
            }
            _ => None,
        };
        let mut pen = Pen { p, sizes, pictures, asked: &mut self.asked, ask, clicked: None };
        let mut goal = None;
        // a picture can be on the page twice: it is let go of when no copy is near
        let (mut near, mut far): (HashSet<&String>, HashSet<&String>) = Default::default();
        self.top = None;
        for (at, (block, height)) in self.blocks.iter().zip(&mut self.heights).enumerate() {
            let above = view.top() - ui.cursor().top();
            if above >= 0.0 {
                if let Some(name) = block.anchors.last() {
                    self.top = Some((name.clone(), above));
                }
            }
            if target == Some(at) {
                goal = Some(ui.cursor().top());
            }
            if *height > 0.0 {
                let place = egui::Rect::from_min_size(ui.cursor().min, vec2(width, *height));
                if !ui.is_rect_visible(place) {
                    let away = place.bottom() < view.top() - 4000.0 || place.top() > view.bottom() + 4000.0;
                    if away { &mut far } else { &mut near }.extend(block.pictures());
                    ui.allocate_space(vec2(width, *height));
                    continue;
                }
            }
            near.extend(block.pictures());
            let drawn = ui.vertical(|ui| pen.block(ui, block));
            *height = drawn.response.rect.height();
            if self.found == Some(at) {
                let area = drawn.response.rect.expand2(vec2(6.0, 3.0));
                ui.painter().rect_stroke(area, 6.0, egui::Stroke::new(1.5, p.accent), egui::StrokeKind::Outside);
            }
        }
        let clicked = pen.clicked;
        for src in far.difference(&near) {
            pictures.remove(*src);
            self.asked.remove(*src);
        }
        let line = |y: f32| egui::Rect::from_min_size(egui::pos2(start.x, y), vec2(1.0, 1.0));
        let now = egui::style::ScrollAnimation::none();
        match (jump, goal) {
            (Some(Jump::Top), _) => ui.scroll_to_rect_animation(line(start.y - 10_000.0), Some(egui::Align::TOP), now),
            (Some(Jump::Kept(_, by)), Some(y)) => ui.scroll_to_rect_animation(line(y + by), Some(egui::Align::TOP), now),
            (Some(Jump::Text(..)), Some(y)) => ui.scroll_to_rect_animation(line(y), Some(egui::Align::Center), now),
            (Some(_), Some(y)) => ui.scroll_to_rect_animation(line(y - 8.0), Some(egui::Align::TOP), now),
            _ => {}
        }
        clicked
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn formatted_text_keeps_links_and_drops_styles() {
        let b = parse("<style>p{x}</style><p>Use <b>7.1</b> &amp; <a href=\"https://x.test/?a=1&amp;b\">this</a></p><ul><li>one</li></ul>");
        assert_eq!(b.len(), 2);
        let text: String = b[0].spans.iter().map(|s| s.text.as_str()).collect();
        assert_eq!(text, "Use 7.1 & this");
        assert!(b[0].spans[1].bold);
        assert_eq!(b[0].spans[3].link.as_deref(), Some("https://x.test/?a=1&b"));
        assert!(b[1].bullet);
    }

    #[test]
    fn pictures_and_places_to_jump_to_are_found() {
        let html = "<p><a name=\"early\"></a></p><h2><a name=\"set-up\"></a><span>Set up</span></h2>\
            <td><p align=\"center\"><a href=\"https://x.test\"><img src=\"file:///tmp/a%20b.png\" width=\"600\" /></a><br /><span>Dark</span></p></td>\
            <p><img src=\"https://x.test/remote.png\" /></p>";
        let b = parse(html);
        assert_eq!(b.len(), 2, "{b:?}");
        assert_eq!(b[0].anchors, ["early", "set-up"]);
        assert_eq!(b[1].spans[0].picture, Some(("file:///tmp/a%20b.png".into(), 600.0)));
        assert_eq!(b[1].spans[0].link.as_deref(), Some("https://x.test"));
    }

    #[test]
    fn a_page_stays_in_place_when_its_pictures_arrive() {
        let mut old = Page::new(1, "<h2><a name=\"a\"></a>A</h2>", "guide", None);
        assert!(old.jump.is_none());
        old.top = Some(("a".into(), 40.0));
        let same = Page::new(2, "<h2><a name=\"a\"></a>A</h2><p>more</p>", "guide", Some(old));
        assert_eq!(same.jump, Some(Jump::Kept("a".into(), 40.0)));
        let mut read = same;
        read.jump = None;
        assert_eq!(Page::new(3, "<p>x</p>", "install", Some(read)).jump, Some(Jump::Top));
    }

    #[test]
    fn a_find_goes_to_the_right_one_of_equal_paragraphs() {
        let page = Page::new(1, "<ul><li>Docker</li></ul><table><tr><td><p>Docker</p></td><td><p>a</p></td></tr></table><h2>Docker</h2><p>Use  Docker</p>", "g", None);
        let at = |text: &str, nth| page.paragraph(text, nth);
        assert_eq!([at("Docker", 0), at("Docker", 1), at("Docker", 2), at("Docker", 9)], [Some(0), Some(1), Some(2), Some(2)]);
        assert_eq!([at("Use Docker", 0), at("Use", 0), at("", 0), at("other", 0)], [Some(3), Some(3), None, None]);
    }

    #[test]
    fn a_picture_used_twice_is_asked_for_once() {
        let picture = "<p><img src=\"file:///a.png\" width=\"100\"></p>";
        let html = format!("{picture}{}{picture}", "<p>text</p>".repeat(900));
        let mut page = Page::new(1, &html, "guide", None);
        let (ctx, mut pictures, mut asks) = (egui::Context::default(), HashMap::new(), 0);
        crate::look::fonts(&ctx);
        for _ in 0..6 {
            let mut drawn = ctx.run_ui(egui::RawInput { screen_rect: Some(egui::Rect::from_min_size(egui::Pos2::ZERO, vec2(800.0, 600.0))), ..Default::default() }, |ui| {
                egui::ScrollArea::vertical().show(ui, |ui| {
                    let mut ask = Vec::new();
                    page.show(ui, crate::look::palette(true), &Value::Null, &mut pictures, &mut ask);
                    for (src, _) in ask {
                        asks += 1;
                        let image = egui::ColorImage::filled([1, 1], egui::Color32::RED);
                        pictures.insert(src, ui.ctx().load_texture("a", image, Default::default()));
                    }
                });
            });
            drawn.textures_delta.clear();
        }
        assert_eq!((asks, pictures.len()), (1, 1));
    }

    #[test]
    fn a_table_keeps_its_rows_and_columns() {
        let html = "<p>Before</p><table border=\"1\"><thead>\n<tr>\n<td></td><th><p>Sets</p></th></tr></thead>\
            <tr><td><p><a name=\"row\"></a><span>-a</span></p></td><td><p>The <b>action</b></p><table><tr><td>inner</td></tr></table></td></tr></table><p>After</p>";
        let b = parse(html);
        assert_eq!(b.len(), 4, "{b:?}");
        assert_eq!((b[0].text().as_str(), b[3].text().as_str()), ("Before", "After"));
        let row = b[2].row.as_ref().unwrap();
        assert_eq!(row.cells.len(), 2);
        assert_eq!(row.columns.len(), 2);
        assert_eq!(b[2].anchors, ["row"]);
        assert!(b[1].row.as_ref().unwrap().cells[1][0].spans[0].bold);
        assert!(b[2].count("The action") > 0 && b[2].count("inner") > 0 && b[1].count("-a") == 0);
        for room in [60.0, 300.0, 2000.0] {
            let widths = column_widths(&[(40.0, 60.0), (80.0, 900.0)], room);
            assert!(widths.iter().sum::<f32>() <= room + 0.1, "{widths:?}");
        }
    }

    #[test]
    fn odd_text_is_kept() {
        assert_eq!(plain("a & b"), "a & b");
        assert_eq!(plain("<b>50 &euro; é &"), "50 &euro; é &");
        assert_eq!(parse("x <"), parse("x "));
    }
}
