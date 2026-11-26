"""Schematic 3D backbone model of a protein, generated locally.

This is NOT a structure prediction (no folding physics, no AlphaFold/ESMFold).
It does two simple, documented things:

1. Assigns secondary structure (helix / strand / coil) per residue from
   Chou-Fasman propensities.
2. Lays the C-alpha trace out as ideal geometry for each segment (alpha-helix,
   extended strand, flexible coil) joined by turns biased towards the chain's
   centre so it stays compact.

The layout is deterministic and only depends on the residues seen so far, so
two proteins sharing an N-terminal prefix share identical coordinates for it.
That makes the point where an edit changes the protein easy to see.
"""
from __future__ import annotations

import math
import random

# Chou-Fasman propensities (helix, sheet)
PA = {"E": 1.51, "M": 1.45, "A": 1.42, "L": 1.21, "K": 1.16, "F": 1.13, "Q": 1.11,
      "W": 1.08, "I": 1.08, "V": 1.06, "D": 1.01, "H": 1.00, "R": 0.98, "T": 0.83,
      "S": 0.77, "C": 0.70, "Y": 0.69, "N": 0.67, "P": 0.57, "G": 0.57}
PB = {"V": 1.70, "I": 1.60, "Y": 1.47, "F": 1.38, "W": 1.37, "L": 1.30, "C": 1.19,
      "T": 1.19, "Q": 1.10, "M": 1.05, "R": 0.93, "N": 0.89, "H": 0.87, "A": 0.83,
      "S": 0.75, "G": 0.75, "K": 0.74, "P": 0.55, "D": 0.54, "E": 0.37}

WINDOW = 6
MIN_RUN = {"H": 4, "E": 3}
CA_STEP = 3.8          # Å between consecutive C-alpha atoms (coil)
HELIX_R, HELIX_RISE, HELIX_TWIST = 2.3, 1.5, math.radians(100)
STRAND_RISE, STRAND_ZIG = 3.3, 0.8
MAX_RESIDUES = 6000


def assign_secondary_structure(protein: str) -> str:
    """One char per residue: H (helix), E (strand) or C (coil)."""
    n = len(protein)
    ss = []
    for i in range(n):
        w = protein[max(0, i - WINDOW // 2): i + WINDOW // 2 + 1]
        pa = sum(PA.get(a, 1.0) for a in w) / len(w)
        pb = sum(PB.get(a, 1.0) for a in w) / len(w)
        if pa > 1.03 and pa >= pb:
            ss.append("H")
        elif pb > 1.05 and pb > pa:
            ss.append("E")
        else:
            ss.append("C")
    # drop runs too short to form a real element
    i = 0
    while i < n:
        j = i
        while j < n and ss[j] == ss[i]:
            j += 1
        if ss[i] in MIN_RUN and j - i < MIN_RUN[ss[i]]:
            ss[i:j] = ["C"] * (j - i)
        i = j
    return "".join(ss)


# -- tiny vector helpers (3-tuples; avoids a numpy dependency here) ----------
def _add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _mul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def _dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    m = math.sqrt(_dot(a, a)) or 1.0
    return (a[0] / m, a[1] / m, a[2] / m)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _perp(d, rng):
    """A random unit vector perpendicular to d."""
    r = _norm((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)))
    return _norm(_sub(r, _mul(d, _dot(r, d))))


def build_backbone(protein: str, seed: int = 7) -> dict:
    """Return {"coords": [[x, y, z], ...], "ss": "HHHEEC..."} for the protein."""
    protein = protein[:MAX_RESIDUES]
    ss = assign_secondary_structure(protein)
    rng = random.Random(seed)
    pos = (0.0, 0.0, 0.0)
    d = (0.0, 0.0, 1.0)
    coords: list[tuple] = []
    sums = [0.0, 0.0, 0.0]

    def centre():
        n = max(len(coords), 1)
        return (sums[0] / n, sums[1] / n, sums[2] / n)

    def push(p):
        coords.append(p)
        sums[0] += p[0]; sums[1] += p[1]; sums[2] += p[2]

    i = 0
    while i < len(protein):
        j = i
        while j < len(protein) and ss[j] == ss[i]:
            j += 1
        kind, length = ss[i], j - i
        u = _perp(d, rng)
        v = _cross(d, u)

        if kind == "H":
            for k in range(length):
                t = k * HELIX_TWIST
                push(_add(pos, _add(
                    _add(_mul(u, HELIX_R * (math.cos(t) - 1)), _mul(v, HELIX_R * math.sin(t))),
                    _mul(d, HELIX_RISE * k))))
            pos = _add(pos, _mul(d, HELIX_RISE * length))
        elif kind == "E":
            for k in range(length):
                push(_add(_add(pos, _mul(d, STRAND_RISE * k)),
                          _mul(u, STRAND_ZIG if k % 2 else 0.0)))
            pos = _add(pos, _mul(d, STRAND_RISE * length))
        else:
            for _ in range(length):
                d = _norm(_add(d, _mul(_perp(d, rng), 1.3)))
                pos = _add(pos, _mul(d, CA_STEP))
                push(pos)
        # turn towards the chain's centre (keeps it globular) with some noise
        to_centre = _norm(_sub(centre(), pos))
        d = _norm(_add(_add(_mul(d, 0.1), _mul(to_centre, 1.0)), _mul(_perp(d, rng), 0.4)))
        i = j

    return {"coords": coords, "ss": ss}


def ss_fractions(ss: str) -> dict:
    n = len(ss) or 1
    return {"helix": round(100 * ss.count("H") / n), "strand": round(100 * ss.count("E") / n),
            "coil": round(100 * ss.count("C") / n)}
