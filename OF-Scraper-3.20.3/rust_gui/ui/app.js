"use strict";
/* The Rust window's interface. Each site's process describes its page
   (gui/rust_bridge.py); this draws the description and sends back what the
   user does. Nothing here decides what a setting means or whether a scrape may
   start: the GUI's own code does, as in the PyQt6 windows. */

const { invoke } = window.__TAURI__.core;
const { listen } = window.__TAURI__.event;
const $ = (id) => document.getElementById(id);

const sites = new Map();
let current = null;
const LOG_LIMIT = 3000, ROW_HEIGHT = 31;

function newSite(id, label) {
  return { id, label, state: "stopped", busy: false, view: {}, rows: [], log: [], progress: null,
    bytes: 0, speed: 0, phase: "", badges: new Map(), tasks: new Map(), filters: false, code: null };
}
const send = (message, site = current) => invoke("send", { site, message }).catch(() => {});

// --- building elements -------------------------------------------------------------------

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node[key] = value;
    else if (key in node && key !== "list") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

/* Make `old` match `fresh` and keep what the user is doing: focus, the caret,
   scrolling, and a field being typed in. */
function morph(old, fresh) {
  if (old.nodeType !== fresh.nodeType || old.nodeName !== fresh.nodeName || old.dataset?.key !== fresh.dataset?.key
      || old.type !== fresh.type) {
    old.replaceWith(fresh);
    return;
  }
  if (old.nodeType === Node.TEXT_NODE) {
    if (old.data !== fresh.data) old.data = fresh.data;
    return;
  }
  for (const { name } of [...old.attributes]) if (!fresh.hasAttribute(name)) old.removeAttribute(name);
  for (const { name, value } of fresh.attributes) if (old.getAttribute(name) !== value) old.setAttribute(name, value);
  for (const name of ["onclick", "onchange", "oninput", "onkeydown", "ondblclick", "onscroll"]) old[name] = fresh[name];
  if (old.dataset.own) return; // draws its own contents
  const a = [...old.childNodes], b = [...fresh.childNodes];
  b.forEach((child, i) => (i < a.length ? morph(a[i], child) : old.append(child)));
  a.slice(b.length).forEach((child) => child.remove());
  if ("value" in old && ["INPUT", "SELECT", "TEXTAREA"].includes(old.nodeName)) {
    if (old.type === "checkbox" || old.type === "radio") old.checked = fresh.checked;
    else if (document.activeElement !== old && old.value !== fresh.value) old.value = fresh.value;
    old.disabled = fresh.disabled;
  }
}
function draw(host, ...children) {
  const fresh = host.cloneNode(false);
  fresh.append(...children.flat().filter(Boolean));
  morph(host, fresh);
}

/* Text with formatting from the GUI's own labels and help pages. Scripts,
   styles and anything else not listed are dropped. */
const ALLOWED = new Set(["B", "STRONG", "I", "EM", "U", "S", "BR", "P", "DIV", "SPAN", "A", "UL", "OL", "LI", "CODE", "PRE",
  "H1", "H2", "H3", "H4", "H5", "TABLE", "TBODY", "THEAD", "TR", "TD", "TH", "HR", "BLOCKQUOTE"]);
function rich(html, id) {
  const clean = (from, into) => {
    for (const child of from.childNodes) {
      if (child.nodeType === Node.TEXT_NODE) into.append(child.data);
      else if (child.nodeType === Node.ELEMENT_NODE && !["SCRIPT", "STYLE", "HEAD", "TITLE"].includes(child.nodeName)) {
        if (!ALLOWED.has(child.nodeName)) { clean(child, into); continue; }
        const copy = document.createElement(child.nodeName);
        const href = child.getAttribute("href");
        if (child.nodeName === "A" && href) {
          copy.href = "#";
          copy.onclick = (e) => { e.preventDefault(); send({ c: "link", id, href }); };
        }
        clean(child, copy);
        into.append(copy);
      }
    }
  };
  const out = document.createDocumentFragment();
  clean(new DOMParser().parseFromString(html, "text/html").body, out);
  return out;
}

// --- drawing a described page ---------------------------------------------------------------

const set = (id, v, more = {}) => send({ c: "set", id, v, ...more });
const click = (id) => send({ c: "click", id });
const typing = new Map();
/* A field's text goes out shortly after the last key, and at once when left. */
function typed(node, input, done, enter) {
  clearTimeout(typing.get(node.id));
  const go = () => { typing.delete(node.id); set(node.id, input.value, { done, enter }); };
  if (done || enter) go(); else typing.set(node.id, setTimeout(go, 200));
}

const DRAW = {
  col: (n) => el("div", { class: "col" }, n.c.map(node)),
  row: (n) => el("div", { class: "row" }, n.c.map(node)),
  flow: (n) => el("div", { class: "flow" }, n.c.map(node)),
  space: () => el("span", { class: "space" }),
  rule: () => el("hr"),
  grid(n) {
    const box = el("div", { class: "grid" });
    const width = Math.max(...n.cells.map(([, c, , span]) => c + span));
    box.style.gridTemplateColumns = `repeat(${width}, minmax(0, auto))`;
    for (const [r, c, rows, span, inner] of n.cells) {
      const cell = el("div", {}, node(inner));
      cell.style.gridArea = `${r + 1} / ${c + 1} / span ${rows} / span ${span}`;
      box.append(cell);
    }
    return box;
  },
  form: (n) => el("div", { class: "form" }, n.rows.flatMap(([label, field]) =>
    label ? [el("div", { class: "lab" }, node(label)), el("div", { class: "field" }, node(field))]
      : [el("div", { class: "wide" }, node(field))])),
  group: (n) => el("section", { class: "group", "data-key": n.id }, n.title || n.on !== undefined
    ? el("div", { class: "title" }, n.on !== undefined
      ? el("label", { class: "tick" }, el("input", { type: "checkbox", checked: n.on, onchange: (e) => set(n.id, e.target.checked) }), n.title)
      : n.title) : null, n.c.map(node)),
  tabs: (n) => el("div", { class: "tabs", "data-key": n.id },
    el("div", { class: "bar", role: "tablist" }, n.names.map((name, i) =>
      el("button", { role: "tab", "aria-selected": String(i === n.at), onclick: () => set(n.id, i) }, name))),
    el("div", { "data-key": `${n.id}-${n.at}`, role: "tabpanel" }, n.c.map(node))),
  label: (n) => el("div", { class: `label ${n.look || ""} ${n.html ? "rich" : ""}`, title: n.tip }, n.html ? rich(n.text, n.id) : n.text),
  html: (n) => el("div", { class: "html" }, rich(n.html, n.id)),
  check: (n) => el("label", { class: `tick ${n.off ? "off" : ""}`, title: n.tip, "data-key": n.id },
    el("input", { type: "checkbox", checked: n.on, disabled: !!n.off, onchange: (e) => set(n.id, e.target.checked) }), n.text),
  radio: (n) => el("label", { class: `choice ${n.off ? "off" : ""}`, title: n.tip, "data-key": n.id },
    el("input", { type: "radio", checked: n.on, disabled: !!n.off, onchange: () => set(n.id, true) }), n.text),
  button: (n) => el("button", { class: `btn ${n.main ? "main" : ""} ${n.text === "?" ? "help" : ""}`, title: n.tip, "data-key": n.id,
    disabled: !!n.off, "aria-pressed": n.on === undefined ? null : String(n.on), "aria-label": n.text === "?" ? "Help" : null,
    onclick: () => click(n.id) }, n.text),
  combo(n) {
    if (n.edit) {
      const list = `choices-${n.id}`;
      return el("span", { class: "combo", "data-key": n.id, title: n.tip },
        el("input", { class: "line", value: n.value, list, disabled: !!n.off, onchange: (e) => {
          const at = n.items.indexOf(e.target.value);
          set(n.id, at >= 0 ? at : e.target.value);
        } }), el("datalist", { id: list }, n.items.map((t) => el("option", { value: t }))));
    }
    const pick = el("select", { class: "combo", "data-key": n.id, title: n.tip, disabled: !!n.off, onchange: (e) => set(n.id, Number(e.target.value)) },
      n.items.map((t, i) => el("option", { value: String(i), selected: i === n.at }, t)));
    pick.value = String(n.at);
    return pick;
  },
  spin: (n) => el("span", { "data-key": n.id, title: n.tip },
    el("input", { class: "line", type: "number", min: n.min, max: n.max, step: n.places ? "any" : n.step, value: String(n.value), disabled: !!n.off,
      onchange: (e) => e.target.value !== "" && set(n.id, Number(e.target.value)) }),
    (n.special && n.value === n.min) || n.unit ? el("span", { class: "unit" }, n.special && n.value === n.min ? n.special : n.unit) : null),
  date: (n) => el("input", { class: "line", type: n.kind, value: n.value, title: n.tip, "data-key": n.id, disabled: !!n.off,
    onchange: (e) => e.target.value && set(n.id, e.target.value) }),
  slider: (n) => el("input", { type: "range", min: n.min, max: n.max, value: String(n.value), "data-key": n.id, onchange: (e) => set(n.id, Number(e.target.value)) }),
  progress: (n) => el("div", { class: `bar100 ${n.max <= n.min ? "wait" : ""}` }, bar(n.max > n.min ? (n.value - n.min) / (n.max - n.min) : null)),
  line: (n) => el("input", { class: "line", type: n.secret ? "password" : "text", value: n.value, placeholder: n.hint, title: n.tip, "data-key": n.id,
    disabled: !!n.off, readOnly: !!n.fixed, spellcheck: false, autocomplete: "off",
    oninput: (e) => typed(n, e.target), onchange: (e) => typed(n, e.target, true),
    onkeydown: (e) => e.key === "Enter" && typed(n, e.target, true, true) }),
  text: (n) => el("textarea", { value: n.value, placeholder: n.hint, title: n.tip, "data-key": n.id, disabled: !!n.off, readOnly: !!n.fixed, spellcheck: false,
    oninput: (e) => typed(n, e.target), onchange: (e) => typed(n, e.target, true) }, n.value),
  list: (n) => el("div", { class: "scroll", "data-key": n.id }, el("ul", { class: "list" }, n.items.map((it) => el("li", { class: it.sel ? "sel" : "" },
    it.on === undefined ? el("span", { onclick: () => set(n.id, !it.sel, { rows: [it.i] }) }, it.text)
      : el("label", { class: "tick" }, el("input", { type: "checkbox", checked: it.on, onchange: (e) => set(n.id, e.target.checked, { rows: [it.i] }) }), it.text))))),
  table: (n) => el("div", { class: "scroll", "data-key": n.id }, el("table", {},
    el("thead", {}, el("tr", {}, n.heads.map((h) => el("th", {}, h)))),
    el("tbody", {}, n.rows.map((row) => el("tr", { class: row.i === n.at ? "sel" : "", onclick: (e) => e.target.closest("input,select,button") || send({ c: "set", id: n.id, row: row.i }) },
      row.cells.map((cell, k) => el("td", {}, typeof cell === "object" ? node(cell) : tableCell(n, row, k, cell)))))),
    n.more ? el("tfoot", {}, el("tr", {}, el("td", { colSpan: n.heads.length }, `${n.more} more rows aren't shown.`))) : null)),
  creators: (n) => n.items.length ? el("div", { class: "creators", "data-key": n.id }, n.items.map(([i, name, since, price, on]) =>
    el("label", { class: "creator", "data-key": `${n.id}:${i}` },
      el("input", { type: "checkbox", checked: on, onchange: (e) => set(n.id, e.target.checked, { rows: [i] }) }),
      el("span", { class: "face" }, name.slice(0, 1)), el("span", { class: "who", title: name }, name),
      el("span", { class: "more" }, [since && since !== "N/A" ? `since ${since}` : "", Number(price) ? `$${price}` : "free"].filter(Boolean).join(" · ")))))
    : el("div", { class: "missing" }, "No creators to show."),
  missing: (n) => el("div", { class: "missing" }, n.what),
  console: () => null, strip: () => null, badges: () => null, media: () => null,
};
function bar(share) {
  const fill = el("i");
  if (share !== null) fill.style.width = `${Math.min(100, Math.max(0, share * 100))}%`;
  return fill;
}
function tableCell(n, row, k, value) {
  if (!n.edit) return value;
  const go = (e) => send({ c: "set", id: n.id, row: row.i, col: n.cols[k], v: e.target.value });
  const options = n.choices?.[k];
  if (options) {
    const pick = el("select", { onchange: go }, (options.includes(value) ? options : [value, ...options]).map((t) => el("option", { value: t }, t)));
    pick.value = value;
    return pick;
  }
  return el("input", { class: "line", value, onchange: go });
}
function node(n) {
  if (!n) return null;
  const make = DRAW[n.t];
  return make ? make(n) : el("div", { class: "missing" }, `"${n.t}" isn't shown in the Rust trial yet.`);
}

// --- a run: progress, results, log ------------------------------------------------------------

function size(bytes) {
  if (!bytes) return "0 MB";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const i = Math.min(units.length - 1, Math.floor(Math.log10(bytes) / 3));
  return `${(bytes / 1000 ** i).toFixed(i > 2 ? 2 : i > 1 ? 1 : 0)} ${units[i]}`;
}
const WORDS = {
  download_cart: { "[downloaded]": "good", "[failed]": "bad", "[added]": "info", "[downloading]": "warn", Locked: "faint" },
  downloaded: { True: "good", "N/A": "faint", False: "bad" },
  unlocked: { True: "good", Included: "good", Preview: "info", Locked: "faint", False: "bad" },
  duplicate: { Duplicate: "warn" }, liked: { Liked: "good", Unliked: "warn", Failed: "bad" },
};
const WIDTHS = { number: 64, download_cart: 126, username: 150, downloaded: 104, duplicate: 96, unlocked: 92, length: 84, mediatype: 92, post_date: 150, responsetype: 124, price: 72, liked: 78, text: 380 };

function meter(s) {
  const [done, total] = s.progress || [0, 0];
  const waiting = s.busy && !total;
  return el("div", { class: "meter" },
    el("div", { class: "top" },
      el("span", { class: "big" }, total ? `${done} / ${total}` : s.busy ? "Working…" : "Ready"),
      el("span", { class: "stat" }, size(s.bytes)),
      s.busy && s.speed ? el("span", { class: "stat" }, `${size(s.speed)}/s`) : null,
      el("span", { class: "phase" }, s.view.body?.daemon || (s.busy ? s.phase : ""))),
    el("div", { class: `bar100 ${waiting ? "wait" : ""}` }, bar(waiting ? null : total ? done / total : 0)),
    s.badges.size ? el("div", { class: "badges" }, [...s.badges].map(([name, state]) => el("span", { class: `badge ${state}` }, name))) : null);
}

function runPage(s, n) {
  const buttons = n.buttons.map((b) => {
    const made = node(b);
    if (/^Cancel|^Stop/.test(b.text)) made.classList.add("stop");
    return made;
  });
  return el("div", { class: "run" },
    el("div", { class: "runhead" }, el("h1", {}, "Scrape"), ...buttons,
      n.filters ? el("button", { class: "btn", "aria-pressed": String(s.filters), onclick: () => { s.filters = !s.filters; paint(); } }, "Filters") : null),
    n.cart.length > 1 ? el("div", { class: "flow" }, n.cart.map(node)) : null,
    meter(s),
    el("div", { class: "split" },
      s.filters && n.filters ? el("aside", { class: "filters", "data-key": "filters" }, el("div", { class: "row" }, n.apply.map(node)), node(n.filters)) : null,
      el("div", { class: "right", "data-key": "right" },
        el("div", { class: "label muted" }, n.count),
        el("div", { class: "media", id: "media", "data-own": "1", onscroll: () => requestAnimationFrame(drawRows) }),
        el("div", { class: "console", id: "console", "data-own": "1", tabIndex: 0, role: "log", "aria-label": "Log" }))));
}

/* Only the rows in view exist, so a table of 100,000 stays quick. */
function drawRows() {
  const box = $("media"), s = sites.get(current);
  if (!box || !s?.view.body?.media) return;
  const { heads, hidden } = s.view.body.media;
  const shown = heads.map((h, i) => [h, i]).filter(([, i]) => !hidden.includes(i));
  const first = Math.max(0, Math.floor(box.scrollTop / ROW_HEIGHT) - 10);
  const last = Math.min(s.rows.length, first + Math.ceil(box.clientHeight / ROW_HEIGHT) + 20);
  const gap = (rows) => { const tr = el("tr"); tr.style.height = `${rows * ROW_HEIGHT}px`; return tr; };
  const cell = (row, [head, i]) => {
    const look = WORDS[head.toLowerCase()]?.[row[i]];
    return el("td", { class: look ? `v-${look}` : "", title: head === "Text" ? row[i] : null }, row[i]);
  };
  const table = el("table", {},
    el("colgroup", {}, shown.map(([h]) => { const c = el("col"); c.style.width = `${WIDTHS[h.toLowerCase()] || 130}px`; return c; })),
    el("thead", {}, el("tr", {}, shown.map(([h]) => el("th", {}, h.replaceAll("_", " "))))),
    el("tbody", {}, gap(first), s.rows.slice(first, last).map((row) => el("tr", {}, shown.map((c) => cell(row, c)))), gap(s.rows.length - last)));
  const parts = s.rows.length ? [table] : [table, el("div", { class: "empty" }, s.busy ? "Results appear here as each creator is read." : "No results yet.")];
  const fresh = el("div", {}, parts);
  [...fresh.childNodes].forEach((child, i) => (box.childNodes[i] ? morph(box.childNodes[i], child) : box.append(child)));
  while (box.childNodes.length > parts.length) box.lastChild.remove();
}

function drawLog(s, added) {
  const box = $("console");
  if (!box) return;
  const low = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  const line = ([level, text]) => el("div", { class: level }, text);
  if (added && box.dataset.site === s.id) {
    box.append(...added.map(line));
    while (box.childNodes.length > LOG_LIMIT) box.firstChild.remove();
  } else {
    box.replaceChildren(...s.log.map(line));
    box.dataset.site = s.id;
  }
  if (low || !added) box.scrollTop = box.scrollHeight;
}

// --- the window ---------------------------------------------------------------------------------

function drawSites() {
  draw($("sites"), [...sites.values()].map((s) => el("button", { class: "site", role: "tab", "data-key": s.id,
    "aria-selected": String(s.id === current), onclick: () => show(s.id) },
    el("span", { class: `dot ${s.busy ? "busy" : s.state === "on" ? "on" : ""}` }), s.label)));
}
function startPage(s) {
  const why = s.code ? ` It stopped unexpectedly (code ${s.code}); the terminal has the details.` : "";
  if (s.state === "starting") return el("div", { class: "centre" }, el("div", { class: "spin" }), `Starting ${s.label}…`);
  return el("div", { class: "centre" }, el("h1", {}, s.label), `${s.label} isn't running.${why}`,
    el("button", { class: "btn main", onclick: () => startSite(s) }, `Start ${s.label}`));
}
let lastPlace = "";
function paint() {
  const s = sites.get(current);
  if (!s) return;
  drawSites();
  const { frame, body } = s.view, on = s.state === "on" && frame;
  if (on) document.documentElement.dataset.theme = frame.dark ? "dark" : "light";
  const main = $("main"), run = on && body?.t === "run";
  main.className = run ? "fill" : "";
  draw($("nav"), on ? [
    ...frame.nav.map(([id, text]) => el("button", { class: "page", "data-key": id, "aria-current": id === frame.page ? "page" : null,
      onclick: () => send({ c: "nav", page: id }) }, text)),
    el("div", { class: "tools", "data-key": "tools" }, frame.tools.map(node),
      frame.developer ? el("div", { class: "developer", "data-key": "developer" }, node(frame.developer)) : null)] : []);
  const place = `${s.id}/${on ? `${frame.page}/${frame.step}` : s.state}`;
  const content = on ? (run ? runPage(s, body) : node(body) || el("div", { class: "missing" }, "This page is empty.")) : startPage(s);
  draw(main, el("div", { "data-key": place, class: run ? "run" : "" }, content));
  if (place !== lastPlace) main.scrollTop = 0;
  if (run) { drawRows(); if ($("console").dataset.site !== s.id) drawLog(s); }
  lastPlace = place;
  $("status").textContent = on ? frame.status : "";
  drawDialogs(s);
}

function drawDialogs(s) {
  const list = s.state === "on" ? s.view.dialogs || [] : [];
  draw($("dialogs"), list.map((d) => {
    if (d.t === "menu") return el("div", { class: "veil", "data-key": d.id, onclick: () => send({ c: "menu", id: d.id, i: -1 }) },
      el("div", { class: "dialog" }, el("div", { class: "body col" }, d.items.map((it) => it.line ? el("hr")
        : el("button", { class: "btn", disabled: it.off, onclick: (e) => { e.stopPropagation(); send({ c: "menu", id: d.id, i: it.i }); } }, it.text)))));
    const message = d.t === "message";
    return el("div", { class: "veil", "data-key": d.id }, el("div", { class: `dialog ${message ? "" : "large"}`, role: "dialog", "aria-modal": "true", "aria-label": d.title },
      el("header", {}, el("h2", { class: message ? `icon-${d.icon}` : "" }, d.title), el("button", { class: "btn help", "aria-label": "Close", onclick: () => send({ c: "close", id: d.id }) }, "✕")),
      el("div", { class: "body" }, message ? [
        el("div", { class: `label ${d.html ? "rich" : ""}` }, d.html ? rich(d.text, d.id) : d.text),
        d.info ? el("div", { class: "info" }, /<[a-z]/i.test(d.info) ? rich(d.info, d.id) : d.info) : null,
        d.details ? el("details", {}, el("summary", {}, "Details"), el("pre", {}, d.details)) : null,
        d.check ? node(d.check) : null] : node(d.body)),
      message ? el("footer", {}, d.buttons.map((b) => el("button", { class: `btn ${b.main ? "main" : ""}`, "data-key": b.id, disabled: b.off, onclick: () => click(b.id) }, b.text))) : null));
  }));
  const top = $("dialogs").lastElementChild;
  if (top && !top.contains(document.activeElement)) (top.querySelector(".btn.main") || top.querySelector("footer .btn, .btn"))?.focus();
}

function toast(title, text) {
  const box = el("div", { class: "toast" }, title ? el("b", {}, title) : null, text);
  $("toasts").append(box);
  setTimeout(() => box.remove(), 7000);
}
function show(id) {
  current = id;
  const s = sites.get(id);
  lastPlace = "";
  paint();
  if (s.state === "on") send({ c: "shown" });
  if (s.state === "stopped" && s.code === null) startSite(s);
}
// test control asked for a picture: that site's tab, without the Test control button
async function picture(site, number) {
  if (current !== site) show(site);
  document.body.classList.add("picture");
  const pause = (ms) => new Promise((done) => setTimeout(done, ms));
  await Promise.race([new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))), pause(400)]);
  await pause(60);
  await invoke("picture", { site, number }).catch((e) => send({ c: "picture", n: number, error: String(e) }, site));
  await pause(400);
  document.body.classList.remove("picture");
}
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.altKey && e.code === "KeyD") { e.preventDefault(); send({ c: "developer" }); }
});
function startSite(s) {
  Object.assign(s, newSite(s.id, s.label), { state: "starting" });
  invoke("start_site", { site: s.id }).catch((e) => { s.state = "stopped"; s.code = String(e); paint(); });
  paint();
}

// --- messages from the sites ------------------------------------------------------------------------

const EVENTS = {
  log(s, lines) {
    s.log.push(...lines);
    if (s.log.length > LOG_LIMIT) s.log.splice(0, s.log.length - LOG_LIMIT);
    if (s.id === current) drawLog(s, lines);
  },
  log_clear(s) { s.log = []; if (s.id === current) drawLog(s); },
  scrape_started(s) { s.busy = true; s.progress = null; s.bytes = s.speed = 0; s.tasks.clear(); },
  scraping_finished(s) { s.busy = false; s.speed = 0; s.tasks.clear(); },
  model_badges_reset(s, names) { s.badges = new Map((names || []).map((n) => [n, ""])); },
  model_item_started(s, name) { s.badges.set(name, "now"); },
  model_item_result(s, name, ok) { s.badges.set(name, ok ? "ok" : "bad"); },
};
const LATEST = {
  overall_progress_updated(s, done, total) { s.progress = [done, total]; },
  total_bytes_updated(s, bytes) { s.bytes = bytes; },
  download_speed_updated(s, speed) { s.speed = speed; },
  scrape_phase_changed(s, phase) { s.phase = phase.replaceAll("_", " "); },
  status_message(s, text) { s.phase = text; },
};
function onSite({ site, m }) {
  const s = sites.get(site);
  if (!s) return;
  switch (m.e) {
    case "starting": s.state = "starting"; break;
    case "connected": s.state = "on"; s.code = null; if (site === current) send({ c: "shown" }); break;
    case "stopped":
      Object.assign(s, newSite(s.id, s.label), { code: m.error || m.code || (m.code === 0 ? 0 : "unknown") });
      break;
    case "view": Object.assign(s.view, m); s.state = "on"; break;
    case "busy": case "idle": s.busy = m.e === "busy"; break;
    case "picture": picture(site, m.n); return;
    case "notify": toast(`${s.label}: ${m.p?.title || ""}`.replace(/: $/, ""), m.p?.message || ""); return;
    case "rows": s.rows = m.reset ? m.rows : s.rows.concat(m.rows); if (site === current) drawRows(); return;
    case "cells": for (const [r, c, v] of m.cells) if (s.rows[r]) s.rows[r][c] = v; if (site === current) drawRows(); return;
    case "events":
      for (const [name, args] of m.list) EVENTS[name]?.(s, ...(name === "log" ? [args] : args));
      for (const [name, args] of Object.entries(m.latest)) LATEST[name]?.(s, ...args);
      break;
    default: return;
  }
  if (site === current) paint(); else drawSites();
}

(async () => {
  await listen("site", (event) => onSite(event.payload));
  await listen("closing", () => { document.body.inert = true; toast("Closing", "Waiting for the sites to stop…"); });
  const start = await invoke("ready");
  document.documentElement.dataset.theme = start.theme === "light" ? "light" : "dark";
  for (const { site, label } of start.sites) if (!sites.has(site)) sites.set(site, newSite(site, label));
  for (const { site } of start.sites) if (start.running.includes(site) && sites.get(site).state === "stopped") sites.get(site).state = "starting";
  current = start.first || start.sites[0].site;
  new ResizeObserver(() => drawRows()).observe($("main"));
  paint();
})();
