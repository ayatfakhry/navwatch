"""Minimal RINEX navigation file reader: RINEX 3 (GPS and Galileo) and RINEX 2 (GPS)."""
from __future__ import annotations

import gzip
from dataclasses import dataclass
from datetime import datetime

# Fields per broadcast orbit line group; GPS and Galileo both use 7 lines.
_KEYS_GPS = [
    ["iode", "crs", "dn", "m0"],
    ["cuc", "e", "cus", "sqrta"],
    ["toe", "cic", "omega0", "cis"],
    ["i0", "crc", "omega", "omegadot"],
    ["idot", "codes", "week", "l2p"],
    ["accuracy", "health", "tgd", "iodc"],
    ["ttx", "fit", "s1", "s2"],
]
_KEYS_GAL = [
    ["iode", "crs", "dn", "m0"],
    ["cuc", "e", "cus", "sqrta"],
    ["toe", "cic", "omega0", "cis"],
    ["i0", "crc", "omega", "omegadot"],
    ["idot", "source", "week", "s0"],
    ["accuracy", "health", "bgd_e5a", "bgd_e5b"],
    ["ttx", "s1", "s2", "s3"],
]


@dataclass
class Ephemeris:
    sat: str
    toc: datetime
    af0: float
    af1: float
    af2: float
    p: dict

    @property
    def system(self) -> str:
        return self.sat[0]


def _num(s: str) -> float:
    s = s.strip().replace("D", "E").replace("d", "e")
    return float(s) if s else 0.0


def _fields(line: str, start: int, n: int) -> list[float]:
    out = []
    for k in range(n):
        out.append(_num(line[start + 19 * k : start + 19 * (k + 1)]))
    return out


def read_nav(path: str, systems: str = "GE") -> list[Ephemeris]:
    """Read ephemeris records for the given systems (G=GPS, E=Galileo). RINEX 2 files (GPS only) are detected
    from the header and read with read_nav2."""
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", errors="replace") as fh:
        lines = fh.read().splitlines()
    if lines and lines[0][:9].strip().startswith("2"):
        return read_nav2(lines) if "G" in systems else []
    i = 0
    while i < len(lines) and "END OF HEADER" not in lines[i]:
        i += 1
    i += 1
    recs: list[Ephemeris] = []
    while i < len(lines):
        head = lines[i]
        sys_ = head[0:1]
        if sys_ not in ("G", "E", "R", "C", "J", "I", "S"):
            i += 1
            continue
        nlines = {"G": 8, "E": 8, "C": 8, "J": 8, "I": 8, "R": 4, "S": 4}[sys_]
        if sys_ not in systems:
            i += nlines
            continue
        try:
            toc = datetime(*[int(x) for x in head[4:23].split()])
            af0, af1, af2 = _fields(head, 23, 3)
            keys = _KEYS_GPS if sys_ == "G" else _KEYS_GAL
            p: dict = {}
            for k, names in enumerate(keys):
                vals = _fields(lines[i + 1 + k], 4, 4)
                p.update(dict(zip(names, vals)))
            recs.append(Ephemeris(head[:3].replace(" ", "0"), toc, af0, af1, af2, p))
        except (ValueError, IndexError):
            pass
        i += nlines
    return recs


def read_nav2(lines: list[str]) -> list[Ephemeris]:
    """RINEX 2 GPS navigation records (8 lines each, the same broadcast-orbit order as RINEX 3 GPS)."""
    i = 0
    while i < len(lines) and "END OF HEADER" not in lines[i]:
        i += 1
    i += 1
    recs: list[Ephemeris] = []
    while i + 7 < len(lines) + 1 and i < len(lines):
        head = lines[i]
        if not head[:2].strip():
            i += 1
            continue
        try:
            prn, yy = int(head[0:2]), int(head[3:5])
            year = 2000 + yy if yy < 80 else 1900 + yy
            mo, dd, hh, mi = (int(head[6 + 3 * k: 8 + 3 * k]) for k in range(4))
            toc = datetime(year, mo, dd, hh, mi, int(float(head[17:22])))
            af0, af1, af2 = _fields(head, 22, 3)
            p: dict = {}
            for k, names in enumerate(_KEYS_GPS):
                p.update(dict(zip(names, _fields(lines[i + 1 + k], 3, 4))))
            recs.append(Ephemeris(f"G{prn:02d}", toc, af0, af1, af2, p))
        except (ValueError, IndexError):
            pass
        i += 8
    return recs
