"""Turn an ``engine.simulate`` report into display-ready structures.

Everything here is server-side and dependency-free: the templates render the
returned dicts as HTML/inline SVG, so the visualisation page needs no JS.
"""
from __future__ import annotations

from . import structure

DNA_FLANK = 30          # bases shown on each side of the cut
BLOCK = 50              # residues per protein alignment row
CHART_W, CHART_H = 720, 160

# Residue classes -> CSS class (colours live in the template)
RESIDUE_CLASS = {
    **dict.fromkeys("AVILMFWC", "hydrophobic"),
    **dict.fromkeys("STNQYGP", "polar"),
    **dict.fromkeys("KRH", "basic"),
    **dict.fromkeys("DE", "acidic"),
}


def _gaps(n: int) -> list[dict]:
    # distinct dicts: cells are mutated later (cut marker), so never share one
    return [{"ch": "-", "cls": "gap"} for _ in range(n)]


def dna_view(report: dict) -> dict:
    """Aligned original/edited DNA rows around the cut site."""
    orig, edited = report["original"], report["edited"]
    guide, cut = report["guide"], report["cut_position"]
    s, e = report["edit_start"], report["edit_end"]
    inserted = e - s
    removed = inserted - report["dna_delta"]

    ws = max(0, min(cut, s) - DNA_FLANK)
    we = min(len(orig), max(cut, s + removed) + DNA_FLANK)

    pam_len = len(guide["pam"])
    if guide["strand"] == "+":
        pam_range = (guide["end"], guide["end"] + pam_len)
    else:
        pam_range = (guide["start"] - pam_len, guide["start"])

    # Gapped, equal-length rows: deletions gap the edited row, insertions
    # gap the original row, so the two stay column-aligned.
    top, bottom = [], []
    for i in range(ws, we):
        if i == s:
            top += _gaps(inserted)
            bottom += [{"ch": c, "cls": "ins"} for c in edited[s:e]]
        if s <= i < s + removed:
            top.append({"ch": orig[i], "cls": "del"})
            bottom.append({"ch": "-", "cls": "gap"})
            continue
        cls = ""
        if guide["start"] <= i < guide["end"]:
            cls = "guide"
        elif pam_range[0] <= i < pam_range[1]:
            cls = "pam"
        top.append({"ch": orig[i], "cls": cls})
        shifted = i + inserted - removed if i >= s + removed else i
        bottom.append({"ch": edited[shifted], "cls": ""})
    if s >= we:  # edit sits exactly at the right edge
        top += _gaps(inserted)
        bottom += [{"ch": c, "cls": "ins"} for c in edited[s:e]]

    # Column index of the cut line (before the inserted block, if any).
    cut_col = cut - ws + (inserted if cut > s else 0)
    for row in (top, bottom):
        if 0 <= cut_col < len(row):
            row[cut_col]["cls"] = (row[cut_col]["cls"] + " cut").strip()

    # chunk into rows of 60 columns for wrapping
    def chunk(row):
        return [row[i:i + 60] for i in range(0, len(row), 60)]

    return {
        "window_start": ws + 1,
        "row_pairs": list(zip(chunk(top), chunk(bottom))),
        "strand": guide["strand"],
        "guide": guide["protospacer"],
        "pam": guide["pam"],
    }


def protein_view(report: dict) -> dict:
    comp = report["protein_comparison"]
    a_row, b_row, marks = comp["aligned_original"], comp["aligned_edited"], comp["marks"]

    def cells(row):
        out = []
        for ch, mk in zip(row, marks):
            cls = "gap" if ch == "-" else RESIDUE_CLASS.get(ch, "polar")
            if mk != "=":
                cls += " changed"
            out.append({"ch": ch, "cls": cls})
        return out

    rows = []
    a_cells, b_cells = cells(a_row), cells(b_row)
    pos_a = pos_b = 0
    for i in range(0, len(a_cells), BLOCK):
        top, bot = a_cells[i:i + BLOCK], b_cells[i:i + BLOCK]
        rows.append({
            "start_a": pos_a + 1,
            "start_b": pos_b + 1,
            "original": top,
            "edited": bot,
            "marks": marks[i:i + BLOCK],
        })
        pos_a += sum(c["ch"] != "-" for c in top)
        pos_b += sum(c["ch"] != "-" for c in bot)

    la, lb = len(report["original_protein"]), len(report["edited_protein"])
    scale = 700 / max(la, lb, 1)
    # Edited-protein bar as runs of identical (blue) / differing (red) residues.
    segments, x = [], 0.0
    for ch, mk in zip(b_row, marks):
        if ch == "-":
            continue  # residue absent from the edited protein
        changed = mk != "="
        if segments and segments[-1]["changed"] == changed:
            segments[-1]["w"] += scale
        else:
            segments.append({"x": x, "w": scale, "changed": changed})
        x += scale
    for seg in segments:
        seg["x"], seg["w"] = round(seg["x"], 1), round(seg["w"], 1)
    bar = {"orig_w": round(la * scale, 1), "segments": segments,
           "has_change": comp["first_difference"] is not None}
    return {"rows": rows, "bar": bar}


def hydropathy_chart(report: dict) -> dict:
    """SVG polyline points for Kyte-Doolittle hydropathy of both proteins."""
    orig, edit = report["original_hydropathy"], report["edited_hydropathy"]
    n = max(len(orig), len(edit), 2)
    lo, hi = -4.5, 4.5

    def pts(values):
        return " ".join(
            f"{i / (n - 1) * CHART_W:.1f},{(hi - v) / (hi - lo) * CHART_H:.1f}"
            for i, v in enumerate(values)
        )

    return {
        "width": CHART_W, "height": CHART_H,
        "zero_y": round(hi / (hi - lo) * CHART_H, 1),
        "original": pts(orig), "edited": pts(edit),
        "n": n,
    }


def model_3d(report: dict) -> dict:
    """Schematic 3D C-alpha traces of both proteins for the canvas viewer.

    Both chains are centred on the original's centroid (not their own), so the
    shared N-terminal prefix overlays exactly and divergence is visible.
    """
    comp = report["protein_comparison"]
    # per residue: changed flag and its partner residue in the other protein
    # ('-' = no counterpart, i.e. deleted/inserted)
    changed = {"orig": [], "edit": []}
    partner = {"orig": [], "edit": []}
    pidx = {"orig": [], "edit": []}      # index of the matching residue in the other chain (-1 = none)
    ia = ib = 0
    for a, b, mk in zip(comp["aligned_original"], comp["aligned_edited"], comp["marks"]):
        if a != "-":
            changed["orig"].append(mk != "=")
            partner["orig"].append(b)
            pidx["orig"].append(ib if b != "-" else -1)
        if b != "-":
            changed["edit"].append(mk != "=")
            partner["edit"].append(a)
            pidx["edit"].append(ia if a != "-" else -1)
        ia += a != "-"
        ib += b != "-"

    chains = {
        "original": structure.build_backbone(report["original_protein"]),
        "edited": structure.build_backbone(report["edited_protein"]),
    }
    orig_xyz = chains["original"]["coords"]
    n = max(len(orig_xyz), 1)
    c = [sum(p[k] for p in orig_xyz) / n for k in range(3)]
    out = {}
    start = report.get("cds_start", 0)
    for name, flags, pair, idx, protein, dna in (
            ("original", changed["orig"], partner["orig"], pidx["orig"], report["original_protein"], report["original"]),
            ("edited", changed["edit"], partner["edit"], pidx["edit"], report["edited_protein"], report["edited"])):
        ch = chains[name]
        n_res = len(ch["coords"])
        out[name] = {
            "seq": protein[:n_res],
            "partner": "".join(pair[:n_res]),
            "partner_idx": idx[:n_res],
            "codons": [dna[start + 3 * k: start + 3 * k + 3] for k in range(n_res)],
            "effect": comp["effect"],
            "first_diff": comp["first_difference"],
            "coords": [[round(p[k] - c[k], 1) for k in range(3)] for p in ch["coords"]],
            "ss": ch["ss"],
            "changed": [int(f) for f in flags[:len(ch["coords"])]],
            "stats": structure.ss_fractions(ch["ss"]),
        }
    return out


LEVELS = {
    "none": "Little or no effect",
    "mild": "Possible effect",
    "severe": "Likely breaks the protein",
}


def plain_summary(report: dict) -> dict:
    """One-sentence, jargon-free description of what an edit did to the protein."""
    comp = report["protein_comparison"]
    effect = comp["effect"]
    before, after = len(report["original_protein"]), len(report["edited_protein"])
    delta = report["dna_delta"]
    changed = comp["marks"].count("x")

    if effect == "silent":
        head, detail, level = ("No change to the protein",
                               "The DNA letters changed, but they still spell exactly the same protein.", "none")
    elif effect == "missense":
        head = "Some amino acids were swapped" if changed != 1 else "One amino acid was swapped"
        detail = (f"{changed} amino acid{'s' if changed != 1 else ''} now differ. "
                  f"The protein is still {after} amino acids long and may work a little differently.")
        level = "mild"
    elif effect.startswith("nonsense"):
        head, level = "The protein is cut short", "severe"
        detail = f"A new 'stop' signal appears, so the protein ends after {after} of its {before} amino acids."
    elif effect.startswith("frameshift"):
        head, level = "The protein is scrambled after the edit", "severe"
        n = abs(delta)
        detail = (f"The edit shifted the reading frame by {n} DNA letter{'s' if n != 1 else ''}, "
                  "so every amino acid after it changes")
        detail += (f" and the protein stops early, at {after} of {before} amino acids. " if after < before else ". ")
        detail += "This usually switches the gene off."
    elif effect == "in-frame indel":
        n = abs(delta) // 3
        head, level = (f"{n} amino acid{'s' if n != 1 else ''} {'added' if delta > 0 else 'removed'}", "mild")
        detail = "The rest of the protein stays in the same order, so it may still work."
    else:  # start-loss
        head, level = "No protein would be made", "severe"
        detail = "The start signal was destroyed, so the cell can't begin building the protein."
    return {"headline": head, "detail": detail, "level": level, "level_label": LEVELS[level],
            "technical": effect}


def ortholog_summary(sim: dict) -> dict:
    """Plain-English summary of a cross-species swap."""
    n, total = len(sim["selected_positions"]), len(sim["substitutions"])
    gene, donor = sim["human"]["gene"], sim["donor"]["key"].replace("-", " ")
    if not n:
        return {"headline": "Nothing swapped", "level": "none", "level_label": LEVELS["none"],
                "detail": f"No differences were selected, so human {gene} is unchanged.",
                "technical": "no change"}
    detail = (f"Human {gene} is {sim['identity_pct']}% the same as the {donor} version. "
              f"After these swaps it would be {sim['identity_after_pct']}% the same. "
              f"It would take {len(sim['plan'])} guide{'s' if len(sim['plan']) != 1 else ''} and "
              f"{sim['nt_changes']} DNA letter change{'s' if sim['nt_changes'] != 1 else ''}.")
    if sim["unreachable"]:
        detail += f" {sim['unreachable']} swap{'s are' if sim['unreachable'] != 1 else ' is'} too far from a cut for Cas9."
    return {"headline": f"{n} of {total} differences swapped in", "detail": detail, "level": "mild",
            "level_label": "Simulated mix", "technical": sim["report"]["protein_comparison"]["effect"]}


def build_protein_context(report: dict) -> dict:
    """Context for the protein/3D/hydropathy partials (no guide-specific DNA view)."""
    return {
        "report": report,
        "protein": protein_view(report),
        "hydropathy": hydropathy_chart(report),
        "model3d": model_3d(report),
        "summary": plain_summary(report),
    }


def build_context(report: dict) -> dict:
    return {
        "report": report,
        "dna": dna_view(report),
        "protein": protein_view(report),
        "hydropathy": hydropathy_chart(report),
        "model3d": model_3d(report),
        "summary": plain_summary(report),
    }
