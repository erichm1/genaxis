"""In-silico CRISPR-Cas9 editing engine.

Models the textbook SpCas9 mechanism on a DNA sequence:

1. Cas9 is guided by a 20-nt protospacer (the gRNA) that must sit directly
   5' of a PAM (``NGG`` for SpCas9) on either strand.
2. Cas9 makes a blunt double-strand break 3 bp upstream of the PAM.
3. The cell repairs the break by either
   * NHEJ  - error-prone; leaves small insertions/deletions (indels), or
   * HDR   - copies a supplied donor template into the break.
4. The edited coding sequence is translated and compared with the original
   protein to classify the consequence (silent, missense, nonsense,
   frameshift, in-frame indel).

Biopython supplies sequence handling, translation, protein physico-chemistry
and the pairwise protein alignment. Nothing here predicts real editing
efficiency; indel sampling and scores are simple, documented heuristics meant
for simulation and teaching.
"""
from __future__ import annotations

import random
import re
from collections import Counter
from dataclasses import dataclass, asdict

from Bio import Align
from Bio.Align import substitution_matrices
from Bio.Seq import Seq
from Bio.SeqUtils import gc_fraction
from Bio.SeqUtils.ProtParam import ProteinAnalysis

GUIDE_LENGTH = 20
CUT_OFFSET = 3  # Cas9 cuts 3 bp upstream of the PAM
IUPAC = {
    "A": "A", "C": "C", "G": "G", "T": "T",
    "N": "[ACGT]", "R": "[AG]", "Y": "[CT]", "S": "[GC]",
    "W": "[AT]", "K": "[GT]", "M": "[AC]",
}
MAX_SEQUENCE_LENGTH = 200_000


class CrisprError(ValueError):
    """Raised for invalid input to the simulator."""


# --------------------------------------------------------------------------
# Sequence helpers
# --------------------------------------------------------------------------
def clean_sequence(raw: str) -> str:
    """Upper-case a DNA string, dropping FASTA headers, digits and whitespace."""
    lines = [ln for ln in (raw or "").splitlines() if not ln.startswith(">")]
    seq = re.sub(r"[\s\d]", "", "".join(lines)).upper().replace("U", "T")
    if not seq:
        raise CrisprError("Sequence is empty.")
    if len(seq) > MAX_SEQUENCE_LENGTH:
        raise CrisprError(f"Sequence is longer than {MAX_SEQUENCE_LENGTH} bp.")
    bad = set(seq) - set("ACGT")
    if bad:
        raise CrisprError(f"Sequence has non-ACGT characters: {''.join(sorted(bad))}")
    return seq


def revcomp(seq: str) -> str:
    return str(Seq(seq).reverse_complement())


def _pam_regex(pam: str) -> str:
    try:
        return "".join(IUPAC[c] for c in pam.upper())
    except KeyError as exc:
        raise CrisprError(f"Unsupported PAM symbol {exc} in '{pam}'.") from exc


# --------------------------------------------------------------------------
# Guide design
# --------------------------------------------------------------------------
@dataclass
class Guide:
    protospacer: str   # 5'->3' as the gRNA reads it (on its own strand)
    pam: str
    strand: str        # '+' or '-'
    start: int         # 0-based, forward-strand coordinates of the protospacer
    end: int
    cut_position: int  # boundary index: cut falls between seq[cut-1] and seq[cut]
    gc: float
    score: float       # heuristic 0-100, see _score_guide

    @property
    def quality(self) -> str:
        return "Good" if self.score >= 80 else "OK" if self.score >= 60 else "Poor"

    def to_dict(self) -> dict:
        return asdict(self)


def _score_guide(protospacer: str) -> float:
    """Heuristic guide quality (0-100); NOT a trained efficiency model.

    Rewards 40-70 % GC, penalises poly-T (Pol III terminator), long
    homopolymers and a 3' end that is not G-rich (seed region friendliness).
    """
    score = 100.0
    gc = gc_fraction(protospacer) * 100
    if gc < 40:
        score -= (40 - gc) * 1.5
    elif gc > 70:
        score -= (gc - 70) * 1.5
    if "TTTT" in protospacer:
        score -= 30
    for base in "ACGT":
        if base * 5 in protospacer:
            score -= 15
    if protospacer[-1] != "G":
        score -= 5
    return round(max(score, 0.0), 1)


def find_guides(sequence: str, pam: str = "NGG") -> list[Guide]:
    """All protospacer+PAM sites on both strands, ordered by position."""
    seq = clean_sequence(sequence)
    pam_len = len(pam)
    pam_re = _pam_regex(pam)
    guides: list[Guide] = []

    # + strand: protospacer = seq[i:i+20], PAM = seq[i+20:i+20+len(pam)]
    for m in re.finditer(f"(?=({'[ACGT]' * GUIDE_LENGTH})({pam_re}))", seq):
        i = m.start()
        proto, pam_seq = m.group(1), m.group(2)
        guides.append(Guide(
            proto, pam_seq, "+", i, i + GUIDE_LENGTH,
            i + GUIDE_LENGTH - CUT_OFFSET, round(gc_fraction(proto) * 100, 1),
            _score_guide(proto),
        ))

    # - strand: PAM appears as its reverse complement on the + strand,
    # immediately 5' of the protospacer's reverse complement.
    rc_pam_re = _pam_regex(_rc_iupac(pam))
    for m in re.finditer(f"(?=({rc_pam_re})({'[ACGT]' * GUIDE_LENGTH}))", seq):
        j = m.start()
        pam_fwd, proto_fwd = m.group(1), m.group(2)
        proto = revcomp(proto_fwd)
        guides.append(Guide(
            proto, revcomp(pam_fwd), "-", j + pam_len, j + pam_len + GUIDE_LENGTH,
            j + pam_len + CUT_OFFSET, round(gc_fraction(proto) * 100, 1),
            _score_guide(proto),
        ))

    guides.sort(key=lambda g: (g.cut_position, g.strand))
    return guides


_IUPAC_COMP = {"A": "T", "T": "A", "C": "G", "G": "C", "N": "N",
               "R": "Y", "Y": "R", "S": "S", "W": "W", "K": "M", "M": "K"}


def _rc_iupac(pam: str) -> str:
    return "".join(_IUPAC_COMP[c] for c in reversed(pam.upper()))


def locate_guide(sequence: str, protospacer: str, pam: str = "NGG") -> Guide:
    """Find a user-supplied 20-mer (with a valid PAM) in the sequence."""
    protospacer = clean_sequence(protospacer)
    if len(protospacer) != GUIDE_LENGTH:
        raise CrisprError(f"Guide must be {GUIDE_LENGTH} nt, got {len(protospacer)}.")
    hits = [g for g in find_guides(sequence, pam) if g.protospacer == protospacer]
    if not hits:
        raise CrisprError("Guide not found next to a valid PAM in this sequence.")
    if len(hits) > 1:
        raise CrisprError(
            f"Guide matches {len(hits)} sites with a PAM; pick a more specific guide."
        )
    return hits[0]


# --------------------------------------------------------------------------
# Off-target scan
# --------------------------------------------------------------------------
@dataclass
class OffTarget:
    start: int
    strand: str
    site: str
    pam: str
    mismatches: int
    mismatch_positions: list[int]

    def to_dict(self) -> dict:
        return asdict(self)


def find_off_targets(sequence: str, guide: Guide, max_mismatches: int = 3,
                     pam: str = "NGG") -> list[OffTarget]:
    """Sites in the same sequence resembling the guide (excluding the guide itself)."""
    hits = []
    for g in find_guides(sequence, pam):
        if (g.start, g.strand) == (guide.start, guide.strand):
            continue
        pos = [k for k, (a, b) in enumerate(zip(g.protospacer, guide.protospacer)) if a != b]
        if len(pos) <= max_mismatches:
            hits.append(OffTarget(g.start, g.strand, g.protospacer, g.pam, len(pos), pos))
    hits.sort(key=lambda h: h.mismatches)
    return hits


# --------------------------------------------------------------------------
# Repair outcomes
# --------------------------------------------------------------------------
# Rough, qualitative NHEJ profile: +1 insertions and short deletions dominate.
# (indel length -> weight); negative = deletion. Heuristic, for simulation only.
NHEJ_PROFILE = {
    1: 30, 2: 3, -1: 25, -2: 8, -3: 6, -4: 4, -5: 3, -6: 3, -7: 2, -8: 2, -9: 2, -10: 2,
}


def sample_nhej_outcomes(n: int = 100, seed: int | None = None) -> Counter:
    """Draw ``n`` repair events from the heuristic NHEJ indel profile."""
    rng = random.Random(seed)
    sizes, weights = zip(*NHEJ_PROFILE.items())
    return Counter(rng.choices(sizes, weights=weights, k=n))


@dataclass
class EditResult:
    original: str
    edited: str
    guide: Guide
    mode: str
    cut_position: int
    description: str
    # coordinates in the *edited* sequence of what changed (for display)
    edit_start: int
    edit_end: int

    def to_dict(self) -> dict:
        d = asdict(self)
        d["guide"] = self.guide.to_dict()
        return d


def apply_nhej(sequence: str, guide: Guide, indel: int | None = None,
               seed: int | None = None) -> EditResult:
    """Simulate NHEJ repair at the guide's cut site.

    ``indel`` > 0 inserts that many random bases at the cut, < 0 deletes that
    many bases centred on it, 0 is perfect re-ligation. ``None`` samples the
    most plausible outcome from the heuristic profile (reproducible by seed).
    """
    seq = clean_sequence(sequence)
    rng = random.Random(seed)
    if indel is None:
        sizes, weights = zip(*NHEJ_PROFILE.items())
        indel = rng.choices(sizes, weights=weights, k=1)[0]
    cut = guide.cut_position

    if indel >= 0:
        # An insertion of 1 bp at a Cas9 cut is most often a duplicate of the
        # base 5' of the cut; mimic that, randomise the rest.
        ins = "".join(rng.choice("ACGT") for _ in range(indel))
        if indel == 1 and cut > 0:
            ins = seq[cut - 1]
        edited = seq[:cut] + ins + seq[cut:]
        desc = f"NHEJ: +{indel} bp insertion ({ins})" if indel else "NHEJ: perfect re-ligation (no change)"
        return EditResult(seq, edited, guide, "nhej", cut, desc, cut, cut + indel)

    n = -indel
    start = max(0, cut - n // 2)
    end = min(len(seq), start + n)
    edited = seq[:start] + seq[end:]
    return EditResult(seq, edited, guide, "nhej", cut,
                      f"NHEJ: {end - start} bp deletion ({seq[start:end]})", start, start)


def apply_hdr(sequence: str, guide: Guide, donor: str, delete: int = 0) -> EditResult:
    """Simulate HDR: insert ``donor`` at the cut, optionally removing ``delete``
    bases immediately 3' of the cut (a simple model of a replacement template)."""
    seq = clean_sequence(sequence)
    donor = donor.strip().upper()
    if donor:
        donor = clean_sequence(donor)
    if delete < 0:
        raise CrisprError("HDR delete length cannot be negative.")
    if not donor and not delete:
        raise CrisprError("HDR needs a donor sequence and/or a deletion length.")
    cut = guide.cut_position
    end = min(len(seq), cut + delete)
    edited = seq[:cut] + donor + seq[end:]
    desc = f"HDR: {end - cut} bp replaced by {len(donor)} bp donor"
    return EditResult(seq, edited, guide, "hdr", cut, desc, cut, cut + len(donor))


# --------------------------------------------------------------------------
# Protein consequences
# --------------------------------------------------------------------------
def find_start(sequence: str) -> int:
    """Index of the first ATG (0 if the sequence already starts in frame)."""
    seq = clean_sequence(sequence)
    idx = seq.find("ATG")
    if idx < 0:
        raise CrisprError("No ATG start codon found; cannot translate.")
    return idx


def translate(sequence: str, start: int = 0) -> str:
    """Translate from ``start`` until the first stop codon (excluded)."""
    seq = clean_sequence(sequence)[start:]
    seq = seq[: len(seq) - len(seq) % 3]
    return str(Seq(seq).translate(to_stop=True))


_aligner = Align.PairwiseAligner()
_aligner.substitution_matrix = substitution_matrices.load("BLOSUM62")
_aligner.open_gap_score = -10
_aligner.extend_gap_score = -0.5
_aligner.mode = "global"

# Kyte-Doolittle hydropathy
KD = {"A": 1.8, "R": -4.5, "N": -3.5, "D": -3.5, "C": 2.5, "Q": -3.5, "E": -3.5,
      "G": -0.4, "H": -3.2, "I": 4.5, "L": 3.8, "K": -3.9, "M": 1.9, "F": 2.8,
      "P": -1.6, "S": -0.8, "T": -0.7, "W": -0.9, "Y": -1.3, "V": 4.2}


def hydropathy_profile(protein: str, window: int = 9) -> list[float]:
    """Sliding-window mean Kyte-Doolittle hydropathy (window shrinks at ends)."""
    half = window // 2
    out = []
    for i in range(len(protein)):
        chunk = protein[max(0, i - half): i + half + 1]
        out.append(round(sum(KD.get(a, 0) for a in chunk) / len(chunk), 3))
    return out


def protein_properties(protein: str) -> dict:
    if not protein:
        return {"length": 0, "mass_da": 0, "pi": None, "gravy": None, "instability": None}
    pa = ProteinAnalysis(protein)
    return {
        "length": len(protein),
        "mass_da": round(pa.molecular_weight(), 1),
        "pi": round(pa.isoelectric_point(), 2),
        "gravy": round(pa.gravy(), 3),
        "instability": round(pa.instability_index(), 1),
    }


def classify_effect(original: str, edited: str, dna_delta: int) -> str:
    """Name the protein-level consequence of an edit."""
    if original == edited:
        return "silent"
    if not edited:
        return "start-loss"
    if dna_delta % 3 != 0:
        return "frameshift (premature stop)" if len(edited) < len(original) else "frameshift"
    if dna_delta != 0:
        return "in-frame indel"
    return "nonsense (premature stop)" if len(edited) < len(original) else "missense"


def compare_proteins(original: str, edited: str, dna_delta: int = 0) -> dict:
    """Align the two proteins and classify the edit's consequence."""
    first_diff = next((i for i, (a, b) in enumerate(zip(original, edited)) if a != b), None)
    if first_diff is None and original != edited:
        first_diff = min(len(original), len(edited))

    # Gapped alignment only makes sense when the reading frame is preserved
    # (in-frame indel). After a frameshift the downstream residues are
    # unrelated, so compare position by position instead of inventing gaps.
    if original and edited and original != edited and dna_delta != 0 and dna_delta % 3 == 0:
        alignment = _aligner.align(original, edited)[0]
        a_row, b_row = alignment[0], alignment[1]
    else:
        width = max(len(original), len(edited))
        a_row, b_row = original.ljust(width, "-"), edited.ljust(width, "-")

    marks = "".join("=" if a == b else ("-" if "-" in (a, b) else "x")
                    for a, b in zip(a_row, b_row))
    identity = marks.count("=") / len(marks) * 100 if marks else 100.0
    return {
        "effect": classify_effect(original, edited, dna_delta),
        "first_difference": first_diff,
        "aligned_original": a_row,
        "aligned_edited": b_row,
        "marks": marks,
        "identity_pct": round(identity, 1),
    }


def simulate(sequence: str, guide: Guide | str, mode: str = "nhej", *,
             indel: int | None = None, seed: int | None = None,
             donor: str = "", delete: int = 0, pam: str = "NGG",
             translate_from_atg: bool = True) -> dict:
    """Run a full edit and return a JSON-friendly report (DNA + protein)."""
    seq = clean_sequence(sequence)
    if isinstance(guide, str):
        guide = locate_guide(seq, guide, pam)

    if mode == "nhej":
        result = apply_nhej(seq, guide, indel=indel, seed=seed)
    elif mode == "hdr":
        result = apply_hdr(seq, guide, donor, delete)
    else:
        raise CrisprError("mode must be 'nhej' or 'hdr'.")

    return {
        **result.to_dict(),
        **protein_report(seq, result.edited, translate_from_atg),
        "off_targets": [o.to_dict() for o in find_off_targets(seq, guide, pam=pam)],
    }


def protein_report(original_dna: str, edited_dna: str, translate_from_atg: bool = True) -> dict:
    """Protein-level comparison of two DNA sequences (shared by every simulator)."""
    original_dna, edited_dna = clean_sequence(original_dna), clean_sequence(edited_dna)
    start = find_start(original_dna) if translate_from_atg else 0
    orig_protein = translate(original_dna, start)
    new_protein = translate(edited_dna, start)
    delta = len(edited_dna) - len(original_dna)
    return {
        "original": original_dna,
        "edited": edited_dna,
        "dna_delta": delta,
        "cds_start": start,
        "original_protein": orig_protein,
        "edited_protein": new_protein,
        "protein_comparison": compare_proteins(orig_protein, new_protein, delta),
        "original_properties": protein_properties(orig_protein),
        "edited_properties": protein_properties(new_protein),
        "original_hydropathy": hydropathy_profile(orig_protein),
        "edited_hydropathy": hydropathy_profile(new_protein),
    }
