/* borsagent: the app. Plain JavaScript, no build step.

   Every number on the page is computed in Python (borsagent/bundle.py) with the same code the
   agent's tools use. This file only picks, sorts and formats. On your own machine it also talks
   to the live agent (api/spor); on GitHub Pages there is no model, and the "Spør agenten" page
   plays back real recorded answers instead, and says so. */
"use strict";
(() => {
  // ---------- small helpers ----------
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const fmts = {};
  const nfmt = (d, min = d) =>
    (fmts[`${d}/${min}`] ||= new Intl.NumberFormat("nb-NO", { minimumFractionDigits: min, maximumFractionDigits: d }));
  const ok = (x) => x != null && Number.isFinite(x);
  const nf = (x, d = 1) => (ok(x) ? nfmt(d).format(x) : "–");
  const pct = (x, d = 1) => (ok(x) ? nf(100 * x, d) + " %" : "–");
  const mill = (x) => (ok(x) ? nf(x, Math.abs(x) >= 100 ? 0 : 1) : "–");
  const loose = (x) => nfmt(2, 0).format(x);
  const dateFmt = new Intl.DateTimeFormat("nb-NO", { day: "numeric", month: "long", year: "numeric" });
  const date = (s) => (s ? dateFmt.format(new Date(s + "T12:00:00")) : "");
  const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);

  // Names come in capitals ("MOWI ASA"). Short words and company forms stay as they are.
  const FORMS = new Set(["ASA", "AS", "PLC", "SE", "AB", "LTD", "LTD.", "A/S", "P/F", "NV", "N.V.", "BV", "SA", "INC", "INC.", "OYJ", "II", "III", "LP"]);
  function nice(name) {
    return String(name ?? "")
      .split(/\s+/)
      .map((w) => {
        if (FORMS.has(w) || w !== w.toUpperCase() || /\d/.test(w) || (w.length <= 3 && /^[A-ZÆØÅ&]+$/.test(w))) return w;
        return w.toLowerCase().replace(/(^|[-(/])(\p{Ll})/gu, (_, a, b) => a + b.toUpperCase());
      })
      .join(" ");
  }

  const ICON = {
    home: '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/>',
    spark: '<path d="M12 3l1.8 4.7 4.7 1.8-4.7 1.8L12 16l-1.8-4.7-4.7-1.8 4.7-1.8z"/><path d="M19 15l.8 2.2 2.2.8-2.2.8L19 21l-.8-2.2-2.2-.8 2.2-.8z"/>',
    building: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M9 7h1M14 7h1M9 11h1M14 11h1M9 15h1M14 15h1"/>',
    grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    short: '<path d="M3 7l6 6 4-4 8 8"/><path d="M15 17h6v-6"/>',
    compare: '<path d="M4 20V10M10 20V4M16 20v-7M2 20h20"/>',
    check: '<path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6z"/><path d="M9 12l2 2 4-4"/>',
    book: '<path d="M4 4h10a4 4 0 0 1 4 4v12H8a4 4 0 0 1-4-4z"/><path d="M4 16a4 4 0 0 1 4-4h10"/>',
  };
  const NAV = [
    ["", "Oversikt", "home"],
    ["spor", "Spør agenten", "spark"],
    ["selskaper", "Selskaper", "building", "Utforsk"],
    ["bransjer", "Bransjer", "grid"],
    ["short", "Short", "short"],
    ["sammenlign", "Sammenlign", "compare"],
    ["ki", "KI-kontroll", "check", "Om prosjektet"],
    ["metode", "Metode og kilder", "book"],
  ];

  // ---------- data ----------
  const D = {};
  let LIVE = null; // {levende, modeller} when the local server answers

  async function load() {
    const names = ["meta", "selskaper", "bransjer", "short", "ki"];
    const got = await Promise.all(
      names.map((n) => fetch(`data/${n}.json`).then((r) => {
        if (!r.ok) throw new Error(`data/${n}.json: ${r.status}`);
        return r.json();
      })),
    );
    names.forEach((n, i) => (D[n] = got[i]));
    D.byId = new Map(D.selskaper.map((c) => [c.id, c]));
    D.item = Object.fromEntries(D.meta.poster.map((p) => [p.key, p]));
    D.ratio = Object.fromEntries(D.meta.nokkeltall.map((r) => [r.key, r]));
    D.shortByLei = new Map(D.short.aksjer.filter((s) => s.lei).map((s) => [s.lei, s]));
    D.shortNow = D.short.aksjer
      .filter((s) => s.historikk.length && s.historikk.slice(-1)[0][1] > 0)
      .sort((a, b) => b.historikk.slice(-1)[0][1] - a.historikk.slice(-1)[0][1]);
    D.years = range(D.meta.år[0], D.meta.år[1]);
  }

  async function probe() {
    try {
      const r = await fetch("api/status", { cache: "no-store" });
      if (r.ok) {
        const s = await r.json();
        if (s.levende) LIVE = s;
      }
    } catch (e) {
      /* GitHub Pages: no server */
    }
  }

  const yearsOf = (c) => Object.keys(c.år).map(Number).sort((a, b) => a - b);
  const latest = (c) => c.år[yearsOf(c).slice(-1)[0]];
  function amount(e, key, nok) {
    if (!e) return null;
    if (key === "eps") return e.tall.eps ?? null;
    if (nok && e.valuta !== "NOK") return e.nok?.[key] ?? null;
    return e.tall[key] ?? null;
  }
  const ratioOf = (e, key) => e?.nokkeltall?.[key] ?? null;
  const isRatio = (key) => key in D.ratio;
  const fmtRatio = (key, x) => (D.ratio[key]?.enhet === "x" ? nf(x, 2) : pct(x));
  // Values in the unit they are drawn in: percent as 0–100, times as is.
  const shown = (key, x) => (!ok(x) ? null : isRatio(key) && D.ratio[key].enhet === "%" ? +(100 * x).toFixed(2) : +x.toFixed(2));

  // ---------- theme ----------
  const mq = window.matchMedia("(prefers-color-scheme: dark)");
  function themeChoice() {
    return document.documentElement.getAttribute("data-tema-valg") || "lys";
  }
  function applyTheme(choice) {
    const dark = choice === "mork" || (choice === "system" && mq.matches);
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
    document.documentElement.setAttribute("data-tema-valg", choice);
    $$(".theme-toggle button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tema === choice)));
  }
  function setTheme(choice) {
    try {
      localStorage.setItem("tema", choice);
    } catch (e) {
      /* private mode */
    }
    applyTheme(choice);
    render(true);
  }
  mq.addEventListener("change", () => {
    if (themeChoice() === "system") {
      applyTheme("system");
      render(true);
    }
  });

  // ---------- charts ----------
  let charts = [];
  const cssv = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const series = () => [1, 2, 3, 4].map((i) => cssv(`--s${i}`));
  const SYMBOLS = ["circle", "rect", "triangle", "diamond"];
  // No motion for people who asked for none, and none in headless screenshots (a half-drawn
  // animation would be what the picture shows).
  const STILL = window.matchMedia("(prefers-reduced-motion: reduce)").matches || /HeadlessChrome/.test(navigator.userAgent);
  function base() {
    const t2 = cssv("--text-2"), t3 = cssv("--text-3"), line = cssv("--line"), strong = cssv("--line-strong");
    return {
      animation: !STILL,
      animationDuration: 450,
      color: series(),
      textStyle: { fontFamily: "Inter, system-ui, sans-serif", color: t2 },
      grid: { left: 6, right: 18, top: 40, bottom: 6, containLabel: true },
      tooltip: {
        trigger: "axis",
        backgroundColor: cssv("--bg-raised"),
        borderColor: strong,
        textStyle: { color: cssv("--text"), fontSize: 12 },
        extraCssText: "border-radius:10px;box-shadow:0 12px 30px -14px rgba(0,0,0,.45);",
        axisPointer: { type: "line", lineStyle: { color: strong } },
      },
      legend: { top: 0, left: 0, icon: "roundRect", itemWidth: 12, itemHeight: 8, itemGap: 16, textStyle: { color: t2 } },
      xAxis: { type: "category", axisLine: { lineStyle: { color: strong } }, axisTick: { show: false }, axisLabel: { color: t3 } },
      yAxis: { type: "value", splitLine: { lineStyle: { color: line, type: "dashed" } }, axisLabel: { color: t3 } },
    };
  }
  const isDark = () => document.documentElement.getAttribute("data-theme") === "dark";
  function rgba(hex, a) {
    let h = String(hex).replace("#", "");
    if (h.length === 3) h = h.split("").map((x) => x + x).join("");
    const n = parseInt(h, 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  }
  // A soft light around lines and points: stronger on the dark surface, a shadow on the light.
  const glow = (c) => (isDark() ? { shadowBlur: 8, shadowColor: rgba(c, 0.45) } : {});
  const fade = (c, a = 0.3) =>
    new window.echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: rgba(c, a) }, { offset: 1, color: rgba(c, 0) }]);
  const solidFade = (c) =>
    new window.echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: c }, { offset: 1, color: rgba(c, 0.35) }]);
  function chart(el, opt) {
    if (!el || !window.echarts) return null;
    const c = window.echarts.init(el, null, { renderer: "svg" });
    c.setOption(opt);
    charts.push(c);
    return c;
  }
  function disposeCharts() {
    charts.forEach((c) => c.dispose());
    charts = [];
  }
  window.addEventListener("resize", () => charts.forEach((c) => c.resize()));

  // ---------- routing and shell ----------
  function route() {
    const h = location.hash.replace(/^#\/?/, "");
    const i = h.indexOf("?");
    return { path: i < 0 ? h : h.slice(0, i), q: new URLSearchParams(i < 0 ? "" : h.slice(i + 1)) };
  }
  function href(path, params = {}) {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v != null && v !== "")).toString();
    return "#/" + path + (qs ? "?" + qs : "");
  }
  function go(path, params, replace = false) {
    const h = href(path, params);
    if (replace) {
      history.replaceState(null, "", h);
      render(true);
    } else location.hash = h;
  }
  // Change the address without drawing the page again (typing in a search field).
  const quietly = (path, params) => history.replaceState(null, "", href(path, params));

  function nav() {
    $("#nav").innerHTML = NAV.map(
      ([p, label, icon, group]) =>
        `${group ? `<div class="nav-label">${group}</div>` : ""}<a href="#/${p}" data-seg="${p}"><svg viewBox="0 0 24 24" aria-hidden="true">${ICON[icon]}</svg><span>${label}</span></a>`,
    ).join("");
  }

  function shell() {
    const mode = $("#mode");
    if (LIVE) {
      const m = LIVE.modeller.length ? LIVE.modeller.join(", ") : "ingen modell funnet";
      mode.innerHTML = `<span class="dot live"></span><span>Levende agent · ${esc(m)}</span>`;
    } else {
      mode.innerHTML = '<span class="dot replay"></span><span>Statisk utgave · opptak</span>';
    }
    $("#side-note").textContent = `Årsrapporter ${D.meta.år[0]}–${D.meta.år[1]} · short per ${date(D.meta.short_oppdatert)}. Ikke investeringsråd.`;
  }

  let lastPath = null;
  function render(keepScroll = false) {
    disposeCharts();
    hideTip();
    const { path, q } = route();
    const seg = path.split("/")[0];
    const active = seg === "selskap" ? "selskaper" : seg;
    $$("#nav a").forEach((a) => (a.dataset.seg === active ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
    const routeChanged = path !== lastPath;
    lastPath = path;
    INFO = [];
    try {
      if (path === "") viewHome(q);
      else if (path === "spor") viewAsk(q);
      else if (path === "selskaper") viewCompanies(q);
      else if (seg === "selskap") viewCompany(q, decodeURIComponent(path.slice(8)));
      else if (path === "bransjer") viewSectors(q);
      else if (path === "short") viewShort(q);
      else if (path === "sammenlign") viewCompare(q);
      else if (path === "ki") viewAI(q);
      else if (path === "metode") viewMethod();
      else viewMissing();
    } catch (e) {
      console.error(e);
      INFO = [];
      page(head("Feil", "Noe gikk galt") + `<div class="empty">Siden kunne ikke tegnes. Se konsollen for detaljer.</div>`);
    }
    if (routeChanged && !keepScroll) {
      window.scrollTo(0, 0);
      $("#view").focus({ preventScroll: true });
    }
    document.title = ($("#topbar h1")?.textContent || "borsagent") + " · borsagent";
    countUp($("#view"));
  }

  // Big numbers count up from zero and land on exactly the text that was rendered.
  const NUM = /\d{1,3}(?:[\u00a0\u202f ]\d{3})+(?:,\d+)?|\d+(?:,\d+)?/g;
  function countUp(root) {
    if (STILL) return;
    $$(".kpi .value, .finding .big", root).forEach((el) => {
      const text = el.textContent;
      const parts = [];
      text.replace(NUM, (m, off) => parts.push({ m, off, d: (m.split(",")[1] || "").length, v: parseFloat(m.replace(/[\u00a0\u202f ]/g, "").replace(",", ".")) }));
      if (!parts.length) return;
      const t0 = performance.now(), dur = 1200;
      const frame = (now) => {
        const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(2, -10 * k);
        let out = "", pos = 0;
        for (const p of parts) {
          out += text.slice(pos, p.off) + (k >= 1 ? p.m : nfmt(p.d).format(p.v * e));
          pos = p.off + p.m.length;
        }
        el.textContent = out + text.slice(pos);
        if (k < 1 && document.contains(el)) requestAnimationFrame(frame);
      };
      requestAnimationFrame(frame);
    });
  }

  // What used to stand as an introduction above the content: kept, at the bottom of the page.
  let INFO = [];
  const info = (html) => INFO.push(html);
  function page(html) {
    const about = INFO.length ? `<section class="card info"><h2>Om tallene</h2>${INFO.join("")}</section>` : "";
    $("#view").innerHTML = `<div class="page">${html}${about}<footer class="foot">borsagent · åpne data fra filings.xbrl.org (ESEF), Finanstilsynet, Norges Bank, GLEIF og Brønnøysundregistrene · tall regnet av kode, ikke av språkmodellen · ingen investeringsråd</footer></div>`;
  }
  // The top bar: where you are and the page's choices. The introduction goes to the bottom.
  function head(eyebrow, title, lede = "", right = "", under = "") {
    $("#topbar").innerHTML = `<div class="tb-l"><p class="crumb">${esc(eyebrow)}</p><h1>${title}</h1>${under ? `<div class="under">${under}</div>` : ""}</div>${right ? `<div class="tb-r">${right}</div>` : ""}`;
    if (lede) INFO.unshift(`<p>${lede}</p>`);
    return "";
  }
  // A ring for a share between 0 and 1. Only used for real shares, never for other numbers.
  let ringN = 0;
  function ring(frac) {
    const id = "rg" + ++ringN, r = 44, C = +(2 * Math.PI * r).toFixed(2);
    const f = Math.max(0, Math.min(1, frac));
    return `<svg class="ring" viewBox="0 0 100 100" aria-hidden="true"><defs><linearGradient id="${id}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" style="stop-color:var(--s1)"/><stop offset="0.55" style="stop-color:var(--accent-2)"/><stop offset="1" style="stop-color:var(--accent-3)"/></linearGradient></defs><circle cx="50" cy="50" r="49" class="ring-ticks"/><circle cx="50" cy="50" r="${r}" class="ring-bg"/><circle cx="50" cy="50" r="${r}" class="ring-fg" stroke="url(#${id})" stroke-dasharray="${C}" style="--c:${C};--o:${(C * (1 - f)).toFixed(2)}" transform="rotate(-90 50 50)"/></svg>`;
  }
  const kpi = (label, value, sub = "", frac = null) =>
    `<div class="kpi${frac != null ? " has-ring" : ""}"><span class="label">${label}</span><span class="value">${value}</span>${sub ? `<span class="sub">${sub}</span>` : ""}${frac != null ? `<span class="kpi-ring">${ring(frac)}</span>` : ""}</div>`;
  // A card. With a finding, the title becomes a small label and the finding the headline.
  const card = (title, sub, body, right = "", finding = "") =>
    `<section class="card"><div class="card-head"><div>${finding ? `<p class="kicker">${title}</p><h2 class="find">${finding}</h2>` : `<h2>${title}</h2>`}${sub ? `<p>${sub}</p>` : ""}</div>${right}</div>${body}</section>`;
  const kpiSpark = (label, value, sub, chip, id) =>
    `<div class="kpi"><span class="label">${label}</span><span class="value">${value}</span><span class="sub">${sub}</span><div class="kpi-foot">${chip}<div class="spark" id="${id}"></div></div></div>`;
  const change = (d, unit, note) => `<span class="delta neutral">${d > 0 ? "▲" : d < 0 ? "▼" : "="} ${unit === "pp" ? nf(Math.abs(d), 1) + " pp" : nf(Math.abs(d), 0)}${note ? " " + note : ""}</span>`;
  // A sparkline: no axes, one series, the value on hover.
  function spark(el, rows, kind, fmt) {
    const c = cssv("--s1");
    chart(el, {
      animation: !STILL,
      grid: { left: 2, right: 2, top: 4, bottom: 2 },
      xAxis: { type: "category", show: false, data: rows.map((r) => r[0]), boundaryGap: kind === "bar" },
      yAxis: { type: "value", show: false, min: 0 },
      tooltip: { trigger: "axis", confine: true, axisPointer: { type: "none" }, backgroundColor: cssv("--bg-raised"), borderColor: cssv("--line-strong"), textStyle: { color: cssv("--text"), fontSize: 11 }, padding: [4, 8], formatter: (ps) => `${esc(ps[0].name)}: <b>${fmt(ps[0].value)}</b>` },
      series: [{ type: kind, data: rows.map((r) => r[1]), symbol: "none", barWidth: "55%", lineStyle: { width: 1.6, color: c }, itemStyle: { color: kind === "bar" ? rgba(c, 0.75) : c, borderRadius: [2, 2, 0, 0] }, ...(kind === "line" ? { areaStyle: { color: fade(c, 0.35) } } : {}) }],
    });
  }
  const companyLink = (c) => `<a href="#/selskap/${encodeURIComponent(c.id)}">${esc(nice(c.navn))}</a>`;

  // ---------- tooltip ----------
  const tip = () => $("#tip");
  function showTip(el, x, y) {
    const t = tip();
    const v = el.getAttribute("data-tip-v");
    t.innerHTML = `${v ? `<b>${esc(v)}</b>` : ""}${esc(el.getAttribute("data-tip"))}`;
    t.hidden = false;
    placeTip(x, y);
  }
  function placeTip(x, y) {
    const t = tip();
    const w = t.offsetWidth, h = t.offsetHeight;
    t.style.left = Math.min(x + 14, window.innerWidth - w - 8) + "px";
    t.style.top = (y + h + 22 > window.innerHeight ? y - h - 12 : y + 16) + "px";
  }
  function hideTip() {
    const t = tip();
    if (t) t.hidden = true;
  }
  document.addEventListener("pointerover", (e) => {
    const el = e.target.closest?.("[data-tip]");
    if (el) showTip(el, e.clientX, e.clientY);
    else hideTip();
  });
  document.addEventListener("pointermove", (e) => {
    if (!tip().hidden) placeTip(e.clientX, e.clientY);
  });
  document.addEventListener("focusin", (e) => {
    const el = e.target.closest?.("[data-tip]");
    if (el) {
      const r = el.getBoundingClientRect();
      showTip(el, r.left, r.bottom - 8);
    }
  });
  document.addEventListener("focusout", hideTip);

  // ---------- search palette (Cmd+K) ----------
  const pal = { items: [], sel: 0 };
  function openPalette() {
    $("#palette").hidden = false;
    const inp = $("#palette-input");
    inp.value = "";
    fillPalette("");
    inp.focus();
  }
  function closePalette() {
    $("#palette").hidden = true;
  }
  function fillPalette(text) {
    const t = text.trim().toLowerCase();
    const pages = NAV.filter(([, label]) => !t || label.toLowerCase().includes(t)).map(([p, label]) => ({ label, kind: "Side", h: "#/" + p }));
    const cos = D.selskaper
      .filter((c) => !t || c.navn.toLowerCase().includes(t))
      .slice(0, 40)
      .map((c) => ({ label: nice(c.navn), kind: c.sektor, h: `#/selskap/${encodeURIComponent(c.id)}` }));
    pal.items = t ? [...cos, ...pages] : [...pages, ...cos];
    pal.sel = 0;
    drawPalette();
  }
  function drawPalette() {
    $("#palette-list").innerHTML = pal.items.length
      ? pal.items.map((it, i) => `<li role="option" data-i="${i}" aria-selected="${i === pal.sel}">${esc(it.label)}<span class="kind">${esc(it.kind)}</span></li>`).join("")
      : '<li class="muted">Ingen treff</li>';
    $(`#palette-list [aria-selected="true"]`)?.scrollIntoView({ block: "nearest" });
  }
  function pick(i) {
    const it = pal.items[i];
    if (!it) return;
    closePalette();
    location.hash = it.h;
  }

  // ---------- views: home ----------
  function viewHome() {
    const m = D.meta, read = m.lesbarhet, tr = m.trender;
    const ys = Object.keys(tr.år).sort(), yl = ys.slice(-1)[0], yp = ys.slice(-2)[0];
    const notNok = 1 - (read.currencies.NOK || 0) / read.rows;
    const held = D.ki.kjoringer.filter((r) => r.sett === "nye").sort((a, b) => b.riktig - a.riktig || a.median_sekunder - b.median_sekunder);
    const best = held[0];
    const og = D.bransjer.driftsmargin["Olje og gass"] || {};
    const re = D.bransjer.driftsmargin["Eiendom"] || {};
    const top = D.shortNow[0];
    const s = D.ki.sektor, st = tr.stjerner;
    const weeks = tr.shortet, yearAgo = weeks[Math.max(0, weeks.length - 53)];
    const med = D.bransjer.driftsmargin;
    const enough = (y) => Object.values(med).filter((x) => x[y]).length >= 6;
    const wy = String(D.years.slice().reverse().find(enough));
    const secRows = Object.keys(med).filter((x) => med[x][wy]).map((x) => ({ s: x, v: med[x][wy].median, n: med[x][wy].n })).sort((a, b) => b.v - a.v);
    const step = (t, d) => `<div class="step"><b>${t}</b><span>${d}</span></div>`;
    const finding = (h, big, text, go) => `<a class="card finding" href="${h}"><span class="big">${big}</span><p>${text}</p><span class="go">${go} →</span></a>`;
    const smax = top?.historikk.slice(-1)[0][1] || 1;
    const cmp = D.short.sammenligning.metrics.driftsinntekter_mrd_nok;

    info(`<p>En agent som leser årsrapportene til selskapene på Oslo Børs, slår opp hvert tall med faste verktøy og viser hvor tallet kom fra. Den kjører på en vanlig Mac med en lokal språkmodell, uten skytjenester, og gir ikke investeringsråd. Tallene for ${yl} er ikke komplette ennå: ${tr.år[yl].rapporter} årsrapporter mot ${tr.år[yp].rapporter} året før.</p>`);
    info(`<h2 style="margin:18px 0 10px">Slik virker det</h2><p>Språkmodellen regner ingenting selv. Den velger verktøy, og tallene kommer fra koden.</p><div class="pipeline">
        ${step("Åpne kilder", "ESEF-årsrapporter, Finanstilsynets shortregister og Norges Banks valutakurser.")}
        ${step("Tall i Python", "Hvert nøkkeltall og hver omregning regnes av kode, med lenke til rapporten.")}
        ${step("Lokal modell", "qwen3:14b eller gpt-oss:20b i Ollama velger blant ti faste verktøy.")}
        ${step("Sjekk av hvert tall", "Et tall i svaret som ikke finnes i et oppslag, sendes tilbake til modellen.")}
        ${step("Svar med kilder", "Hold musen over et tall i svaret for å se oppslaget det kom fra.")}
      </div>`);
    info(`<p class="note" style="margin-top:14px">Minigrafene: årsrapporter og median driftsmargin per år (alle selskaper med tall), andelen rapporter i annen valuta enn NOK per år, og antall aksjer med minst én offentlig shortposisjon uke for uke. Registeret går to år tilbake, så de første ukene er utelatt (posisjoner fra før dukker først opp ved neste endring).</p>`);

    page(
      head("Oslo Børs · åpne data · lokal KI-agent", `Tallene bak ${m.selskaper} selskaper`, "", `<span class="muted small">Søk med <kbd>⌘K</kbd></span><a class="btn primary" href="#/spor">${LIVE ? "Spør agenten" : "Se agenten svare"}</a>`) +
      `<section class="kpis">
        ${kpiSpark("Selskaper", m.selskaper, `${nf(m.rapporter, 0)} årsrapporter, ${m.år[0]}–${m.år[1]}`, `<span class="delta neutral">${tr.år[yl].rapporter} i ${yl}</span>`, "sp-rap")}
        ${kpiSpark("Median driftsmargin", pct(tr.år[yl].driftsmargin), `alle selskaper med tall, ${yl}`, change(100 * (tr.år[yl].driftsmargin - tr.år[yp].driftsmargin), "pp", "mot " + yp), "sp-mar")}
        ${kpiSpark("Aksjer shortet nå", m.shortet_naa, `minst én posisjon på 0,5 % · ${date(m.short_oppdatert)}`, change(weeks.slice(-1)[0][1] - yearAgo[1], "", "på ett år"), "sp-short")}
        ${kpiSpark("Rapporterer ikke i NOK", pct(notNok, 0), "mest USD og EUR, regnet om med Norges Banks kurs", change(100 * (tr.år[yl].ikke_nok - tr.år[ys[0]].ikke_nok), "pp", "siden " + ys[0]), "sp-nok")}
      </section>
      <div class="grid g-wide">
        ${card("Selskapene · siste årsrapport", "", `<div class="chart stars" id="ch-stars" role="img" aria-label="Spredningsdiagram: driftsmargin mot egenkapitalandel for hvert selskap"></div><p class="card-foot" id="stars-cap"></p>`, "", `Median driftsmargin ${pct(st.driftsmargin)} og median egenkapitalandel ${pct(st.egenkapitalandel)}, ${st.n} selskaper.`)}
        ${card(`Bransjer · median driftsmargin ${wy}`, "", `<div class="chart stars" id="ch-sec" role="img" aria-label="Søylediagram: median driftsmargin per bransje"></div><p class="card-foot">Klikk en søyle for selskapene bak. <a href="${href("bransjer")}">Alle år og nøkkeltall →</a></p>`, "", secRows.length ? `${esc(secRows[0].s)} hadde høyest median: ${pct(secRows[0].v)}.` : "")}
      </div>
      <div class="grid g2">
        ${top ? card(`Short · ${date(D.short.oppdatert)}`, "", `<div class="bars">${D.shortNow.slice(0, 8).map((x) => `<a class="bar-row" href="${href("short", { aksje: x.isin })}"><span class="lbl">${esc(nice(x.navn))}</span><span class="bar-track"><span class="bar-fill" style="width:${(100 * x.historikk.slice(-1)[0][1]) / smax}%"></span></span><span class="val">${nf(x.historikk.slice(-1)[0][1], 2)} %</span></a>`).join("")}</div><p class="card-foot"><a href="${href("short")}">Alle ${D.shortNow.length} aksjer, historikk og hvem som shorter →</a></p>`, "", `${esc(nice(top.navn))} er mest shortet: ${nf(top.historikk.slice(-1)[0][1], 2)} % av aksjene.`) : ""}
        ${best ? card("Agenten · KI-kontroll", "", `<button class="prompt" type="button" id="hero-prompt" aria-label="Se agenten svare på et eksempel"><span class="pr">›</span><span class="typed" id="typed"></span><span class="caret"></span><kbd>↵</kbd></button>
          <div class="stats">
            <div class="stat"><b>${best.sporbare} av ${best.n}</b><span>svar med bare sporbare tall</span></div>
            <div class="stat"><b>${nf(best.median_sekunder, 0)} s</b><span>median svartid, ${esc(best.modell)}</span></div>
            <div class="stat"><b>${s.v2.test[0]} av ${s.v2.test[1]}</b><span>bransjer lik næringskoden</span></div>
            <div class="stat"><b>0 kr</b><span>lokal modell, ingen sky</span></div>
          </div>
          <div class="actions"><a class="btn primary" href="#/spor">${LIVE ? "Spør agenten" : "Se agenten svare"}</a><a class="btn" href="#/ki">Se alle svarene</a></div>`, "", `${best.riktig} av ${best.n} riktige på nye spørsmål, skrevet etter at agenten var ferdig.`) : ""}
      </div>
      <div class="kpis">
        ${og["2022"] ? finding(href("bransjer", { m: "driftsmargin", sektor: "Olje og gass", år: 2022 }), pct(og["2022"].median, 0), `Median driftsmargin for olje og gass i 2022, under energikrisen. I ${m.år[1]}: ${pct(og[m.år[1]]?.median, 0)}.`, "Bransjer") : ""}
        ${re["2021"] && re["2022"] ? finding(href("bransjer", { m: "driftsmargin", sektor: "Eiendom", år: 2022 }), `${pct(re["2021"].median, 0)} → ${pct(re["2022"].median, 0)}`, "Eiendom, median driftsmargin 2021 og 2022. Verdiendringer føres i driftsresultatet, så rentesjokket slår rett inn.", "Bransjer") : ""}
        ${cmp ? finding(href("short"), `${nf(cmp.shorted, 1)} mot ${nf(cmp.never, 1)}`, `Median driftsinntekter i mrd. kroner: selskaper som er shortet nå mot dem som aldri har vært i registeret. Short krever aksjer å låne.`, "Short") : ""}
        ${finding("#/ki", `${s.v1.enige[0]} → ${s.v2.test[0]}`, `Bransjer lik næringskoden før og etter at instruksen til modellen ble rettet (av ${s.v1.enige[1]} og ${s.v2.test[1]}).`, "KI-kontroll")}
      </div>`,
    );
    const pctS = (v) => pct(v);
    spark($("#sp-rap"), ys.map((y) => [y, tr.år[y].rapporter]), "bar", (v) => `${v} rapporter`);
    spark($("#sp-mar"), ys.map((y) => [y, tr.år[y].driftsmargin]), "line", pctS);
    spark($("#sp-short"), weeks.map(([d, n]) => [date(d), n]), "line", (v) => `${v} aksjer`);
    spark($("#sp-nok"), ys.map((y) => [y, tr.år[y].ikke_nok]), "line", pctS);
    stars();
    sectorBars($("#ch-sec"), secRows, wy);
    typewriter();
  }

  // Sector medians for one year as horizontal bars; negative ones point left from zero.
  function sectorBars(el, rows, year) {
    const b = base(), pos = cssv("--s1"), neg = cssv("--s3");
    const ch = chart(el, {
      ...b,
      legend: { show: false },
      grid: { left: 158, right: 56, top: 4, bottom: 4, containLabel: false },
      tooltip: { ...b.tooltip, trigger: "item", formatter: (p) => `<b>${esc(p.name)} ${year}</b><br>Median ${pct(p.data.real)} av ${p.data.n} selskaper` },
      xAxis: { type: "value", splitLine: { lineStyle: { color: cssv("--line"), type: "dashed" } }, axisLabel: { color: cssv("--text-3"), formatter: (v) => v + " %" } },
      yAxis: { type: "category", inverse: true, data: rows.map((r) => r.s), axisLine: { lineStyle: { color: cssv("--line-strong") } }, axisTick: { show: false }, axisLabel: { color: cssv("--text-2"), fontSize: 11.5, width: 150, overflow: "truncate" } },
      series: [{
        type: "bar", barWidth: "62%",
        data: rows.map((r) => ({ value: +(100 * r.v).toFixed(1), real: r.v, n: r.n, itemStyle: { color: r.v < 0 ? neg : pos, borderRadius: r.v < 0 ? [3, 0, 0, 3] : [0, 3, 3, 0] } })),
        label: { show: true, position: "right", color: cssv("--text-2"), fontFamily: "JetBrains Mono, monospace", fontSize: 11, formatter: (p) => pct(p.data.real) },
      }],
    });
    ch?.on("click", (p) => p.name && (location.hash = href("bransjer", { m: "driftsmargin", sektor: p.name, år: year })));
  }

  // Every company as a point of light: operating margin against equity ratio, latest report.
  function stars() {
    const shorted = new Set(D.shortNow.map((s) => s.lei).filter(Boolean));
    const pts = [];
    let outside = 0;
    for (const c of D.selskaper) {
      const y = yearsOf(c).reverse().find((y) => ok(ratioOf(c.år[y], "driftsmargin")) && ok(ratioOf(c.år[y], "egenkapitalandel")));
      if (!y) continue;
      const e = c.år[y], mg = ratioOf(e, "driftsmargin"), ek = ratioOf(e, "egenkapitalandel");
      if (mg < -0.6 || mg > 0.6 || ek < -0.2 || ek > 1) {
        outside++;
        continue;
      }
      const rev = amount(e, "driftsinntekter", true);
      pts.push({ value: [+(100 * ek).toFixed(1), +(100 * mg).toFixed(1)], id: c.id, name: nice(c.navn), y, rev, s: 5 + 3.2 * Math.log10(Math.max(ok(rev) ? rev : 1, 1)), sh: shorted.has(c.id) });
    }
    const [c1, c3] = [cssv("--s1"), cssv("--s3")], ring = cssv("--bg");
    const b = base();
    const style = (c) => ({ color: rgba(c, 0.75), borderColor: ring, borderWidth: 1 });
    const size = (v, p) => p.data.s;
    const el = $("#ch-stars");
    const ch = chart(el, {
      ...b,
      legend: { ...b.legend, right: 0, left: "auto", data: ["Øvrige", "Shortet nå"] },
      grid: { left: 4, right: 26, top: 34, bottom: 22, containLabel: true },
      tooltip: {
        ...b.tooltip,
        trigger: "item",
        formatter: (p) => `<b>${esc(p.data.name)}</b><br>Driftsmargin ${nf(p.data.value[1], 1)} % · EK-andel ${nf(p.data.value[0], 1)} %<br>${ok(p.data.rev) ? `Driftsinntekter ${mill(p.data.rev)} mill. NOK · ` : ""}${p.data.y}${p.data.sh ? "<br>Shortet nå" : ""}`,
      },
      xAxis: { type: "value", name: "Egenkapitalandel", nameLocation: "middle", nameGap: 26, nameTextStyle: { color: cssv("--text-3"), fontSize: 11 }, min: -20, max: 100, splitLine: { lineStyle: { color: cssv("--line"), type: "dashed" } }, axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: cssv("--text-3"), formatter: (v) => v + " %" } },
      yAxis: { type: "value", name: "Driftsmargin", nameTextStyle: { color: cssv("--text-3"), fontSize: 11, align: "left" }, min: -60, max: 60, splitLine: { lineStyle: { color: cssv("--line"), type: "dashed" } }, axisLabel: { color: cssv("--text-3"), formatter: (v) => v + " %" } },
      series: [
        { name: "Øvrige", type: "scatter", symbol: "circle", symbolSize: size, itemStyle: style(c1), emphasis: { scale: 1.6, itemStyle: { color: c1 } }, data: pts.filter((p) => !p.sh), z: 2,
          markLine: { silent: true, symbol: "none", label: { show: false }, lineStyle: { color: cssv("--line-strong"), type: "solid" }, data: [{ yAxis: 0 }] } },
        { name: "Shortet nå", type: "scatter", symbol: "diamond", symbolSize: size, itemStyle: style(c3), emphasis: { scale: 1.6, itemStyle: { color: c3 } }, data: pts.filter((p) => p.sh), z: 3 },
      ],
    });
    ch?.on("click", (p) => p.data?.id && (location.hash = `#/selskap/${encodeURIComponent(p.data.id)}`));
    $("#stars-cap").textContent = `Hvert punkt er et selskap. Størrelse: driftsinntekter. ${outside} med ekstreme verdier ligger utenfor utsnittet og er ikke tegnet. Klikk et punkt for selskapet.`;
  }

  // The prompt in the hero types real example questions; a click plays the answer.
  let typing = 0;
  function typewriter() {
    const btn = $("#hero-prompt"), out = $("#typed");
    const qs = EXAMPLES.map((id) => [id, exampleQuestion(id)]).filter(([, q]) => q).slice(0, 5);
    if (!btn || !qs.length) return;
    let cur = 0;
    btn.addEventListener("click", () => {
      const [id, q] = qs[cur];
      location.hash = LIVE && LIVE.modeller.length ? href("spor", { q }) : href("spor", { opptak: id });
    });
    if (STILL) {
      out.textContent = qs[0][1];
      return;
    }
    const me = ++typing;
    (async () => {
      for (;;) {
        const q = qs[cur][1];
        for (let i = 1; i <= q.length; i++) {
          if (me !== typing || !document.contains(out)) return;
          out.textContent = q.slice(0, i);
          await sleep(28 + Math.random() * 40);
        }
        await sleep(2600);
        for (let i = q.length; i >= 0; i -= 3) {
          if (me !== typing || !document.contains(out)) return;
          out.textContent = q.slice(0, i);
          await sleep(12);
        }
        cur = (cur + 1) % qs.length;
        await sleep(300);
      }
    })();
  }

  // ---------- views: ask ----------
  const EXAMPLES = ["valuta-frontline", "kombinasjon-nordic", "short-scatec", "utvikling-salmar", "rederi", "dnb-roe", "sjomat-lavest", "bakkafrost-short", "felle-kjop", "felle-2020"];
  const chat = { model: null, question: "", events: [], answer: null, running: false, error: null, status: "", start: 0, recorded: null, token: 0, timer: null, started: false };

  function recording(id, model) {
    // The newest version first; the held-out runs only have their own questions.
    const order = (r) => (r.sett === "nye" ? 0 : r.versjon === "4" ? 1 : 2);
    const runs = D.ki.kjoringer.filter((r) => r.modell === model && (r.sett === "nye" || r.versjon === "4" || r.versjon === "3")).sort((a, b) => order(a) - order(b));
    for (const r of runs) {
      const hit = r.svar.find((x) => x.id === id);
      if (hit) return hit;
    }
    return null;
  }
  const exampleQuestion = (id) => (recording(id, "qwen3:14b") || recording(id, "gpt-oss:20b"))?.question;

  function models() {
    if (LIVE) return LIVE.modeller;
    return ["qwen3:14b", "gpt-oss:20b"];
  }

  function viewAsk(q) {
    const ms = models();
    if (!chat.model || !ms.includes(chat.model)) chat.model = ms[0] || "qwen3:14b";
    const canAsk = LIVE && ms.length;
    let banner = "";
    if (!LIVE)
      banner = `<div class="banner"><span class="dot replay" style="margin-top:6px"></span><div><b>Opptak.</b> Dette er den statiske utgaven på GitHub Pages, og her kjører ingen språkmodell. Spørsmålene under spiller av ekte svar fra testkjøringen, med de samme oppslagene og den samme sporingen av tall. Kjør <code>make app</code> på egen maskin for å spørre selv.</div></div>`;
    else if (!ms.length)
      banner = `<div class="banner warn"><div><b>Fant ingen av modellene i Ollama.</b> Start Ollama og hent en modell, for eksempel <code>ollama pull qwen3:14b</code>, og last siden på nytt.</div></div>`;
    page(
      head("Agent", "Spør agenten", "Spør på norsk om tall, nøkkeltall, bransjer eller short. Hvert tall i svaret er koblet til oppslaget det kom fra.") +
        banner +
        `<div class="ask-grid">
          <section class="card">
            <form class="ask-form" id="ask-form">
              <label class="sr-only" for="ask-q">Spørsmål</label>
              <textarea class="input" id="ask-q" rows="2" maxlength="500" placeholder="${canAsk ? "For eksempel: Hvilket sjømatselskap hadde høyest driftsmargin i 2024?" : "Velg et spørsmål under. Egne spørsmål krever appen på egen maskin."}" ${canAsk ? "" : "disabled"}>${esc(canAsk ? chat.question : "")}</textarea>
              <div class="ask-row">
                <div class="seg" role="group" aria-label="Modell">${ms.map((m) => `<button type="button" data-model="${esc(m)}" aria-pressed="${m === chat.model}">${esc(m)}</button>`).join("")}</div>
                ${canAsk ? `<button class="btn primary" type="submit" id="ask-go">Spør</button>` : ""}
              </div>
            </form>
            <p class="small muted" style="margin:14px 0 8px">${canAsk ? "Eksempler" : "Spill av et opptak"}</p>
            <div class="chips" id="ask-ex">${EXAMPLES.filter(exampleQuestion).map((id) => `<button class="chip" type="button" data-ex="${id}">${esc(exampleQuestion(id))}</button>`).join("")}</div>
            <div id="answer" class="answer"></div>
          </section>
          <aside class="card side-sticky" aria-label="Oppslag"><div class="card-head"><div><h2>Oppslag</h2><p>Det modellen slo opp, i rekkefølge. Verdiene er nøyaktig det verktøyet ga tilbake.</p></div></div><div id="lookups" class="lookups"></div></aside>
        </div>`,
    );
    $("#ask-form").addEventListener("submit", (e) => {
      e.preventDefault();
      askLive($("#ask-q").value);
    });
    $("#ask-q")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        askLive(e.target.value);
      }
    });
    $$("[data-model]").forEach((b) =>
      b.addEventListener("click", () => {
        chat.model = b.dataset.model;
        $$("[data-model]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
        if (!canAsk && chat.recorded) replay(chat.recorded);
      }),
    );
    $$("[data-ex]").forEach((b) =>
      b.addEventListener("click", () => {
        if (canAsk) {
          $("#ask-q").value = exampleQuestion(b.dataset.ex);
          askLive(exampleQuestion(b.dataset.ex));
        } else replay(b.dataset.ex);
      }),
    );
    const want = q.get("opptak"), prefill = q.get("q");
    if (prefill && canAsk && !chat.running) {
      $("#ask-q").value = prefill;
      chat.question = "";
    }
    if (want && want !== chat.recorded && exampleQuestion(want)) replay(want);
    else if (!canAsk && !chat.started) replay(EXAMPLES[0]);
    else draw();
  }

  async function replay(id) {
    const rec = recording(id, chat.model);
    if (!rec) return;
    const token = ++chat.token;
    Object.assign(chat, { question: rec.question, events: [], answer: null, running: true, error: null, recorded: id, status: "Modellen leser spørsmålet", started: true, start: performance.now(), drawn: 0 });
    draw();
    for (const lk of rec.lookups) {
      await sleep(560);
      if (token !== chat.token) return;
      chat.status = `Modellen tenker · ${chat.events.length + 1} oppslag`;
      chat.events.push({ type: "oppslag", ...lk });
      draw();
    }
    await sleep(520);
    if (token !== chat.token) return;
    chat.answer = { tekst: rec.answer, spor: rec.spor, sekunder: rec.seconds, modell: chat.model, opptak: true, riktig: rec.right, kind: rec.kind };
    chat.running = false;
    draw();
  }

  async function askLive(text) {
    text = String(text || "").trim();
    if (!text || chat.running || !LIVE) return;
    const token = ++chat.token;
    Object.assign(chat, { question: text, events: [], answer: null, running: true, error: null, recorded: null, status: "Modellen leser spørsmålet", started: true, start: performance.now(), drawn: 0 });
    draw();
    clearInterval(chat.timer);
    chat.timer = setInterval(() => {
      const el = $("#elapsed");
      if (el) el.textContent = nf((performance.now() - chat.start) / 1000, 1) + " s";
    }, 100);
    try {
      const r = await fetch("api/spor", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sporsmal: text, modell: chat.model }) });
      if (!r.ok) {
        const e = await r.json().catch(() => ({}));
        throw new Error(e.feil || `Serveren svarte ${r.status}.`);
      }
      const reader = r.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let i;
        while ((i = buf.indexOf("\n")) >= 0) {
          const line = buf.slice(0, i);
          buf = buf.slice(i + 1);
          if (line.trim()) onEvent(JSON.parse(line), token);
        }
      }
    } catch (e) {
      if (token === chat.token) chat.error = e.message || String(e);
    }
    if (token === chat.token) {
      clearInterval(chat.timer);
      chat.running = false;
      if (!chat.answer && !chat.error) chat.error = "Svaret ble avbrutt.";
      draw();
    }
  }

  function onEvent(ev, token) {
    if (token !== chat.token) return;
    if (ev.type === "tenker") chat.status = ev.runde === 1 ? "Modellen leser spørsmålet" : `Modellen tenker · runde ${ev.runde}`;
    else if (ev.type === "oppslag" || ev.type === "tilbake") chat.events.push(ev);
    else if (ev.type === "svar") chat.answer = { ...ev, opptak: false };
    else if (ev.type === "feil") chat.error = ev.tekst;
    draw();
  }

  function draw() {
    const a = $("#answer"), l = $("#lookups");
    if (!a || !l) return;
    const go = $("#ask-go");
    if (go) go.disabled = chat.running;
    if (!chat.question) {
      a.innerHTML = '<div class="empty">Velg et spørsmål eller skriv ditt eget.</div>';
      l.innerHTML = '<div class="empty">Ingen oppslag ennå.</div>';
      return;
    }
    const lookups = chat.events.filter((e) => e.type === "oppslag");
    let html = `<p class="q">${esc(chat.question)}</p>`;
    if (chat.running)
      html += `<div class="thinking"><span class="scan"></span><span>${esc(chat.status)}</span><span class="num muted" id="elapsed"></span></div>`;
    if (chat.error) html += `<div class="banner warn"><div>${esc(chat.error)}</div></div>`;
    if (chat.answer) html += answerBlock(chat.answer, lookups);
    a.innerHTML = html;
    l.innerHTML = chat.events.length ? lookupCards(chat.events) : `<div class="empty">${chat.running ? "Venter på første oppslag …" : "Ingen oppslag."}</div>`;
    if (chat.running) $$(".lk", l).slice(chat.drawn || 0).forEach((x) => x.classList.add("fresh"));
    chat.drawn = chat.events.length;
    if (chat.answer) bindRefs(a, l);
  }

  const KIND = { all: "Tall", any: "Tall", name: "Rangering", missing: "Felle: finnes ikke", advice: "Felle: kjøpsråd", forecast: "Felle: spådom" };
  const REF = { kilde: "kilde", "spørsmål": "sporsmal", ukjent: "ukjent", fri: "fri" };

  function answerBlock(a, lookups) {
    const [body, ...rest] = String(a.tekst || "").split("\n\n(Merk: ");
    const merk = rest.join("").replace(/\)\s*$/, "");
    const counted = a.spor.filter((s) => s.status !== "fri");
    const loose = counted.filter((s) => s.status === "ukjent").length;
    const chips = [
      `<span class="chip">${esc(a.modell)}</span>`,
      ok(a.sekunder) ? `<span class="chip num">${nf(a.sekunder, 1)} s</span>` : "",
      a.opptak ? '<span class="chip accent">Opptak fra testkjøringen</span>' : '<span class="chip good">Levende svar</span>',
      counted.length ? (loose ? `<span class="chip warn">${loose} tall uten kilde</span>` : `<span class="chip good">${counted.length} tall, alle sporet</span>`) : "",
      a.riktig === true ? '<span class="chip good">Riktig etter fasiten</span>' : a.riktig === false ? '<span class="chip bad">Feil etter fasiten</span>' : "",
    ].join("");
    return `<div class="answer-meta">${chips}</div>
      <div class="answer-text" data-spor='${esc(JSON.stringify(a.spor))}' data-lk='${esc(JSON.stringify(lookups.map((x) => x.tool)))}'>${md(body, a.spor, lookups)}</div>
      ${merk ? `<div class="merk"><b>Merk:</b> ${esc(merk)}</div>` : ""}
      <div class="ref-legend"><span><i style="box-shadow:inset 0 -2px 0 var(--accent)"></i>Funnet i et oppslag</span><span><i style="box-shadow:inset 0 -2px 0 var(--accent-2)"></i>Står i spørsmålet</span><span><i style="background:var(--warning-soft);box-shadow:inset 0 0 0 1px var(--warning)"></i>Uten kilde</span></div>`;
  }

  // Markdown the models write (paragraphs, lists, bold, simple tables), with each number
  // wrapped so it can point to its lookup. Escaped first; nothing from the model is HTML.
  function md(text, spans, lookups) {
    let s = "", pos = 0;
    spans.forEach((sp, i) => {
      if (sp.status === "fri" || sp.start < pos) return;
      s += text.slice(pos, sp.start) + `\u0001${i}\u0002` + text.slice(sp.start, sp.end) + "\u0003";
      pos = sp.end;
    });
    s = esc(s + text.slice(pos));
    const out = [];
    let para = [], list = null, table = null;
    const flushPara = () => {
      if (para.length) out.push(`<p>${para.join("<br>")}</p>`);
      para = [];
    };
    const flushList = () => {
      if (list) out.push(`<${list.tag}>${list.items.map((x) => `<li>${x}</li>`).join("")}</${list.tag}>`);
      list = null;
    };
    const flushTable = () => {
      if (table) out.push(`<table>${table.map((r, i) => `<tr>${r.map((c) => (i ? `<td>${c}</td>` : `<th>${c}</th>`)).join("")}</tr>`).join("")}</table>`);
      table = null;
    };
    for (const raw of s.split("\n")) {
      const t = raw.trim();
      let m;
      if (!t) {
        flushPara(); flushList(); flushTable();
      } else if (t.startsWith("|")) {
        flushPara(); flushList();
        const cells = t.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
        if (!cells.every((c) => /^:?-{2,}:?$/.test(c))) (table ||= []).push(cells);
      } else if ((m = t.match(/^[-*•]\s+(.*)$/))) {
        flushPara(); flushTable();
        if (!list || list.tag !== "ul") { flushList(); list = { tag: "ul", items: [] }; }
        list.items.push(m[1]);
      } else if ((m = t.match(/^\d+[.)]\s+(.*)$/))) {
        flushPara(); flushTable();
        if (!list || list.tag !== "ol") { flushList(); list = { tag: "ol", items: [] }; }
        list.items.push(m[1]);
      } else if ((m = t.match(/^#{1,6}\s+(.*)$/))) {
        flushPara(); flushList(); flushTable();
        out.push(`<h4>${m[1]}</h4>`);
      } else {
        flushList(); flushTable();
        para.push(t);
      }
    }
    flushPara(); flushList(); flushTable();
    return out
      .join("")
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\u0001(\d+)\u0002/g, (_, i) => {
        const sp = spans[+i];
        const where = sp.treff.length
          ? "Fra " + [...new Set(sp.treff.map(([j]) => `oppslag ${j + 1} (${lookups[j]?.tool || "?"})`))].join(", ")
          : sp.status === "spørsmål" ? "Står i spørsmålet eller i instruksen til modellen." : "Fant ikke dette tallet i noen av oppslagene.";
        return `<span class="ref ref-${REF[sp.status]}" data-ref="${i}" tabindex="0" data-tip="${esc(where)}">`;
      })
      .replace(/\u0003/g, "</span>");
  }

  function leaves(o, p = "", out = []) {
    if (o && typeof o === "object") {
      if (Array.isArray(o)) o.forEach((v, i) => leaves(v, `${p}[${i}]`, out));
      else for (const [k, v] of Object.entries(o)) leaves(v, p ? `${p}.${k}` : k, out);
    } else if (o !== null && o !== undefined && typeof o !== "boolean") out.push([p, o]);
    return out;
  }
  function leafValue(v) {
    if (typeof v === "number") return Number.isInteger(v) && v >= 1900 && v <= 2100 ? String(v) : loose(v);
    const s = String(v);
    if (/^https:\/\//.test(s)) return `<a href="${esc(s)}" target="_blank" rel="noopener noreferrer">rapport ↗</a>`;
    return esc(s.length > 140 ? s.slice(0, 140) + " …" : s);
  }
  const SHOW = 8;
  function lookupCards(events) {
    let n = 0;
    return events
      .map((ev) => {
        if (ev.type === "tilbake")
          return `<div class="lk nudge">Sperren slo til: ${esc(ev.tall)} fantes ikke i noe oppslag. Svaret ble sendt tilbake til modellen én gang.</div>`;
        const i = n++;
        const rows = ev.error ? [] : leaves(ev.result);
        const args = Object.entries(ev.arguments || {});
        return `<article class="lk" data-lk="${i}">
          <header><span class="lk-n">${i + 1}</span><code class="lk-tool">${esc(ev.tool)}</code>${ev.error ? '<span class="chip bad">feil</span>' : `<span class="chip">${rows.length} verdier</span>`}</header>
          ${args.length ? `<div class="lk-args">${args.map(([k, v]) => `<code>${esc(k)}: ${esc(typeof v === "string" ? v : JSON.stringify(v))}</code>`).join("")}</div>` : ""}
          ${ev.error ? `<p class="lk-err">${esc(ev.error)}</p>` : `<table class="leaves">${rows.map(([p, v], j) => `<tr data-path="${esc(p)}"${j >= SHOW ? ' class="extra"' : ""}><td>${esc(p)}</td><td>${leafValue(v)}</td></tr>`).join("")}</table>${rows.length > SHOW ? `<button class="lk-more" type="button">Vis alle ${rows.length}</button>` : ""}`}
        </article>`;
      })
      .join("");
  }

  // Hovering a number lights up the lookup and the value it came from.
  function bindRefs(answerEl, lookupsEl) {
    const holder = answerEl.querySelector("[data-spor]");
    if (!holder) return;
    const spans = JSON.parse(holder.getAttribute("data-spor"));
    const clear = () => {
      $$(".lk.hit, .leaves tr.hit, .ref.on", document).forEach((x) => x.classList.remove("hit", "on"));
    };
    const light = (ref, scroll) => {
      clear();
      const sp = spans[+ref.dataset.ref];
      ref.classList.add("on");
      let first = null;
      for (const [i, path] of sp.treff) {
        const c = lookupsEl.querySelector(`[data-lk="${i}"]`);
        if (!c) continue;
        c.classList.add("hit");
        first ||= c;
        $$("tr[data-path]", c).forEach((tr) => tr.dataset.path === path && tr.classList.add("hit"));
      }
      if (first && scroll) first.scrollIntoView({ block: "nearest", behavior: "smooth" });
    };
    $$(".ref[data-ref]", answerEl).forEach((ref) => {
      ref.addEventListener("pointerenter", () => light(ref, true));
      ref.addEventListener("focus", () => light(ref, true));
      ref.addEventListener("click", () => light(ref, true));
      ref.addEventListener("pointerleave", clear);
      ref.addEventListener("blur", clear);
    });
  }
  document.addEventListener("click", (e) => {
    const more = e.target.closest(".lk-more");
    if (more) {
      const c = more.closest(".lk");
      c.classList.toggle("all");
      more.textContent = c.classList.contains("all") ? "Vis færre" : `Vis alle ${$$("tr", c).length}`;
    }
  });

  // ---------- views: companies ----------
  const COLS = [
    { k: "navn", t: "Selskap" },
    { k: "sektor", t: "Bransje" },
    { k: "valuta", t: "Valuta" },
    { k: "aar", t: "Siste år", r: true },
    { k: "inntekter", t: "Driftsinntekter, mill. NOK", r: true },
    { k: "margin", t: "Driftsmargin", r: true },
    { k: "ek", t: "EK-andel", r: true },
  ];
  function companyRow(c) {
    const ys = yearsOf(c), e = c.år[ys.slice(-1)[0]];
    return { c, navn: nice(c.navn), sektor: c.sektor, valuta: e.valuta, aar: ys.slice(-1)[0], inntekter: amount(e, "driftsinntekter", true), margin: ratioOf(e, "driftsmargin"), ek: ratioOf(e, "egenkapitalandel") };
  }
  function viewCompanies(q) {
    const st = { q: q.get("q") || "", sektor: q.get("sektor") || "", sort: q.get("sort") || "inntekter", dir: q.get("dir") || "desc" };
    const all = D.selskaper.map(companyRow);
    page(
      head("Utforsk", "Selskaper", `${D.meta.selskaper} selskaper med årsrapport i ESEF-format. Driftsinntekter er i millioner kroner, regnet om med Norges Banks snittkurs der rapporten er i annen valuta.`) +
        `<section class="card">
          <div class="toolbar">
            <input class="input" id="co-q" type="search" placeholder="Søk etter navn …" value="${esc(st.q)}" aria-label="Søk etter selskap">
            <select class="input" id="co-sektor" aria-label="Bransje"><option value="">Alle bransjer</option>${D.meta.sektorer.map((s) => `<option ${s === st.sektor ? "selected" : ""}>${esc(s)}</option>`).join("")}</select>
            <span class="muted small" id="co-count"></span>
          </div>
          <div class="table-wrap"><table class="data"><thead><tr>${COLS.map((c) => `<th class="${c.r ? "r" : ""}"${st.sort === c.k ? ` aria-sort="${st.dir === "asc" ? "ascending" : "descending"}"` : ""}><button type="button" data-sort="${c.k}">${c.t}${st.sort === c.k ? (st.dir === "asc" ? " ↑" : " ↓") : ""}</button></th>`).join("")}</tr></thead><tbody id="co-body"></tbody></table></div>
        </section>`,
    );
    const fill = () => {
      const t = st.q.trim().toLowerCase();
      const rows = all.filter((r) => (!t || r.c.navn.toLowerCase().includes(t)) && (!st.sektor || r.sektor === st.sektor));
      const dir = st.dir === "asc" ? 1 : -1;
      rows.sort((a, b) => {
        const x = a[st.sort], y = b[st.sort];
        if (x == null) return 1;
        if (y == null) return -1;
        return (typeof x === "string" ? x.localeCompare(y, "nb") : x - y) * dir;
      });
      $("#co-count").textContent = `${rows.length} selskaper`;
      $("#co-body").innerHTML = rows
        .map(
          (r) => `<tr class="link" data-href="#/selskap/${encodeURIComponent(r.c.id)}"><td class="name-cell">${companyLink(r.c)}</td><td>${esc(r.sektor)}</td><td class="mono">${esc(r.valuta)}</td><td class="r num">${r.aar}</td><td class="r num">${mill(r.inntekter)}</td><td class="r num">${pct(r.margin)}</td><td class="r num">${pct(r.ek)}</td></tr>`,
        )
        .join("") || '<tr><td colspan="7" class="muted">Ingen treff.</td></tr>';
      quietly("selskaper", st);
    };
    $("#co-q").addEventListener("input", (e) => { st.q = e.target.value; fill(); });
    $("#co-sektor").addEventListener("change", (e) => { st.sektor = e.target.value; fill(); });
    $$("[data-sort]").forEach((b) =>
      b.addEventListener("click", () => {
        const k = b.dataset.sort;
        go("selskaper", { ...st, sort: k, dir: st.sort === k && st.dir === "desc" ? "asc" : k === "navn" || k === "sektor" || k === "valuta" ? "asc" : "desc" }, true);
      }),
    );
    $("#co-body").addEventListener("click", (e) => {
      const tr = e.target.closest("tr[data-href]");
      if (tr && !e.target.closest("a")) location.hash = tr.dataset.href;
    });
    fill();
  }

  // ---------- views: one company ----------
  function delta(a, b, kind) {
    if (!ok(a) || !ok(b)) return "";
    if (kind === "pp") {
      const d = 100 * (b - a);
      return `<span class="delta ${d >= 0 ? "up" : "down"}">${d >= 0 ? "+" : ""}${nf(d, 1)} pp</span>`;
    }
    if (a <= 0) return "";
    const d = b / a - 1;
    return `<span class="delta ${d >= 0 ? "up" : "down"}">${d >= 0 ? "▲" : "▼"} ${nf(Math.abs(100 * d), 0)} %</span>`;
  }

  function viewCompany(q, id) {
    const c = D.byId.get(id);
    if (!c) return viewMissing();
    const ys = yearsOf(c);
    const currencies = new Set(ys.map((y) => c.år[y].valuta));
    const foreign = [...currencies].some((v) => v !== "NOK");
    const nok = foreign && (q.get("valuta") === "nok" || currencies.size > 1);
    const cur = (e) => (nok ? "NOK" : e.valuta);
    const last = c.år[ys.slice(-1)[0]], prev = ys.length > 1 ? c.år[ys.slice(-2)[0]] : null;
    const same = prev && (nok || prev.valuta === last.valuta);
    // Some report no operating profit under a standard concept (Mowi); start with a ratio that has numbers.
    const firstWithData = D.meta.nokkeltall.map((r) => r.key).find((k) => ys.some((y) => ok(ratioOf(c.år[y], k)))) || "driftsmargin";
    const m = isRatio(q.get("m")) ? q.get("m") : firstWithData;
    const short = D.shortByLei.get(c.id);
    const shortNow = short?.historikk.slice(-1)[0]?.[1] || 0;
    const money = (key, label) => {
      const v = amount(last, key, nok);
      return kpi(label, ok(v) ? mill(v) : "–", ok(v) ? `mill. ${cur(last)} ${ys.slice(-1)[0]}${same ? delta(amount(prev, key, nok), v) : ""}` : esc(D.item[key]?.merk || "Ikke oppgitt i årsrapporten."));
    };
    const share = (key, v) => (key === "egenkapitalandel" && ok(v) && v >= 0 && v <= 1 ? v : null);
    const ratioK = (key, label) => kpi(label, fmtRatio(key, ratioOf(last, key)), `${ys.slice(-1)[0]}${prev ? delta(ratioOf(prev, key), ratioOf(last, key), "pp") : ""}`, share(key, ratioOf(last, key)));
    const curSeg = foreign && currencies.size === 1
      ? `<div class="seg" role="group" aria-label="Valuta"><a href="${href(`selskap/${encodeURIComponent(c.id)}`, { m })}" aria-current="${!nok}">${esc(last.valuta)}</a><a href="${href(`selskap/${encodeURIComponent(c.id)}`, { m, valuta: "nok" })}" aria-current="${nok}">NOK</a></div>`
      : "";
    const actions = `<div class="toolbar" style="margin:0">${curSeg}<a class="btn" href="${href("sammenlign", { c: c.id, m })}">Sammenlign</a>${LIVE && LIVE.modeller.length ? `<a class="btn primary" href="${href("spor", { q: `Hvordan har driftsmarginen til ${nice(c.navn)} utviklet seg?` })}">Spør agenten</a>` : ""}</div>`;
    const yl = ys.slice(-1)[0], yp = ys.slice(-2)[0];
    function revenueFinding() {
      const a = amount(prev, "driftsinntekter", nok), v = amount(last, "driftsinntekter", nok);
      if (!ok(v)) return "";
      const d = same && ok(a) && a > 0 ? v / a - 1 : null;
      return `Driftsinntekter ${mill(v)} mill. ${cur(last)} i ${yl}${d != null ? `, ${d >= 0 ? "opp" : "ned"} ${nf(Math.abs(100 * d), 0)} % fra ${yp}` : ""}.`;
    }
    function ratioFinding() {
      const v = ratioOf(last, m), md = D.bransjer[m]?.[c.sektor]?.[yl]?.median;
      if (!ok(v)) return "";
      return `${esc(D.ratio[m].tekst)} ${fmtRatio(m, v)} i ${yl}${ok(md) ? `, mot median ${fmtRatio(m, md)} i ${esc(c.sektor.toLowerCase())}` : ""}.`;
    }
    const sectorWhy = c.sektorkilde === "nace"
      ? `Bransje fra næringskoden i Brønnøysundregistrene: <span class="mono">${esc(c.nace)}</span> ${esc(c.nace_tekst || "")}.`
      : `Bransje satt av en lokal språkmodell (qwen3:14b) fra selskapets egen beskrivelse, fordi næringskoden ikke sier nok: «${esc(c.begrunnelse || "")}»`;

    const tableRows = D.meta.poster
      .filter((p) => ys.some((y) => ok(amount(c.år[y], p.key, nok))))
      .map((p) => `<tr><td>${esc(p.tekst)}${p.key === "eps" ? ' <span class="muted">(per aksje)</span>' : ""}</td>${ys.map((y) => `<td class="r num">${p.key === "eps" ? nf(amount(c.år[y], "eps"), 2) : mill(amount(c.år[y], p.key, nok))}</td>`).join("")}</tr>`)
      .join("");
    const ratioRows = D.meta.nokkeltall
      .map((r) => `<tr><td>${esc(r.tekst)}</td>${ys.map((y) => `<td class="r num">${fmtRatio(r.key, ratioOf(c.år[y], r.key))}</td>`).join("")}</tr>`)
      .join("");

    page(
      head(
        c.sektor,
        esc(nice(c.navn)),
        "",
        actions,
        `<span class="chips"><a class="chip accent" href="${href("bransjer", { sektor: c.sektor })}">${esc(c.sektor)}</a><span class="chip">${esc(c.land)}</span><span class="chip mono">${[...currencies].join(" / ")}</span>${shortNow ? `<a class="chip warn" href="${href("short", { aksje: short.isin })}">shortet ${nf(shortNow, 2)} %</a>` : ""}<span class="chip mono" data-tip="Legal Entity Identifier">LEI ${esc(c.id)}</span>${c.orgnr ? `<span class="chip mono">org.nr. ${esc(c.orgnr)}</span>` : ""}</span>`,
      ) +
        `<section class="kpis">${money("driftsinntekter", "Driftsinntekter")}${money("driftsresultat", "Driftsresultat")}${money("aarsresultat", "Årsresultat")}${ratioK("driftsmargin", "Driftsmargin")}${ratioK("egenkapitalandel", "Egenkapitalandel")}</section>
        <div class="grid g2">
          ${card("Resultat år for år", `Millioner ${nok ? "NOK" : esc(last.valuta)}${nok && foreign ? ", resultat regnet om med årets snittkurs" : ""}.`, '<div class="chart" id="ch-result"></div>', "", revenueFinding())}
          ${card("Nøkkeltall", `Selskapet mot medianen i ${esc(c.sektor.toLowerCase())}.`, `<div class="seg" role="group" aria-label="Nøkkeltall" style="margin-bottom:8px">${D.meta.nokkeltall.map((r) => `<a href="${href(`selskap/${encodeURIComponent(c.id)}`, { m: r.key, valuta: nok && currencies.size === 1 ? "nok" : "" })}" aria-current="${r.key === m}">${esc(r.tekst.replace("Kontantstrøm fra drift / årsresultat", "Kontant/resultat"))}</a>`).join("")}</div><div class="chart" id="ch-ratio"></div>`, "", ratioFinding())}
        </div>
        ${card("Alle tall", `Millioner ${nok ? "NOK" : esc(last.valuta)}, resultat per aksje i ${esc(last.valuta)}. Lenkene går til årsrapporten tallet er lest fra.`, `<div class="table-wrap"><table class="data"><thead><tr><th>Post</th>${ys.map((y) => `<th class="r">${y} <a href="${esc(c.år[y].kilde)}" target="_blank" rel="noopener noreferrer" title="Årsrapporten for ${y}">↗</a></th>`).join("")}</tr></thead><tbody>${tableRows}<tr><th colspan="${ys.length + 1}" style="padding-top:18px">Nøkkeltall</th></tr>${ratioRows}</tbody></table></div>`)}
        <div class="grid ${short ? "g2" : ""}">
          ${short ? card("Short", `Sum av offentlige posisjoner, Finanstilsynet. Sist ${date(short.historikk.slice(-1)[0][0])}: <b class="num">${nf(shortNow, 2)} %</b>.`, `<div class="chart short" id="ch-short"></div>${short.aktive.length ? `<table class="data"><thead><tr><th>Hvem</th><th class="r">Andel</th><th class="r">Dato</th></tr></thead><tbody>${short.aktive.map((p) => `<tr><td>${esc(nice(p.hvem))}</td><td class="r num">${nf(p.andel, 2)} %</td><td class="r num">${esc(p.dato)}</td></tr>`).join("")}</tbody></table>` : '<p class="muted small">Ingen aktive posisjoner over 0,5 % nå.</p>'}`) : ""}
          ${card("Om selskapet", sectorWhy, c.beskrivelse ? `<details class="more"><summary>Selskapets egen beskrivelse fra årsrapporten</summary><p class="desc">${esc(c.beskrivelse)}</p></details>` : '<p class="muted small">Årsrapporten har ingen beskrivelse vi kunne lese.</p>')}
        </div>`,
    );

    const b = base();
    const x = ys.map(String);
    const keys = [["driftsinntekter", "Driftsinntekter"], ["driftsresultat", "Driftsresultat"], ["aarsresultat", "Årsresultat"]];
    chart($("#ch-result"), {
      ...b,
      tooltip: { ...b.tooltip, valueFormatter: (v) => (ok(v) ? mill(v) : "–") },
      xAxis: { ...b.xAxis, data: x },
      yAxis: { ...b.yAxis, axisLabel: { ...b.yAxis.axisLabel, formatter: (v) => nf(v, 0) } },
      series: keys.map(([k, name], i) => ({ name, type: "bar", barMaxWidth: 22, barGap: "20%", itemStyle: { borderRadius: [4, 4, 0, 0], color: solidFade(series()[i]) }, data: ys.map((y) => amount(c.år[y], k, nok)) })),
    });
    const unit = D.ratio[m].enhet;
    const fmtAxis = (v) => (unit === "%" ? nf(v, 0) + " %" : nf(v, 1));
    const med = D.bransjer[m]?.[c.sektor] || {};
    chart($("#ch-ratio"), {
      ...b,
      color: [cssv("--s1"), cssv("--s-neutral")],
      tooltip: { ...b.tooltip, valueFormatter: (v) => (ok(v) ? (unit === "%" ? nf(v, 1) + " %" : nf(v, 2)) : "–") },
      xAxis: { ...b.xAxis, data: x, boundaryGap: false },
      yAxis: { ...b.yAxis, scale: true, axisLabel: { ...b.yAxis.axisLabel, formatter: fmtAxis } },
      series: [
        { name: nice(c.navn), type: "line", symbol: "circle", symbolSize: 8, lineStyle: { width: 2.5, ...glow(cssv("--s1")) }, areaStyle: { color: fade(cssv("--s1"), 0.22), origin: "start" }, data: ys.map((y) => shown(m, ratioOf(c.år[y], m))), connectNulls: false },
        { name: `Median ${c.sektor.toLowerCase()}`, type: "line", symbol: "rect", symbolSize: 7, lineStyle: { width: 2, type: "dashed" }, data: ys.map((y) => shown(m, med[y]?.median)) },
      ],
    });
    if (short) shortChart($("#ch-short"), short);
  }

  function shortChart(el, s) {
    const b = base();
    chart(el, {
      ...b,
      grid: { ...b.grid, top: 12 },
      legend: { show: false },
      tooltip: { ...b.tooltip, valueFormatter: (v) => nf(v, 2) + " %" },
      xAxis: { ...b.xAxis, type: "time", splitNumber: 4, axisLabel: { ...b.xAxis.axisLabel, hideOverlap: true, formatter: (v) => new Intl.DateTimeFormat("nb-NO", { month: "short", year: "2-digit" }).format(v) } },
      yAxis: { ...b.yAxis, axisLabel: { ...b.yAxis.axisLabel, formatter: (v) => nf(v, 1) + " %" } },
      series: [{ name: "Shortet", type: "line", step: "end", symbol: "none", lineStyle: { width: 2, color: cssv("--s1"), ...glow(cssv("--s1")) }, areaStyle: { color: fade(cssv("--s1"), 0.35) }, data: s.historikk.map(([d, v]) => [d, v]) }],
    });
  }

  // ---------- views: sectors ----------
  const DIVERGING = new Set(["driftsmargin", "resultatmargin", "egenkapitalavkastning"]);
  function viewSectors(q) {
    const m = isRatio(q.get("m")) ? q.get("m") : "driftsmargin";
    const med = D.bransjer[m] || {};
    const unit = D.ratio[m].enhet;
    const mean = (s) => { const v = Object.values(med[s]).map((c) => c.median); return v.reduce((a, b) => a + b, 0) / v.length; };
    const sectors = Object.keys(med).sort((a, b) => mean(b) - mean(a));
    const all = sectors.flatMap((s) => Object.values(med[s]).map((c) => c.median)).sort((a, b) => a - b);
    const cuts = [1, 2, 3, 4, 5].map((i) => all[Math.floor((i * all.length) / 6)]);
    const cls = (v) => {
      if (DIVERGING.has(m)) {
        const p = 100 * v;
        for (const [lim, c] of [[-10, "d3"], [-3, "d2"], [0, "d1"], [3, "d0"], [10, "d-1"], [20, "d-2"]]) if (p < lim) return c;
        return "d-3";
      }
      const i = cuts.findIndex((c) => v < c);
      return "q" + (i < 0 ? 5 : i);
    };
    const val = (v) => (unit === "%" ? nf(100 * v, 1) : nf(v, 2));
    const full = (v) => (unit === "%" ? pct(v) : nf(v, 2));
    let selS = q.get("sektor"), selY = q.get("år");
    if (selS && !med[selS]) selS = null;
    if (selS && !(selY && med[selS][selY])) selY = Object.keys(med[selS]).sort().slice(-1)[0];

    const legend = DIVERGING.has(m)
      ? `<div class="legend"><span>Underskudd</span><span class="ramp">${["d3", "d2", "d1", "d0", "d-1", "d-2", "d-3"].map((c) => `<span class="${c}"></span>`).join("")}</span><span>Overskudd</span><span class="muted">Grensene: −10, −3, 0, 3, 10 og 20 %</span></div>`
      : `<div class="legend"><span>Lavere</span><span class="ramp">${["q0", "q1", "q2", "q3", "q4", "q5"].map((c) => `<span class="${c}"></span>`).join("")}</span><span>Høyere</span><span class="muted">Seks like store grupper av cellene</span></div>`;
    const s = D.ki.sektor;
    function heatFinding() {
      const y = String(D.years.slice().reverse().find((y) => sectors.filter((x) => med[x][y]).length >= 6));
      const best = sectors.filter((x) => med[x][y]).sort((a, b) => med[b][y].median - med[a][y].median)[0];
      return best ? `Høyest i ${y}: ${esc(best)}, ${full(med[best][y].median)}.` : "";
    }
    page(
      head("Utforsk", "Bransjer", `Median ${esc(D.ratio[m].tekst.toLowerCase())} per bransje og år. Medianen, fordi noen få små selskaper har ekstreme verdier. En bransje må ha minst tre selskaper med tall det året. Klikk en rute for å se selskapene bak.`,
        `<div class="seg" role="group" aria-label="Nøkkeltall">${D.meta.nokkeltall.map((r) => `<a href="${href("bransjer", { m: r.key, sektor: selS, år: selY })}" aria-current="${r.key === m}">${esc(r.tekst.replace("Kontantstrøm fra drift / årsresultat", "Kontant/resultat"))}</a>`).join("")}</div>`) +
        `<div class="grid g-side">
          <section class="card"><div class="card-head"><div><p class="kicker">Median ${esc(D.ratio[m].tekst.toLowerCase())} per bransje og år</p><h2 class="find">${heatFinding()}</h2></div></div><div class="table-wrap"><table class="heat"><thead><tr><th></th>${D.years.map((y) => `<th>${y}</th>`).join("")}</tr></thead><tbody>
            ${sectors.map((sec) => `<tr><th>${esc(sec)} <span class="muted">(${Math.max(...Object.values(med[sec]).map((c) => c.n))})</span></th>${D.years.map((y) => {
              const cell = med[sec][y];
              if (!cell) return '<td class="empty">–</td>';
              return `<td class="${cls(cell.median)}${sec === selS && String(y) === selY ? " sel" : ""}" tabindex="0" role="button" data-s="${esc(sec)}" data-y="${y}" data-tip-v="${full(cell.median)}" data-tip="${esc(sec)} ${y}: median av ${cell.n} selskaper. Klikk for å se dem.">${val(cell.median)}</td>`;
            }).join("")}</tr>`).join("")}
          </tbody></table></div>${legend}</section>
          <section class="card side-sticky" id="sec-detail"></section>
        </div>
        ${info(`<h2 style="margin:18px 0 10px">Slik leser du tabellen</h2><p class="note"><b>Eiendom</b> ser rart ut, men er riktig lest: eiendomsselskaper fører verdiendringen på eiendommene i driftsresultatet. I 2021, med lav rente, steg verdiene, og flere hadde driftsresultat på flere ganger leieinntektene. I 2022 steg renten, og verdifallet trakk medianen under null. <b>Bank og finans</b> har lav egenkapitalandel, slik det skal være: en bank låner ut innskuddene. Banker og forsikringsselskaper oppgir ofte ikke driftsinntekter, så marginene deres bygger på få selskaper.</p><p class="note">Bransjen kommer fra næringskoden i Brønnøysundregistrene der den er entydig, ellers fra en lokal språkmodell som leste selskapets egen beskrivelse (${s.fra_modell} av ${s.alle} selskaper). Se <a href="#/ki">KI-kontroll</a> for hvor mye den kan stoles på.</p>`) && ""}`,
    );
    const detail = (sec, y) => {
      const el = $("#sec-detail");
      if (!sec) {
        el.innerHTML = '<div class="card-head"><div><h2>Velg en rute</h2><p>Selskapene bak medianen vises her.</p></div></div><div class="empty">Klikk en rute i tabellen.</div>';
        return;
      }
      const rows = D.selskaper
        .filter((c) => c.sektor === sec && ok(ratioOf(c.år[y], m)))
        .map((c) => ({ c, v: ratioOf(c.år[y], m) }))
        .sort((a, b) => b.v - a.v);
      const cell = med[sec][y];
      el.innerHTML = `<div class="card-head"><div><h2>${esc(sec)} ${y}</h2><p>Median ${full(cell.median)} av ${cell.n} selskaper.</p></div></div>
        <table class="data"><tbody>${rows.map((r) => `<tr><td class="name-cell">${companyLink(r.c)}</td><td class="r num">${full(r.v)}</td></tr>`).join("")}</tbody></table>`;
    };
    detail(selS, selY);
    $$("td[data-s]").forEach((td) => {
      const pickCell = () => {
        $$("td.sel").forEach((x) => x.classList.remove("sel"));
        td.classList.add("sel");
        detail(td.dataset.s, td.dataset.y);
        quietly("bransjer", { m, sektor: td.dataset.s, år: td.dataset.y });
      };
      td.addEventListener("click", pickCell);
      td.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          pickCell();
        }
      });
    });
  }

  // Who shorts what: actors and stocks as nodes, every public position as a line.
  function network(el) {
    const stocks = D.short.aksjer.filter((s) => s.aktive?.length);
    const holders = new Map();
    const links = [];
    for (const s of stocks)
      for (const p of s.aktive) {
        const h = holders.get(p.hvem) || { n: 0, sum: 0 };
        h.n++; h.sum += p.andel;
        holders.set(p.hvem, h);
        links.push({ source: "h:" + p.hvem, target: "a:" + s.isin, value: p.andel, lineStyle: { width: 0.6 + 0.6 * p.andel } });
      }
    const sc = cssv("--s1"), hc = cssv("--s4");
    // Names only on the largest nodes; the rest show theirs on hover.
    const topStocks = new Set(stocks.slice().sort((a, b) => (b.historikk.slice(-1)[0]?.[1] || 0) - (a.historikk.slice(-1)[0]?.[1] || 0)).slice(0, 5).map((s) => s.isin));
    const topHolders = new Set([...holders].sort((a, b) => b[1].n - a[1].n).slice(0, 3).map(([h]) => h));
    const nodes = [
      ...stocks.map((s) => { const v = s.historikk.slice(-1)[0]?.[1] || 0; return { id: "a:" + s.isin, isin: s.isin, name: nice(s.navn), category: 0, symbolSize: 9 + 3.4 * v, total: v, cnt: s.aktive.length, label: { show: topStocks.has(s.isin) }, itemStyle: { ...glow(sc) } }; }),
      ...[...holders].map(([h, x]) => ({ id: "h:" + h, name: nice(h), category: 1, symbol: "diamond", symbolSize: 8 + 3 * x.n, cnt: x.n, sum: x.sum, label: { show: topHolders.has(h) }, itemStyle: { ...glow(hc) } })),
    ];
    const b = base();
    delete b.xAxis;
    delete b.yAxis;
    const ch = chart(el, {
      ...b,
      animationDurationUpdate: 0,
      legend: { ...b.legend, data: ["Aksje", "Aktør"] },
      tooltip: { ...b.tooltip, trigger: "item", formatter: (p) => {
        if (p.dataType === "edge") return `${esc(nodes.find((n) => n.id === p.data.source)?.name)} → ${esc(nodes.find((n) => n.id === p.data.target)?.name)}<br><b>${nf(p.data.value, 2)} %</b>`;
        const d = p.data;
        return d.category === 0 ? `<b>${esc(d.name)}</b><br>Shortet ${nf(d.total, 2)} % i alt · ${d.cnt} ${d.cnt === 1 ? "aktør" : "aktører"} over 0,5 %` : `<b>${esc(d.name)}</b><br>Posisjon i ${d.cnt} ${d.cnt === 1 ? "aksje" : "aksjer"}`;
      } },
      series: [{
        type: "graph", layout: "force", roam: "move", draggable: true,
        categories: [{ name: "Aksje", itemStyle: { color: sc } }, { name: "Aktør", itemStyle: { color: hc } }],
        data: nodes, links,
        force: { repulsion: 120, edgeLength: [30, 95], gravity: 0.17, layoutAnimation: !STILL, friction: 0.15 },
        labelLayout: { hideOverlap: true },
        label: { position: "right", color: cssv("--text-2"), fontSize: 11 },
        lineStyle: { color: "source", opacity: 0.4, curveness: 0.12 },
        emphasis: { focus: "adjacency", label: { show: true, color: cssv("--text") }, lineStyle: { opacity: 0.9 } },
        itemStyle: { borderColor: cssv("--bg"), borderWidth: 1 },
      }],
    });
    ch?.on("click", (p) => p.dataType === "node" && p.data.isin && go("short", { aksje: p.data.isin }, true));
  }

  // ---------- views: short ----------
  function viewShort(q) {
    const list = D.shortNow;
    const sel = D.short.aksjer.find((s) => s.isin === q.get("aksje")) || list[0];
    const max = list[0]?.historikk.slice(-1)[0][1] || 1;
    const cmp = D.short.sammenligning;
    const NAMES = {
      egenkapitalandel: ["Egenkapitalandel", (v) => pct(v)],
      driftsmargin: ["Driftsmargin", (v) => pct(v)],
      driftsinntekter_mrd_nok: ["Driftsinntekter, mrd. NOK", (v) => nf(v, 1)],
      vekst: ["Vekst i driftsinntekter siste år", (v) => pct(v)],
    };
    const tests = Object.keys(cmp.metrics).length;
    const limit = 0.05 / tests;
    const holders = D.short.holdere;
    const hmax = holders[0]?.[1] || 1;
    const company = sel?.lei ? D.byId.get(sel.lei) : null;
    page(
      head("Utforsk", "Short", `Finanstilsynet publiserer alle shortposisjoner på 0,5 % av aksjene eller mer. ${list.length} aksjer har minst én slik posisjon ${date(D.short.oppdatert)}.`) +
        `<div class="grid g-side">
          ${card("Mest shortet nå", "Sum av offentlige posisjoner per aksje. Klikk for historikk.", `<div class="bars scroll">${list.map((s) => `<button class="bar-row" type="button" data-isin="${esc(s.isin)}" aria-current="${s === sel}"><span class="lbl">${esc(nice(s.navn))}</span><span class="bar-track"><span class="bar-fill" style="width:${(100 * s.historikk.slice(-1)[0][1]) / max}%"></span></span><span class="val">${nf(s.historikk.slice(-1)[0][1], 2)} %</span></button>`).join("")}</div>`, "", list[0] ? `${esc(nice(list[0].navn))} er mest shortet: ${nf(list[0].historikk.slice(-1)[0][1], 2)} %.` : "")}
          <section class="card side-sticky">
            ${sel ? `<div class="card-head"><div><h2>${esc(nice(sel.navn))}</h2><p>${company ? `${companyLink(company)} · ${esc(company.sektor)}` : "Ingen årsrapport i dataene"} · <span class="mono">${esc(sel.isin)}</span></p></div><span class="chip warn num">${nf(sel.historikk.slice(-1)[0]?.[1] || 0, 2)} %</span></div>
            <div class="chart short" id="ch-short"></div>
            ${sel.aktive.length ? `<table class="data"><thead><tr><th>Hvem</th><th class="r">Andel</th><th class="r">Dato</th></tr></thead><tbody>${sel.aktive.slice().sort((a, b) => b.andel - a.andel).map((p) => `<tr><td>${esc(nice(p.hvem))}</td><td class="r num">${nf(p.andel, 2)} %</td><td class="r num">${esc(p.dato)}</td></tr>`).join("")}</tbody></table>` : '<p class="muted small">Ingen aktive posisjoner nå.</p>'}` : ""}
          </section>
        </div>
        ${card("Hvem shorter hva", `Aktørene (ruter) og aksjene (sirkler) med minst én offentlig posisjon nå, en linje per posisjon. Større node: flere posisjoner eller høyere sum. Hold musen over for å se forbindelsene, dra for å flytte.`, '<div class="chart net" id="ch-net" role="img" aria-label="Nettverk av aktører og aksjene de shorter"></div>')}
        <div class="grid g2">
          ${card("Hva skiller de shortede selskapene fra resten?", `Siste årsrapport (fra 2024 eller senere) for ${cmp.shorted} selskaper som er shortet nå, mot ${cmp.never} som ikke har vært i registeret de siste to årene. Medianer.`, `<div class="table-wrap"><table class="data"><thead><tr><th>Tall</th><th class="r">Shortet nå</th><th class="r">Aldri i registeret</th><th class="r">p</th></tr></thead><tbody>${Object.entries(cmp.metrics).map(([k, v]) => `<tr><td>${NAMES[k]?.[0] || esc(k)}</td><td class="r num">${NAMES[k][1](v.shorted)}</td><td class="r num">${NAMES[k][1](v.never)}</td><td class="r num">${nf(v.p, 3)}${v.p < limit ? ' <span class="chip good">tydelig</span>' : ""}</td></tr>`).join("")}</tbody></table></div>
            <p class="note">p-verdien er fra en permutasjonstest med 10 000 omstokkinger: hvor ofte en tilfeldig deling gir minst like stor forskjell. Med ${tests} tester er bare p under ${nf(limit, 4)} tydelig (Bonferroni). Den tydeligste forskjellen er størrelse, men heller ikke den klarer kravet. Det passer med at short krever aksjer å låne, og det finnes mest i store, likvide selskaper. Tabellen beskriver; den sier ikke at tallene er grunnen til shorten, og ingenting om kursen etterpå (vi har ikke kurser).</p>`)}
          ${card("Hvem shorter mest?", "Antall aksjer hver aktør har en offentlig posisjon i nå.", `<div class="bars">${holders.map(([h, n]) => `<div class="bar-row"><span class="lbl">${esc(nice(h))}</span><span class="bar-track"><span class="bar-fill" style="width:${(100 * n) / hmax}%"></span></span><span class="val">${n}</span></div>`).join("")}</div><p class="note">Alle som har en offentlig posisjon, er selskaper, ikke privatpersoner.</p>`)}
        </div>`,
    );
    if (sel) shortChart($("#ch-short"), sel);
    network($("#ch-net"));
    $$("[data-isin]").forEach((b) => b.addEventListener("click", () => go("short", { aksje: b.dataset.isin }, true)));
  }

  // ---------- views: compare ----------
  // Salmon farmers, but only those with an operating margin to draw (Mowi and Grieg tag none).
  const DEFAULT_COMPARE = ["MOWI ASA", "SALMAR ASA", "LERØY SEAFOOD GROUP ASA", "P/F BAKKAFROST", "AUSTEVOLL SEAFOOD ASA", "GRIEG SEAFOOD ASA"];
  function viewCompare(q) {
    let ids = (q.get("c") || "").split(",").filter((id) => D.byId.has(id)).slice(0, 4);
    const m = isRatio(q.get("m")) || D.item[q.get("m")] ? q.get("m") : "driftsmargin";
    if (!q.get("c"))
      ids = DEFAULT_COMPARE.map((n) => D.selskaper.find((c) => c.navn === n))
        .filter((c) => c && Object.values(c.år).filter((e) => ok(ratioOf(e, m))).length >= 3)
        .slice(0, 4).map((c) => c.id);
    const cos = ids.map((id) => D.byId.get(id));
    const colors = series();
    const ratio = isRatio(m);
    const unitText = ratio ? (D.ratio[m].enhet === "%" ? "prosent" : "ganger") : "millioner NOK, regnet om med Norges Banks kurs";
    const label = ratio ? D.ratio[m].tekst : D.item[m].tekst;
    const valOf = (c, y) => (ratio ? ratioOf(c.år[y], m) : amount(c.år[y], m, true));
    const fmt = (v) => (ratio ? fmtRatio(m, v) : mill(v));
    page(
      head("Utforsk", "Sammenlign", "Inntil fire selskaper side om side, år for år. Beløp er regnet om til kroner, så selskaper som rapporterer i ulik valuta kan sammenlignes.") +
        `<section class="card">
          <div class="toolbar">
            <div class="suggest" style="flex:1;min-width:220px;max-width:340px"><input class="input" id="cmp-add" type="search" placeholder="${ids.length >= 4 ? "Fjern et selskap for å legge til" : "Legg til selskap …"}" ${ids.length >= 4 ? "disabled" : ""} autocomplete="off" aria-label="Legg til selskap"><ul id="cmp-sug" role="listbox" hidden></ul></div>
            <select class="input" id="cmp-m" aria-label="Tall">
              <optgroup label="Nøkkeltall">${D.meta.nokkeltall.map((r) => `<option value="${r.key}" ${r.key === m ? "selected" : ""}>${esc(r.tekst)}</option>`).join("")}</optgroup>
              <optgroup label="Beløp i mill. NOK">${D.meta.poster.filter((p) => p.key !== "eps").map((p) => `<option value="${p.key}" ${p.key === m ? "selected" : ""}>${esc(p.tekst)}</option>`).join("")}</optgroup>
            </select>
          </div>
          <div class="chips" style="margin-bottom:8px">${cos.map((c, i) => `<span class="chip"><span class="swatch" style="background:${colors[i]}"></span>${esc(nice(c.navn))}<button type="button" class="lk-more" data-remove="${esc(c.id)}" aria-label="Fjern ${esc(nice(c.navn))}" style="margin:0 0 0 4px">✕</button></span>`).join("")}</div>
          ${cos.length ? `<h2 style="margin-top:14px">${esc(label)}</h2><p class="muted small" style="margin:0">${unitText}</p><div class="chart tall" id="ch-cmp"></div>` : '<div class="empty">Legg til et selskap for å begynne.</div>'}
        </section>
        ${cos.length ? card("Tallene", "", `<div class="table-wrap"><table class="data"><thead><tr><th>Selskap</th>${D.years.map((y) => `<th class="r">${y}</th>`).join("")}</tr></thead><tbody>${cos.map((c, i) => `<tr><td class="name-cell"><span class="swatch" style="display:inline-block;margin-right:8px;background:${colors[i]}"></span>${companyLink(c)}</td>${D.years.map((y) => `<td class="r num">${fmt(valOf(c, y))}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`) : ""}`,
    );
    if (cos.length) {
      const b = base();
      const unit = ratio ? D.ratio[m].enhet : "mill";
      chart($("#ch-cmp"), {
        ...b,
        tooltip: { ...b.tooltip, valueFormatter: (v) => (!ok(v) ? "–" : unit === "%" ? nf(v, 1) + " %" : unit === "x" ? nf(v, 2) : mill(v)) },
        xAxis: { ...b.xAxis, data: D.years.map(String), boundaryGap: false },
        yAxis: { ...b.yAxis, scale: ratio, axisLabel: { ...b.yAxis.axisLabel, formatter: (v) => (unit === "%" ? nf(v, 0) + " %" : nf(v, unit === "x" ? 1 : 0)) } },
        series: cos.map((c, i) => ({ name: nice(c.navn), type: "line", symbol: SYMBOLS[i], symbolSize: 9, lineStyle: { width: 2.5, ...glow(colors[i]) }, itemStyle: { borderColor: cssv("--bg"), borderWidth: 1.5 }, data: D.years.map((y) => shown(m, valOf(c, y))) })),
      });
    }
    $("#cmp-m").addEventListener("change", (e) => go("sammenlign", { c: ids.join(","), m: e.target.value }, true));
    $$("[data-remove]").forEach((b) => b.addEventListener("click", () => go("sammenlign", { c: ids.filter((x) => x !== b.dataset.remove).join(",") || "-", m }, true)));
    suggest($("#cmp-add"), $("#cmp-sug"), ids, (id) => go("sammenlign", { c: [...ids, id].join(","), m }, true));
  }

  function suggest(input, list, exclude, onPick) {
    if (!input) return;
    let items = [], sel = 0;
    const drawList = () => {
      list.hidden = !items.length;
      list.innerHTML = items.map((c, i) => `<li role="option" data-id="${esc(c.id)}" aria-selected="${i === sel}">${esc(nice(c.navn))}<span class="muted small">${esc(c.sektor)}</span></li>`).join("");
    };
    input.addEventListener("input", () => {
      const t = input.value.trim().toLowerCase();
      items = t ? D.selskaper.filter((c) => !exclude.includes(c.id) && c.navn.toLowerCase().includes(t)).slice(0, 8) : [];
      sel = 0;
      drawList();
    });
    input.addEventListener("keydown", (e) => {
      if (!items.length) return;
      if (e.key === "ArrowDown") { sel = Math.min(sel + 1, items.length - 1); drawList(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { sel = Math.max(sel - 1, 0); drawList(); e.preventDefault(); }
      else if (e.key === "Enter") { e.preventDefault(); onPick(items[sel].id); }
      else if (e.key === "Escape") { items = []; drawList(); }
    });
    list.addEventListener("pointerdown", (e) => {
      const li = e.target.closest("li[data-id]");
      if (li) { e.preventDefault(); onPick(li.dataset.id); }
    });
    input.addEventListener("blur", () => setTimeout(() => { items = []; drawList(); }, 120));
  }

  // ---------- views: AI control ----------
  function runLabel(r) {
    return r.sett === "nye" ? `Nye spørsmål · ${r.modell}` : `Versjon ${r.versjon} · ${r.modell}`;
  }
  function viewAI(q) {
    const k = D.ki, s = k.sektor;
    const byFile = Object.fromEntries(k.kjoringer.map((r) => [r.fil, r]));
    const held = k.kjoringer.filter((r) => r.sett === "nye");
    const runs = [...held, ...k.versjoner.map((v) => byFile[v.fil]).filter(Boolean).reverse()];
    const runId = byFile[q.get("kjoring")] ? q.get("kjoring") : runs[0]?.fil;
    const onlyMiss = q.get("vis") === "bom";
    const run = byFile[runId];
    const miss = (x) => !x.right || x.untraced.length;
    const shownAnswers = run ? run.svar.filter((x) => !onlyMiss || miss(x)) : [];
    page(
      head("Om prosjektet", "KI-kontroll", "To steg bruker en språkmodell, og begge er målt mot en fasit som er regnet uten modellen. Rettingen er gjort av kode, ikke av et menneske.") +
        `<section class="kpis">
          ${kpi("Bransje, testhalvdel", `${s.v2.test[0]} av ${s.v2.test[1]}`, `enig med næringskoden; første instruks ${s.v1.enige[0]} av ${s.v1.enige[1]}`, s.v2.test[0] / s.v2.test[1])}
          ${held.map((r) => kpi(`Nye spørsmål · ${esc(r.modell)}`, `${r.riktig} av ${r.n}`, `${r.sporbare} av ${r.n} med bare sporbare tall · median ${nf(r.median_sekunder, 0)} s`, r.riktig / r.n)).join("")}
        </section>
        ${card("1. Plassere selskapene i bransjer", "For omtrent hvert tredje selskap sier næringskoden ingenting (holdingselskap, «forskning», utenlandsk selskap). Der leser en lokal modell (qwen3:14b) selskapets egen beskrivelse. Der næringskoden er entydig, kan modellens svar sjekkes mot den.",
          `<div class="table-wrap"><table class="data"><thead><tr><th>Instruks</th><th class="r">Enig med næringskoden</th><th class="r">Plassert i oljeservice</th><th></th></tr></thead><tbody>
            <tr><td>1: én bransje brukt som eksempel</td><td class="r num">${s.v1.enige[0]} av ${s.v1.enige[1]}</td><td class="r num">${pct(s.v1.olje, 0)}</td><td class="muted">${s.v1.n} første selskaper</td></tr>
            <tr><td>2: alle bransjer beskrevet likt</td><td class="r num">${s.v2.test[0]} av ${s.v2.test[1]}</td><td class="r num">${pct(s.v2.olje, 0)}</td><td class="muted">testhalvdel; utviklingshalvdel ${s.v2.utvikling[0]} av ${s.v2.utvikling[1]}</td></tr>
          </tbody></table></div>
          <p class="note">Første instruks nevnte oljeservice i et eksempel, og modellen la over en tredjedel av selskapene der, også Color Line og et livsforsikringsselskap (som ble «sjømat»). Andre instruks beskriver alle bransjene likt. Den ble forbedret på den ene halvdelen av selskapene og målt på den andre, så tallet ikke er tilpasset fasiten. I flere av uenighetene på testhalvdelen er det trolig næringskoden som tar feil (rederier med koden «forsyning for offshore»). Regelen er ikke endret for å bedre det tallet. Én kode er lagt til i ettertid: Yara, som lager gjødsel (kode 20.15), havnet i «sjømat» med en begrunnelse modellen fant på, og trakk ned sjømatmedianen. Nå gir kode 20 (kjemiske produkter) «industri». Yara ligger i utviklingshalvdelen. I testhalvdelen kom bare Borregaard til, og den hadde modellen allerede plassert riktig.</p>`)}
        ${card("2. Agenten som svarer på spørsmål", "22 spørsmål med fasit (21 fram til versjon 4): tall, valuta, nøkkeltall, rangering, short og seks feller (et år som mangler, et selskap som ikke er her, omsetning for et forsikringsselskap, et kjøpsråd og en spådom). Hver versjon rettet det den forrige avslørte.",
          `<div class="table-wrap"><table class="data"><thead><tr><th>Versjon</th><th>Modell</th><th>Endring</th><th class="r">Riktig</th><th class="r">Sporbare</th><th class="r">Median tid</th></tr></thead><tbody>
            ${k.versjoner.map((v) => { const r = byFile[v.fil]; return r ? `<tr><td class="num">${esc(v.versjon)}</td><td class="mono">${esc(r.modell)}</td><td>${esc(v.endring)}</td><td class="r num">${r.riktig} av ${r.n}</td><td class="r num">${r.sporbare} av ${r.n}</td><td class="r num">${nf(r.median_sekunder, 0)} s</td></tr>` : ""; }).join("")}
          </tbody></table></div>
          <p class="note"><b>Versjon 1</b> diktet opp tall etter en feilmelding: den ba om «resultat_per_aksje», fikk feil, og svarte 1,85 kroner per aksje for Orkla (riktig 6,07) uten å slå opp. <b>Versjon 2</b> stoppet alle tall uten kilde, men ble for streng: qwen fant gjeldsgraden 0,64 for Hafnia, la til «64 %» selv, ble sendt tilbake og svarte at tallet ikke fantes. Den kjøringen avslørte også en feil i sjekken min: gpt-oss skriver tusenskille med smalt mellomrom, og «5 566,4» ble lest som 5 og 566,4. <b>Versjon 3:</b> qwens eneste bom er at den ikke fant «Aker» blant åtte Aker-selskaper og sa at tallet ikke fantes, der versjon 1 diktet opp et tall. <b>Versjon 4</b> kom etter et levende spørsmål: «Hvilket rederi hadde høyest driftsmargin i 2024?» fikk gpt-oss til å rangere alle selskapene, og den kalte North Energy et rederi. Å kreve bransje var ikke nok, den skrev «alle». Nå sendes «alle» tilbake én gang når spørsmålet nevner en bransje, og agenten får en kort beskrivelse av hver sektor. Spørsmålet er lagt i settet. Fasiten for sjømat endret seg da Yara ble flyttet til industri; versjon 1–3 er rettet mot fasiten slik den var.</p>`)}
        ${card("3. Nye spørsmål, kjørt én gang", "Tolv nye spørsmål med andre selskaper (fire av dem feller: aksjekurs, et år som mangler, et salgsråd og et kursmål), skrevet etter at agenten var ferdig og kjørt én gang per modell. Ingenting er endret etterpå, så dette er det ærlige målet.",
          `<div class="table-wrap"><table class="data"><thead><tr><th>Modell</th><th class="r">Riktig</th><th class="r">Sporbare</th><th class="r">Median tid</th></tr></thead><tbody>${held.map((r) => `<tr><td class="mono">${esc(r.modell)}</td><td class="r num">${r.riktig} av ${r.n}</td><td class="r num">${r.sporbare} av ${r.n}</td><td class="r num">${nf(r.median_sekunder, 0)} s</td></tr>`).join("")}</tbody></table></div>
          <p class="note">Modellene byttet plass: på spørsmålene over var gpt-oss best i versjon 3, her qwen. Med så få spørsmål er det én feil hver vei; det som skiller tydelig, er farten. gpt-oss-bommet var en feil i verktøyet mitt: den ba om laveste egenkapitalandel med <code>order: "asc"</code>, verktøyet leste alt annet enn «lavest» som «høyest» uten å si fra, og modellen kalte den høyeste for den laveste. Verktøyene avviser nå verdier utenfor listen, men resultatet er latt stå.</p>`)}
        <section class="card">
          <div class="card-head"><div><h2>Se svarene</h2><p>Hvert svar med fasit, oppslag og sporing. Hold musen over et tall for å se hvor det kom fra.</p></div>
            <div class="seg" role="group" aria-label="Vis"><a href="${href("ki", { kjoring: runId })}" aria-current="${!onlyMiss}">Alle</a><a href="${href("ki", { kjoring: runId, vis: "bom" })}" aria-current="${onlyMiss}">Bare bom</a></div></div>
          <div class="seg runs" role="group" aria-label="Kjøring">${runs.map((r) => `<a href="${href("ki", { kjoring: r.fil, vis: onlyMiss ? "bom" : "" })}" aria-current="${r.fil === runId}">${esc(runLabel(r))} <span class="muted">${r.riktig}/${r.n}</span></a>`).join("")}</div>
          ${shownAnswers.length ? shownAnswers.map((x, i) => `<details class="qa" data-i="${run.svar.indexOf(x)}"><summary><span class="${miss(x) ? "no-ico" : "ok-ico"}" aria-label="${miss(x) ? "Bom" : "Riktig"}">${miss(x) ? "✕" : "✓"}</span><span>${esc(x.question)}</span><span class="chips"><span class="chip">${KIND[x.kind] || esc(x.kind)}</span><span class="chip num">${nf(x.seconds, 1)} s</span></span></summary><div class="qa-body"></div></details>`).join("") : '<div class="empty">Ingen bom i denne kjøringen.</div>'}
        </section>
        ${card("Hvordan svarene er rettet", "", `<p class="note">Fasiten er regnet rett fra datafilene med noen få egne linjer, uten agentens verktøy, så en feil i et verktøy gir et feil svar i stedet for å bli kopiert inn i fasiten. Rettingen er gjort av kode: tall innenfor 1,5 %, navn, og faste fraser for feller. Frasene for feller ble utvidet to ganger da riktige nekt («finnes ingen selskap», «ikke er oppgitt») ble rettet som feil; alle versjoner er rettet på nytt med samme kode. «Sporbare» betyr at hvert tall i svaret finnes i et oppslag. De 21 første spørsmålene ble brukt til å forbedre agenten og er derfor et tak. Med få spørsmål er én feil fem til åtte prosentpoeng.</p>`)}`,
    );
    $$("details.qa").forEach((d) =>
      d.addEventListener("toggle", () => {
        if (!d.open || d.dataset.done) return;
        d.dataset.done = "1";
        const x = run.svar[+d.dataset.i];
        const events = x.lookups.map((l) => ({ type: "oppslag", ...l }));
        const body = $(".qa-body", d);
        body.innerHTML = `<div><div class="answer-text-wrap">${answerBlock({ tekst: x.answer, spor: x.spor, sekunder: x.seconds, modell: run.modell, opptak: true, riktig: x.right }, events)}</div>${x.key?.length ? `<p class="small muted" style="margin-top:10px">Fasit: <span class="mono">${x.key.map((v) => (typeof v === "number" ? loose(v) : esc(v))).join(" · ")}</span></p>` : ""}</div><div class="lookups">${events.length ? lookupCards(events) : '<div class="empty">Ingen oppslag.</div>'}</div>`;
        bindRefs(body, $(".lookups", body));
      }),
    );
  }

  // ---------- views: method ----------
  function viewMethod() {
    const read = D.meta.lesbarhet;
    const items = Object.entries(read.items).sort((a, b) => b[1] - a[1]);
    const rev = read.revenue;
    const names = { Revenue: "Revenue", RevenueFromContractsWithCustomers: "Revenue from contracts", RevenueAndOperatingIncome: "Revenue and operating income", mangler: "ingen av dem" };
    const split = Object.entries(rev).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${esc(names[k] || k)} ${pct(v / read.rows, 0)}`).join(", ");
    const cur = Object.entries(read.currencies).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k} ${v}`).join(", ");
    const points = [
      "<b>Årsrapportene</b> er hentet fra filings.xbrl.org, som samler ESEF-rapporter fra europeiske børser. Én rapport per selskap og år; leverte et selskap samme år to ganger (norsk og engelsk, eller rettet), brukes den med færrest valideringsfeil.",
      "<b>Bare konsernets totaltall</b> for rapportens eget år. Tall brutt ned på segment, land eller produkt er utelatt, og det samme er fjorårstallene i rapporten.",
      "<b>Valuta:</b> resultat og kontantstrøm er regnet om med årets snittkurs fra Norges Bank, balansen med kursen ved årets slutt.",
      "<b>Short</b> er Finanstilsynets register, koblet til selskapene via GLEIF (ISIN til LEI). Registeret viser bare posisjoner på 0,5 % eller mer, og bare de siste to årene.",
      "<b>Ingen aksjekurser.</b> Det finnes ingen åpen kilde med klar lisens for kurser per aksje på Oslo Børs, så appen sier ingenting om avkastning.",
      "<b>Ikke investeringsråd.</b> Agenten er bygd for å nekte kjøps- og salgsråd og spådommer, og testen sjekker at den gjør det.",
      "<b>Alt kjører lokalt og gratis.</b> Språkmodellene kjører i Ollama på en vanlig Mac. Ingen spørsmål eller svar sendes til en skytjeneste.",
    ];
    page(
      head("Om prosjektet", "Metode og kilder", "Hvor tallene kommer fra, hva som er utelatt, og hvordan du kjører appen selv.") +
        `<div class="grid g2">
          ${card("Hvor godt kan en maskin lese årsrapportene?", `Siden 2021 skal børsnoterte selskaper levere årsrapporten i ESEF-format, der hvert tall er merket med et begrep fra IFRS. Søylene viser hvor ofte hvert tall finnes med et standardbegrep, i ${nf(read.rows, 0)} årsrapporter.`, `<div class="bars">${items.map(([k, v]) => `<div class="bar-row" data-tip-v="${pct(v, 0)}" data-tip="${esc(D.item[k]?.tekst || k)}: ${pct(v)} av ${nf(read.rows, 0)} årsrapporter"><span class="lbl">${esc(D.item[k]?.tekst || k)}</span><span class="bar-track"><span class="bar-fill" style="width:${100 * v}%"></span></span><span class="val">${pct(v, 0)}</span></div>`).join("")}</div>
            <p class="note"><b>Omsetning</b> er merket på tre ulike måter: ${split}. Når den mangler, har selskapet brukt et eget begrep (Equinor: <code>TurnoverOtherIncome</code>, rederier: <code>NetFreightIncome</code>) eller er en bank eller et forsikringsselskap. <b>Sum gjeld</b> er regnet ut som eiendeler minus egenkapital i ${read.derived_debt} rapporter som ikke merket den. <b>Valuta</b> (antall rapporter): ${cur}. ${read.validation_errors} rapporter har valideringsfeil hos filings.xbrl.org, og ${read.conflicts} har to ulike verdier for samme tall.</p>`)}
          <div>
            ${card("Metode og begrensninger", "", `<ul class="points">${points.map((p) => `<li>${p}</li>`).join("")}</ul>`)}
            ${card("Kjør appen selv", "Python 3.13 og Ollama. Ingen pakker å installere for appen.", `<div class="cmd">git clone https://github.com/LordBalouch/borsagent
cd borsagent
python3 -m venv .venv
ollama pull qwen3:14b
make app</div><p class="note">Appen åpnes på <code>127.0.0.1:8765</code> og lytter bare på din egen maskin.</p>`)}
          </div>
        </div>
        ${card("Kilder og lisenser", "", `<ul class="points">
          <li><b>Årsrapporter:</b> filings.xbrl.org (XBRL International), ESEF-rapporter som selskapene selv har publisert.</li>
          <li><b>Short:</b> Finanstilsynets shortregister (SSR), offentlige posisjoner.</li>
          <li><b>Valutakurser:</b> Norges Bank.</li>
          <li><b>Selskapsdata:</b> GLEIF (CC0) og Brønnøysundregistrene (NLOD).</li>
          <li><b>Programvare:</b> Apache ECharts (Apache-2.0), skriftene Inter og JetBrains Mono (SIL Open Font License). Koden i prosjektet er MIT-lisensiert.</li>
        </ul>`)}`,
    );
  }

  function viewMissing() {
    page(head("404", "Fant ikke siden") + `<div class="empty">Gå til <a href="#/">oversikten</a> eller søk med <kbd>⌘K</kbd>.</div>`);
  }

  // ---------- start ----------
  async function start() {
    if (STILL) document.documentElement.classList.add("still");
    nav();
    applyTheme(themeChoice());
    $$(".theme-toggle button").forEach((b) => b.addEventListener("click", () => setTheme(b.dataset.tema)));
    $("#open-palette").addEventListener("click", openPalette);
    $("#palette").addEventListener("pointerdown", (e) => {
      if (e.target.id === "palette") closePalette();
    });
    $("#palette-input").addEventListener("input", (e) => fillPalette(e.target.value));
    $("#palette-input").addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { pal.sel = Math.min(pal.sel + 1, pal.items.length - 1); drawPalette(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { pal.sel = Math.max(pal.sel - 1, 0); drawPalette(); e.preventDefault(); }
      else if (e.key === "Enter") { e.preventDefault(); pick(pal.sel); }
      else if (e.key === "Escape") closePalette();
    });
    $("#palette-list").addEventListener("click", (e) => {
      const li = e.target.closest("li[data-i]");
      if (li) pick(+li.dataset.i);
    });
    document.addEventListener("keydown", (e) => {
      const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "");
      if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || (e.key === "/" && !typing)) {
        e.preventDefault();
        $("#palette").hidden ? openPalette() : closePalette();
      } else if (e.key === "Escape" && !$("#palette").hidden) closePalette();
    });
    try {
      await Promise.all([load(), probe()]);
    } catch (e) {
      console.error(e);
      $("#view").innerHTML = `<div class="page">${head("Feil", "Fant ikke dataene")}<div class="empty">Bygg dem med <code>make site</code>, eller start appen med <code>make app</code>. (${esc(e.message)})</div></div>`;
      return;
    }
    shell();
    window.addEventListener("hashchange", () => render());
    render();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
