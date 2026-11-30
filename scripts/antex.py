"""Satellite antenna phase-centre offsets from an ANTEX file, as a radial correction for the broadcast orbit.

Broadcast orbits refer to the antenna phase centre of the ionosphere-free signal pair (GPS L1/L2, Galileo E1/E5a),
the precise SP3 files to the centre of mass. The satellite z-axis points to the Earth, so the phase centre sits
z metres below the centre of mass and the broadcast radial component is about z_if lower than the precise one.
Only the z offset is used (x and y are under 1.5 m for GPS and tiny against the 7 m-per-metre weight in SISRE).
"""
import re
from datetime import datetime
from pathlib import Path

F = {"G01": 1575.42, "G02": 1227.60, "E01": 1575.42, "E05": 1176.45}


def read_atx(path):
    """{svn: [(valid_from, valid_to, {freq: (north, east, up)})]} for GPS and Galileo satellites."""
    out, cur, freq, valid = {}, None, None, [None, None]
    with open(path, errors="replace") as f:
        for line in f:
            lab = line[60:80].strip()
            if lab == "START OF ANTENNA":
                cur, valid, freq = {"f": {}}, [datetime(1900, 1, 1), datetime(2200, 1, 1)], None
                svn = None
            elif cur is None:
                continue
            elif lab == "TYPE / SERIAL NO":
                s = (line[40:50].split() or [""])[0]
                svn = s if re.fullmatch(r"[GE]\d{3}", s) else None
            elif lab == "VALID FROM":
                p = line[:43].split()
                valid[0] = datetime(*map(int, p[:5]))
            elif lab == "VALID UNTIL":
                p = line[:43].split()
                valid[1] = datetime(*map(int, p[:5]))
            elif lab == "START OF FREQUENCY":
                freq = line[3:6]
            elif lab == "NORTH / EAST / UP" and freq:
                n, e, u = (float(x) / 1000.0 for x in line[:30].split())
                cur["f"][freq] = (n, e, u)
            elif lab == "END OF ANTENNA":
                if svn and cur["f"]:
                    out.setdefault(svn, []).append((valid[0], valid[1], cur["f"]))
                cur = None
    return out


def z_if(freqs, system):
    a, b = ("G01", "G02") if system == "G" else ("E01", "E05")
    if a not in freqs or b not in freqs:
        return None
    fa, fb = F[a] ** 2, F[b] ** 2
    return (fa * freqs[a][2] - fb * freqs[b][2]) / (fa - fb)


def lookup(atx, svn, when):
    for v0, v1, fr in atx.get(svn, []):
        if v0 <= when < v1:
            return fr
    return None
