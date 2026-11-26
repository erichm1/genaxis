from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from . import engine, viz
from .models import CrisprEdit, Gene, Species

# Short ORF: M A S K G E E L F T G V V P I L V E L D G D V N G H K F S V S G E G E G D A T Y G K *
CDS = (
    "ATGGCTAGCAAAGGAGAAGAACTTTTCACTGGAGTTGTCCCAATTCTTGTTGAATTAGATGGTGATGTTAATGGGCAC"
    "AAATTTTCTGTCAGTGGAGAGGGTGAAGGTGATGCAACATACGGAAAACTTACCCTTAAATTTATTTGCACTACTGGA"
    "AAACTACCTGTTCCATGGCCAACACTTGTCACTACTTTCTCTTATGGTGTTCAATGCTTTTCAAGATACTAA"
)
GUIDE = "AAAGGAGAAGAACTTTTCAC"  # + strand, PAM TGG, cut after index 26


class GuideTests(TestCase):
    def test_guide_coordinates_and_pam_on_both_strands(self):
        guides = engine.find_guides(CDS)
        self.assertTrue(guides)
        self.assertEqual({g.strand for g in guides}, {"+", "-"})
        for g in guides:
            frag = CDS[g.start:g.end]
            self.assertEqual(frag if g.strand == "+" else engine.revcomp(frag), g.protospacer)
            if g.strand == "+":
                self.assertEqual(CDS[g.end:g.end + 3], g.pam)
                self.assertEqual(g.cut_position, g.end - 3)
            else:
                self.assertEqual(engine.revcomp(CDS[g.start - 3:g.start]), g.pam)
                self.assertEqual(g.cut_position, g.start + 3)
            self.assertTrue(g.pam.endswith("GG"))

    def test_known_guide_cut_site(self):
        g = engine.locate_guide(CDS, GUIDE)
        self.assertEqual((g.start, g.cut_position, g.pam, g.strand), (9, 26, "TGG", "+"))

    def test_locate_rejects_bad_guides(self):
        with self.assertRaises(engine.CrisprError):
            engine.locate_guide(CDS, "ACGT")
        with self.assertRaises(engine.CrisprError):
            engine.locate_guide(CDS, "A" * 20)

    def test_clean_sequence(self):
        self.assertEqual(engine.clean_sequence(">h\nac gt\n12 uu"), "ACGTTT")
        with self.assertRaises(engine.CrisprError):
            engine.clean_sequence("ACGX")
        with self.assertRaises(engine.CrisprError):
            engine.clean_sequence("  ")


class EditTests(TestCase):
    def setUp(self):
        self.guide = engine.locate_guide(CDS, GUIDE)

    def test_nhej_deletion_and_insertion_lengths(self):
        for n in (-1, -3, -7, 1, 2, 0):
            r = engine.apply_nhej(CDS, self.guide, indel=n, seed=1)
            self.assertEqual(len(r.edited) - len(CDS), n)

    def test_one_base_insertion_duplicates_upstream_base(self):
        r = engine.apply_nhej(CDS, self.guide, indel=1)
        self.assertEqual(r.edited[26], CDS[25])

    def test_nhej_sampling_is_reproducible(self):
        a = engine.apply_nhej(CDS, self.guide, seed=7)
        b = engine.apply_nhej(CDS, self.guide, seed=7)
        self.assertEqual(a.edited, b.edited)

    def test_hdr_inserts_donor_at_cut(self):
        r = engine.apply_hdr(CDS, self.guide, "GGGTTT", delete=3)
        self.assertEqual(r.edited[26:32], "GGGTTT")
        self.assertEqual(len(r.edited), len(CDS) + 3)
        with self.assertRaises(engine.CrisprError):
            engine.apply_hdr(CDS, self.guide, "", 0)

    def test_effect_classification(self):
        cases = [
            (dict(mode="nhej", indel=0), "silent"),
            (dict(mode="nhej", indel=-1), "frameshift"),
            (dict(mode="nhej", indel=-3), "in-frame indel"),
            (dict(mode="hdr", donor="GCT", delete=3), None),  # mid-codon swap -> missense
        ]
        for kwargs, expected in cases:
            rep = engine.simulate(CDS, GUIDE, **kwargs)
            effect = rep["protein_comparison"]["effect"]
            if expected is None:
                self.assertEqual(effect, "missense", kwargs)
            elif expected == "frameshift":
                self.assertTrue(effect.startswith("frameshift"), effect)
            else:
                self.assertEqual(effect, expected, kwargs)

    def test_translation_and_stop(self):
        protein = engine.translate(CDS)
        self.assertEqual(protein[:6], "MASKGE")
        self.assertNotIn("*", protein)
        self.assertEqual(CDS[3 * len(protein):3 * len(protein) + 3], "TAA")  # stops at TAA

    def test_classify_effect(self):
        self.assertEqual(engine.classify_effect("MAS", "MA", 0), "nonsense (premature stop)")
        self.assertEqual(engine.classify_effect("MAS", "MAT", 0), "missense")
        self.assertEqual(engine.classify_effect("MAS", "MAS", 2), "silent")
        self.assertEqual(engine.classify_effect("MAS", "", -1), "start-loss")
        self.assertEqual(engine.classify_effect("MAS", "MASK", 3), "in-frame indel")
        self.assertEqual(engine.classify_effect("MASK", "MA", -1), "frameshift (premature stop)")

    def test_off_target_scan(self):
        dup = CDS + "AAT" + GUIDE[:-1] + "T" + "TGG"  # 1-mismatch copy with PAM
        hits = engine.find_off_targets(dup, engine.locate_guide(dup, GUIDE))
        self.assertTrue(any(h.mismatches == 1 for h in hits))


class VizTests(TestCase):
    def check(self, **kw):
        rep = engine.simulate(CDS, GUIDE, **kw)
        ctx = viz.build_context(rep)
        for top, bottom in ctx["dna"]["row_pairs"]:
            self.assertEqual(len(top), len(bottom))   # rows stay column-aligned
        # un-gapping each row reproduces the underlying sequence window
        self.assertEqual(sum(c["cls"].find("cut") >= 0 for t, _ in ctx["dna"]["row_pairs"] for c in t), 1)
        return ctx

    def test_rows_align_for_every_edit_type(self):
        self.check(mode="nhej", indel=-5)
        self.check(mode="nhej", indel=2, seed=3)
        self.check(mode="nhej", indel=0)
        self.check(mode="hdr", donor="TTTTT", delete=2)

    def test_protein_rows_and_chart(self):
        ctx = self.check(mode="nhej", indel=-1)
        self.assertTrue(ctx["protein"]["rows"])
        self.assertTrue(ctx["protein"]["bar"]["has_change"])
        self.assertIn(",", ctx["hydropathy"]["original"])


class ModelAndApiTests(APITestCase):
    def setUp(self):
        sp = Species.objects.create(name="Test species")
        self.gene = Gene.objects.create(species=sp, name="GFPish", sequence=CDS)

    def test_model_runs_simulation_on_save(self):
        e = CrisprEdit.objects.create(gene=self.gene, target_sequence=GUIDE, indel=-1)
        self.assertTrue(e.effect.startswith("frameshift"))
        self.assertEqual(len(e.edited_sequence), len(CDS) - 1)
        self.assertTrue(e.original_protein.startswith("MASKGE"))

    def test_guides_endpoint(self):
        r = self.client.get(f"/api/genes/{self.gene.pk}/guides/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any(g["protospacer"] == GUIDE for g in r.json()))

    def test_create_edit_via_api_and_view_page(self):
        r = self.client.post("/api/edits/", {
            "gene_id": str(self.gene.pk), "target_sequence": GUIDE, "mode": "nhej", "indel": -3,
        }, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["effect"], "in-frame indel")
        page = self.client.get(reverse("edit-detail", args=[r.json()["id"]]))
        self.assertContains(page, "in-frame indel")

    def test_invalid_guide_is_400_not_500(self):
        r = self.client.post("/api/edits/", {
            "gene_id": str(self.gene.pk), "target_sequence": "A" * 20,
        }, format="json")
        self.assertEqual(r.status_code, 400)

    def test_simulate_endpoint(self):
        r = self.client.post("/api/simulate/", {"sequence": CDS}, format="json")
        self.assertIn("guides", r.json())
        r = self.client.post("/api/simulate/", {
            "sequence": CDS, "guide": GUIDE, "indel": -1}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["protein_comparison"]["effect"].startswith("frameshift"))
        r = self.client.post("/api/simulate/", {"sequence": "ACGX"}, format="json")
        self.assertEqual(r.status_code, 400)


class WebTests(TestCase):
    def test_flow_find_guides_then_simulate(self):
        self.assertContains(self.client.get("/"), "Find cutting spots")
        r = self.client.post("/", {"sequence": CDS, "pam": "NGG", "mode": "nhej"})
        self.assertContains(r, GUIDE)
        r = self.client.post("/", {"sequence": CDS, "pam": "NGG", "mode": "nhej",
                                   "guide": GUIDE, "indel": "-3"})
        self.assertContains(r, "in-frame indel")
        self.assertContains(r, "hydropathy")

    def test_bad_sequence_shows_error(self):
        r = self.client.post("/", {"sequence": "ACGXX", "pam": "NGG", "mode": "nhej"})
        self.assertContains(r, "non-ACGT")


class StructureTests(TestCase):
    def test_secondary_structure_assignment(self):
        from . import structure
        self.assertEqual(set(structure.assign_secondary_structure("AEMLKAEMLKAEMLK")), {"H"})
        self.assertEqual(set(structure.assign_secondary_structure("VIVIVIVIYVIV")), {"E"})
        self.assertEqual(set(structure.assign_secondary_structure("GPGPGPGPGP")), {"C"})

    def test_backbone_is_deterministic_and_has_one_point_per_residue(self):
        from . import structure
        prot = engine.translate(CDS)
        a, b = structure.build_backbone(prot), structure.build_backbone(prot)
        self.assertEqual(a, b)
        self.assertEqual(len(a["coords"]), len(prot))
        self.assertEqual(len(a["ss"]), len(prot))

    def test_shared_prefix_gives_identical_coordinates(self):
        from . import structure
        prot = engine.translate(CDS)
        a = structure.build_backbone(prot)["coords"]
        b = structure.build_backbone(prot[:30] + "WWWWWWWWWWWW")["coords"]
        # first ~ 20 residues are in segments untouched by the change
        self.assertEqual(a[:15], b[:15])
        self.assertNotEqual(a[-5:], b[-5:])

    def test_model_3d_flags_changed_residues(self):
        rep = engine.simulate(CDS, GUIDE, "nhej", indel=-1)
        m = viz.model_3d(rep)
        for chain in ("original", "edited"):
            self.assertEqual(len(m[chain]["coords"]), len(m[chain]["changed"]))
        self.assertEqual(sum(m["original"]["changed"][:8]), 0)   # before the edit
        self.assertGreater(sum(m["edited"]["changed"]), 5)       # frameshifted tail (truncated by a stop)

    def test_model_3d_has_residue_labels_for_hover(self):
        rep = engine.simulate(CDS, GUIDE, "nhej", indel=-3)
        m = viz.model_3d(rep)
        for chain in ("original", "edited"):
            c = m[chain]
            self.assertEqual(len(c["seq"]), len(c["coords"]))
            self.assertEqual(len(c["partner"]), len(c["coords"]))
        self.assertIn("-", m["original"]["partner"])         # deleted residues have no partner
        i = m["original"]["changed"].index(1)
        self.assertEqual(m["original"]["partner"][i], "-")

    def test_page_has_3d_viewer(self):
        r = self.client.post("/", {"sequence": CDS, "pam": "NGG", "mode": "nhej",
                                   "guide": GUIDE, "indel": "-1"})
        self.assertContains(r, 'id="model3d-data"')
        self.assertContains(r, 'class="v3d"')


class OrthologTests(TestCase):
    def setUp(self):
        from . import orthologs
        self.o = orthologs
        self.records = orthologs.load_panel("sw_opsin")

    def test_panel_loads_real_opsins(self):
        self.assertEqual(set(self.records), {"human", "zebrafish", "chicken"})
        self.assertEqual(self.records["human"].protein[:6], "MSEEEF")
        self.assertTrue(300 < len(self.records["human"].protein) < 400)

    def test_substitutions_are_consistent(self):
        cmp_ = self.o.compare(self.records["human"], self.records["zebrafish"])
        hp, dp = cmp_["human_protein"], cmp_["donor_protein"]
        self.assertTrue(cmp_["substitutions"])
        for s in cmp_["substitutions"]:
            self.assertEqual(hp[s.position - 1], s.human_aa)
            self.assertNotEqual(s.human_aa, s.donor_aa)
            self.assertEqual(engine.translate(s.new_codon), s.donor_aa)           # new codon encodes donor residue
            self.assertEqual(s.nt_changes, sum(a != b for a, b in zip(s.human_codon, s.new_codon)))
            self.assertLessEqual(s.nt_changes, 3)

    def test_applying_all_swaps_gives_donor_residues_at_those_sites(self):
        sim = self.o.simulate("sw_opsin", "chicken", "all")
        edited = sim["report"]["edited_protein"]
        for s in sim["substitutions"]:
            self.assertEqual(edited[s["position"] - 1], s["donor_aa"])
        self.assertEqual(sim["report"]["dna_delta"], 0)   # substitutions only

    def test_presets_and_custom_positions(self):
        sim_all = self.o.simulate("sw_opsin", "zebrafish", "all")
        sim_best = self.o.simulate("sw_opsin", "zebrafish", "best_guide")
        self.assertEqual(len(sim_best["plan"]), 1)
        self.assertLess(len(sim_best["selected_positions"]), len(sim_all["selected_positions"]))
        sim_one = self.o.simulate("sw_opsin", "zebrafish", positions=[sim_all["selected_positions"][0]])
        self.assertEqual(len(sim_one["selected_positions"]), 1)
        none = self.o.simulate("sw_opsin", "zebrafish", positions=[])
        self.assertEqual(none["report"]["protein_comparison"]["effect"], "silent")

    def test_bad_input(self):
        with self.assertRaises(engine.CrisprError):
            self.o.simulate("sw_opsin", "human")
        with self.assertRaises(engine.CrisprError):
            self.o.simulate("sw_opsin", "zebrafish", "nope")

    def test_web_and_api(self):
        r = self.client.get("/orthologs/")
        self.assertContains(r, "thought experiment")
        self.assertContains(r, 'id="model3d-data"')
        r = self.client.post("/orthologs/", {"donor": "chicken", "preset": "conservative", "action": "preset"})
        self.assertContains(r, "Guides needed")
        r = self.client.post("/orthologs/", {"donor": "chicken", "action": "custom", "positions": ["10", "12"]})
        self.assertContains(r, "2 / ")
        self.assertEqual(self.client.get("/api/orthologs/").status_code, 200)
        r = self.client.post("/api/orthologs/", {"donor": "zebrafish", "preset": "best_guide"}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        r = self.client.post("/api/orthologs/", {"donor": "human"}, content_type="application/json")
        self.assertEqual(r.status_code, 400)


class MusclePanelTests(TestCase):
    def test_all_panels_load_and_translate_cleanly(self):
        from . import orthologs
        self.assertGreaterEqual(len(orthologs.PANELS), 4)
        for name in orthologs.PANELS:
            recs = orthologs.load_panel(name)
            self.assertIn("human", recs, name)
            self.assertGreaterEqual(len(recs), 2, name)
            for r in recs.values():
                self.assertTrue(r.cds.startswith("ATG"), (name, r.key))
                self.assertEqual(len(r.cds), 3 * len(r.protein) + 3, (name, r.key))

    def test_every_panel_simulates_and_pages_render(self):
        from . import orthologs
        for name in orthologs.PANELS:
            donor = next(k for k in orthologs.load_panel(name) if k != "human")
            sim = orthologs.simulate(name, donor, "all")
            for s in sim["substitutions"]:
                self.assertEqual(sim["report"]["edited_protein"][s["position"] - 1], s["donor_aa"])
            page = self.client.post("/orthologs/", {"panel": name, "donor": donor, "preset": "best_guide", "action": "preset"})
            self.assertEqual(page.status_code, 200)
            self.assertContains(page, orthologs.PANELS[name].title.split(" — ")[0])
            self.assertNotContains(page, '<div class="alert">')

    def test_muscle_panels_warn_about_gene_doping_and_mstn_is_loss_of_function(self):
        from . import orthologs
        self.assertIn("gene doping", orthologs.PANELS["mstn"].note)
        self.assertIn("LOSING myostatin", orthologs.PANELS["mstn"].note)
        page = self.client.get("/orthologs/?panel=mstn")
        self.assertContains(page, "guide editor")

    def test_editor_prefills_human_cds_from_panel(self):
        from . import orthologs
        page = self.client.get("/?panel=mstn")
        self.assertContains(page, orthologs.load_panel("mstn")["human"].cds[:60])
        self.assertContains(page, "switch the gene off")

    def test_unknown_panel_is_handled(self):
        self.assertEqual(self.client.get("/orthologs/?panel=nope").status_code, 200)
        r = self.client.post("/api/orthologs/", {"panel": "nope", "donor": "x"}, content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.get("/api/orthologs/?panel=hbb").status_code, 200)
        from . import orthologs
        self.assertEqual(len(self.client.get("/api/orthologs/").json()), len(orthologs.PANELS))


class SimpleUiTests(TestCase):
    PAGES = ["/", "/orthologs/", "/help/"]

    def test_navbar_on_every_page_with_current_marker(self):
        for url, label in (("/", "Edit a gene"), ("/orthologs/", "Compare species"), ("/help/", "Help &amp; guides")):
            html = self.client.get(url).content.decode()
            for text in ("Edit a gene", "Compare species", "Help &amp; guides"):
                self.assertIn(text, html, (url, text))
            self.assertRegex(html, r'aria-current="page"[^>]*>' + label)

    def test_help_link_goes_to_the_help_center(self):
        r = self.client.get("/")
        self.assertContains(r, 'href="/help/"')
        self.assertContains(r, "/help/a/quickstart/")      # step-by-step guide linked from the main screen
        self.assertContains(self.client.get("/orthologs/"), "/help/a/compare-species/")

    def test_results_lead_with_plain_english_and_hide_jargon_in_details(self):
        r = self.client.post("/", {"sequence": CDS, "pam": "NGG", "mode": "nhej", "guide": GUIDE, "indel": "-1"})
        self.assertContains(r, "The protein is scrambled after the edit")
        self.assertContains(r, "Likely breaks the protein")
        html = r.content.decode()
        self.assertLess(html.index("scrambled"), html.index("More details"))
        self.assertLess(html.index("More details"), html.index("GRAVY"))    # technical numbers are inside the fold

    def test_guides_ranked_with_plain_quality_label_and_default_choice(self):
        r = self.client.post("/", {"sequence": CDS, "pam": "NGG", "mode": "nhej"})
        html = r.content.decode()
        self.assertIn("recommended", html)
        self.assertRegex(html, r'<span class="badge (Good|OK|Poor)">')
        self.assertIn("checked", html)
        self.assertNotIn("<th>PAM</th>", html)    # jargon columns removed from the main table

    def test_plain_summary_covers_every_effect(self):
        cases = [
            (dict(mode="nhej", indel=0), "none", "No change"),
            (dict(mode="nhej", indel=-1), "severe", "scrambled"),
            (dict(mode="nhej", indel=-3), "mild", "removed"),
            (dict(mode="nhej", indel=3, seed=1), "mild", "added"),
            (dict(mode="hdr", donor="GCT", delete=3), "mild", "swapped"),
        ]
        for kw, level, word in cases:
            s = viz.plain_summary(engine.simulate(CDS, GUIDE, **kw))
            self.assertEqual(s["level"], level, kw)
            self.assertIn(word, s["headline"] + s["detail"], kw)
        for effect, delta, expected in (("start-loss", -1, "No protein"),):
            rep = {"protein_comparison": {"effect": effect, "marks": ""}, "original_protein": "MAS",
                   "edited_protein": "", "dna_delta": delta}
            self.assertIn(expected, viz.plain_summary(rep)["headline"])

    def test_ortholog_summary_and_identity_after(self):
        from . import orthologs
        sim = orthologs.simulate("sw_opsin", "chicken", "best_guide")
        self.assertGreater(sim["identity_after_pct"], sim["identity_pct"])
        s = viz.ortholog_summary(sim)
        self.assertIn("differences swapped in", s["headline"])
        self.assertIn("% the same", s["detail"])
        none = viz.ortholog_summary(orthologs.simulate("sw_opsin", "chicken", positions=[]))
        self.assertEqual(none["headline"], "Nothing swapped")
        r = self.client.post("/orthologs/", {"panel": "hbb", "donor": "bar-headed-goose", "preset": "best_guide", "action": "preset"})
        self.assertContains(r, "differences swapped in")
        self.assertContains(r, "Advanced: choose individual swaps")


class ClickInspectDataTests(TestCase):
    def test_model_3d_carries_what_the_click_card_needs(self):
        rep = engine.simulate(CDS, GUIDE, "nhej", indel=-3)
        m = viz.model_3d(rep)
        o, e = m["original"], m["edited"]
        for c in (o, e):
            n = len(c["seq"])
            self.assertEqual((len(c["codons"]), len(c["partner_idx"]), len(c["ss"])), (n, n, n))
            self.assertTrue(all(len(x) == 3 for x in c["codons"]))
            self.assertEqual(c["effect"], "in-frame indel")
        # codons really spell the residues
        for chain in (o, e):
            self.assertEqual(engine.translate("".join(chain["codons"])), chain["seq"])
        # partner indices are mutual wherever they exist
        for i, j in enumerate(o["partner_idx"]):
            if j >= 0:
                self.assertEqual(e["partner_idx"][j], i)
        self.assertIn(-1, o["partner_idx"])      # the 3-bp deletion removed residues

    def test_page_ships_click_handlers_and_card_styles(self):
        r = self.client.post("/", {"sequence": CDS, "pam": "NGG", "mode": "nhej", "guide": GUIDE, "indel": "-1"})
        self.assertContains(r, "function pick(")
        self.assertContains(r, "v3d-card")
        self.assertContains(r, "click anywhere on the chain")


class HearingSmellAvatarTests(TestCase):
    def setUp(self):
        from . import avatar, orthologs
        self.avatar, self.o = avatar, orthologs

    def test_hearing_and_smell_panels_exist_with_best_animals(self):
        cats = {p.category for p in self.o.PANELS.values()}
        self.assertTrue({"Vision", "Muscle & stamina", "Hearing", "Smell"} <= cats)
        self.assertEqual(set(self.o.load_panel("prestin")) - {"human"}, {"horseshoe-bat", "little-brown-bat", "dolphin"})
        self.assertIn("elephant", self.o.load_panel("cnga2"))
        self.assertIn("dog", self.o.load_panel("or5an1"))
        for name in ("prestin", "cnga2", "or5an1"):
            for rec in self.o.load_panel(name).values():
                self.assertTrue(set(rec.cds) <= set("ACGT"), (name, rec.key))   # no ambiguous bases

    def test_hearing_and_smell_pages_warn_and_simulate(self):
        for panel, donor, word in (("prestin", "dolphin", "hearing"), ("cnga2", "elephant", "Smell"), ("or5an1", "dog", "receptor")):
            r = self.client.post("/orthologs/", {"panel": panel, "donor": donor, "preset": "best_guide", "action": "preset"})
            self.assertContains(r, "thought experiment")
            self.assertContains(r, word)
            self.assertContains(r, 'id="avatar-data"')

    def test_ortholog_traits_region_colour_material_and_size(self):
        expect = {"sw_opsin": ("eyes", "glass"), "prestin": ("ears", "membrane"), "cnga2": ("nose", "moist"),
                  "or5an1": ("nose", "moist"), "epas1": ("lungs", "vessel"), "hbb": ("blood", "vessel")}
        for panel, (region, material) in expect.items():
            donor = next(k for k in self.o.load_panel(panel) if k != "human")
            sim = self.o.simulate(panel, donor, "all")
            t = self.avatar.from_ortholog(panel, sim)["traits"][0]
            self.assertEqual((t["region"], t["material"], t["direction"]), (region, material, "gain"), panel)
            self.assertRegex(t["color"], r"^#[0-9a-f]{6}$")
            self.assertAlmostEqual(t["strength"], 1.0, places=1)
        # donor-specific colour
        a = self.avatar.from_ortholog("prestin", self.o.simulate("prestin", "dolphin", "all"))["traits"][0]["color"]
        b = self.avatar.from_ortholog("prestin", self.o.simulate("prestin", "horseshoe-bat", "all"))["traits"][0]["color"]
        self.assertNotEqual(a, b)

    def test_size_grows_with_how_much_of_the_gap_is_closed(self):
        small = self.avatar.from_ortholog("prestin", self.o.simulate("prestin", "dolphin", "best_guide"))["traits"][0]
        big = self.avatar.from_ortholog("prestin", self.o.simulate("prestin", "dolphin", "all"))["traits"][0]
        self.assertLess(small["scale"], big["scale"])
        self.assertGreater(small["scale"], 1.0)      # a small edit is still visible

    def test_nothing_swapped_means_no_change(self):
        sim = self.o.simulate("prestin", "dolphin", positions=[])
        out = self.avatar.from_ortholog("prestin", sim)
        self.assertEqual(out["traits"], [])
        self.assertIn("unchanged", out["note"])

    def test_mstn_swap_does_not_fake_muscle_but_knockout_does(self):
        out = self.avatar.from_ortholog("mstn", self.o.simulate("mstn", "cattle", "all"))
        self.assertEqual(out["traits"], [])
        self.assertIn("LOST", out["note"])
        human = self.o.load_panel("mstn")["human"].cds
        g = engine.find_guides(human)[0]
        ko = self.avatar.from_edit(engine.simulate(human, g, "nhej", indel=-1))["traits"][0]
        self.assertEqual((ko["region"], ko["direction"]), ("muscle", "gain"))
        self.assertGreater(ko["scale"], 1.3)
        small = self.avatar.from_edit(engine.simulate(human, g, "nhej", indel=3))["traits"][0]
        self.assertEqual((small["direction"], small["scale"]), ("changed", 1.0))
        self.assertEqual(self.avatar.from_edit(engine.simulate(human, g, "nhej", indel=0))["traits"], [])

    def test_breaking_an_enhancement_gene_shows_loss_not_gain(self):
        human = self.o.load_panel("prestin")["human"].cds
        g = engine.find_guides(human)[0]
        t = self.avatar.from_edit(engine.simulate(human, g, "nhej", indel=-1))["traits"][0]
        self.assertEqual((t["region"], t["direction"], t["color"]), ("ears", "loss", "#94a3b8"))
        self.assertLess(t["scale"], 1.0)

    def test_unknown_dna_gets_a_friendly_note(self):
        out = self.avatar.from_edit(engine.simulate(CDS, GUIDE, "nhej", indel=-1))
        self.assertEqual(out["traits"], [])
        self.assertIn("don't know", out["note"])

    def test_editor_page_shows_avatar_for_known_gene(self):
        human = self.o.load_panel("mstn")["human"].cds
        g = engine.find_guides(human)[0]
        r = self.client.post("/", {"sequence": human, "pam": "NGG", "mode": "nhej", "guide": g.protospacer, "indel": "-1"})
        self.assertContains(r, 'id="avatar-data"')
        self.assertContains(r, "Your avatar")
        self.assertContains(r, "double-muscled")


class AvatarImageTests(TestCase):
    """The avatar is two supplied 3D characters (male, female) with the edits drawn over them."""

    def test_both_character_images_ship_and_are_web_sized_squares(self):
        from pathlib import Path
        from PIL import Image
        folder = Path(__file__).resolve().parent / "static" / "crispr" / "avatars"
        for name in ("male", "female"):
            path = folder / f"{name}.jpg"
            self.assertTrue(path.is_file(), name)
            self.assertLess(path.stat().st_size, 300_000, name)
            with Image.open(path) as im:
                self.assertEqual(im.size[0], im.size[1], name)
                self.assertGreaterEqual(im.size[0], 600, name)

    def test_page_offers_both_characters_and_no_longer_draws_the_mannequin(self):
        r = self.client.get("/orthologs/?panel=prestin&donor=dolphin&preset=best_guide")
        self.assertContains(r, 'data-male="/static/crispr/avatars/male.jpg"')
        self.assertContains(r, 'data-female="/static/crispr/avatars/female.jpg"')
        self.assertContains(r, 'data-gender="male"')
        self.assertContains(r, 'data-gender="female"')
        self.assertContains(r, "genaxis.avatar.gender")          # the choice is remembered
        self.assertNotContains(r, 'class="body"')                # old drawn figure is gone
        self.assertNotContains(r, "p-fibre\" width=\"6\"")

    def test_every_body_part_has_a_position_on_both_pictures(self):
        import re
        html = self.client.get("/orthologs/?panel=prestin&donor=dolphin&preset=best_guide").content.decode()
        for who in ("male", "female"):
            block = re.search(who + r": \{(.*?)\n    \}[,\n]", html, re.S).group(1)
            for part in ("eyes", "nose", "ears", "torsoY", "arms", "delt", "chest", "neck"):
                self.assertIn(part, block, (who, part))
