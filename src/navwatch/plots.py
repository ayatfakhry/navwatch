"""Figures for the integrity report."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

COL = {"G": "#1f6f78", "E": "#c4572e"}


def summary_figure(d: pd.DataFrame, ev: pd.DataFrame, path: str, thr: dict) -> None:
    fig, ax = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    # 1: distribution of calibrated SISRE by system
    for s, g in d.groupby("sys"):
        ax[0, 0].hist(g.sisre_c.clip(upper=4), bins=80, alpha=0.6, color=COL[s], label=f"{s} (n={len(g):,})")
        ax[0, 0].axvline(thr[s], color=COL[s], ls="--", lw=1)
    ax[0, 0].set_yscale("log")
    ax[0, 0].set_xlabel("SISRE after radial-offset calibration (m, clipped at 4)")
    ax[0, 0].set_ylabel("5-minute epochs")
    ax[0, 0].set_title("Error distribution and alarm threshold")
    ax[0, 0].legend()
    # 2: daily RMS per system
    d = d.assign(day=d.time.dt.date)
    rms = d.groupby(["day", "sys"]).sisre_c.apply(lambda x: (x.clip(upper=50) ** 2).mean() ** 0.5).unstack()
    for s in rms:
        ax[0, 1].plot(rms.index, rms[s], color=COL[s], label=s)
    ax[0, 1].set_ylabel("daily RMS SISRE (m)")
    ax[0, 1].set_title("Daily constellation SISRE")
    ax[0, 1].legend()
    ax[0, 1].tick_params(axis="x", rotation=30)
    # 3: per-satellite median
    med = d.groupby("sat").sisre_c.median().sort_values()
    ax[1, 0].bar(range(len(med)), med.values, color=[COL[s[0]] for s in med.index])
    ax[1, 0].set_xticks(range(len(med)))
    ax[1, 0].set_xticklabels(med.index, rotation=90, fontsize=6)
    ax[1, 0].set_ylabel("median SISRE (m)")
    ax[1, 0].set_title("Per-satellite median error")
    # 4: event timeline
    if len(ev):
        sats = sorted(ev.sat.unique())
        for _, r in ev.iterrows():
            y = sats.index(r.sat)
            ax[1, 1].plot([r.start, r.end], [y, y], lw=6, color=COL[r.sat[0]],
                          alpha=1.0 if r.health_flag_set else 0.45, solid_capstyle="butt")
        ax[1, 1].set_yticks(range(len(sats)))
        ax[1, 1].set_yticklabels(sats)
    ax[1, 1].set_title("Detected events (pale = broadcast health flag never set)")
    ax[1, 1].tick_params(axis="x", rotation=30)
    fig.savefig(path, dpi=140)
    fig.savefig(path.replace(".png", ".svg"))
    plt.close(fig)


def event_figure(d: pd.DataFrame, sat: str, start, end, path: str, pad_h: float = 6) -> None:
    pad = pd.Timedelta(hours=pad_h)
    g = d[(d.sat == sat) & (d.time >= start - pad) & (d.time <= end + pad)]
    fig, ax = plt.subplots(2, 1, figsize=(10, 5.5), sharex=True, constrained_layout=True)
    ax[0].plot(g.time, g.dclk, label="clock", color="#c4572e")
    ax[0].plot(g.time, g.dRc, label="radial", color="#1f6f78")
    ax[0].plot(g.time, g.dA, label="along", color="#6a8f3b", lw=0.8)
    ax[0].plot(g.time, g.dC, label="cross", color="#7b5ea7", lw=0.8)
    ax[0].set_ylabel("error (m)")
    ax[0].legend(ncol=4)
    ax[0].set_title(f"{sat}: broadcast minus precise")
    ax[1].plot(g.time, g.sisre_c, color="k")
    ax[1].plot(g.time, g.thr, color="red", ls="--", lw=1, label="alarm threshold")
    ax[1].set_ylabel("SISRE (m)")
    hb = g[g.health != 0]
    if len(hb):
        ax[1].scatter(hb.time, [g.sisre_c.max() * 0.95] * len(hb), s=6, color="orange", label="health flag set")
    ax[1].legend()
    fig.savefig(path, dpi=140)
    plt.close(fig)
