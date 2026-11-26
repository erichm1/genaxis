import requests
import logging

logger = logging.getLogger(__name__)

BASE_URL = "https://api.genome.ucsc.edu"

def _build_url(endpoint, **params):
    """
    Monta a URL para UCSC API, usando ';' para separar parâmetros na query string.
    Exemplo: /getData/track?genome=hg38;track=refGene
    """
    if params:
        query = ";".join(f"{k}={v}" for k, v in params.items())
        url = f"{BASE_URL}/{endpoint}?{query}"
    else:
        url = f"{BASE_URL}/{endpoint}"
    logger.debug(f"Construída URL: {url}")
    return url

def list_ucsc_genomes():
    """
    Retorna a lista de genomas disponíveis no UCSC Genome Browser.
    """
    url = _build_url("list/ucscGenomes")
    logger.info(f"Solicitando genomas UCSC: {url}")
    try:
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        logger.info(f"Resposta recebida com status {response.status_code}")
        return response.json()
    except requests.RequestException as e:
        logger.error(f"Erro ao listar genomas UCSC: {e}")
        raise

def list_tracks(genome):
    """
    Retorna a lista de tracks disponíveis para um genoma UCSC.
    """
    url = _build_url("list/tracks", genome=genome)
    logger.info(f"Solicitando tracks para genoma '{genome}': {url}")
    try:
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        logger.info(f"Resposta recebida com status {response.status_code}")
        return response.json()
    except requests.RequestException as e:
        logger.error(f"Erro ao listar tracks para genoma '{genome}': {e}")
        raise

def map_row_to_dict(data_row, columns):
    """
    Mapeia uma lista de valores (data_row) para um dicionário com keys nas colunas.
    """
    return dict(zip(columns, data_row))


def fetch_genes_for_species(genome="hg38", track="refGene", max_items=None, chrom=None):
    """Return gene rows (list of dicts keyed by UCSC column name) for a genome/track.

    Pure fetch + parse: no database access. Persisting is the caller's job
    (see the ``import_ucsc_genes`` management command).
    """
    params = {"genome": genome, "track": track, "jsonOutputArrays": 1}
    if max_items is not None:
        params["maxItemsOutput"] = str(max_items)
    if chrom:
        params["chrom"] = chrom

    url = _build_url("getData/track", **params)
    logger.info(f"Buscando genes para genoma '{genome}', track '{track}': {url}")
    try:
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as e:
        logger.error(f"Erro ao buscar genes: {e}")
        raise

    if track not in data:
        logger.warning(f"Track '{track}' não encontrado na resposta")
        return []

    columns = [col["name"] for col in data.get("columnTypes", [])]
    track_data = data[track]
    # Without ``chrom`` the API groups rows per chromosome; with it, a flat list.
    groups = track_data.values() if isinstance(track_data, dict) else [track_data]
    return [map_row_to_dict(row, columns) for rows in groups for row in rows]


def _int_list(value):
    """UCSC returns exonStarts/Ends as '1,2,3,' strings or lists."""
    if isinstance(value, str):
        value = value.split(",")
    return [int(v) for v in value if str(v).strip() != ""]


def build_cds(gene_data, genomic_dna, region_start):
    """Splice the coding sequence of a gene out of its genomic DNA.

    ``genomic_dna`` covers [region_start, region_start+len) on the + strand.
    Exons are clipped to [cdsStart, cdsEnd), concatenated, and reverse
    complemented for '-' strand genes.
    """
    from Bio.Seq import Seq

    cds_start, cds_end = int(gene_data["cdsStart"]), int(gene_data["cdsEnd"])
    parts = []
    for start, end in zip(_int_list(gene_data["exonStarts"]), _int_list(gene_data["exonEnds"])):
        lo, hi = max(start, cds_start), min(end, cds_end)
        if lo < hi:
            parts.append(genomic_dna[lo - region_start: hi - region_start])
    cds = "".join(parts).upper()
    if gene_data.get("strand") == "-":
        cds = str(Seq(cds).reverse_complement())
    return cds


def fetch_sequence_for_region(genome, chrom, start, end, rev_comp=False):
    """
    Busca a sequência para uma região genômica no UCSC Genome Browser.
    """
    params = {
        "genome": genome,
        "chrom": chrom,
        "start": start,
        "end": end,
    }
    if rev_comp:
        params["revComp"] = 1
    url = _build_url("getData/sequence", **params)
    logger.info(f"Solicitando sequência para região {chrom}:{start}-{end} no genoma '{genome}': {url}")
    try:
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        logger.info(f"Resposta recebida com status {response.status_code}")
        return response.json()
    except requests.RequestException as e:
        logger.error(f"Erro ao buscar sequência para região {chrom}:{start}-{end}: {e}")
        raise

def search_ucsc(term, genome, categories=None):
    """
    Realiza busca por termo no UCSC Genome Browser, podendo filtrar por categorias.
    """
    params = {
        "search": term,
        "genome": genome,
    }
    if categories:
        params["categories"] = categories
    url = _build_url("search", **params)
    logger.info(f"Buscando termo '{term}' no genoma '{genome}' com categorias '{categories}': {url}")
    try:
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        logger.info(f"Resposta recebida com status {response.status_code}")
        return response.json()
    except requests.RequestException as e:
        logger.error(f"Erro na busca UCSC para termo '{term}': {e}")
        raise
