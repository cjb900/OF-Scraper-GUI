//! The formatted text of Qt labels and help pages, as far as the window shows
//! it: headings, bold, code, links, lists and plain table rows.

use eframe::egui::{self, vec2, FontFamily, FontId, RichText, Ui};

use crate::look::{bold, Pal};

#[derive(Clone, Default, Debug, PartialEq)]
pub struct Span {
    pub text: String,
    pub bold: bool,
    pub italic: bool,
    pub code: bool,
    pub link: Option<String>,
}

#[derive(Default, Debug, PartialEq)]
pub struct Block {
    pub heading: u8,
    pub bullet: bool,
    pub rule: bool,
    pub spans: Vec<Span>,
}

pub struct Page {
    pub key: u64,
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
            if blocks.last().is_some_and(|b| !b.spans.is_empty() || b.rule) {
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
            "b" | "strong" | "i" | "em" | "code" | "tt" | "a" | "span" => {
                if closing {
                    if let Some(k) = styles.iter().rposition(|(n, _)| *n == name) {
                        now = styles[k].1.clone();
                        styles.truncate(k);
                    }
                    continue;
                }
                styles.push((name.clone(), now.clone()));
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
    blocks.retain(|b| b.rule || b.spans.iter().any(|s| !s.text.trim().is_empty()));
    for b in &mut blocks {
        while b.spans.last().is_some_and(|s| s.text.trim().is_empty()) {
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
    let lines: Vec<String> = parse(text).iter().map(|b| b.spans.iter().map(|s| s.text.as_str()).collect()).collect();
    lines.join("\n")
}

impl Page {
    pub fn new(key: u64, html: &str) -> Self {
        let blocks = parse(html);
        Page { key, heights: vec![0.0; blocks.len()], blocks, width: 0.0 }
    }

    /// Draws it; returns a link that was clicked. Blocks out of view only keep
    /// their place.
    pub fn show(&mut self, ui: &mut Ui, p: Pal) -> Option<String> {
        let width = ui.available_width();
        if (width - self.width).abs() > 0.5 {
            self.width = width;
            self.heights.fill(0.0);
        }
        let mut clicked = None;
        for (block, height) in self.blocks.iter().zip(&mut self.heights) {
            if *height > 0.0 {
                let place = egui::Rect::from_min_size(ui.cursor().min, vec2(width, *height));
                if !ui.is_rect_visible(place) {
                    ui.allocate_space(vec2(width, *height));
                    continue;
                }
            }
            let drawn = ui.vertical(|ui| {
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
                                clicked = Some(href.clone());
                            }
                        } else {
                            ui.label(text);
                        }
                    }
                });
            });
            *height = drawn.response.rect.height();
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
    fn odd_text_is_kept() {
        assert_eq!(plain("a & b"), "a & b");
        assert_eq!(plain("<b>50 &euro; é &"), "50 &euro; é &");
        assert_eq!(parse("x <"), parse("x "));
    }
}
