from django.db import models
import uuid

class Species(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)  # ex: Homo sapiens
    scientific_name = models.CharField(max_length=150, blank=True)
    common_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name_plural = "Species"


class Gene(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    species = models.ForeignKey('Species', related_name='genes', on_delete=models.CASCADE)

    name = models.CharField(max_length=100, blank=True, default="", db_index=True,
                            help_text="Gene symbol, e.g. TP53")
    sequence = models.TextField(
        help_text="Coding sequence (5'->3', ideally starting at ATG) used for edit simulation",
        blank=True, null=True,
    )

    bin = models.PositiveSmallIntegerField(help_text="Indexing field for fast queries", blank=True, null=True)
    chrom = models.CharField(max_length=255, help_text="Chromosome or scaffold", blank=True, null=True)
    strand = models.CharField(
        max_length=1, 
        choices=[('+', '+'), ('-', '-')], 
        help_text="Strand direction", 
        blank=True, 
        null=True
    )
    txStart = models.PositiveIntegerField(help_text="Transcription start", blank=True, null=True)
    txEnd = models.PositiveIntegerField(help_text="Transcription end", blank=True, null=True)
    cdsStart = models.PositiveIntegerField(help_text="CDS start", blank=True, null=True)
    cdsEnd = models.PositiveIntegerField(help_text="CDS end", blank=True, null=True)
    exonCount = models.PositiveIntegerField(help_text="Number of exons", blank=True, null=True)
    exonStarts = models.TextField(help_text="Comma-separated exon starts", blank=True, null=True)
    exonEnds = models.TextField(help_text="Comma-separated exon ends", blank=True, null=True)
    score = models.IntegerField(blank=True, null=True)
    exonFrames = models.TextField(help_text="Exon reading frames", blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name or 'unnamed'} ({self.species.name}, {self.chrom or 'unknown chrom'})"

    class Meta:
        verbose_name_plural = "Genes"


class CrisprEdit(models.Model):
    """A simulated Cas9 edit. Outcome fields are computed by ``engine.simulate``."""

    MODE_NHEJ = "nhej"
    MODE_HDR = "hdr"
    MODE_CHOICES = [(MODE_NHEJ, "NHEJ (indel)"), (MODE_HDR, "HDR (donor template)")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    gene = models.ForeignKey(Gene, on_delete=models.CASCADE, related_name='edits')

    # inputs
    target_sequence = models.CharField(max_length=100, help_text="20-nt guide (protospacer)")
    replacement_sequence = models.CharField(
        max_length=1000, blank=True, help_text="HDR donor sequence inserted at the cut")
    mode = models.CharField(max_length=4, choices=MODE_CHOICES, default=MODE_NHEJ)
    pam = models.CharField(max_length=10, default="NGG")
    indel = models.IntegerField(null=True, blank=True,
                                help_text="NHEJ: +N insertion / -N deletion; blank = sample")
    hdr_delete = models.PositiveIntegerField(default=0, help_text="HDR: bases removed after the cut")
    seed = models.IntegerField(null=True, blank=True, help_text="Seed for reproducible sampling")

    # outputs
    edited_sequence = models.TextField(blank=True)
    strand = models.CharField(max_length=1, blank=True)
    cut_position = models.PositiveIntegerField(null=True, blank=True)
    effect = models.CharField(max_length=60, blank=True)
    original_protein = models.TextField(blank=True)
    edited_protein = models.TextField(blank=True)
    report = models.JSONField(default=dict, blank=True, help_text="Full simulation report")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Edit on {self.gene} ({self.mode})"

    def run_simulation(self):
        """Run the engine and store the outcome on this instance."""
        from . import engine

        report = engine.simulate(
            self.gene.sequence or "", self.target_sequence, self.mode,
            indel=self.indel, seed=self.seed, donor=self.replacement_sequence,
            delete=self.hdr_delete, pam=self.pam,
        )
        self.edited_sequence = report["edited"]
        self.strand = report["guide"]["strand"]
        self.cut_position = report["cut_position"]
        self.effect = report["protein_comparison"]["effect"]
        self.original_protein = report["original_protein"]
        self.edited_protein = report["edited_protein"]
        self.report = report
        return report

    def save(self, *args, **kwargs):
        # Validate/simulate on every save so stored outcomes never go stale.
        # engine.CrisprError (a ValueError) propagates for invalid input.
        self.run_simulation()
        super().save(*args, **kwargs)

    class Meta:
        verbose_name_plural = "CRISPR Edits"
        ordering = ["-created_at"]
