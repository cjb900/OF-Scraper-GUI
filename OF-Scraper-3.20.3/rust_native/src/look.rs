//! Colours, fonts and the small controls drawn by hand.

use eframe::egui::{
    self, pos2, vec2, Color32, CornerRadius, FontData, FontDefinitions, FontFamily, FontId, Margin,
    Response, Sense, Shape, Stroke, StrokeKind, TextStyle, Ui,
};
use std::sync::Arc;

#[derive(Clone, Copy)]
pub struct Pal {
    pub dark: bool,
    pub bg: Color32,
    pub panel: Color32,
    pub raised: Color32,
    pub line: Color32,
    pub text: Color32,
    pub soft: Color32,
    pub faint: Color32,
    pub accent: Color32,
    pub on_accent: Color32,
    pub accent_soft: Color32,
    pub good: Color32,
    pub warn: Color32,
    pub bad: Color32,
    pub info: Color32,
}

const fn rgb(hex: u32) -> Color32 {
    Color32::from_rgb((hex >> 16) as u8, (hex >> 8) as u8, hex as u8)
}

pub fn palette(dark: bool) -> Pal {
    if dark {
        Pal {
            dark,
            bg: rgb(0x12141a),
            panel: rgb(0x1a1d25),
            raised: rgb(0x232732),
            line: rgb(0x2e3340),
            text: rgb(0xe7e9ee),
            soft: rgb(0xa3aabb),
            faint: rgb(0x7d859a),
            accent: rgb(0x4cc2b0),
            on_accent: rgb(0x06231f),
            accent_soft: rgb(0x1f3034),
            good: rgb(0x63cf8b),
            warn: rgb(0xf0b354),
            bad: rgb(0xf2777a),
            info: rgb(0x7ab8f5),
        }
    } else {
        Pal {
            dark,
            bg: rgb(0xf3f5f8),
            panel: rgb(0xffffff),
            raised: rgb(0xeef1f5),
            line: rgb(0xd5dae3),
            text: rgb(0x1a1f2b),
            soft: rgb(0x515a6e),
            faint: rgb(0x6b7488),
            accent: rgb(0x0c7f70),
            on_accent: rgb(0xffffff),
            accent_soft: rgb(0xe1f0ee),
            good: rgb(0x1c8048),
            warn: rgb(0x94600a),
            bad: rgb(0xc0353a),
            info: rgb(0x1b66b3),
        }
    }
}

pub fn bold(size: f32) -> FontId {
    FontId::new(size, FontFamily::Name("bold".into()))
}

/// The system's own text font where there is one; egui's otherwise.
pub fn fonts(ctx: &egui::Context) {
    let windows = std::env::var("WINDIR").unwrap_or_else(|_| "C:\\Windows".into()) + "\\Fonts\\";
    let first = |paths: &[String]| paths.iter().find_map(|p| std::fs::read(p).ok());
    let noto = "/usr/share/fonts/truetype/noto/NotoSans-";
    let regular = first(&[
        windows.clone() + "segoeui.ttf",
        format!("{noto}Regular.ttf"),
        "/usr/share/fonts/noto/NotoSans-Regular.ttf".into(),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf".into(),
    ]);
    let strong = first(&[
        windows + "seguisb.ttf",
        format!("{noto}SemiBold.ttf"),
        format!("{noto}Bold.ttf"),
        "/usr/share/fonts/noto/NotoSans-Bold.ttf".into(),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf".into(),
    ]);
    let mut all = FontDefinitions::default();
    let mut family = all.families[&FontFamily::Proportional].clone();
    if let Some(data) = regular {
        all.font_data.insert("system".into(), Arc::new(FontData::from_owned(data)));
        family.insert(0, "system".into());
        all.families.insert(FontFamily::Proportional, family.clone());
    }
    if let Some(data) = strong {
        all.font_data.insert("system-bold".into(), Arc::new(FontData::from_owned(data)));
        family.insert(0, "system-bold".into());
    }
    all.families.insert(FontFamily::Name("bold".into()), family);
    ctx.set_fonts(all);
}

pub fn style(ctx: &egui::Context, p: Pal) {
    ctx.set_theme(if p.dark { egui::Theme::Dark } else { egui::Theme::Light });
    ctx.all_styles_mut(|s| {
        s.text_styles.insert(TextStyle::Body, FontId::proportional(14.0));
        s.text_styles.insert(TextStyle::Button, FontId::proportional(14.0));
        s.text_styles.insert(TextStyle::Small, FontId::proportional(12.5));
        s.text_styles.insert(TextStyle::Monospace, FontId::monospace(12.5));
        s.spacing.item_spacing = vec2(10.0, 10.0);
        s.spacing.button_padding = vec2(14.0, 7.0);
        s.spacing.interact_size = vec2(36.0, 32.0);
        s.spacing.combo_height = 320.0;
        s.spacing.tooltip_width = 420.0;
        s.spacing.scroll.floating = false;
        s.spacing.scroll.bar_width = 9.0;
        s.spacing.scroll.foreground_color = false;
        let v = &mut s.visuals;
        v.dark_mode = p.dark;
        v.panel_fill = p.panel;
        v.window_fill = p.panel;
        v.window_stroke = Stroke::new(1.0, p.line);
        v.window_corner_radius = CornerRadius::same(14);
        v.menu_corner_radius = CornerRadius::same(8);
        v.extreme_bg_color = p.bg;
        v.faint_bg_color = p.raised;
        v.hyperlink_color = p.accent;
        v.warn_fg_color = p.warn;
        v.error_fg_color = p.bad;
        v.weak_text_color = Some(p.faint);
        v.selection.bg_fill = p.accent.gamma_multiply(0.35);
        v.selection.stroke = Stroke::new(1.5, p.accent);
        let w = &mut v.widgets;
        for (state, fill, line, text) in [
            (&mut w.noninteractive, p.panel, p.line, p.text),
            (&mut w.inactive, p.raised, p.line, p.text),
            (&mut w.hovered, p.raised, p.faint, p.text),
            (&mut w.active, p.line, p.accent, p.text),
            (&mut w.open, p.raised, p.accent, p.text),
        ] {
            state.bg_fill = fill;
            state.weak_bg_fill = fill;
            state.bg_stroke = Stroke::new(1.0, line);
            state.fg_stroke = Stroke::new(1.0, text);
            state.corner_radius = CornerRadius::same(8);
            state.expansion = 0.0;
        }
    });
}

pub fn card(p: Pal) -> egui::Frame {
    egui::Frame::new().fill(p.bg).stroke(Stroke::new(1.0, p.line)).corner_radius(10).inner_margin(Margin::symmetric(16, 14))
}

fn ring(ui: &Ui, r: &Response, p: Pal) {
    if r.has_focus() {
        ui.painter().rect_stroke(r.rect.expand(2.0), 7, Stroke::new(1.5, p.accent), StrokeKind::Outside);
    }
}

pub fn box_mark(ui: &Ui, at: egui::Rect, on: bool, round: bool, p: Pal) {
    let paint = ui.painter();
    if round {
        paint.circle(at.center(), 8.5, p.bg, Stroke::new(1.5, if on { p.accent } else { p.faint }));
        if on {
            paint.circle_filled(at.center(), 5.0, p.accent);
        }
    } else if on {
        paint.rect_filled(at, 5, p.accent);
        let point = |x: f32, y: f32| pos2(at.left() + at.width() * x, at.top() + at.height() * y);
        let mark = vec![point(0.24, 0.53), point(0.42, 0.71), point(0.77, 0.31)];
        paint.add(Shape::line(mark, Stroke::new(2.0, p.on_accent)));
    } else {
        paint.rect(at, 5, p.bg, Stroke::new(1.5, p.faint), StrokeKind::Inside);
    }
}

/// A check box or radio button with its text; `wide` draws it as a card.
pub fn tick(ui: &mut Ui, on: bool, round: bool, text: &str, wide: bool, p: Pal) -> Response {
    let pad = if wide { vec2(14.0, 9.0) } else { vec2(0.0, 3.0) };
    let room = (ui.available_width() - 29.0 - pad.x * 2.0).max(60.0);
    let words = ui.painter().layout(text.to_owned(), FontId::proportional(14.0), p.text, room);
    let full = wide && ui.layout().main_dir() == egui::Direction::TopDown;
    let inner = vec2(if text.is_empty() { 18.0 } else { 29.0 + words.size().x }, words.size().y.max(18.0));
    let mut size = inner + pad * 2.0;
    if full {
        size.x = ui.available_width().min(760.0);
    }
    let (rect, r) = ui.allocate_exact_size(size, Sense::click());
    if ui.is_rect_visible(rect) {
        if wide {
            let (fill, line) = if on { (p.accent_soft, p.accent) } else { (p.bg, if r.hovered() { p.faint } else { p.line }) };
            ui.painter().rect(rect, 10, fill, Stroke::new(1.0, line), StrokeKind::Inside);
        }
        let middle = rect.center().y;
        let mark = egui::Rect::from_center_size(pos2(rect.left() + pad.x + 9.0, middle), vec2(18.0, 18.0));
        box_mark(ui, mark, on, round, p);
        ui.painter().galley(pos2(mark.right() + 11.0, middle - words.size().y / 2.0), words, p.text);
        ring(ui, &r, p);
    }
    r.on_hover_cursor(egui::CursorIcon::PointingHand)
}

/// A share of 0 to 1, or None for "busy, no total yet".
pub fn bar(ui: &mut Ui, share: Option<f32>, p: Pal) {
    let (rect, _) = ui.allocate_exact_size(vec2(ui.available_width(), 8.0), Sense::hover());
    ui.painter().rect_filled(rect, 4, p.raised);
    let part = match share {
        Some(x) => egui::Rect::from_min_size(rect.min, vec2(rect.width() * x.clamp(0.0, 1.0), 8.0)),
        None => {
            let t = ui.input(|i| i.time) as f32 / 1.4 % 1.0;
            ui.ctx().request_repaint_after(std::time::Duration::from_millis(33));
            let left = rect.left() + rect.width() * (t * 1.3 - 0.3);
            egui::Rect::from_min_size(pos2(left, rect.top()), vec2(rect.width() * 0.3, 8.0)).intersect(rect)
        }
    };
    if part.width() > 0.5 {
        ui.painter().rect_filled(part, 4, p.accent);
    }
}
