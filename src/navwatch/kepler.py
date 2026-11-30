"""Broadcast ephemeris to ECEF position and satellite clock (IS-GPS-200 / Galileo OS SIS ICD)."""
from __future__ import annotations

import math
from datetime import datetime

import numpy as np

GPS_EPOCH = datetime(1980, 1, 6)
C = 299792458.0
OMEGA_E = 7.2921151467e-5
GM = {"G": 3.986005e14, "E": 3.986004418e14, "C": 3.986004418e14}
OMEGA = {"G": OMEGA_E, "E": OMEGA_E, "C": 7.292115e-5}   # BeiDou ICD value
BDT_MINUS_GPST = -14.0                                        # seconds
F_REL = {"G": -4.442807633e-10, "E": -4.442807309e-10, "C": -4.442807309e-10}


def gps_seconds(t: datetime) -> tuple[int, float]:
    d = t - GPS_EPOCH
    s = d.days * 86400 + d.seconds + d.microseconds * 1e-6
    return int(s // 604800), s % 604800


def _wrap(dt: float) -> float:
    if dt > 302400:
        dt -= 604800
    elif dt < -302400:
        dt += 604800
    return dt


def kepler_E(M: float, e: float) -> float:
    E = M
    for _ in range(30):
        En = E + (M - E + e * math.sin(E)) / (1 - e * math.cos(E))
        if abs(En - E) < 1e-13:
            return En
        E = En
    return E


def sat_state(eph, t: datetime, relativistic: bool = False) -> tuple[np.ndarray, float]:
    """Return ECEF position (m) at GPS time t and the satellite clock offset (s).

    The clock is the broadcast polynomial. Precise (IGS/ESA) clocks do not contain the periodic
    relativistic term either, so it is left out by default and the two are comparable as they are.
    A receiver applies the term itself; pass relativistic=True to include it.
    """
    p = eph.p
    sysc = eph.system
    _, tow = gps_seconds(t)
    if sysc == "C":
        tow = (tow + BDT_MINUS_GPST) % 604800.0      # BeiDou time
    a = p["sqrta"] ** 2
    tk = _wrap(tow - p["toe"])
    n = math.sqrt(GM[sysc] / a**3) + p["dn"]
    M = p["m0"] + n * tk
    E = kepler_E(M, p["e"])
    sE, cE = math.sin(E), math.cos(E)
    nu = math.atan2(math.sqrt(1 - p["e"] ** 2) * sE, cE - p["e"])
    phi = nu + p["omega"]
    s2, c2 = math.sin(2 * phi), math.cos(2 * phi)
    u = phi + p["cus"] * s2 + p["cuc"] * c2
    r = a * (1 - p["e"] * cE) + p["crs"] * s2 + p["crc"] * c2
    inc = p["i0"] + p["idot"] * tk + p["cis"] * s2 + p["cic"] * c2
    xo, yo = r * math.cos(u), r * math.sin(u)
    oe = OMEGA[sysc]
    om = p["omega0"] + (p["omegadot"] - oe) * tk - oe * p["toe"]
    cO, sO = math.cos(om), math.sin(om)
    ci, si = math.cos(inc), math.sin(inc)
    pos = np.array([xo * cO - yo * ci * sO, xo * sO + yo * ci * cO, yo * si])
    dtc = _wrap(tow - gps_seconds(eph.toc)[1])
    clk = eph.af0 + eph.af1 * dtc + eph.af2 * dtc**2
    if relativistic:
        clk += F_REL[sysc] * p["e"] * p["sqrta"] * sE
    return pos, clk
