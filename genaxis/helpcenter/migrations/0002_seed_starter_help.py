"""Create the starter help center when the app is migrated, so /help/ is never empty on a fresh install.

Uses the historical models and the data in helpcenter.seed. Only adds what is missing (matched by slug), so it never
rewrites a guide that staff edited. `python manage.py seed_help` does the same later, after upgrades add new guides.
"""
from django.db import migrations


def seed_starter_help(apps, schema_editor):
    from helpcenter.seed import GUIDES, SECTIONS

    Section, Article = apps.get_model("helpcenter", "HelpSection"), apps.get_model("helpcenter", "HelpArticle")
    by_slug = {}
    for order, (slug, title, description) in enumerate(SECTIONS, start=1):
        by_slug[slug], _ = Section.objects.get_or_create(
            slug=slug, defaults={"title": title, "description": description, "order": order * 10})
    for order, (section_slug, slug, title, summary, body) in enumerate(GUIDES, start=1):
        Article.objects.get_or_create(
            slug=slug, defaults={"section": by_slug[section_slug], "title": title, "summary": summary,
                                 "body": body, "order": order * 10})


class Migration(migrations.Migration):
    dependencies = [("helpcenter", "0001_initial")]
    operations = [migrations.RunPython(seed_starter_help, migrations.RunPython.noop)]
