"""What did each event mean for a user? Range error and position error for a receiver in Cairo, and a world map.

For every event epoch the broadcast-minus-precise error of the satellite is turned into the range error a receiver
sees (clock error minus the line-of-sight part of the orbit error). The position error is what a plain least-squares
fix would show if that one range were wrong and all other satellites were right, using the real geometry: all GPS and
Galileo satellites above a 10 degree mask, one receiver clock per system. This is a bias-to-position mapping, not a
simulation of any receiver: real receivers can detect and exclude a bad range (RAIM) when enough satellites are in view.
"""
import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from _load import load_all  # noqa: E402
from navwatch import detect, fetch  # noqa: E402
from navwatch.sp3 import read_sp3  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--events", required=True)
ap.add_argument("--ref-end", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--cache", default=str(ROOT / "data" / "cache"))
ap.add_argument("--min-peak", type=float, default=3.0, help="only events whose peak error is at least this (m)")
ap.add_argument("--lag", default=None)
ap.add_argument("--maps", type=int, default=4, help="number of world maps (largest events)")
a = ap.parse_args()
OUT = Path(a.out)
MASK = np.radians(10.0)
A_E, F = 6378137.0, 1 / 298.257223563


def geodetic_to_ecef(lat, lon, h=0.0):
    lat, lon = np.radians(lat), np.radians(lon)
    e2 = F * (2 - F)
    n = A_E / np.sqrt(1 - e2 * np.sin(lat) ** 2)
    return np.array([(n + h) * np.cos(lat) * np.cos(lon), (n + h) * np.cos(lat) * np.sin(lon),
                     (n * (1 - e2) + h) * np.sin(lat)])


def enu_matrix(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    return np.array([[-np.sin(lo), np.cos(lo), 0],
                     [-np.sin(la) * np.cos(lo), -np.sin(la) * np.sin(lo), np.cos(la)],
                     [np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]])


def rac_to_ecef(pos, vel, d):
    r = pos / np.linalg.norm(pos)
    c = np.cross(pos, vel)
    c /= np.linalg.norm(c)
    al = np.cross(c, r)
    return d[0] * r + d[1] * al + d[2] * c


def fix_error(users, sats, vis, k, b, sys_of):
    """Position error (E, N, U) at each user from a bias b on satellite k. users Mx3, sats Sx3, vis MxS bool."""
    M, S = vis.shape
    e = sats[None, :, :] - users[:, None, :]
    e /= np.linalg.norm(e, axis=2, keepdims=True)
    G = np.zeros((M, S, 5))
    G[:, :, :3] = -e
    G[:, :, 3] = (sys_of == "G")[None, :]
    G[:, :, 4] = (sys_of == "E")[None, :]
    W = vis.astype(float)
    N = np.einsum("msi,ms,msj->mij", G, W, G) + 1e-9 * np.eye(5)
    rhs = G[:, k, :] * (b * W[:, k])[:, None]
    x = np.linalg.solve(N, rhs[:, :, None])[:, :, 0]
    n_by_sys = np.stack([(vis & (sys_of == "G")[None, :]).sum(1), (vis & (sys_of == "E")[None, :]).sum(1)], 1)
    ok = (n_by_sys[:, 0] >= 1) & (n_by_sys[:, 1] >= 1) & (vis.sum(1) >= 6)
    return x[:, :3], ok, vis.sum(1)


al = load_all(a.data)
cal = detect.calibrate(al[al.day <= a.ref_end])
ev = pd.read_csv(a.events, parse_dates=["start", "end"])
ev = ev[ev.peak_sisre_m >= a.min_peak].reset_index(drop=True)
cairo = geodetic_to_ecef(30.0444, 31.2357, 20.0)
Rc = enu_matrix(30.0444, 31.2357)
sp_cache = {}
rows, maps = [], []
lat_g, lon_g = np.meshgrid(np.arange(-85, 86, 5.0), np.arange(-180, 180, 5.0), indexing="ij")
cells = np.array([geodetic_to_ecef(la, lo) for la, lo in zip(lat_g.ravel(), lon_g.ravel())])
_la, _lo = np.radians(lat_g.ravel()), np.radians(lon_g.ravel())
UP = cells / np.linalg.norm(cells, axis=1, keepdims=True)
EV = np.stack([-np.sin(_lo), np.cos(_lo), 0 * _lo], 1)
NV = np.stack([-np.sin(_la) * np.cos(_lo), -np.sin(_la) * np.sin(_lo), np.cos(_la)], 1)
for ei, e in ev.iterrows():
    d0 = e.start.date()
    key = d0
    if key not in sp_cache:
        sp_cache.clear()
        p = fetch.get_sp3(d0, a.cache, "esa")
        sp_cache[key] = read_sp3(p, "GE")
    sp = sp_cache[key]
    if e.sat not in sp:
        continue
    sats = sorted(sp)
    k = sats.index(e.sat)
    times = sp[e.sat][0]
    res = al[(al.sat == e.sat) & (al.day == str(d0))].copy()
    res["time"] = pd.to_datetime(res["time"])
    res = res[(res.time >= e.start) & (res.time <= e.end)]
    off = cal["offset"].get(e.sat, 0.0)
    vis_min, und_min, hmax, vmax, bmax, nvis_list = 0, 0, 0.0, 0.0, 0.0, []
    sat_sys = np.array([s[0] for s in sats])
    best = (0.0, None)
    for _, r in res.iterrows():
        try:
            i = times.index(r.time.to_pydatetime())
        except ValueError:
            continue
        if i < 1 or i >= len(times) - 1:
            continue
        P = np.array([sp[s][1][i] for s in sats if len(sp[s][1]) == len(times)]) if False else None
        P = np.zeros((len(sats), 3))
        okp = np.ones(len(sats), bool)
        for j, s in enumerate(sats):
            if len(sp[s][1]) != len(times):
                okp[j] = False
                continue
            P[j] = sp[s][1][i]
        v = (sp[e.sat][1][i + 1] - sp[e.sat][1][i - 1]) / 600.0
        dx = rac_to_ecef(sp[e.sat][1][i], v, np.array([r.dR - off, r.dA, r.dC]))
        los = P[k] - cairo
        los_u = los / np.linalg.norm(los)
        b = (r.dclk if np.isfinite(r.dclk) else 0.0) - los_u @ dx
        # visibility of all satellites from Cairo
        enu = (Rc @ (P - cairo).T).T
        el = np.arcsin(enu[:, 2] / np.linalg.norm(enu, axis=1))
        vis = (el >= MASK) & okp
        if not vis[k]:
            continue
        err, ok, nv = fix_error(cairo[None, :], P, vis[None, :], k, b, sat_sys)
        enu_err = Rc @ err[0]
        h, vtc = float(np.hypot(enu_err[0], enu_err[1])), float(abs(enu_err[2]))
        vis_min += 5
        declared = (r.health != 0) or (r.get("accuracy", 1.0) < 0) or (r.get("accuracy", 1.0) >= 1000)
        if declared:
            continue
        und_min += 5
        bmax = max(bmax, abs(b))
        hmax, vmax = max(hmax, h), max(vmax, vtc)
        nvis_list.append(int(nv[0]))
        if h > best[0]:
            best = (h, i)
    rows.append(dict(sat=e.sat, start=e.start, end=e.end, event_minutes=int((e.end - e.start).total_seconds() / 60) + 5,
                     peak_sisre_m=e.peak_sisre_m, minutes_visible_from_cairo=vis_min, minutes_visible_and_not_declared=und_min,
                     max_range_error_not_declared_m=round(bmax, 2), max_horizontal_error_not_declared_m=round(hmax, 2),
                     max_vertical_error_not_declared_m=round(vmax, 2),
                     median_sats_in_view=int(np.median(nvis_list)) if nvis_list else None,
                     notice=e.get("notice", e.get("reference", ""))))
    maps.append((ei, e, sp, sats, k, off, d0))
imp = pd.DataFrame(rows)
OUT.mkdir(exist_ok=True)
imp.to_csv(OUT / "user_impact_cairo.csv", index=False)
print(imp.drop(columns=["notice"]).to_string())


# ---- world map: for the largest events that were not declared at some point, where would it have been felt?
lag = pd.read_csv(a.lag) if a.lag else None
CITIES = {"Cairo": (30.04, 31.24), "London": (51.5, -0.1), "New York": (40.7, -74.0), "Tokyo": (35.7, 139.7),
          "Sydney": (-33.9, 151.2), "Sao Paulo": (-23.5, -46.6), "Cape Town": (-33.9, 18.4), "Delhi": (28.6, 77.2)}
und_events = []
for m in maps:
    ei, e, sp, sats, k, off, d0 = m
    row = lag[(lag.sat == e.sat) & (pd.to_datetime(lag.start) == e.start)]
    if len(row) and row.declared_by.iloc[0] != "already declared before the alarm":
        und_events.append(m)
und_events = [m for m in sorted(und_events, key=lambda m: -m[1].peak_sisre_m) if m[1].sat != 'G07'][:a.maps]  # G07 24-27 May carried a health flag throughout
if und_events:
    fig, axs = plt.subplots(2, 2, figsize=(13, 7), squeeze=False)
    sat_sys_all = None
    for ax, m in zip(axs.ravel(), und_events):
        ei, e, sp, sats, k, off, d0 = m
        times = sp[e.sat][0]
        sat_sys_all = np.array([s[0] for s in sats])
        res = al[(al.sat == e.sat) & (al.day == str(d0))].copy()
        res["time"] = pd.to_datetime(res["time"])
        res = res[(res.time >= e.start) & (res.time <= e.end)]
        H = np.zeros(len(cells))
        T = np.zeros(len(cells))
        for _, r in res.iterrows():
            declared = (r.health != 0) or (r.get("accuracy", 1.0) < 0) or (r.get("accuracy", 1.0) >= 1000)
            if declared:
                continue
            try:
                i = times.index(r.time.to_pydatetime())
            except ValueError:
                continue
            if i < 1 or i >= len(times) - 1:
                continue
            P = np.zeros((len(sats), 3))
            okp = np.ones(len(sats), bool)
            for j, s in enumerate(sats):
                if len(sp[s][1]) != len(times):
                    okp[j] = False
                else:
                    P[j] = sp[s][1][i]
            v = (sp[e.sat][1][i + 1] - sp[e.sat][1][i - 1]) / 600.0
            dx = rac_to_ecef(sp[e.sat][1][i], v, np.array([r.dR - off, r.dA, r.dC]))
            los = P[k][None, :] - cells
            los_u = los / np.linalg.norm(los, axis=1, keepdims=True)
            b = (r.dclk if np.isfinite(r.dclk) else 0.0) - los_u @ dx
            vec = P[None, :, :] - cells[:, None, :]
            el = np.arcsin(np.einsum("msi,mi->ms", vec, UP) / np.linalg.norm(vec, axis=2))
            vis = (el >= MASK) & okp[None, :]
            err, ok, nv = fix_error(cells, P, vis, k, 1.0, sat_sys_all)
            hh = np.hypot(np.einsum("mi,mi->m", err, EV), np.einsum("mi,mi->m", err, NV)) * np.abs(b)
            seen = vis[:, k] & ok
            H = np.where(seen, np.maximum(H, hh), H)
            T += seen * 5
        im = ax.pcolormesh(lon_g, lat_g, np.where(T.reshape(lat_g.shape) > 0, H.reshape(lat_g.shape), np.nan),
                           cmap="viridis", vmin=0, shading="auto")
        ax.set_facecolor("#eeeeee")
        for n_, (la, lo) in CITIES.items():
            ax.plot(lo, la, "o", ms=3, color="#c0392b" if n_ == "Cairo" else "k")
            ax.text(lo + 3, la + 2, n_, fontsize=6)
        ax.set_xlim(-180, 180)
        ax.set_ylim(-85, 85)
        ax.set_title(f"{e.sat}  {e.start:%d %b %Y %H:%M}-{e.end:%H:%M} UTC, peak {e.peak_sisre_m:g} m (not declared)", fontsize=8)
        plt.colorbar(im, ax=ax, label="largest horizontal position error (m)", shrink=0.8)
        ax.set_xlabel("longitude")
        ax.set_ylabel("latitude")
    for ax in axs.ravel()[len(und_events):]:
        ax.axis("off")
    fig.suptitle("Where an undeclared satellite error would have shifted a position fix (grey = satellite never above 10 degrees)", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "user_impact_map.png", dpi=130)
    print("map written", len(und_events))
