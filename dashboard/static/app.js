/* Static dashboard: results from window.DATA (filled by dashboard/build_static.py from results/ through
 * dashboard/data.py) and a live detector demo (dashboard/static/detect.js, checked against Python). */
(function () {
  "use strict";
  const D = window.DATA, NW = window.NWDetect;
  const GC = { "NANU": "#1f5fa8", "E14/E18": "#7a8696", "Expired message": "#d95f02", "Cluster (valid msg)": "#e6a23c",
               "Unexplained": "#b42318", "G03 noise": "#1a7f4b" };
  const $ = s => document.querySelector(s);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const md = s => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  const fx = (v, d) => v == null ? "n/a" : Number(v).toFixed(d);
  const big = v => Number(v).toLocaleString("en-US");
  const src = (...items) => { const seen = []; items.forEach(it => { const l = typeof it === "string" ? `<code>${esc(it)}</code>` : `<code>${esc(it.source)}</code> → <code>${esc(it.path)}</code>`; if (!seen.includes(l)) seen.push(l); }); return `<div class="src">Source: ${seen.join("; ")}</div>`; };
  function scale(d0, d1, r0, r1, log) {
    const f = log ? Math.log10 : x => x, a = f(d0), b = f(d1), s = v => r0 + (f(v) - a) / (b - a) * (r1 - r0);
    s.ticks = () => { if (log) { const t = []; for (let e = Math.ceil(a); e <= Math.floor(b); e++) t.push(10 ** e); return t; }
      const span = d1 - d0, s0 = 10 ** Math.floor(Math.log10(span / 5)), st = [1, 2, 5, 10].map(k => k * s0).find(k => span / k <= 6), t = []; for (let v = Math.ceil(d0 / st) * st; v <= d1 + 1e-9; v += st) t.push(+v.toFixed(6)); return t; };
    return s;
  }
  const tick = t => t >= 1000 ? (t / 1000) + "k" : Number.isInteger(t) ? String(t) : String(+t.toPrecision(3));
  function frame(w, h, m, xs, ys, xl, yl, xt) {
    let g = `<svg viewBox="0 0 ${w} ${h}" role="img">`;
    ys.ticks().forEach(t => { const y = ys(t); g += `<line x1="${m.l}" x2="${w - m.r}" y1="${y}" y2="${y}" stroke="#e7edf4"/><text x="${m.l - 6}" y="${y + 4}" text-anchor="end">${tick(t)}</text>`; });
    (xt || xs.ticks().map(t => [t, tick(t)])).forEach(([t, l]) => { g += `<text x="${xs(t)}" y="${h - m.b + 16}" text-anchor="middle">${esc(l)}</text>`; });
    g += `<line x1="${m.l}" x2="${w - m.r}" y1="${h - m.b}" y2="${h - m.b}" stroke="#9aa6b5"/><text x="${(m.l + w - m.r) / 2}" y="${h - 4}" text-anchor="middle">${esc(xl)}</text>`;
    return g + `<text transform="translate(12 ${(m.t + h - m.b) / 2}) rotate(-90)" text-anchor="middle">${esc(yl)}</text>`;
  }
  const poly = (pts, c, w, dash) => `<polyline fill="none" stroke="${c}" stroke-width="${w}" ${dash ? `stroke-dasharray="${dash}"` : ""} points="${pts.map(p => p.join(",")).join(" ")}"/>`;
  const legend = items => `<div class="legend">${items.map(([n, c]) => `<span><i style="background:${c}"></i>${esc(n)}</span>`).join("")}</div>`;
  document.querySelectorAll("nav.tabs button").forEach(b => b.addEventListener("click", () => {
    document.querySelectorAll("nav.tabs button").forEach(x => x.setAttribute("aria-selected", x === b));
    document.querySelectorAll("section.panel").forEach(p => p.classList.toggle("active", p.id === b.dataset.tab));
  }));
  $("#status").innerHTML = md(D.status);

  // ------------------------------------------------------------------ events
  const O = D.overview, R = D.review, EV = D.events.rows;
  $("#ev-kpis").innerHTML = [
    [big(O.events.value), "events in the stored run", O.events],
    [big(R.past.value), "used a GPS message past its fit interval", R.past],
    [`${O.days.value} d · ${O.sats.value}`, "test days · satellites", O.days],
    [big(O.epochs.value), "satellite epochs tested", O.epochs],
  ].map(([v, l]) => `<div class="card kpi"><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join("");
  $("#ev-run").innerHTML = `Stored run: version <code>${esc(O.run_version.value)}</code>, message selection <code>${esc(O.selection.value)}</code>; test days ${esc(O.test_days.value)}, reference ${esc(O.ref_days.value)}. Thresholds: ` +
    Object.entries(O.thresholds).map(([k, v]) => `${k === "G" ? "GPS" : "Galileo"} ${fx(v.value, 2)} m`).join(", ") + "." + src(O.run_version, O.selection, O.thresholds.G);
  const active = new Set(R.groups.map(g => g.short));
  $("#ev-chips").innerHTML = R.groups.map(g => `<button aria-pressed="true" data-g="${esc(g.short)}"><span class="dot" style="background:${GC[g.short]}"></span>${esc(g.short)} (${g.n.value})</button>`).join("");
  document.querySelectorAll("#ev-chips button").forEach(b => b.addEventListener("click", () => {
    const g = b.dataset.g; if (active.has(g)) active.delete(g); else active.add(g); b.setAttribute("aria-pressed", active.has(g)); drawEvents();
  }));
  function drawEvents() {
    const rows = EV.filter(r => active.has(r.short)), w = 900, h = 330, m = { l: 56, r: 14, t: 12, b: 40 };
    const t = s => Date.parse(s.replace(" ", "T") + "Z");
    const all = EV.map(r => t(r.start)), t0 = Math.min(...all), t1 = Math.max(...all);
    const xs = scale(t0 - 3 * 864e5, t1 + 3 * 864e5, m.l, w - m.r), ys = scale(1, 1e5, h - m.b, m.t, true);
    const xt = []; for (let mo = 4; mo <= 9; mo++) { const d = Date.UTC(2024, mo, 1); if (d >= t0 - 3 * 864e5 && d <= t1 + 3 * 864e5) xt.push([d, new Date(d).toLocaleString("en", { month: "short", timeZone: "UTC" }) + " 2024"]); }
    let g = frame(w, h, m, xs, ys, "event start (UTC)", "peak SISRE (m, log scale)", xt);
    rows.forEach(r => { g += `<circle cx="${xs(t(r.start)).toFixed(1)}" cy="${ys(Math.max(1, r.peak_sisre_m)).toFixed(1)}" r="4.5" fill="${GC[r.short]}" fill-opacity=".75" stroke="#fff"><title>${esc(r.sat)} ${esc(r.start)}: ${fx(r.peak_sisre_m, 2)} m, message age up to ${fx(r.max_age_h, 2)} h (${esc(r.short)})</title></circle>`; });
    $("#ev-chart").innerHTML = g + "</svg>" + src(D.events.source);
    $("#ev-table").innerHTML = `<table><thead><tr><th>Satellite</th><th>Start (UTC)</th><th>Epochs</th><th>Peak SISRE (m)</th><th>Peak orbit (m)</th><th>Peak clock (m)</th><th>Max msg age (h)</th><th>Health flag</th><th>Group</th><th>Reference</th></tr></thead><tbody>` +
      rows.map(r => `<tr><td>${esc(r.sat)}</td><td>${esc(r.start)}</td><td>${r.epochs}</td><td>${fx(r.peak_sisre_m, 2)}</td><td>${fx(r.peak_orbit_m, 2)}</td><td>${fx(r.peak_clock_m, 2)}</td><td class="${r.message_past_validity ? "bad" : ""}">${fx(r.max_age_h, 2)}</td><td>${r.health_flag_set ? "set" : "no"}</td><td><span class="dot" style="background:${GC[r.short]}"></span>${esc(r.short)}</td><td style="text-align:left">${esc(r.reference)}</td></tr>`).join("") + "</tbody></table>";
    $("#ev-count").textContent = `${rows.length} of ${EV.length} events shown.`;
  }
  drawEvents();

  // ------------------------------------------------------------------ expired messages
  const A = D.age.rows;
  (function () {
    const w = 900, h = 340, m = { l: 56, r: 14, t: 14, b: 40 };
    const xs = scale(-6, 7, m.l, w - m.r), ys = scale(1, 1000, h - m.b, m.t, true);
    let g = frame(w, h, m, xs, ys, "hours since the message reference time (toe)", "3D orbit error (m, log scale)");
    g += `<rect x="${xs(-2)}" y="${m.t}" width="${xs(2) - xs(-2)}" height="${h - m.b - m.t}" fill="#1a7f4b" fill-opacity=".08"/><text x="${xs(0)}" y="${m.t + 14}" text-anchor="middle" fill="#1a7f4b">fit interval</text>`;
    g += `<rect x="${xs(3)}" y="${m.t}" width="${xs(4) - xs(3)}" height="${h - m.b - m.t}" fill="#d95f02" fill-opacity=".1"/><text x="${xs(3.5)}" y="${m.t + 14}" text-anchor="middle" fill="#d95f02">age of the ${R.past.value} events</text>`;
    [["max", "#b42318", "4 3"], ["p95", "#d95f02", ""], ["median", "#1f5fa8", ""]].forEach(([k, c, dash]) => {
      g += poly(A.map(r => [xs(r.hour_bin + 0.5).toFixed(1), ys(Math.max(1, r[k])).toFixed(1)]), c, 2.2, dash);
      A.forEach(r => { g += `<circle cx="${xs(r.hour_bin + 0.5).toFixed(1)}" cy="${ys(Math.max(1, r[k])).toFixed(1)}" r="3" fill="${c}"><title>${r.hour_bin} to ${r.hour_bin + 1} h: ${k} ${fx(r[k], 1)} m (${r.n} epochs)</title></circle>`; });
    });
    $("#age-chart").innerHTML = g + "</svg>" + legend([["median", "#1f5fa8"], ["95th percentile", "#d95f02"], ["max", "#b42318"]]) + src(D.age.source, D.age.data);
    $("#age-table").innerHTML = `<table><thead><tr><th>Hours since toe</th><th>Epochs</th><th>Median (m)</th><th>95th pct (m)</th><th>Max (m)</th><th>Inside fit interval</th></tr></thead><tbody>` +
      A.map(r => `<tr><td>${r.hour_bin} to ${r.hour_bin + 1}</td><td>${r.n}</td><td>${fx(r.median, 1)}</td><td>${fx(r.p95, 1)}</td><td>${fx(r.max, 1)}</td><td class="${r.inside_fit_interval ? "good" : "bad"}">${r.inside_fit_interval ? "yes" : "no"}</td></tr>`).join("") + "</tbody></table>";
    const S = D.age.selection.value;
    $("#sel-table").innerHTML = `<table><thead><tr><th>Selection rule</th><th>Epochs</th><th>Message age (h)</th><th>Epochs past validity</th><th>Median 3D error (m)</th><th>Max 3D error (m)</th></tr></thead><tbody>` +
      Object.entries(S).map(([k, v]) => `<tr><td>${k === "icd" ? "ICD (v0.2.0 default)" : "legacy (v0.1.0)"}</td><td>${v.epochs}</td><td>${fx(v.age_h_min, 2)} to ${fx(v.age_h_max, 2)}</td><td class="${v.epochs_beyond_validity ? "bad" : "good"}">${v.epochs_beyond_validity}</td><td>${fx(v.err_3d_median_m, 2)}</td><td>${fx(v.err_3d_max_m, 2)}</td></tr>`).join("") + "</tbody></table>" + src(D.age.selection);
    const P = R.past_single.value;
    $("#past-list").innerHTML = `${R.past.value} of ${R.total.value} events happened while a message past its fit interval was in use (rule: ${esc(R.rule.value)}); ${R.past_cluster.value} of them are in the 4 to 5 September cluster. The single-satellite ones:` +
      `<ul>${P.map(p => `<li><b>${esc(p.sat)}</b> from ${esc(p.start)}: orbit error ${fx(p.peak_orbit_m, 1)} m, clock ${fx(p.peak_clock_m, 2)} m, message age ${fx(p.max_age_h, 2)} h</li>`).join("")}</ul>` + src(R.past, R.past_cluster, R.past_single);
  })();

  // ------------------------------------------------------------------ sensitivity
  (function () {
    const rows = D.injection.rows, w = 900, h = 320, m = { l: 56, r: 14, t: 14, b: 40 };
    const mags = [...new Set(rows.map(r => r.magnitude_m))].sort((a, b) => a - b);
    const xs = scale(Math.min(...mags), Math.max(...mags), m.l, w - m.r, true), ys = scale(0, 100, h - m.b, m.t);
    let g = frame(w, h, m, xs, ys, "injected clock fault (m, log scale)", "faults detected (%)", mags.map(v => [v, String(v)]));
    const thr = O.thresholds.G.value;
    g += `<line x1="${xs(thr)}" x2="${xs(thr)}" y1="${m.t}" y2="${h - m.b}" stroke="#7a8696" stroke-dasharray="4 3"/><text x="${xs(thr) + 4}" y="${m.t + 12}">threshold</text>`;
    [["step", "#1f5fa8"], ["ramp", "#d95f02"]].forEach(([k, c]) => {
      const r = rows.filter(x => x.kind === k).sort((a, b) => a.magnitude_m - b.magnitude_m);
      g += poly(r.map(x => [xs(x.magnitude_m).toFixed(1), ys(100 * x.prob).toFixed(1)]), c, 2.4);
      r.forEach(x => { g += `<circle cx="${xs(x.magnitude_m).toFixed(1)}" cy="${ys(100 * x.prob).toFixed(1)}" r="3.5" fill="${c}"><title>${k} ${x.magnitude_m} m: ${fx(100 * x.prob, 1)}% of ${x.n}</title></circle>`; });
    });
    $("#inj-chart").innerHTML = g + "</svg>" + legend([["step", "#1f5fa8"], ["ramp over 30 min", "#d95f02"]]) + src(D.injection.source, O.thresholds.G);
    $("#inj-table").innerHTML = `<table><thead><tr><th>Kind</th><th>Size (m)</th><th>Faults</th><th>Detected</th><th>Median delay (min)</th><th>90th pct delay (min)</th></tr></thead><tbody>` +
      rows.map(x => `<tr><td>${esc(x.kind)}</td><td>${x.magnitude_m}</td><td>${x.n}</td><td>${fx(100 * x.prob, 1)}%</td><td>${fx(x.median_delay_min, 1)}</td><td>${fx(x.p90_delay_min, 1)}</td></tr>`).join("") + "</tbody></table>";
  })();

  // ------------------------------------------------------------------ detector demo
  const P = D.protocol.value;
  $("#dm-proto").innerHTML = `Detector settings: ${P.min_epochs} consecutive epochs over the threshold, alarms less than ${P.gap_epochs + 1} epochs apart merged, ${P.epoch_s / 60}-minute epochs.` + src(D.protocol);
  function demo() {
    const sys = $("#dm-sys").value, cal = { median: O.calibration[sys].median.value, sigma: O.calibration[sys].sigma.value };
    const thr = O.thresholds[sys].value, kind = $("#dm-kind").value, gapOn = $("#dm-gap").checked || kind === "spikes";
    const o = { hours: 12, fault: +$("#dm-mag").value, kind, start: 5, dur: +$("#dm-dur").value, gap: gapOn ? [3.5, 4.5] : null, seed: +$("#dm-seed").value };
    if (kind === "spikes") o.gap = [4, 6];
    const s = NW.synthetic(cal, o), pp = { ...P, contiguous: $("#dm-rule").value === "v0.2" }, r = NW.detect(s.minutes, s.sisre, thr, pp);
    const w = 900, h = 300, m = { l: 50, r: 14, t: 14, b: 40 }, ymax = Math.max(thr * 1.5, ...s.sisre) * 1.08;
    const xs = scale(0, 720, m.l, w - m.r), ys = scale(0, ymax, h - m.b, m.t);
    let g = frame(w, h, m, xs, ys, "time (h)", "SISRE (m)", [0, 2, 4, 6, 8, 10, 12].map(v => [v * 60, String(v)]));
    if (o.gap) g += `<rect x="${xs(o.gap[0] * 60)}" y="${m.t}" width="${xs(o.gap[1] * 60) - xs(o.gap[0] * 60)}" height="${h - m.b - m.t}" fill="#7a8696" fill-opacity=".12"/><text x="${xs((o.gap[0] + o.gap[1]) * 30)}" y="${m.t + 12}" text-anchor="middle">no data</text>`;
    r.events.forEach(e => { g += `<rect x="${xs(e.start) - 3}" y="${m.t}" width="${xs(e.end) - xs(e.start) + 6}" height="${h - m.b - m.t}" fill="#b42318" fill-opacity=".12"/>`; });
    g += `<line x1="${m.l}" x2="${w - m.r}" y1="${ys(thr)}" y2="${ys(thr)}" stroke="#b42318" stroke-dasharray="5 4"/><text x="${w - m.r - 4}" y="${ys(thr) - 5}" text-anchor="end" fill="#b42318">threshold ${fx(thr, 2)} m</text>`;
    let segs = [[]]; s.minutes.forEach((t, i) => { if (i && t - s.minutes[i - 1] > 7.5) segs.push([]); segs[segs.length - 1].push([xs(t).toFixed(1), ys(s.sisre[i]).toFixed(1)]); });
    segs.forEach(sg => { g += poly(sg, "#1f5fa8", 1.4); });
    s.minutes.forEach((t, i) => { if (r.alarm[i]) g += `<circle cx="${xs(t).toFixed(1)}" cy="${ys(s.sisre[i]).toFixed(1)}" r="3" fill="#b42318"/>`; });
    $("#dm-chart").innerHTML = g + "</svg>" + legend([["synthetic SISRE", "#1f5fa8"], ["alarm epochs / events", "#b42318"]]);
    $("#dm-out").innerHTML = r.events.length ? `<div class="card alert"><b>${r.events.length} event${r.events.length > 1 ? "s" : ""}</b>: ` +
      r.events.map(e => `${fx(e.start / 60, 2)} h to ${fx(e.end / 60, 2)} h, ${e.epochs} epoch${e.epochs > 1 ? "s" : ""}, peak ${fx(e.peak, 2)} m`).join("; ") + "</div>" :
      `<div class="card okbox"><b>No event.</b></div>`;
  }
  ["#dm-sys", "#dm-kind", "#dm-mag", "#dm-dur", "#dm-gap", "#dm-rule", "#dm-seed"].forEach(id => $(id).addEventListener("input", demo));
  demo();

  // ------------------------------------------------------------------ limits
  $("#lim-review").innerHTML = D.review_notes.map(s => `<li>${md(s)}</li>`).join("");
  $("#lim-readme").innerHTML = D.limits.map(s => `<li>${md(s)}</li>`).join("");
})();
