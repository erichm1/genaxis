"""Turn a finished edit into avatar traits: which body region, colour, size and material.

This is an illustration layer, not a phenotype predictor. Nothing here knows what
a real person would look like or be able to do. It only maps:

* which gene was edited         -> body region (eyes, ears, nose, muscle, chest, blood)
* the donor animal              -> colour
* how much of the human-to-animal gap the edit closed -> size/strength
* the kind of tissue            -> surface material (glass, membrane, moist, fibre, vessel)
"""
from __future__ import annotations

import math

from . import engine, orthologs

MATERIAL_NAMES = {
    "glass": "glassy, light-catching",
    "membrane": "thin, finely ridged membrane",
    "moist": "moist, glossy",
    "fibre": "striped muscle fibre",
    "vessel": "branching blood vessels",
}


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _trait(spec: dict, *, strength: float, direction: str, color: str, source: str, why: str) -> dict:
    """direction: 'gain' (bigger, coloured), 'loss' (smaller, grey) or 'changed' (marked, same size)."""
    scale = {"gain": 1 + spec["size"] * strength, "loss": 1 - 0.25 * strength, "changed": 1.0}[direction]
    return {
        "region": spec["region"], "label": spec["label"], "material": spec["material"],
        "material_name": MATERIAL_NAMES[spec["material"]],
        "color": "#94a3b8" if direction == "loss" else color,   # lost function reads as grey
        "scale": round(scale, 2), "strength": round(strength, 2), "direction": direction,
        "source": source, "why": why,
    }


def from_ortholog(panel: str, sim: dict) -> dict:
    """Traits for a finished cross-species swap."""
    spec = orthologs.PANELS[panel].avatar
    if not spec:
        return {"traits": [], "note": "No visible trait is defined for this gene."}
    if spec.get("loss_of_function_gain"):
        return {"traits": [], "note": "Copying another animal's normal MSTN does not make muscle bigger: double-muscled animals "
                                      "LOST this gene's function. Try Edit a gene → knock out the human MSTN gene to see that on the avatar."}
    n = len(sim["selected_positions"])
    if not n:
        return {"traits": [], "note": "Nothing was swapped, so the avatar is unchanged."}
    before, after = sim["identity_pct"], sim["identity_after_pct"]
    closed = _clamp((after - before) / max(100 - before, 1e-9))   # share of the human↔animal gap closed
    strength = _clamp(max(math.sqrt(closed), 0.15))                # sqrt so small edits stay visible
    donor = sim["donor"]["key"]
    color = spec.get("donor_colors", {}).get(donor, spec["color"])
    why = f"{n} of {len(sim['substitutions'])} differences copied from the {donor.replace('-', ' ')} — closes {round(closed * 100)}% of the gap."
    return {"traits": [_trait(spec, strength=strength, direction="gain", color=color,
                              source=f"{sim['human']['gene']} ← {donor.replace('-', ' ')}", why=why)],
            "note": ""}


def identify_panel(dna: str) -> str | None:
    """Which panel's human gene is this sequence (exact match), if any."""
    try:
        dna = engine.clean_sequence(dna)
    except engine.CrisprError:
        return None
    for name in orthologs.PANELS:
        if orthologs.load_panel(name)["human"].cds == dna:
            return name
    return None


def from_edit(report: dict) -> dict:
    """Traits for a finished Cas9 edit, when the edited sequence is a gene we know."""
    panel = identify_panel(report["original"])
    if panel is None:
        return {"traits": [], "note": "We don't know a visible trait for this DNA, so the avatar stays as it is. "
                                      "Try the MSTN (muscle) gene from Compare species, or paste a gene from there."}
    spec = orthologs.PANELS[panel].avatar
    gene = orthologs.load_panel(panel)["human"].gene
    effect = report["protein_comparison"]["effect"]
    severe = effect.startswith(("frameshift", "nonsense")) or effect == "start-loss"
    if effect == "silent":
        return {"traits": [], "note": f"The {gene} protein is unchanged, so nothing shows on the avatar."}
    if spec.get("loss_of_function_gain") and severe:
        # like double-muscled cattle: losing myostatin lets muscle grow
        return {"traits": [_trait(spec, strength=0.9, direction="gain", color=spec["color"], source=f"{gene} switched off",
                                  why="Switching MSTN off is what makes some cattle and dogs 'double-muscled'.")], "note": ""}
    if severe:
        return {"traits": [_trait(spec, strength=0.9, direction="loss", color=spec["color"], source=f"{gene} edited ({effect})",
                                  why="The protein is broken, so this ability is likely weakened.")], "note": ""}
    return {"traits": [_trait(spec, strength=0.35, direction="changed", color=spec["color"], source=f"{gene} edited ({effect})",
                              why="The protein changed a little. We can't tell whether the ability gets better or worse.")],
            "note": ""}
