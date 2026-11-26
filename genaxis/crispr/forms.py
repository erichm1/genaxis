from django import forms

from . import engine
from .models import Gene

SAMPLE_SEQUENCE = (
    "ATGGCTAGCAAAGGAGAAGAACTTTTCACTGGAGTTGTCCCAATTCTTGTTGAATTAGATGGTGATGTTAATGGGCAC"
    "AAATTTTCTGTCAGTGGAGAGGGTGAAGGTGATGCAACATACGGAAAACTTACCCTTAAATTTATTTGCACTACTGGA"
    "AAACTACCTGTTCCATGGCCAACACTTGTCACTACTTTCTCTTATGGTGTTCAATGCTTTTCAAGATACTAA"
)


class SimulatorForm(forms.Form):
    gene = forms.ModelChoiceField(
        queryset=Gene.objects.exclude(sequence__isnull=True).exclude(sequence=""),
        required=False, empty_label="— paste a sequence instead —")
    sequence = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"rows": 5, "spellcheck": "false"}),
        help_text="Paste the DNA letters (A, C, G, T) of a gene. FASTA is fine.")
    pam = forms.CharField(initial="NGG", max_length=8,
                          help_text="Leave as NGG unless you know you need another.")
    guide = forms.CharField(required=False, widget=forms.HiddenInput)
    mode = forms.ChoiceField(
        label="What kind of edit?",
        choices=[("nhej", "Cut and let the cell repair it (small random change)"),
                 ("hdr", "Cut and paste in my own DNA piece")],
        initial="nhej")
    indel = forms.IntegerField(
        required=False, min_value=-50, max_value=50,
        help_text="Letters added (+) or removed (−) at the cut. Leave blank for a typical random outcome.")
    seed = forms.IntegerField(required=False, help_text="Optional number that makes a random outcome repeatable.")
    donor = forms.CharField(required=False, help_text="The DNA piece to paste in at the cut.")
    hdr_delete = forms.IntegerField(required=False, min_value=0, max_value=500, initial=0,
                                    help_text="How many original letters the new piece replaces.")

    def clean(self):
        data = super().clean()
        gene, raw = data.get("gene"), data.get("sequence", "")
        try:
            if gene:
                data["dna"] = engine.clean_sequence(gene.sequence)
            else:
                data["dna"] = engine.clean_sequence(raw)
        except engine.CrisprError as exc:
            self.add_error("sequence", str(exc))
        try:
            engine._pam_regex(data.get("pam") or "")
        except engine.CrisprError as exc:
            self.add_error("pam", str(exc))
        return data
