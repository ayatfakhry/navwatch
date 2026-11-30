/* Port of navwatch.detect (flag_epochs + events) for one satellite, and of the synthetic series in
 * dashboard/data.py. tests/test_dashboard.py runs both in Node and compares them with the Python code. */
(function (root) {
  "use strict";
  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1) >>> 0;
      t = (t ^ ((t + (Math.imul(t ^ (t >>> 7), t | 61) >>> 0)) >>> 0)) >>> 0;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  // cal = {median, sigma}; returns {minutes, sisre}
  function synthetic(cal, o) {
    const n = Math.floor(o.hours * 12), rnd = mulberry32(o.seed), vals = [];
    for (let i = 0; i < n; i++) {
      const u1 = Math.max(rnd(), 1e-12), u2 = rnd();
      const z = Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2), t = i / 12;
      let f = 0;
      if (o.kind === "spikes") {
        if (o.gap && (i === Math.floor(o.gap[0] * 12) - 1 || i === Math.floor(o.gap[1] * 12))) f = o.fault;
      } else if (t >= o.start && t < o.start + o.dur) {
        f = o.kind === "step" ? o.fault : o.fault * Math.min(1, (i - Math.floor(o.start * 12) + 1) / 6);
      }
      vals.push(Math.abs(cal.median + cal.sigma * z + f));
    }
    const minutes = [], sisre = [];
    for (let i = 0; i < n; i++) {
      if (o.gap && i / 12 >= o.gap[0] && i / 12 < o.gap[1]) continue;
      minutes.push(i * 5); sisre.push(vals[i]);
    }
    return { minutes, sisre };
  }
  // p = {min_epochs, gap_epochs, epoch_s, contiguous}
  function detect(minutes, sisre, thr, p) {
    const n = sisre.length, over = sisre.map(v => v > thr), seg = new Array(n);
    let s = 0;
    for (let i = 0; i < n; i++) {
      if (i > 0 && p.contiguous && (minutes[i] - minutes[i - 1]) * 60 > 1.5 * p.epoch_s) s++;
      seg[i] = s;
    }
    const pers = new Array(n).fill(false);
    for (let i = p.min_epochs - 1; i < n; i++) {
      let ok = true;
      for (let k = 0; k < p.min_epochs; k++) if (!over[i - k] || seg[i - k] !== seg[i]) { ok = false; break; }
      pers[i] = ok;
    }
    const alarm = pers.slice();
    for (let i = 0; i < n; i++) for (let k = 1; k < p.min_epochs; k++) if (i + k < n && seg[i + k] === seg[i] && pers[i + k]) alarm[i] = true;
    for (let i = 0; i < n; i++) alarm[i] = alarm[i] && over[i];
    const events = []; let cur = null;
    for (let i = 0; i < n; i++) {
      if (!alarm[i]) continue;
      if (cur && (minutes[i] - cur.end) * 60 / p.epoch_s > p.gap_epochs + 1) { events.push(cur); cur = null; }
      if (!cur) cur = { start: minutes[i], end: minutes[i], epochs: 0, peak: 0 };
      cur.end = minutes[i]; cur.epochs++; cur.peak = Math.max(cur.peak, sisre[i]);
    }
    if (cur) events.push(cur);
    events.forEach(e => { e.peak = Math.round(e.peak * 100) / 100; });
    return { alarm, events };
  }
  const api = { mulberry32, synthetic, detect };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.NWDetect = api;
})(this);
