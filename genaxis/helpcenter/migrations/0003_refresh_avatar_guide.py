"""The avatar is now a 3D character with a Male/Female choice, so refresh its guide.

Only touches the guide if it still has the text we seeded earlier (a staff edit is never overwritten).
"""
from django.db import migrations

OLD_MARKER = "a plain, grey figure that picks up your edits"


def refresh(apps, schema_editor):
    from helpcenter.seed import GUIDES

    Article = apps.get_model("helpcenter", "HelpArticle")
    new = next(g for g in GUIDES if g[1] == "avatar")
    Article.objects.filter(slug="avatar", body__contains=OLD_MARKER).update(summary=new[3], body=new[4])


class Migration(migrations.Migration):
    dependencies = [("helpcenter", "0002_seed_starter_help")]
    operations = [migrations.RunPython(refresh, migrations.RunPython.noop)]
