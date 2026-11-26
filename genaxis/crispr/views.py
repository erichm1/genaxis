from django.shortcuts import get_object_or_404, render
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from . import avatar, engine, orthologs, viz
from .forms import SAMPLE_SEQUENCE, SimulatorForm
from .models import CrisprEdit, Gene, Species
from .serializers import (CrisprEditSerializer, GeneSerializer,
                          SimulationRequestSerializer, SpeciesSerializer)


class SpeciesViewSet(viewsets.ModelViewSet):
    queryset = Species.objects.all()
    serializer_class = SpeciesSerializer


class GeneViewSet(viewsets.ModelViewSet):
    queryset = Gene.objects.select_related("species")
    serializer_class = GeneSerializer

    @action(detail=True, methods=["get"])
    def guides(self, request, pk=None):
        """List candidate Cas9 guides (protospacer + PAM) for this gene's sequence."""
        gene = self.get_object()
        pam = request.query_params.get("pam", "NGG")
        try:
            guides = engine.find_guides(gene.sequence or "", pam)
        except engine.CrisprError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response([g.to_dict() for g in guides])


class CrisprEditViewSet(viewsets.ModelViewSet):
    queryset = CrisprEdit.objects.select_related("gene", "gene__species")
    serializer_class = CrisprEditSerializer


class SimulateView(APIView):
    """Stateless simulation: nothing is stored."""

    @swagger_auto_schema(request_body=SimulationRequestSerializer)
    def post(self, request):
        ser = SimulationRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        try:
            if not d.get("guide"):
                return Response(
                    {"guides": [g.to_dict() for g in engine.find_guides(d["sequence"], d["pam"])]})
            report = engine.simulate(
                d["sequence"], d["guide"], d["mode"], indel=d.get("indel"), seed=d.get("seed"),
                donor=d.get("donor", ""), delete=d.get("hdr_delete", 0), pam=d["pam"])
        except engine.CrisprError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(report)


def simulator(request):
    """Web UI: paste/choose a sequence -> pick a guide -> see the edited protein."""
    ctx = {"form": None, "guides": None, "result": None, "error": None}
    if request.method == "POST":
        form = SimulatorForm(request.POST)
        ctx["form"] = form
        if form.is_valid():
            c = form.cleaned_data
            try:
                if c["guide"]:
                    report = engine.simulate(
                        c["dna"], c["guide"], c["mode"], indel=c["indel"], seed=c["seed"],
                        donor=c["donor"], delete=c["hdr_delete"] or 0, pam=c["pam"])
                    ctx.update(viz.build_context(report))
                    ctx["avatar"] = avatar.from_edit(report)
                    ctx["result"] = True
                else:
                    ctx["guides"] = sorted(engine.find_guides(c["dna"], c["pam"]), key=lambda g: -g.score)
                    ctx["dna_len"] = len(c["dna"])
                    if not ctx["guides"]:
                        ctx["error"] = f"No {c['pam']} sites found in this sequence."
            except engine.CrisprError as exc:
                ctx["error"] = str(exc)
    else:
        initial = {"sequence": SAMPLE_SEQUENCE}
        panel = request.GET.get("panel")
        if panel:  # "open this human gene in the editor" link from the ortholog page
            try:
                initial["sequence"] = orthologs.load_panel(panel)["human"].cds
                ctx["loaded_from"] = orthologs.panel_info(panel)["title"]
            except (engine.CrisprError, KeyError):
                ctx["error"] = "Unknown gene panel."
        ctx["form"] = SimulatorForm(initial=initial)
    return render(request, "crispr/simulator.html", ctx)


def edit_detail(request, pk):
    """Visualise a stored edit."""
    edit = get_object_or_404(CrisprEdit.objects.select_related("gene"), pk=pk)
    ctx = viz.build_context(edit.report)
    ctx.update({"result": True, "edit": edit, "avatar": avatar.from_edit(edit.report)})
    return render(request, "crispr/simulator.html", ctx)


ORTHOLOG_PRESETS = [
    ("best_guide", "A small, realistic set (one guide)"),
    ("conservative", "Only gentle swaps (similar amino acids)"),
    ("single_nt", "Only one-letter DNA changes"),
    ("reachable", "Everything a cut can reach"),
    ("all", "Everything (unrealistic: needs many guides)"),
]


def _positions(values):
    try:
        return [int(v) for v in values]
    except ValueError as exc:
        raise engine.CrisprError("Invalid residue selection.") from exc


def ortholog_page(request):
    """Combine a human gene with another species' version, in silico."""
    data = request.POST if request.method == "POST" else request.GET
    panel = data.get("panel", orthologs.DEFAULT_PANEL)
    ctx = {"presets": ORTHOLOG_PRESETS, "error": None, "result": None, "panel_key": panel,
           "panels": [(k, orthologs.panel_info(k)) for k in orthologs.PANELS]}
    try:
        ctx["panel"] = orthologs.panel_info(panel)
        records = orthologs.load_panel(panel)
        ctx["donors"] = [r for k, r in records.items() if k != "human"]
        ctx["human"] = records["human"].public()
        ctx["donor_key"] = data.get("donor") if data.get("donor") in records else ctx["donors"][0].key
        ctx["preset"] = data.get("preset", "best_guide")
        custom = request.method == "POST" and data.get("action") == "custom"
        sim = orthologs.simulate(
            panel, ctx["donor_key"], ctx["preset"],
            positions=_positions(data.getlist("positions")) if custom else None)
        ctx.update(viz.build_protein_context(sim["report"]))
        ctx["summary"] = viz.ortholog_summary(sim)
        ctx["avatar"] = avatar.from_ortholog(panel, sim)
        ctx.update(sim=sim, result=True, selected=set(sim["selected_positions"]))
    except engine.CrisprError as exc:
        ctx["error"] = str(exc)
        ctx.setdefault("panel", {"title": "Unknown panel", "blurb": "", "note": "", "editor_hint": ""})
        ctx.setdefault("donors", [])
        ctx.setdefault("human", {})
    return render(request, "crispr/orthologs.html", ctx)


class OrthologSimulateView(APIView):
    """GET: list the ortholog panel. POST: run a human<->donor transplant."""

    def get(self, request):
        """Without ?panel= lists the panels; with it, that panel's sequences."""
        panel = request.query_params.get("panel")
        try:
            if not panel:
                return Response([orthologs.panel_info(k) for k in orthologs.PANELS])
            return Response([r.public() for r in orthologs.load_panel(panel).values()])
        except engine.CrisprError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    def post(self, request):
        d = request.data
        try:
            sim = orthologs.simulate(
                d.get("panel", orthologs.DEFAULT_PANEL), d.get("donor", ""), d.get("preset", "best_guide"),
                positions=[int(p) for p in d["positions"]] if d.get("positions") else None)
        except (engine.CrisprError, ValueError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(sim)

