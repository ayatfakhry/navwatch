"""Download broadcast navigation and precise orbit files from the BKG open IGS archive."""
from __future__ import annotations

import os
import urllib.error
import urllib.request
from datetime import date

BKG = "https://igs.bkg.bund.de/root_ftp/IGS"
ESA = "http://navigation-office.esa.int/products/gnss-products"
GFZ = "https://isdc-data.gfz.de/gnss/products/final"
GPS0 = date(1980, 1, 6)


def gps_week(d: date) -> int:
    return (d - GPS0).days // 7


def doy(d: date) -> int:
    return d.timetuple().tm_yday


def urls_nav(d: date) -> list[str]:
    y, n = d.year, doy(d)
    return [
        f"{BKG}/BRDC/{y}/{n:03d}/BRDC00IGS_R_{y}{n:03d}0000_01D_MN.rnx.gz",
        f"{BKG}/BRDC/{y}/{n:03d}/BRD400DLR_S_{y}{n:03d}0000_01D_MN.rnx.gz",
        f"{BKG}/BRDC/{y}/{n:03d}/BRDC00WRD_R_{y}{n:03d}0000_01D_MN.rnx.gz",
    ]


def urls_sp3(d: date, source: str = "esa") -> list[str]:
    """Final orbits and clocks, no login needed. esa and gfz carry GPS and Galileo; igs is GPS only."""
    y, n, w = d.year, doy(d), gps_week(d)
    if source == "esa":
        return [f"{ESA}/{w}/ESA0MGNFIN_{y}{n:03d}0000_01D_05M_ORB.SP3.gz"]
    if source == "gfz":
        return [f"{GFZ}/w{w}/GFZ0OPSFIN_{y}{n:03d}0000_01D_05M_ORB.SP3.gz",
                f"{GFZ}/w{w}/GFZ0OPSFIN_{y}{n:03d}0000_01D_15M_ORB.SP3.gz"]
    if source == "igs":
        return [f"{BKG}/products/{w}/IGS0OPSFIN_{y}{n:03d}0000_01D_15M_ORB.SP3.gz"]
    raise ValueError(source)


def _get(urls: list[str], cache: str) -> str | None:
    os.makedirs(cache, exist_ok=True)
    for u in urls:
        dest = os.path.join(cache, u.rsplit("/", 1)[1])
        if os.path.exists(dest) and os.path.getsize(dest) > 1000:
            return dest
    for u in urls:
        dest = os.path.join(cache, u.rsplit("/", 1)[1])
        try:
            with urllib.request.urlopen(u, timeout=60) as r, open(dest, "wb") as f:
                f.write(r.read())
            if os.path.getsize(dest) > 1000:
                return dest
        except (urllib.error.URLError, TimeoutError, OSError):
            continue
    return None


def get_nav(d: date, cache: str) -> str | None:
    return _get(urls_nav(d), cache)


def get_sp3(d: date, cache: str, source: str = "esa") -> str | None:
    return _get(urls_sp3(d, source), cache)
