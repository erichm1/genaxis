from django.core.management.base import BaseCommand, CommandError

from clients import ucsc_client
from crispr.models import Gene, Species


def _csv(value):
    """Store list-like UCSC fields as comma-separated text."""
    if isinstance(value, (list, tuple)):
        return ",".join(str(v) for v in value)
    return value or ""


def _strand(value):
    if isinstance(value, int):
        return "+" if value == 1 else "-"
    return value if value in ("+", "-") else None


class Command(BaseCommand):
    help = "Importa genes da UCSC Genome API para uma espécie (opcionalmente com a sequência codificante)"

    def add_arguments(self, parser):
        parser.add_argument("species_name", help="Nome da espécie (ex: 'Homo sapiens')")
        parser.add_argument("genome", help="Código do genoma UCSC (ex: hg38)")
        parser.add_argument("--track", default="refGene")
        parser.add_argument("--chrom", help="Limita a um cromossomo (recomendado: ex. chr17)")
        parser.add_argument("--limit", type=int, help="Número máximo de genes")
        parser.add_argument(
            "--with-sequence", action="store_true",
            help="Baixa o DNA e grava a CDS (exons unidos) em Gene.sequence, usada pelo simulador CRISPR")

    def handle(self, *args, **opts):
        species, created = Species.objects.get_or_create(name=opts["species_name"])
        if created:
            self.stdout.write(f"Espécie '{species.name}' criada.")

        try:
            rows = ucsc_client.fetch_genes_for_species(
                genome=opts["genome"], track=opts["track"],
                max_items=opts["limit"], chrom=opts["chrom"])
        except Exception as exc:
            raise CommandError(f"Falha ao consultar a UCSC: {exc}") from exc
        self.stdout.write(f"Total de genes recebidos: {len(rows)}")

        imported = failed = 0
        for row in rows:
            name = row.get("name2") or row.get("name") or "unknown"
            try:
                defaults = {
                    "bin": row.get("bin"), "chrom": row.get("chrom"),
                    "strand": _strand(row.get("strand")),
                    "txEnd": row.get("txEnd"), "cdsStart": row.get("cdsStart"),
                    "cdsEnd": row.get("cdsEnd"), "exonCount": row.get("exonCount"),
                    "exonStarts": _csv(row.get("exonStarts")),
                    "exonEnds": _csv(row.get("exonEnds")),
                    "score": row.get("score"), "exonFrames": _csv(row.get("exonFrames")),
                }
                if opts["with_sequence"]:
                    defaults["sequence"] = self._cds(opts["genome"], row)
                Gene.objects.update_or_create(
                    species=species, name=name, txStart=row.get("txStart"), defaults=defaults)
                imported += 1
            except Exception as exc:  # keep going; report at the end
                failed += 1
                self.stderr.write(f"Erro ao importar gene {name}: {exc}")

        self.stdout.write(self.style.SUCCESS(
            f"Importação finalizada: {imported} genes para '{species.name}' ({failed} falhas)"))

    @staticmethod
    def _cds(genome, row):
        start, end = int(row["txStart"]), int(row["txEnd"])
        data = ucsc_client.fetch_sequence_for_region(genome, row["chrom"], start, end)
        return ucsc_client.build_cds(row, data["dna"], start)
