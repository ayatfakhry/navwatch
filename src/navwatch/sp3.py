"""SP3-c/d reader (positions in metres, clocks in seconds)."""
from __future__ import annotations

import gzip
from datetime import datetime

import numpy as np


def read_sp3(path: str, systems: str = "GE") -> dict:
    """Return {sat: (times list[datetime], pos Nx3 m, clk N s)}; bad clocks become NaN."""
    opener = gzip.open if str(path).endswith(".gz") else open
    data: dict[str, list] = {}
    t = None
    with opener(path, "rt", errors="replace") as fh:
        for line in fh:
            if line.startswith("*"):
                f = line[1:].split()
                sec = float(f[5])
                t = datetime(int(f[0]), int(f[1]), int(f[2]), int(f[3]), int(f[4]), int(sec))
            elif line.startswith("P") and t is not None:
                sat = line[1:4].replace(" ", "0")
                if sat[0] not in systems:
                    continue
                try:
                    x, y, z, c = (float(line[4 + 14 * k : 18 + 14 * k]) for k in range(4))
                except ValueError:
                    continue
                if x == 0.0 and y == 0.0 and z == 0.0:
                    continue
                clk = np.nan if c >= 999999.0 else c * 1e-6
                data.setdefault(sat, []).append((t, x * 1e3, y * 1e3, z * 1e3, clk))
    out = {}
    for sat, rows in data.items():
        out[sat] = (
            [r[0] for r in rows],
            np.array([[r[1], r[2], r[3]] for r in rows]),
            np.array([r[4] for r in rows]),
        )
    return out
