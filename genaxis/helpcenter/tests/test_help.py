from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from helpcenter import helpmd, seed
from helpcenter.models import HelpArticle, HelpSection


class SeedTests(TestCase):
    def setUp(self):
        HelpArticle.objects.all().delete()      # migrate already seeded; start empty to test seed() itself
        HelpSection.objects.all().delete()

    def test_seed_creates_sections_and_guides_and_is_idempotent(self):
        s, g = seed.seed()
        self.assertEqual((s, g), (len(seed.SECTIONS), len(seed.GUIDES)))
        self.assertEqual(seed.seed(), (0, 0))
        self.assertEqual(HelpArticle.objects.count(), len(seed.GUIDES))

    def test_seed_never_rewrites_an_edited_guide(self):
        seed.seed()
        HelpArticle.objects.filter(slug="welcome").update(title="Edited by staff", body="mine")
        seed.seed()
        a = HelpArticle.objects.get(slug="welcome")
        self.assertEqual((a.title, a.body), ("Edited by staff", "mine"))

    def test_every_guide_has_a_section_summary_and_unique_slug(self):
        slugs = [g[1] for g in seed.GUIDES]
        self.assertEqual(len(slugs), len(set(slugs)))
        sections = {s[0] for s in seed.SECTIONS}
        for section, slug, title, summary, body in seed.GUIDES:
            self.assertIn(section, sections)
            self.assertTrue(title and summary and len(body) > 100, slug)

    def test_internal_links_in_guides_point_to_real_guides_and_pages(self):
        import re
        slugs = {g[1] for g in seed.GUIDES}
        for g in seed.GUIDES:
            for kind, target in re.findall(r"\]\(/help/(a|s)/([\w-]+)/\)", g[4]):
                self.assertIn(target, slugs if kind == "a" else {s[0] for s in seed.SECTIONS}, (g[1], target))

    def test_guides_cover_every_ability_panel_and_the_avatar(self):
        from crispr import orthologs
        body = " ".join(g[4] for g in seed.GUIDES if g[1] == "abilities")
        for panel in orthologs.PANELS.values():
            self.assertIn(panel.title.split(" — ")[0].split(" (")[0].split()[0], body, panel.title)
        self.assertTrue(any(g[1] == "avatar" for g in seed.GUIDES))
        self.assertTrue(any(g[1] == "limits-and-ethics" and "gene doping" in g[4] for g in seed.GUIDES))


class RenderingTests(TestCase):
    def test_every_guide_renders_without_stray_markdown(self):
        import re
        for g in seed.GUIDES:
            html, _ = helpmd.render(g[4])
            plain = re.sub(r"<(pre|code)\b.*?</\1>", "", html, flags=re.S)       # code may contain markup characters
            for marker in ("**", "```", "](/"):
                self.assertNotIn(marker, plain, f"{g[1]}: unrendered {marker!r}")


class ViewTests(TestCase):
    def setUp(self):
        seed.seed()

    def test_index_lists_sections_with_counts(self):
        r = self.client.get(reverse("help_index"))
        self.assertContains(r, "How can we help?")
        for _, title, _ in seed.SECTIONS:
            self.assertContains(r, title)
        self.assertContains(r, "2-minute quickstart")

    def test_section_page_lists_its_guides(self):
        r = self.client.get(reverse("help_section", args=["how-crispr-works"]))
        self.assertContains(r, "CRISPR in plain words")
        self.assertContains(r, "Why one missing letter is a big deal")
        own = [g for g in seed.GUIDES if g[0] == "how-crispr-works"]
        self.assertContains(r, 'class="help-card"', count=len(own))   # cards = this section's guides only

    def test_article_renders_markdown_toc_pager_and_counts_views(self):
        url = reverse("help_article", args=["repair-nhej-hdr"])
        r = self.client.get(url)
        self.assertContains(r, "<h2")
        self.assertContains(r, "On this page")           # toc from the h2 headings
        self.assertContains(r, "Sloppy glue (NHEJ)")
        self.assertContains(r, "CRISPR in plain words")  # previous guide
        self.assertContains(r, "Why one missing letter") # next guide
        self.assertContains(r, 'class="table-responsive"')
        self.client.get(url)
        self.assertEqual(HelpArticle.objects.get(slug="repair-nhej-hdr").views, 2)
        self.assertContains(self.client.get(reverse("help_index")), "Popular articles")

    def test_code_block_and_links_render(self):
        r = self.client.get(reverse("help_article", args=["one-missing-letter"]))
        self.assertContains(r, 'class="help-code"')
        r = self.client.get(reverse("help_article", args=["welcome"]))
        self.assertContains(r, 'href="/help/a/limits-and-ethics/"')

    def test_search_matches_title_summary_and_body(self):
        r = self.client.get(reverse("help_index"), {"q": "frameshift"})
        self.assertContains(r, "Search results")
        self.assertContains(r, "Why one missing letter is a big deal")
        r = self.client.get(reverse("help_index"), {"q": "zzzqqq"})
        self.assertContains(r, "Nothing found")
        r = self.client.get(reverse("help_index"), {"q": "hearing prestin"})      # every word must match
        self.assertContains(r, "Abilities you can compare")

    def test_unknown_pages_are_404(self):
        self.assertEqual(self.client.get(reverse("help_article", args=["nope"])).status_code, 404)
        self.assertEqual(self.client.get(reverse("help_section", args=["nope"])).status_code, 404)

    def test_drafts_are_hidden_from_the_public_but_not_from_staff(self):
        HelpArticle.objects.filter(slug="glossary").update(is_published=False)
        self.assertEqual(self.client.get(reverse("help_article", args=["glossary"])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("help_section", args=["reference"])), 'href="/help/a/glossary/"')
        self.assertContains(self.client.get(reverse("help_section", args=["reference"])), 'href="/help/a/limits-and-ethics/"')
        self.assertNotContains(self.client.get(reverse("help_index"), {"q": "glossary"}), 'href="/help/a/glossary/"')
        staff = get_user_model().objects.create_user("editor", password="x", is_staff=True)
        self.client.force_login(staff)
        r = self.client.get(reverse("help_article", args=["glossary"]))
        self.assertContains(r, "Draft")
        self.client.get(reverse("help_article", args=["glossary"]))
        self.assertEqual(HelpArticle.objects.get(slug="glossary").views, 0)     # staff reads aren't counted

    def test_unpublished_section_hides_its_guides_from_the_public(self):
        HelpSection.objects.filter(slug="reference").update(is_published=False)
        self.assertEqual(self.client.get(reverse("help_section", args=["reference"])).status_code, 404)
        self.assertEqual(self.client.get(reverse("help_article", args=["glossary"])).status_code, 404)

    def test_empty_help_center_explains_how_to_seed(self):
        HelpArticle.objects.all().delete()
        self.assertContains(self.client.get(reverse("help_index")), "seed_help")

    def test_navbar_marks_help_as_current_on_every_help_page(self):
        for url in (reverse("help_index"), reverse("help_section", args=["reference"]), reverse("help_article", args=["glossary"])):
            self.assertRegex(self.client.get(url).content.decode(), r'aria-current="page"[^>]*>Help &amp; guides')


class MarkdownTests(TestCase):
    def test_raw_html_is_escaped(self):
        html, _ = helpmd.render("<script>alert(1)</script> and <img src=x onerror=alert(1)>")
        self.assertNotIn("<script", html)
        self.assertNotIn("<img", html)
        self.assertIn("&lt;script&gt;", html)

    def test_unsafe_link_targets_are_dropped(self):
        html, _ = helpmd.render("[x](javascript:alert(1)) [ok](/help/) [ext](https://example.com)")
        self.assertNotIn("javascript:", html)
        self.assertIn('href="/help/"', html)
        self.assertIn('rel="noopener noreferrer nofollow"', html)

    def test_headings_get_ids_and_toc(self):
        html, toc = helpmd.render("## One\n\ntext\n\n### Two\n\n## One")
        self.assertEqual([t[0] for t in toc], [2, 3, 2])
        self.assertEqual(len({t[1] for t in toc}), 3)       # duplicate headings still get unique ids
        self.assertIn(f'id="{toc[0][1]}"', html)

    def test_tables_lists_and_plain_text(self):
        html, _ = helpmd.render("| a | b |\n|---|---|\n| 1 | 2 |\n\n- x\n- y")
        self.assertIn("<table", html)
        self.assertIn("<li>", html)
        self.assertEqual(helpmd.plain_text("**bold** [link](/x) `code`"), "bold link code")


class MigrationSeedTests(TestCase):
    """The test database is built by migrate, so the starter help center must already be there."""

    def test_migrate_creates_the_starter_help_center(self):
        self.assertEqual(HelpSection.objects.count(), len(seed.SECTIONS))
        self.assertEqual(HelpArticle.objects.count(), len(seed.GUIDES))
        self.assertContains(self.client.get(reverse("help_index")), "How can we help?")
        self.assertContains(self.client.get(reverse("help_article", args=["quickstart"])), "Find cutting spots")

    def test_seed_help_after_migrate_adds_nothing_and_keeps_edits(self):
        HelpArticle.objects.filter(slug="welcome").update(title="Edited by staff")
        self.assertEqual(seed.seed(), (0, 0))
        self.assertEqual(HelpArticle.objects.get(slug="welcome").title, "Edited by staff")


class AvatarGuideTests(TestCase):
    def test_avatar_guide_describes_the_characters_not_the_old_figure(self):
        body = next(g[4] for g in seed.GUIDES if g[1] == "avatar")
        self.assertIn("Male", body)
        self.assertIn("Female", body)
        self.assertNotIn("plain, grey figure", body)

    def test_migration_refreshes_an_untouched_old_guide_but_not_an_edited_one(self):
        import importlib
        from django.apps import apps as django_apps
        mod = importlib.import_module("helpcenter.migrations.0003_refresh_avatar_guide")
        HelpArticle.objects.filter(slug="avatar").update(body="old " + mod.OLD_MARKER + " text")
        mod.refresh(django_apps, None)
        self.assertIn("Male", HelpArticle.objects.get(slug="avatar").body)
        HelpArticle.objects.filter(slug="avatar").update(body="Staff wrote this instead")
        mod.refresh(django_apps, None)
        self.assertEqual(HelpArticle.objects.get(slug="avatar").body, "Staff wrote this instead")
