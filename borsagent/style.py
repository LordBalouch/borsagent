"""Look of the page: the same as bht-radar's, Fasit's and Etterspurt's, so the projects read as
one series.

The heat map is diverging around zero (for margins) or around the median (for equity ratios):
blue for above, orange for below, grey in the middle. The value is printed in every cell, so
the colour is never the only carrier."""

CSS = """
:root { color-scheme: light; --page:#f9f9f9; --surface:#ffffff; --ink:#191919; --ink2:#666666;
  --grid:#e7e7e7; --axis:#c2c2c2; --line:rgba(11,11,11,.10); --s1:#257de0; --s2:#f47230;
  --p1:#1b64be; --p2:#84b9f3; --zero:#f1f1f1; }
@media (prefers-color-scheme: dark) { :root { color-scheme: dark; --page:#0b0b0b; --surface:#191919;
  --ink:#efefef; --ink2:#9c9c9c; --grid:#303030; --axis:#474747; --line:rgba(255,255,255,.10);
  --s1:#338ced; --s2:#e76624; --p1:#6aabf1; --p2:#1757ac; --zero:#262626; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--page); color:var(--ink);
  font:16px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width:1080px; margin:0 auto; padding:48px 28px 64px; }
.eyebrow { color:var(--ink2); font-size:14px; margin:0 0 6px; letter-spacing:.02em; }
h1 { font-size:44px; line-height:1.1; margin:0 0 16px; font-weight:650; letter-spacing:-.01em; }
.lede { font-size:19px; max-width:68ch; margin:0; }
h2 { font-size:24px; margin:0 0 6px; font-weight:620; }
h3 { font-size:18px; margin:28px 0 4px; }
section { background:var(--surface); border:1px solid var(--line); border-radius:12px;
  padding:26px 28px; margin:22px 0; }
header.top { padding:8px 0 10px; }
.intro { color:var(--ink2); max-width:72ch; margin:0 0 14px; }
.note { color:var(--ink2); font-size:14px; max-width:80ch; margin:12px 0 0; }
.kpis { display:grid; grid-template-columns:repeat(auto-fit, minmax(210px, 1fr)); gap:0;
  padding:0; overflow:hidden; }
.kpi { padding:20px 22px; border-right:1px solid var(--line); display:flex; flex-direction:column; gap:2px; }
.kpi:last-child { border-right:0; }
.kpi .label { font-size:14px; color:var(--ink2); }
.kpi .value { font-size:40px; font-weight:620; line-height:1.15; }
.kpi .sub { font-size:13px; color:var(--ink2); }
.legend { display:flex; gap:22px; flex-wrap:wrap; font-size:14px; color:var(--ink2); margin:0 0 8px; }
.legend span { display:inline-flex; align-items:center; gap:8px; }
.key { display:inline-block; width:18px; height:2px; border-radius:1px; }
.key.p1, .key.p2 { height:10px; width:14px; border-radius:2px; }
.dotkey { display:inline-block; width:10px; height:10px; border-radius:50%; }
.key.s1, .dotkey.s1 { background:var(--s1); } .key.s2, .dotkey.s2 { background:var(--s2); }
.key.p1 { background:var(--p1); } .key.p2 { background:var(--p2); }
.panels { display:grid; grid-template-columns:repeat(auto-fit, minmax(180px, 1fr)); gap:8px; }
svg { width:100%; height:auto; display:block; overflow:visible; }
svg text { font-family:inherit; }
.ptitle { font-size:13px; font-weight:600; fill:var(--ink); }
.tick { font-size:11px; fill:var(--ink2); font-variant-numeric:tabular-nums; }
.rowlabel { font-size:13px; fill:var(--ink); }
.dlabel { font-size:12px; font-weight:600; fill:var(--ink); }
.grid { stroke:var(--grid); stroke-width:1; }
.axis { stroke:var(--axis); stroke-width:1; }
.line { fill:none; stroke-width:2; stroke-linejoin:round; stroke-linecap:round; }
.line.s1 { stroke:var(--s1); } .line.s2 { stroke:var(--s2); }
.dot { stroke:var(--surface); stroke-width:2; }
.dot.s1 { fill:var(--s1); } .dot.s2 { fill:var(--s2); }
.stem { stroke:var(--axis); stroke-width:2; }
.bar.p1 { fill:var(--p1); } .bar.p2 { fill:var(--p2); }
.hit { fill:transparent; }
.mark { cursor:default; outline:none; }
.mark:hover .dot, .mark:focus .dot { stroke:var(--ink); }
.mark:hover .bar, .mark:focus .bar { opacity:.82; }
table { border-collapse:collapse; width:100%; font-size:14px; }
table.heat { table-layout:fixed; }
table.heat th { font-weight:600; text-align:left; padding:6px 8px; font-size:14px; }
table.heat thead th { text-align:center; }
table.heat thead th span { display:block; font-weight:400; color:var(--ink2); font-size:12px; }
table.heat td { text-align:center; padding:14px 6px; font-weight:600; border:2px solid var(--surface);
  border-radius:6px; font-variant-numeric:tabular-nums; }
table.heat td.mark:hover, table.heat td.mark:focus { outline:2px solid var(--ink); outline-offset:-2px; }
table.data { margin-top:12px; font-variant-numeric:tabular-nums; }
table.data th, table.data td { padding:6px 10px; border-bottom:1px solid var(--grid); text-align:right; }
table.data th:first-child, table.data td:first-child, table.data td:nth-child(2) { text-align:left; }
table.data th { font-weight:600; color:var(--ink2); font-size:13px; }
.muted { color:var(--ink2); }
.skills { display:grid; grid-template-columns:repeat(auto-fit, minmax(300px, 1fr)); gap:16px 28px; margin-top:10px; }
.skills table.data td:nth-child(2), table.counts td:nth-child(2) { text-align:right; }
.skills table.data td, .skills table.data th { white-space:nowrap; }
.skills table.data td:first-child { white-space:normal; }
details { margin:8px 0; } summary { cursor:pointer; color:var(--s1); }
.examples { display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:12px; margin-top:10px; }
.ex { margin:0; border:1px solid var(--line); border-radius:10px; padding:14px 16px;
  display:flex; flex-direction:column; background:var(--page); }
.ex figcaption { display:flex; justify-content:space-between; gap:8px; font-size:13px; }
.ex figcaption span { color:var(--ink2); }
.ex blockquote { margin:10px 0; font-size:13px; line-height:1.5; flex:1; white-space:pre-line; }
.verdict { margin:0; font-size:13px; color:var(--ink2); border-top:1px solid var(--line); padding-top:8px; }
.method ul { margin:0; padding-left:20px; max-width:80ch; } .method li { margin:6px 0; }
.method li p { display:inline; margin:0; }
footer { color:var(--ink2); font-size:13px; text-align:center; margin-top:30px; }
#tip { position:fixed; z-index:9; pointer-events:none; background:var(--surface); color:var(--ink);
  border:1px solid var(--line); border-radius:8px; padding:8px 10px; max-width:280px;
  box-shadow:0 4px 18px rgba(0,0,0,.14); font-size:13px; line-height:1.4; }
#tip b { display:block; font-size:16px; }
#tip span { color:var(--ink2); }
.d-3 { background:#1b64be; color:#fff; } .d-2 { background:#5b9be6; } .d-1 { background:#b9d6f6; }
.d0 { background:#ececec; } .d1 { background:#f8c9a8; } .d2 { background:#ef8a4c; }
.d3 { background:#c9531a; color:#fff; }
@media (prefers-color-scheme: dark) {
  .d-3 { background:#6aabf1; color:#0b0b0b; } .d-2 { background:#2f6fbf; color:#fff; }
  .d-1 { background:#1d3c63; color:#fff; } .d0 { background:#2a2a2a; }
  .d1 { background:#5a3218; color:#fff; } .d2 { background:#a84d17; color:#fff; }
  .d3 { background:#f08a4b; color:#0b0b0b; } }
table.heat td.lbl { text-align:left; font-weight:500; padding-left:4px; }
table.rank td, table.rank th { white-space:nowrap; }
table.rank th:nth-child(2), table.rank td:nth-child(2), table.rank th:nth-child(4),
table.rank td:nth-child(4) { text-align:left; }
table.facts td, table.facts th { white-space:nowrap; }
table.facts td:first-child, table.facts th:first-child { white-space:normal; text-align:left; }
table.rank td.name { white-space:normal; text-align:left; }
.pill { display:inline-block; font-size:12px; padding:1px 8px; border-radius:10px;
  border:1px solid var(--line); color:var(--ink2); }
.pill.ok { border-color:var(--s1); color:var(--s1); }
.pill.warn { border-color:var(--s2); color:var(--s2); }
.meter { display:inline-block; width:60px; height:8px; border-radius:4px; background:var(--zero);
  vertical-align:middle; margin-right:6px; overflow:hidden; }
.meter i { display:block; height:100%; background:var(--p1); border-radius:4px; }
.letter p { max-width:70ch; }
.letter ol { padding-left:20px; max-width:72ch; } .letter li { margin:8px 0; }
.letter li b { display:block; }
a { color:var(--s1); }
nav.back { margin:0 0 8px; font-size:14px; }
@media (max-width:640px) { h1 { font-size:32px; } section { padding:20px 16px; }
  .kpi { border-right:0; border-bottom:1px solid var(--line); } }
"""

JS = """
const tip = document.getElementById('tip');
function show(el, x, y) {
  tip.querySelector('b').textContent = el.dataset.v;
  tip.querySelector('span').textContent = el.dataset.l;
  tip.hidden = false;
  const r = tip.getBoundingClientRect();
  tip.style.left = Math.min(x + 14, innerWidth - r.width - 8) + 'px';
  tip.style.top = Math.max(8, y - r.height - 12) + 'px';
}
document.querySelectorAll('.mark').forEach(el => {
  el.addEventListener('pointermove', ev => show(el, ev.clientX, ev.clientY));
  el.addEventListener('pointerleave', () => { tip.hidden = true; });
  el.addEventListener('focus', () => { const b = el.getBoundingClientRect(); show(el, b.right, b.top); });
  el.addEventListener('blur', () => { tip.hidden = true; });
});
"""
