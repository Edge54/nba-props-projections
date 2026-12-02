"""Builds docs/index.html - a phone-friendly page served by GitHub Pages."""
import json

from . import config

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Props Projections</title>
<style>
:root{--bg:#0f1115;--card:#181b22;--line:#2a2f3a;--text:#e8eaf0;--mute:#9aa3b2;--good:#3ecf8e;--warn:#f5b041;--bad:#ef5a5a;--accent:#6aa9ff}
@media (prefers-color-scheme: light){:root{--bg:#f5f6f8;--card:#fff;--line:#e2e5ea;--text:#141820;--mute:#5d6676;--good:#14905c;--warn:#b7791f;--bad:#c53030;--accent:#2f6fd6}}
*{box-sizing:border-box}body{margin:0;font:15px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--text)}
header{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line);padding:10px 12px 8px}
h1{font-size:17px;margin:0}.sub{color:var(--mute);font-size:12px}
.tabs{display:flex;gap:6px;margin-top:8px}.tabs button{flex:1;padding:7px;border:1px solid var(--line);background:var(--card);color:var(--text);border-radius:8px;font-weight:600}
.tabs button.on{background:var(--accent);border-color:var(--accent);color:#fff}
.filters{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px;margin-top:8px}
.filters select,.filters input{width:100%;padding:6px;border-radius:7px;border:1px solid var(--line);background:var(--card);color:var(--text);font-size:14px}
.filters .wide{grid-column:span 3}
main{padding:10px 12px 40px;max-width:760px;margin:auto}
.note{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px;margin-bottom:10px;color:var(--mute)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px;margin-bottom:8px}
.row{display:flex;justify-content:space-between;align-items:center;gap:8px}
.name{font-weight:700}.meta{color:var(--mute);font-size:12px}
.pick{font-size:16px;font-weight:700;margin:4px 0}
.g{display:inline-block;min-width:26px;text-align:center;border-radius:6px;padding:2px 6px;font-weight:800;color:#fff}
.gA{background:var(--good)}.gB{background:#3a9b6e}.gC{background:var(--warn)}.gD{background:#7a8190}
.nums{display:grid;grid-template-columns:repeat(4,1fr);gap:4px;margin-top:6px;text-align:center}
.nums div{background:var(--bg);border-radius:8px;padding:5px 2px}.nums b{display:block;font-size:15px}.nums span{font-size:11px;color:var(--mute)}
.edge{color:var(--good)}
.more{display:none;margin-top:8px;border-top:1px solid var(--line);padding-top:8px;font-size:13px}
.card.open .more{display:block}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:4px 6px;border-bottom:1px solid var(--line);text-align:left}th{color:var(--mute);font-weight:600}
.flag{display:inline-block;font-size:11px;border-radius:5px;padding:1px 6px;margin:2px 4px 0 0;background:rgba(245,176,65,.18);color:var(--warn)}
.win{color:var(--good)}.loss{color:var(--bad)}
.bars{display:flex;gap:3px;align-items:flex-end;height:44px;margin:4px 0}
.bars i{flex:1;background:var(--accent);border-radius:3px 3px 0 0;min-height:2px;position:relative}
.bars i.hit{background:var(--good)}.bars i.miss{background:var(--bad)}
small.d{color:var(--mute)}
</style></head><body>
<header>
  <h1>NBA Props Projections</h1>
  <div class="sub">Updated __UPDATED__ · for research only, 21+, bet responsibly</div>
  <div class="tabs"><button id="t1" class="on" onclick="tab(1)">Plays</button><button id="t2" onclick="tab(2)">Results</button><button id="t3" onclick="tab(3)">Model</button></div>
  <div class="filters" id="filters">
    <select id="fStat"><option value="">All stats</option></select>
    <select id="fBook"><option value="">All books</option></select>
    <select id="fSide"><option value="">Over/Under</option><option>Over</option><option>Under</option></select>
    <select id="fEdge"><option value="0">Edge 0%+</option><option value="0.03">3%+</option><option value="0.05" selected>5%+</option><option value="0.1">10%+</option></select>
    <select id="fGrade"><option value="">All grades</option><option value="A">A only</option><option value="AB">A or B</option></select>
    <select id="fSort"><option value="edge">Sort: edge</option><option value="start">Sort: tip-off</option><option value="prob">Sort: win prob</option></select>
    <input class="wide" id="fName" placeholder="Search player or team">
  </div>
</header>
<main id="main"></main>
<script>
const PLAYS = __PLAYS__;
const RESULTS = __RESULTS__;
const CALIB = __CALIB__;
const NOTE = __NOTE__;
let cur = 1;
const $ = id => document.getElementById(id);
const pct = x => x == null ? "–" : (x*100).toFixed(1) + "%";
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const t = s => s ? new Date(s).toLocaleTimeString([], {hour:"numeric", minute:"2-digit"}) : "";
[...new Set(PLAYS.map(p => p.stat_label))].sort().forEach(s => $("fStat").add(new Option(s, s)));
[...new Set(PLAYS.flatMap(p => p.all_books.map(b => b.book)))].sort().forEach(s => $("fBook").add(new Option(s, s)));
document.querySelectorAll("#filters select,#filters input").forEach(e => e.addEventListener("input", render));
function tab(n){cur=n;[1,2,3].forEach(i=>$("t"+i).classList.toggle("on",i==n));$("filters").style.display=n==1?"grid":"none";render();}
function bars(p){
  const vals = p.last10, max = Math.max(p.line*1.6, ...vals, 1);
  return '<div class="bars">' + vals.map(v => {
    const hit = p.side=="Over" ? v>p.line : v<p.line;
    return `<i class="${hit?"hit":"miss"}" style="height:${Math.max(4,100*v/max)}%" title="${v}"></i>`;}).join("") + "</div>";
}
function card(p, i){
  const flags = p.flags.map(f => `<span class="flag">${f=="injury"?"injury: "+esc(p.injury):f}</span>`).join("")
    + (p.teammates_out.length ? `<span class="flag">teammate out: ${esc(p.teammates_out.join(", "))}</span>` : "");
  const h = p.hit;
  return `<div class="card" onclick="this.classList.toggle('open')">
    <div class="row"><div><div class="name">${esc(p.player)} <small class="d">${esc(p.team)} vs ${esc(p.opp)}</small></div>
    <div class="meta">${esc(p.game)} · ${t(p.start)}</div></div><span class="g g${p.grade}">${p.grade}</span></div>
    <div class="pick">${p.side} ${p.line} ${esc(p.stat_label)} <span class="meta">${p.price} @ ${esc(p.book)}</span></div>
    <div class="nums"><div><b>${p.projection}</b><span>Projection</span></div><div><b>${p.fair}</b><span>Fair price</span></div>
    <div><b class="edge">+${(p.edge*100).toFixed(1)}%</b><span>Edge</span></div><div><b>${pct(p.prob)}</b><span>Win prob</span></div></div>
    ${flags ? "<div>"+flags+"</div>" : ""}
    <div class="more">
      <div class="meta">Last 10 games vs line ${p.line} (green = would have cashed)</div>${bars(p)}
      <table><tr><th>Hit rate</th><th>L5</th><th>L10</th><th>L20</th><th>Season</th></tr>
      <tr><td>${p.side}</td><td>${pct(h.l5)}</td><td>${pct(h.l10)}</td><td>${pct(h.l20)}</td><td>${pct(h.season)}</td></tr></table>
      <p class="meta">Vs ${esc(p.opp)} this season: ${p.h2h.length ? p.h2h.join(", ") : "no games yet"} · Projected minutes ${p.proj_min} · ${p.games} games of data</p>
      <p class="meta">Model projects ${p.projection}, books imply ${p.market_proj ?? "–"}. Model ${pct(p.model_prob)} · Market ${pct(p.market_prob)} · Blended ${pct(p.prob)}. Stop betting if the price drops below ${p.fair}.</p>
      <table><tr><th>Book</th><th>Price</th><th>Edge</th></tr>${p.all_books.map(b=>`<tr><td>${esc(b.book)}</td><td>${b.price}</td><td>${(b.edge*100).toFixed(1)}%</td></tr>`).join("")}</table>
    </div></div>`;
}
function renderPlays(){
  const st=$("fStat").value, bk=$("fBook").value, sd=$("fSide").value, me=+$("fEdge").value, gr=$("fGrade").value, q=$("fName").value.toLowerCase(), so=$("fSort").value;
  let rows = PLAYS.map(p => {
    if (!bk) return p;
    const b = p.all_books.find(x => x.book == bk);
    return b ? {...p, book:b.book, price:b.price, edge:b.edge} : null;
  }).filter(p => p && (!st || p.stat_label==st) && (!sd || p.side==sd) && p.edge>=me
      && (!gr || gr.includes(p.grade)) && (!q || (p.player+" "+p.team+" "+p.opp).toLowerCase().includes(q)));
  rows.sort((a,b) => so=="start" ? (a.start||"").localeCompare(b.start||"") : so=="prob" ? b.prob-a.prob : b.edge-a.edge);
  return (NOTE ? `<div class="note">${esc(NOTE)}</div>` : "") +
    `<div class="meta" style="margin-bottom:6px">${rows.length} plays · tap a card for details</div>` +
    (rows.length ? rows.slice(0,300).map(card).join("") : `<div class="note">No plays match these filters.</div>`);
}
function renderResults(){
  const s = RESULTS.summary || {};
  let h = `<div class="note">Every play with edge of ${__TRACK__}%+ is logged before tip-off and graded the next day at 1 unit each. Judge the model on hundreds of bets, not a few days.</div>`;
  h += `<table><tr><th>Group</th><th>Bets</th><th>W-L</th><th>Units</th><th>ROI</th></tr>` +
    Object.entries(s).map(([k,v]) => `<tr><td>${esc(k)}</td><td>${v.bets}</td><td>${v.wins}-${v.losses}</td><td class="${v.units>=0?"win":"loss"}">${v.units>0?"+":""}${v.units}</td><td>${v.roi==null?"–":(v.roi*100).toFixed(1)+"%"}</td></tr>`).join("") + `</table>`;
  const r = RESULTS.recent || [];
  h += `<h3>Recent graded plays</h3>` + (r.length ? `<table><tr><th>Date</th><th>Play</th><th>Actual</th><th>Result</th></tr>` +
    r.map(x => `<tr><td>${x.date.slice(5)}</td><td>${esc(x.player)} ${x.side[0]} ${x.line} ${esc(x.stat)}</td><td>${x.actual ?? "–"}</td><td class="${x.result}">${x.result} ${x.units>0?"+":""}${x.units}</td></tr>`).join("") + `</table>` : `<div class="note">Nothing graded yet - check back tomorrow.</div>`);
  return h;
}
function renderModel(){
  return `<div class="note">Projection = projected minutes × recent per-minute production × opponent adjustment. Probabilities come from a distribution fitted each day by back-testing every past game using only data available before it. Edge blends the model with the sportsbooks' no-vig consensus (model weight ${__WEIGHT__}).</div>
  <table><tr><th>Stat</th><th>Back-test games</th><th>Avg miss</th><th>Bias fix</th><th>Spread curve</th></tr>` +
  Object.entries(CALIB).map(([k,v]) => `<tr><td>${esc(k)}</td><td>${v.n}</td><td>${v.mae}</td><td>${v.bias}</td><td>${v.c}·μ^${v.p}</td></tr>`).join("") + `</table>`;
}
function render(){ $("main").innerHTML = cur==1 ? renderPlays() : cur==2 ? renderResults() : renderModel(); }
render();
</script></body></html>
"""


def write(plays, results, calib, updated, note=""):
    def js(obj):
        return json.dumps(obj).replace("</", "<\\/")
    html = (TEMPLATE.replace("__PLAYS__", js(plays)).replace("__RESULTS__", js(results))
            .replace("__CALIB__", js(calib)).replace("__NOTE__", js(note))
            .replace("__UPDATED__", updated).replace("__TRACK__", str(int(config.TRACK_MIN_EDGE * 100)))
            .replace("__WEIGHT__", str(config.MODEL_WEIGHT)))
    config.DOCS.mkdir(exist_ok=True)
    (config.DOCS / "index.html").write_text(html)
