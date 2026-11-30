(function () {
  "use strict";
  var D = window.NW;
  var NS = "http://www.w3.org/2000/svg";
  var GROUPS = {
    nanu: { label: "Matches a GPS notice", color: "var(--s-nanu)", shape: "circle" },
    declared: { label: "Galileo E14/E18, declared not usable", color: "var(--s-declared)", shape: "square" },
    none: { label: "No notice found", color: "var(--s-none)", shape: "diamond" }
  };

  function $(s) { return document.querySelector(s); }
  function el(tag, attrs, text) {
    var n = document.createElement(tag);
    for (var k in attrs || {}) n.setAttribute(k, attrs[k]);
    if (text != null) n.textContent = text;
    return n;
  }
  function svg(tag, attrs) {
    var n = document.createElementNS(NS, tag);
    for (var k in attrs || {}) n.setAttribute(k, attrs[k]);
    return n;
  }
  function fmt(v) {
    if (v >= 1000) return Math.round(v).toLocaleString("en-US");
    if (v >= 100) return v.toFixed(1);
    return v.toFixed(2);
  }
  function count(f) { return D.events.filter(f).length; }
  function marker(shape, x, y, r, color) {
    var m;
    if (shape === "square") m = svg("rect", { x: x - r * 0.88, y: y - r * 0.88, width: r * 1.76, height: r * 1.76, rx: 1.5 });
    else if (shape === "diamond") m = svg("path", { d: "M" + x + " " + (y - r * 1.2) + "L" + (x + r * 1.2) + " " + y + "L" + x + " " + (y + r * 1.2) + "L" + (x - r * 1.2) + " " + y + "Z" });
    else m = svg("circle", { cx: x, cy: y, r: r });
    m.setAttribute("fill", color);
    m.setAttribute("stroke", "var(--surface)");
    m.setAttribute("stroke-width", "2");
    return m;
  }
  function legendItem(g) {
    var s = el("span");
    var ic = svg("svg", { width: 16, height: 16, viewBox: "0 0 16 16", "aria-hidden": "true" });
    ic.appendChild(marker(GROUPS[g].shape, 8, 8, 5, GROUPS[g].color));
    s.appendChild(ic);
    s.appendChild(document.createTextNode(" " + GROUPS[g].label));
    return s;
  }

  // ------------------------------------------------------------ key results
  (function tiles() {
    var total = D.events.length;
    var maxHor = Math.max.apply(null, D.impact.map(function (r) { return r.hor; }));
    var data = [
      { v: total, t: "events in the 2024 test period", lead: true },
      { v: count(function (e) { return e.group === "nanu"; }), t: "match a published GPS outage notice", g: "nanu" },
      { v: count(function (e) { return e.group === "declared"; }), t: "from two Galileo satellites already declared unusable", g: "declared" },
      { v: count(function (e) { return e.group === "none"; }), t: "with no notice found", g: "none" },
      { v: maxHor.toFixed(2) + " m", t: "largest horizontal shift seen from Cairo" }
    ];
    var box = $("#tiles");
    data.forEach(function (d) {
      var t = el("div", { class: "tile" + (d.lead ? " lead" : "") });
      t.appendChild(el("b", null, String(d.v)));
      var s = el("span");
      if (d.g) { var i = el("i"); i.style.background = GROUPS[d.g].color; s.appendChild(i); }
      s.appendChild(document.createTextNode(d.t));
      t.appendChild(s);
      box.appendChild(t);
    });
    var maxVer = Math.max.apply(null, D.impact.map(function (r) { return r.ver; }));
    $("#cairo-count").textContent = D.impact.length + " of " + D.cairo_events + " events qualify. The horizontal shift stays under " +
      Math.ceil(maxHor) + " m; the vertical shift reaches " + maxVer.toFixed(1) + " m.";
    var tb = $("#cairo-table");
    var head = el("thead"), hr = el("tr");
    ["Satellite", "Date", "Minutes", "Range (m)", "Horizontal (m)", "Vertical (m)"].forEach(function (h, i) {
      hr.appendChild(el("th", { scope: "col", class: i > 1 ? "num" : "" }, h));
    });
    head.appendChild(hr); tb.appendChild(head);
    var body = el("tbody");
    D.impact.forEach(function (r) {
      var tr = el("tr");
      tr.appendChild(el("td", { class: "sat" }, r.sat));
      tr.appendChild(el("td", null, r.start.slice(0, 10)));
      [r.minutes, r.rng.toFixed(2), r.hor.toFixed(2), r.ver.toFixed(2)].forEach(function (v) { tr.appendChild(el("td", { class: "num" }, String(v))); });
      body.appendChild(tr);
    });
    tb.appendChild(body);
  })();

  // ------------------------------------------------------------ events table
  (function table() {
    var state = { sys: "all", group: "all", key: "start", dir: 1 };
    var seg = $("#f-sys");
    [["all", "All"], ["GPS", "GPS"], ["Galileo", "Galileo"]].forEach(function (o) {
      var n = count(function (e) { return o[0] === "all" || e.sys === o[0]; });
      var b = el("button", { type: "button", role: "radio", "aria-checked": o[0] === "all" ? "true" : "false", "data-v": o[0] }, o[1] + " (" + n + ")");
      b.addEventListener("click", function () {
        state.sys = o[0];
        seg.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-checked", x === b ? "true" : "false"); });
        render();
      });
      seg.appendChild(b);
    });
    seg.addEventListener("keydown", function (ev) {
      if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft") return;
      var bs = Array.prototype.slice.call(seg.querySelectorAll("button"));
      var i = bs.indexOf(document.activeElement); if (i < 0) return;
      var j = (i + (ev.key === "ArrowRight" ? 1 : bs.length - 1)) % bs.length;
      bs[j].focus(); bs[j].click(); ev.preventDefault();
    });
    $("#f-group").addEventListener("change", function (ev) { state.group = ev.target.value; render(); });
    var ths = document.querySelectorAll("#ev-table thead th");
    ths.forEach(function (th) {
      th.tabIndex = 0;
      function go() {
        var k = th.getAttribute("data-k");
        state.dir = state.key === k ? -state.dir : (["peak", "clock", "orbit"].indexOf(k) >= 0 ? -1 : 1);
        state.key = k; render();
      }
      th.addEventListener("click", go);
      th.addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); go(); } });
    });
    function render() {
      var rows = D.events.filter(function (e) {
        return (state.sys === "all" || e.sys === state.sys) && (state.group === "all" || e.group === state.group);
      }).sort(function (a, b) {
        var x = a[state.key], y = b[state.key];
        return (x > y ? 1 : x < y ? -1 : 0) * state.dir;
      });
      ths.forEach(function (th) {
        th.setAttribute("aria-sort", th.getAttribute("data-k") === state.key ? (state.dir > 0 ? "ascending" : "descending") : "none");
      });
      var tb = $("#ev-table tbody");
      tb.textContent = "";
      rows.forEach(function (e) {
        var tr = el("tr");
        var c = el("td", { class: "sat" });
        var d = el("span", { class: "dot", "aria-hidden": "true" }); d.style.background = GROUPS[e.group].color;
        c.appendChild(d); c.appendChild(document.createTextNode(e.sat));
        tr.appendChild(c);
        tr.appendChild(el("td", null, e.start));
        tr.appendChild(el("td", null, e.end));
        tr.appendChild(el("td", { class: "num" }, fmt(e.peak)));
        tr.appendChild(el("td", { class: "num" }, fmt(e.clock)));
        tr.appendChild(el("td", { class: "num" }, fmt(e.orbit)));
        tr.appendChild(el("td", null, e.flag ? "Set" : "Not set"));
        tr.appendChild(el("td", { class: "wrap-cell" }, e.ref));
        tb.appendChild(tr);
      });
      if (!rows.length) {
        var tr = el("tr"); tr.appendChild(el("td", { colspan: 8 }, "No events match these filters.")); tb.appendChild(tr);
      }
      $("#f-count").textContent = rows.length + " of " + D.events.length + " events shown";
    }
    render();
  })();

  // ------------------------------------------------------------ timeline
  (function timeline() {
    var box = $("#timeline");
    var W = 1000, H = 330, m = { l: 52, r: 16, t: 14, b: 34 };
    var t = function (s) { return Date.parse(s.replace(" ", "T") + ":00Z"); };
    var t0 = Date.UTC(2024, 4, 15), t1 = Date.UTC(2024, 9, 1);
    var x = function (v) { return m.l + (v - t0) / (t1 - t0) * (W - m.l - m.r); };
    var lo = 0, hi = 5;
    var y = function (v) { return H - m.b - (Math.log10(Math.max(v, 1)) - lo) / (hi - lo) * (H - m.t - m.b); };
    var s = svg("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "Timeline of the 31 events of 2024 by start date and peak error on a log scale. The same data is in the events table." });
    for (var e = lo; e <= hi; e++) {
      s.appendChild(svg("line", { x1: m.l, x2: W - m.r, y1: y(Math.pow(10, e)), y2: y(Math.pow(10, e)), class: "grid" }));
      var lab = svg("text", { x: m.l - 8, y: y(Math.pow(10, e)) + 4, "text-anchor": "end" });
      lab.textContent = ["1 m", "10 m", "100 m", "1 km", "10 km", "100 km"][e];
      s.appendChild(lab);
    }
    for (var mo = 5; mo <= 9; mo++) {
      var d = Date.UTC(2024, mo, 1);
      s.appendChild(svg("line", { x1: x(d), x2: x(d), y1: m.t, y2: H - m.b, class: "grid" }));
      var tl = svg("text", { x: x(d), y: H - m.b + 20, "text-anchor": "middle" });
      tl.textContent = new Date(d).toLocaleString("en-GB", { month: "short", timeZone: "UTC" }) + " 2024";
      s.appendChild(tl);
    }
    s.appendChild(svg("line", { x1: m.l, x2: W - m.r, y1: H - m.b, y2: H - m.b, class: "axis" }));
    var tip = el("div", { class: "tip", role: "status" });
    box.appendChild(s); box.appendChild(tip);
    D.events.slice().sort(function (a, b) { return b.peak - a.peak; }).forEach(function (ev) {
      var g = svg("g", { tabindex: "0", role: "img", "aria-label": ev.sat + ", " + ev.start + " UTC, peak " + fmt(ev.peak) + " m, " + GROUPS[ev.group].label });
      var cx = x(t(ev.start)), cy = y(ev.peak);
      g.appendChild(svg("circle", { cx: cx, cy: cy, r: 12, fill: "transparent" }));
      g.appendChild(marker(GROUPS[ev.group].shape, cx, cy, 5.5, GROUPS[ev.group].color));
      function show() {
        var r = s.getBoundingClientRect(), br = box.getBoundingClientRect(), k = r.width / W;
        var off = r.left - br.left + box.scrollLeft;
        tip.textContent = "";
        tip.appendChild(el("b", null, ev.sat + "  "));
        tip.appendChild(document.createTextNode(ev.start + " UTC"));
        tip.appendChild(el("br"));
        tip.appendChild(document.createTextNode("Peak " + fmt(ev.peak) + " m · " + GROUPS[ev.group].label));
        tip.style.left = (off + Math.min(Math.max(cx * k, 120), r.width - 120)) + "px";
        tip.style.top = cy * k + "px";
        tip.classList.add("on");
      }
      function hide() { tip.classList.remove("on"); }
      g.addEventListener("mouseenter", show); g.addEventListener("focus", show);
      g.addEventListener("mouseleave", hide); g.addEventListener("blur", hide);
      s.appendChild(g);
    });
    ["nanu", "declared", "none"].forEach(function (k) { $("#tl-legend").appendChild(legendItem(k)); });
  })();

  // ------------------------------------------------------------ history small multiples
  (function history() {
    var order = ["GPS-IIR-A", "GPS-IIR-B", "GPS-IIR-M", "GPS-IIF", "GPS-IIIA", "GAL-1", "GAL-2"];
    var names = { "GPS-IIR-A": "GPS IIR-A", "GPS-IIR-B": "GPS IIR-B", "GPS-IIR-M": "GPS IIR-M", "GPS-IIF": "GPS IIF",
      "GPS-IIIA": "GPS III", "GAL-1": "Galileo GAL-1", "GAL-2": "Galileo GAL-2" };
    var years = [2020, 2021, 2022, 2023, 2024, 2025];
    var ymax = Math.ceil(Math.max.apply(null, D.history.map(function (r) { return r.median; })) * 5) / 5;
    var box = $("#history");
    var W = 260, H = 150, m = { l: 34, r: 10, t: 10, b: 24 };
    var x = function (yr) { return m.l + (yr - 2020) / 5 * (W - m.l - m.r); };
    var y = function (v) { return H - m.b - v / ymax * (H - m.t - m.b); };
    order.forEach(function (b) {
      var rows = D.history.filter(function (r) { return r.block === b; }).sort(function (p, q) { return p.year - q.year; });
      var color = b.indexOf("GAL") === 0 ? "var(--gal)" : "var(--gps)";
      var p = el("div", { class: "panel" });
      var h = el("h4", null, names[b] + " ");
      var sats = rows.map(function (r) { return r.sats; });
      h.appendChild(el("small", null, Math.min.apply(null, sats) === Math.max.apply(null, sats) ? sats[0] + " satellites" : Math.min.apply(null, sats) + " to " + Math.max.apply(null, sats) + " satellites"));
      p.appendChild(h);
      var s = svg("svg", { viewBox: "0 0 " + W + " " + H, role: "img",
        "aria-label": names[b] + " median error: " + rows.map(function (r) { return r.year + " " + r.median.toFixed(2) + " m"; }).join(", ") });
      for (var v = 0; v <= ymax + 1e-9; v += 0.2) {
        s.appendChild(svg("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), class: "grid" }));
        var tl = svg("text", { x: m.l - 6, y: y(v) + 4, "text-anchor": "end" }); tl.textContent = v.toFixed(1); s.appendChild(tl);
      }
      [2020, 2025].forEach(function (yr) {
        var t = svg("text", { x: x(yr), y: H - 6, "text-anchor": yr === 2020 ? "start" : "end" }); t.textContent = String(yr); s.appendChild(t);
      });
      s.appendChild(svg("polyline", { points: rows.map(function (r) { return x(r.year) + "," + y(r.median); }).join(" "), fill: "none", stroke: color, "stroke-width": 2, "stroke-linejoin": "round" }));
      rows.forEach(function (r) {
        var c = svg("circle", { cx: x(r.year), cy: y(r.median), r: 4, fill: color, stroke: "var(--surface)", "stroke-width": 2 });
        var ti = svg("title"); ti.textContent = r.year + ": median " + r.median.toFixed(3) + " m, 95th percentile " + r.p95.toFixed(3) + " m (" + r.sats + " satellites)";
        c.appendChild(ti); s.appendChild(c);
      });
      var last = rows[rows.length - 1];
      var lab = svg("text", { x: x(last.year) - 6, y: y(last.median) - 9, "text-anchor": "end" });
      lab.textContent = last.median.toFixed(2) + " m"; s.appendChild(lab);
      p.appendChild(s);
      box.appendChild(p);
    });
    var tb = $("#history-table");
    var hr = el("tr"); hr.appendChild(el("th", { scope: "col" }, "Block"));
    years.forEach(function (yr) { hr.appendChild(el("th", { scope: "col", class: "num" }, String(yr))); });
    var th = el("thead"); th.appendChild(hr); tb.appendChild(th);
    var body = el("tbody");
    order.forEach(function (b) {
      var tr = el("tr"); tr.appendChild(el("th", { scope: "row" }, names[b]));
      years.forEach(function (yr) {
        var r = D.history.filter(function (q) { return q.block === b && q.year === yr; })[0];
        tr.appendChild(el("td", { class: "num" }, r ? r.median.toFixed(3) : "-"));
      });
      body.appendChild(tr);
    });
    tb.appendChild(body);
  })();

  // ------------------------------------------------------------ maps
  (function maps() {
    var ext = D.map_extent; // lon0, lon1, latTop, latBottom
    var vb = (ext[0] + 180) + " " + (90 - ext[2]) + " " + (ext[1] - ext[0]) + " " + (ext[2] - ext[3]);
    var panels = [
      { id: "e12", sat: "E12", note: "Galileo, clock error, never health-flagged" },
      { id: "g17", sat: "G17", note: "GPS, before its health flag was set" },
      { id: "g20", sat: "G20", note: "GPS, no notice found" },
      { id: "g21", sat: "G21", note: "GPS, no notice found" }
    ];
    var start = { g17: "2024-05-17 00:00", g20: "2024-06-03 18:05", g21: "2024-08-10 19:25", e12: "2024-07-21 17:50" };
    var box = $("#maps");
    panels.forEach(function (p) {
      var ev = D.events.filter(function (e) { return e.sat === p.sat && e.start === start[p.id]; })[0];
      var f = el("figure", { class: "mapcard" });
      var cap = el("figcaption");
      cap.appendChild(el("b", null, p.sat));
      cap.appendChild(document.createTextNode("  " + ev.start.slice(0, 10) + ", " + ev.start.slice(11) + " to " + ev.end.slice(11) +
        " UTC, peak " + fmt(ev.peak) + " m. " + p.note + "."));
      f.appendChild(cap);
      var row = el("div", { class: "maprow" });
      var mb = el("div", { class: "mapbox" });
      mb.appendChild(el("img", { src: "assets/map_" + p.id + ".webp", alt: "Largest horizontal position error across the world for " + p.sat + " on " + ev.start.slice(0, 10) + ". Cairo is marked in red.", width: 595, height: 329, decoding: "async" }));
      var s = svg("svg", { viewBox: vb, preserveAspectRatio: "none", "aria-hidden": "true" });
      s.appendChild(svg("path", { d: window.NW_COAST }));
      mb.appendChild(s);
      row.appendChild(mb);
      var sc = el("div", { class: "scale" });
      sc.appendChild(el("img", { src: "assets/bar_" + p.id + ".webp", alt: "Colour scale for the " + p.sat + " panel, in metres" }));
      sc.appendChild(el("span", null, "metres"));
      row.appendChild(sc);
      f.appendChild(row);
      box.appendChild(f);
    });
  })();

  // ------------------------------------------------------------ 2025
  (function y2025() {
    var Y = D.y2025, odd = Y.none[0];
    $("#y25-text").textContent = "The detector raised " + Y.total + " raw events. " + Y.g21 + " of them are one satellite, GPS G21, which had no data in the " +
      "2025 reference window. Without that window it has no calibrated antenna offset, so its alarms reflect the missing calibration, not a fault. " +
      "Of the other " + Y.rest + " events, " + Y.declared + " are Galileo E14 and E18, " + Y.nanu + " match GPS outage notices, and Galileo " + odd.sat +
      " on " + odd.start.slice(0, 10) + " reached " + fmt(odd.peak_sisre_m) + " m with no notice found.";
    var rows = [
      ["G21, not calibrated", Y.g21, true],
      ["Galileo E14/E18", Y.declared],
      ["Match a GPS notice", Y.nanu],
      ["No notice (" + odd.sat + ")", Y.none.length]
    ];
    var box = $("#y25-bars");
    box.setAttribute("aria-label", "2025 events: " + rows.map(function (r) { return r[0] + " " + r[1]; }).join(", "));
    rows.forEach(function (r) {
      var b = el("div", { class: "brow" });
      b.appendChild(el("span", null, r[0]));
      var tr = el("div", { class: "track" }), fl = el("div", { class: "fill" + (r[2] ? " muted" : "") });
      fl.style.width = Math.max(r[1] / Y.total * 100, 0.8) + "%";
      tr.appendChild(fl); b.appendChild(tr);
      b.appendChild(el("b", null, String(r[1])));
      box.appendChild(b);
    });
  })();
})();
