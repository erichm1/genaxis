"""In-silico ortholog "transplant": combine a human gene with another species.

Given the human coding sequence of a vision gene and the matching gene from an
animal with different visual abilities (e.g. zebrafish UV opsin), this module

1. aligns the two proteins and lists every amino-acid difference,
2. for each difference finds the smallest DNA change in the *human* sequence
   that would encode the animal's residue,
3. checks which Cas9 cut sites are close enough to make that change by HDR, and
4. applies a chosen subset to the human CDS so the existing engine/visualiser
   can show the resulting protein.

It is a computational thought-experiment. It cannot predict whether a
substitution shifts spectral sensitivity, whether the protein folds or
traffics correctly, or whether any edit would be safe or permitted in people.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from Bio import SeqIO
from Bio.Align import substitution_matrices
from Bio.Data import CodonTable

from . import engine

DATA_DIR = Path(__file__).resolve().parent / "data"


@dataclass(frozen=True)
class Panel:
    path: Path
    title: str
    category: str
    blurb: str      # one-line description shown under the title
    note: str       # what this comparison can and cannot say about the trait
    editor_hint: str = ""   # shown with a link to the guide editor when set
    avatar: dict | None = None   # how a finished edit shows up on the avatar (see avatar.py)


VISION_NOTICE = (
    "Thought-experiment only. This lists sequence differences and what a Cas9 edit could reach. It cannot predict "
    "whether a swap changes colour sensitivity, whether the protein folds or reaches the cell surface, or whether "
    "any edit would be safe. Editing human embryos/germline is prohibited or tightly restricted in most countries; "
    "vision gene therapies are somatic and clinical-trial only.")
MUSCLE_NOTICE = (
    "Thought-experiment only. This lists sequence differences and what a Cas9 edit could reach; it cannot predict "
    "muscle size, endurance, or safety. Using gene editing to enhance athletic performance is banned as gene doping "
    "(WADA), human germline editing is prohibited or tightly restricted in most countries, and altering muscle or "
    "oxygen-sensing genes carries serious risks (e.g. heart and blood effects).")

HEARING_NOTICE = (
    "Thought-experiment only. This lists sequence differences and what a Cas9 edit could reach. It cannot predict "
    "hearing range, and louder or higher-pitched hearing is not automatically better: it can make everyday noise painful "
    "or damaging. Editing human embryos/germline is prohibited or tightly restricted in most countries.")
SMELL_NOTICE = (
    "Thought-experiment only. This lists sequence differences and what a Cas9 edit could reach. Smell sharpness depends "
    "mostly on how many different receptor genes an animal has and on how its brain processes them, so a one-gene swap is a "
    "big simplification. It cannot predict what you would smell, or whether a stronger sense would be pleasant or safe. "
    "Editing human embryos/germline is prohibited or tightly restricted in most countries.")

PANELS = {
    "sw_opsin": Panel(
        DATA_DIR / "opsins_sw.fasta", "SWS1 opsin — violet/UV vision", "Vision",
        "Human violet-cone opsin vs animals that see further into the UV.",
        VISION_NOTICE,
        avatar={"region": "eyes", "label": "Eyes", "material": "glass", "color": "#8b5cf6", "size": 0.5,
                "donor_colors": {"zebrafish": "#7c3aed", "chicken": "#a78bfa"}}),
    "mstn": Panel(
        DATA_DIR / "mstn.fasta", "MSTN (myostatin) — muscle mass", "Muscle & stamina",
        "Myostatin is the brake on muscle growth; cattle and dogs with natural loss-of-function variants are 'double-muscled'.",
        MUSCLE_NOTICE + " Note: the muscle trait in these animals comes from LOSING myostatin function "
        "(a frameshift deletion), not from the ortholog differences below, which only compare the normal genes.",
        "To model the natural trait, simulate a frameshift knockout of the human gene in the guide editor.",
        avatar={"region": "muscle", "label": "Muscle", "material": "fibre", "color": "#c2410c", "size": 0.7,
                "loss_of_function_gain": True}),
    "epas1": Panel(
        DATA_DIR / "epas1.fasta", "EPAS1 (HIF-2α) — oxygen use at altitude", "Muscle & stamina",
        "Oxygen-sensing factor behind high-altitude adaptation; compared with the wild yak (altitude-adapted) and dog.",
        MUSCLE_NOTICE + " Altitude adaptation is polygenic; EPAS1 is one contributor. Yak/dog entries are predicted RefSeq records.",
        avatar={"region": "lungs", "label": "Oxygen use (chest)", "material": "vessel", "color": "#dc2626", "size": 0.3}),
    "hbb": Panel(
        DATA_DIR / "hbb.fasta", "HBB (hemoglobin β) — oxygen carrying", "Muscle & stamina",
        "Human hemoglobin β vs the bar-headed goose, which migrates over the Himalaya at very low oxygen.",
        MUSCLE_NOTICE + " Goose oxygen affinity comes from a small number of substitutions; this tool does not know which.",
        avatar={"region": "blood", "label": "Blood / oxygen carrying", "material": "vessel", "color": "#b91c1c", "size": 0.0}),
    "prestin": Panel(
        DATA_DIR / "prestin.fasta", "Prestin (SLC26A5) — echolocation-grade hearing", "Hearing",
        "The ear's amplifier protein, compared with echolocating bats and dolphins, which hear very high pitches.",
        HEARING_NOTICE + " Bats and dolphins evolved their hearing through changes in many genes; prestin is only one of them.",
        avatar={"region": "ears", "label": "Ears", "material": "membrane", "color": "#f59e0b", "size": 0.9,
                "donor_colors": {"dolphin": "#38bdf8", "horseshoe-bat": "#f59e0b", "little-brown-bat": "#d97706"}}),
    "cnga2": Panel(
        DATA_DIR / "cnga2.fasta", "CNGA2 — the smell signal channel", "Smell",
        "The channel that turns an odour into a nerve impulse, compared with dog and elephant, two of the best smellers.",
        SMELL_NOTICE + " CNGA2 is nearly identical across mammals, so few differences are expected.",
        avatar={"region": "nose", "label": "Nose", "material": "moist", "color": "#0ea5e9", "size": 0.5,
                "donor_colors": {"dog": "#0ea5e9", "elephant": "#64748b"}}),
    "or5an1": Panel(
        DATA_DIR / "or5an1.fasta", "OR5AN1 — a musk odour receptor", "Smell",
        "A real human odour receptor (musk-like scents) compared with the matching dog gene.",
        SMELL_NOTICE + " This is one receptor out of roughly 400 in people, and dogs have well over 800.",
        avatar={"region": "nose", "label": "Nose", "material": "moist", "color": "#14b8a6", "size": 0.35}),
}
DEFAULT_PANEL = "sw_opsin"
BLOSUM = substitution_matrices.load("BLOSUM62")
_CODONS = CodonTable.unambiguous_dna_by_id[1].forward_table  # codon -> aa (no stops)
REACH_BP = 20           # max cut-to-codon distance treated as HDR-reachable
HDR_WINDOW_BP = 10      # distance at which a guide is considered a good fit


@dataclass
class Record:
    key: str          # e.g. "zebrafish"
    gene: str
    accession: str
    species: str
    role: str
    cds: str

    @property
    def protein(self) -> str:
        return engine.translate(self.cds)

    def public(self) -> dict:
        d = asdict(self)
        d.pop("cds")
        d["protein_length"] = len(self.protein)
        return d


def load_panel(name: str = "sw_opsin") -> dict[str, Record]:
    try:
        path = PANELS[name].path
    except KeyError as exc:
        raise engine.CrisprError(f"Unknown panel '{name}'.") from exc
    out = {}
    for rec in SeqIO.parse(path, "fasta"):
        key, gene, acc, species, role = rec.description.split("|")
        out[key] = Record(key, gene, acc, species, role, engine.clean_sequence(str(rec.seq)))
    return out


@dataclass
class Substitution:
    position: int          # 1-based residue number in the human protein
    human_aa: str
    donor_aa: str
    human_codon: str
    new_codon: str
    nt_changes: int
    blosum: int
    conservative: bool
    cut_distance: int | None   # bp from codon to nearest Cas9 cut
    guide: str | None
    guide_strand: str | None
    reachable: bool

    def to_dict(self) -> dict:
        return asdict(self)


def _best_codon(human_codon: str, donor_aa: str, donor_codon: str) -> str:
    """Codon for donor_aa needing the fewest nucleotide changes from human_codon."""
    options = [c for c, aa in _CODONS.items() if aa == donor_aa]
    if not options:
        raise engine.CrisprError(f"No codon for residue '{donor_aa}'.")

    def cost(c):
        return (sum(a != b for a, b in zip(c, human_codon)), c != donor_codon, c)

    return min(options, key=cost)


def _nearest_guide(guides, start: int, end: int):
    best = None
    for g in guides:
        dist = 0 if start <= g.cut_position <= end else min(abs(g.cut_position - start),
                                                            abs(g.cut_position - end))
        key = (dist, -g.score)
        if best is None or key < best[0]:
            best = (key, g, dist)
    return (best[1], best[2]) if best else (None, None)


def compare(human: Record, donor: Record, pam: str = "NGG") -> dict:
    """Align the two proteins; list substitutions and how reachable each is."""
    h_prot, d_prot = human.protein, donor.protein
    alignment = engine._aligner.align(h_prot, d_prot)[0]
    guides = engine.find_guides(human.cds, pam)

    subs: list[Substitution] = []
    matches = aligned = 0
    for (hs, he), (ds, de) in zip(*alignment.aligned):
        for hi, di in zip(range(hs, he), range(ds, de)):
            aligned += 1
            h_aa, d_aa = h_prot[hi], d_prot[di]
            if h_aa == d_aa:
                matches += 1
                continue
            h_codon = human.cds[3 * hi: 3 * hi + 3]
            new_codon = _best_codon(h_codon, d_aa, donor.cds[3 * di: 3 * di + 3])
            guide, dist = _nearest_guide(guides, 3 * hi, 3 * hi + 3)
            score = BLOSUM[h_aa][d_aa]
            subs.append(Substitution(
                hi + 1, h_aa, d_aa, h_codon, new_codon,
                sum(a != b for a, b in zip(h_codon, new_codon)), int(score), score > 0,
                dist, guide.protospacer if guide else None, guide.strand if guide else None,
                dist is not None and dist <= REACH_BP))
    return {
        "human_protein": h_prot, "donor_protein": d_prot,
        "identity_pct": round(100 * matches / max(aligned, 1), 1),
        "aligned_residues": aligned,
        "matches": matches,
        "unaligned_human": len(h_prot) - aligned,
        "substitutions": subs,
    }


def select(subs: list[Substitution], preset: str = "all",
           positions: list[int] | None = None) -> list[Substitution]:
    """Choose which substitutions to apply."""
    if positions is not None:
        wanted = set(positions)
        return [s for s in subs if s.position in wanted]
    if preset == "all":
        return list(subs)
    if preset == "conservative":
        return [s for s in subs if s.conservative]
    if preset == "reachable":
        return [s for s in subs if s.reachable]
    if preset == "best_guide":
        plan = edit_plan(subs)
        keep = set(plan[0]["positions"]) if plan else set()
        return [s for s in subs if s.position in keep]
    if preset == "single_nt":
        return [s for s in subs if s.nt_changes == 1]
    raise engine.CrisprError(f"Unknown preset '{preset}'.")


def apply(human: Record, chosen: list[Substitution]) -> str:
    cds = list(human.cds)
    for s in chosen:
        cds[3 * (s.position - 1): 3 * s.position] = s.new_codon
    return "".join(cds)


def edit_plan(chosen: list[Substitution]) -> list[dict]:
    """Group chosen substitutions by the guide that would serve them."""
    plan: dict[str, dict] = {}
    for s in chosen:
        if not s.reachable:
            continue
        p = plan.setdefault(s.guide, {"guide": s.guide, "strand": s.guide_strand, "positions": []})
        p["positions"].append(s.position)
    return sorted(plan.values(), key=lambda p: -len(p["positions"]))


def panel_info(name: str) -> dict:
    p = PANELS.get(name)
    if p is None:
        raise engine.CrisprError(f"Unknown panel '{name}'.")
    return {"name": name, "title": p.title, "category": p.category, "blurb": p.blurb,
            "note": p.note, "editor_hint": p.editor_hint}


def simulate(panel: str, donor_key: str, preset: str = "all",
             positions: list[int] | None = None, pam: str = "NGG") -> dict:
    records = load_panel(panel)
    if "human" not in records or donor_key not in records or donor_key == "human":
        raise engine.CrisprError("Choose a non-human donor species from the panel.")
    human, donor = records["human"], records[donor_key]
    cmp_ = compare(human, donor, pam)
    chosen = select(cmp_["substitutions"], preset, positions)
    edited = apply(human, chosen)
    report = engine.protein_report(human.cds, edited)
    return {
        "panel": panel_info(panel),
        "human": human.public(), "donor": donor.public(),
        "identity_pct": cmp_["identity_pct"],
        "identity_after_pct": round(100 * (cmp_["matches"] + len(chosen)) / max(cmp_["aligned_residues"], 1), 1),
        "substitutions": [s.to_dict() for s in cmp_["substitutions"]],
        "selected_positions": [s.position for s in chosen],
        "nt_changes": sum(s.nt_changes for s in chosen),
        "unreachable": sum(not s.reachable for s in chosen),
        "plan": edit_plan(chosen),
        "report": report,
        "edited_cds": edited,
    }
