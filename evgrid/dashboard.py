"""A self-contained, offline HTML dashboard for the live demo."""
import json

import numpy as np
import pandas as pd

from .config import CACHE, CLUSTERS, OUT, ROOT, TEST
from .world import load


def payload():
    b, a = np.load(CACHE / "hourly_base.npz"), np.load(CACHE / "hourly_full.npz")
    w, dates = load(), pd.date_range(*TEST, inclusive="left")
    ix = list(range(6, 365, 7))  # every seventh day, so weekdays and seasons are both shown
    ix = sorted(set(ix + list(range(345, 355))))
    r = lambda x: np.round(x[ix], 1).tolist()
    series = {"demand": r(b["demand"].sum(1)), "base": r(b["dc"] + b["sw"]), "ai": r(a["dc"] + a["sw"]),
              "pack0": r(b["b"]), "pack1": r(a["b"]), "bess0": r(b["e"]), "bess1": r(a["e"]),
              "re": r(np.maximum(a["gen"] - a["out"] + a["inn"], 0)), "dam": r(a["q"]), "discom": r(a["u"]),
              "pdc": r(100 * a["delta"][:, 0]), "psw": r(100 * a["delta"][:, 1])}
    stress = pd.read_csv(OUT / "stress_tests.csv").round(2)
    ladder = pd.read_csv(OUT / "ladder.csv").round(2)
    bids = pd.read_csv(OUT / "sample_iex_bid_sheet.csv")
    return dict(clusters=CLUSTERS, dates=[str(dates[i].date()) for i in ix], series=series,
                price=r(w.act["price"]), real=[bool(dates[i] >= pd.Timestamp("2026-01-01")) for i in ix],
                stress=stress.to_dict("records"), ladder=ladder.to_dict("records"),
                bids=bids.values.tolist())


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EV Energy Allocation Control Room</title>
<style>
:root{color-scheme:light;--bg:#f3f2ee;--card:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--line:#e1e0d9;
--s1:#2a78d6;--s2:#eb6834;--s3:#1baf7a;--base:#92918a;--good:#006300;--bad:#b42318}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0d0d0d;--card:#1a1a19;--ink:#f0efec;
--ink2:#c3c2b7;--line:#343432;--s1:#3987e5;--s2:#d95926;--s3:#199e70;--base:#8f8e87;--good:#4cc94c;--bad:#f07a6f}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 system-ui,Segoe UI,sans-serif}
main{max-width:1280px;margin:auto;padding:20px 16px 40px}
h1{font-size:22px;margin:0}h2{font-size:17px;margin:26px 0 8px}h3{font-size:14px;margin:0 0 4px}
p{color:var(--ink2);margin:4px 0}
.filters{display:flex;gap:14px;flex-wrap:wrap;align-items:end;margin:16px 0;position:sticky;top:0;background:var(--bg);padding:8px 0;z-index:3}
label{display:grid;gap:3px;color:var(--ink2);font-size:12px}
select,button{font:inherit;padding:6px 8px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--ink);max-width:90vw}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}
.charts{grid-template-columns:repeat(auto-fit,minmax(min(460px,100%),1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px;position:relative;min-width:0}
.big{font-size:28px;font-weight:650}.was{color:var(--ink2)}
.ok{color:var(--good)}.no{color:var(--bad)}
svg{width:100%;height:auto;display:block}svg text{fill:var(--ink2);font-size:11px}
.legend{display:flex;gap:12px;flex-wrap:wrap;font-size:12px;color:var(--ink2);min-height:18px}
.key{display:inline-block;width:14px;height:3px;vertical-align:middle;margin-right:5px}
.tip{position:absolute;top:44px;pointer-events:none;background:var(--card);border:1px solid var(--line);border-radius:6px;padding:5px 8px;font-size:12px;display:none;white-space:nowrap;z-index:2}
.scroll{overflow:auto;max-height:420px}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{padding:4px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left}th{position:sticky;top:0;background:var(--card)}
details{margin-top:10px}summary{cursor:pointer;color:var(--ink2);padding:4px 0}
</style></head><body><main>
<h1>EV Energy Allocation Control Room</h1>
<p>Hourly FY26 replay of the AI system against the status quo. Weather is real. Prices are real or reconstructed, as labelled. Demand and economics are simulated.</p>
<div class="filters">
<label>Scenario, full year<select id="sc"></select></label>
<label>Cluster<select id="cl"></select></label>
<label>Replay day<select id="day"></select></label>
<button id="play">Play days</button>
</div>
<h2>Goals for the year</h2><div id="kpi" class="grid"></div>
<h2 id="dayhead"></h2><p>The replay always shows the expected FY26 case.</p>
<div id="charts" class="grid charts"></div>
<details><summary>Hourly data table</summary><div class="card scroll" id="table"></div></details>
<h2>Value of each layer</h2><div class="card scroll" id="ladder"></div>
<h2>IEX bid file for 2026-03-16</h2><p>Two price-quantity steps per cluster and 15-minute block.</p>
<div class="card scroll" id="bids"></div>
</main><script>
const D = __DATA__;
const $ = id => document.getElementById(id), S = D.series, H = [...Array(24).keys()];
const option = (el, text, value) => el.add(new Option(text, value));
[...new Set(D.stress.map(s => s.scenario))].forEach(s => option($('sc'), s, s));
option($('cl'), 'All clusters', -1); D.clusters.forEach((c, i) => option($('cl'), c, i));
D.dates.forEach((d, i) => option($('day'), d, i));
$('day').value = D.dates.indexOf('2026-03-16');
const pick = (key, d, c) => S[key][d].map(r => c < 0 ? r.reduce((a, b) => a + b, 0) : r[c]);
const mean = (key, d, c) => S[key][d].map(r => c < 0 ? r.reduce((a, b) => a + b, 0) / r.length : r[c]);

function tiles() {
  const c = +$('cl').value, rows = D.stress.filter(s => s.scenario === $('sc').value);
  const a = rows.find(r => r.policy === 'AI'), b = rows.find(r => r.policy !== 'AI');
  const t = [
    ['Service reliability', c < 0 ? 'reliability' : 'rel_' + c, 89.7, 1, '%'],
    ['Losses, whole network', 'losses', 8, -1, '%'],
    [c < 0 ? 'EBITDA, weakest cluster' : 'EBITDA margin', c < 0 ? 'min_margin' : 'margin_' + c, 12, 1, '%'],
    ['EBITDA, whole network', 'ebitda', null, 1, ' cr']];
  $('kpi').innerHTML = t.map(([name, k, goal, sign, unit]) => {
    const good = goal === null || (a[k] - goal) * sign >= 0, n = v => goal === null ? '₹' + v.toFixed(0) + unit : v.toFixed(1) + unit;
    return `<div class="card"><h3>${name}</h3><div class="big">${n(a[k])}</div><div class="was">Status quo ${n(b[k])}</div>` +
      (goal === null ? '' : `<div class="${good ? 'ok' : 'no'}">${good ? '✓ Meets' : '✕ Misses'} target ${goal}%</div>`) + '</div>';
  }).join('');
}

function chart(el, title, unit, series) {
  const W = 560, HT = 225, L = 44, R = 10, T = 12, B = 24, all = series.flatMap(s => s.v);
  let lo = Math.min(0, ...all), hi = Math.max(1, ...all);
  const span = hi - lo, mag = 10 ** Math.floor(Math.log10(span / 4));
  const step = [1, 2, 5, 10].map(m => m * mag).find(s => span / s <= 5);
  lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
  const x = h => L + h * (W - L - R) / 23, y = v => T + (hi - v) * (HT - T - B) / (hi - lo);
  let g = '';
  for (let v = lo; v <= hi + step / 2; v += step)
    g += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${+v.toFixed(2)}</text>`;
  for (let h = 0; h < 24; h += 3) g += `<text x="${x(h)}" y="${HT - 6}" text-anchor="middle">${h}:00</text>`;
  for (const s of series)
    g += `<polyline fill="none" stroke="var(--${s.c})" stroke-width="2" ${s.dash ? 'stroke-dasharray="5 4"' : ''} points="${s.v.map((v, h) => x(h) + ',' + y(v)).join(' ')}"/>`;
  const card = document.createElement('div');
  card.className = 'card';
  card.innerHTML = `<h3>${title} (${unit})</h3><div class="legend">${series.length < 2 ? '' : series.map(s => `<span><i class="key" style="background:var(--${s.c})"></i>${s.n}</span>`).join('')}</div>` +
    `<svg viewBox="0 0 ${W} ${HT}" role="img" aria-label="${title}">${g}<line class="x" y1="${T}" y2="${HT - B}" stroke="var(--ink2)" visibility="hidden"/></svg><div class="tip"></div>`;
  const svg = card.querySelector('svg'), cross = card.querySelector('.x'), tip = card.querySelector('.tip');
  svg.onpointermove = e => {
    const box = svg.getBoundingClientRect(), px = (e.clientX - box.left) / box.width * W;
    const h = Math.max(0, Math.min(23, Math.round((px - L) / (W - L - R) * 23)));
    cross.setAttribute('x1', x(h)); cross.setAttribute('x2', x(h)); cross.setAttribute('visibility', 'visible');
    tip.innerHTML = `<b>${h}:00</b><br>` + series.map(s => `<i class="key" style="background:var(--${s.c})"></i>${s.n}: ${s.v[h].toFixed(1)}`).join('<br>');
    tip.style.display = 'block';
    const at = x(h) / W * box.width + 20;
    tip.style.left = Math.max(4, at + tip.offsetWidth > box.width ? at - tip.offsetWidth - 28 : at) + 'px';
  };
  svg.onpointerleave = () => { cross.setAttribute('visibility', 'hidden'); tip.style.display = 'none'; };
  el.append(card);
}

function table(el, head, rows) {
  el.innerHTML = '<table><thead><tr>' + head.map(h => `<th>${h}</th>`).join('') + '</tr></thead><tbody>' +
    rows.map(r => '<tr>' + r.map(v => `<td>${v}</td>`).join('') + '</tr>').join('') + '</tbody></table>';
}

function replay() {
  const d = +$('day').value, c = +$('cl').value, el = $('charts');
  const v = {};
  for (const k in S) v[k] = k === 'pdc' || k === 'psw' ? mean(k, d, c) : pick(k, d, c);
  $('dayhead').textContent = `Replay: ${D.dates[d]}, ${c < 0 ? 'all clusters' : D.clusters[c]}`;
  el.innerHTML = '';
  chart(el, 'Energy delivered', 'MW', [{n:'Demand', c:'ink2', v:v.demand, dash:1}, {n:'Status quo', c:'base', v:v.base}, {n:'AI', c:'s1', v:v.ai}]);
  chart(el, `IEX day-ahead price, ${D.real[d] ? 'real' : 'reconstructed'}`, '₹/kWh', [{n:'Price', c:'s2', v:D.price[d]}]);
  chart(el, 'Charged swap packs', 'MWh', [{n:'Status quo', c:'base', v:v.pack0}, {n:'AI', c:'s1', v:v.pack1}]);
  chart(el, 'Stationary batteries', 'MWh', [{n:'Status quo', c:'base', v:v.bess0}, {n:'AI', c:'s1', v:v.bess1}]);
  chart(el, 'AI energy available by source', 'MW', [{n:'Renewables after pooling', c:'s3', v:v.re}, {n:'IEX cleared', c:'s1', v:v.dam}, {n:'DISCOM drawn', c:'s2', v:v.discom}]);
  chart(el, 'AI tariff change', '%', [{n:'DC charging', c:'s1', v:v.pdc}, {n:'Battery swap', c:'s2', v:v.psw}]);
  table($('table'), ['Hour', 'Demand', 'Status quo', 'AI', 'Price', 'RE', 'IEX', 'DISCOM', 'Packs, AI', 'DC tariff %'],
    H.map(h => [h + ':00', ...['demand', 'base', 'ai'].map(k => v[k][h].toFixed(1)), D.price[d][h].toFixed(2),
      ...['re', 'dam', 'discom', 'pack1', 'pdc'].map(k => v[k][h].toFixed(1))]));
  const bids = D.bids.filter(r => c < 0 || r[1] === D.clusters[c]);
  table($('bids'), ['Cluster', 'Block', 'Start', 'Step', 'Buy MW', 'Limit ₹/MWh'], bids.map(r => r.slice(1)));
}

$('sc').onchange = tiles;
$('cl').onchange = () => { tiles(); replay(); };
$('day').onchange = replay;
let timer;
$('play').onclick = () => {
  if (timer) { clearInterval(timer); timer = null; $('play').textContent = 'Play days'; return; }
  $('play').textContent = 'Pause';
  timer = setInterval(() => { $('day').value = (+$('day').value + 1) % D.dates.length; replay(); }, 1500);
};
table($('ladder'), ['Step', 'Reliability %', 'Losses %', 'EBITDA %', 'Weakest cluster %', 'RE used %', 'EBITDA ₹ cr'],
  D.ladder.map(r => [r.policy, ...['reliability', 'losses', 'margin', 'min_margin', 're_used'].map(k => r[k].toFixed(1)), r.ebitda.toFixed(0)]));
tiles(); replay();
</script></body></html>
"""


def build():
    data = json.dumps(payload(), separators=(",", ":")).replace("</", "<\\/")
    dest = ROOT / "submission" / "Demo_Dashboard.html"
    dest.write_text(PAGE.replace("__DATA__", data))
    return dest


if __name__ == "__main__":
    print(build())
