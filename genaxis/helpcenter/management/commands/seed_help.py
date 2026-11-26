from django.core.management.base import BaseCommand

from helpcenter.seed import seed


class Command(BaseCommand):
    help = ("Create the starter help center (sections and guides). Only adds what is missing; "
            "never rewrites edited articles.")

    def handle(self, *args, **opts):
        sections, guides = seed()
        self.stdout.write(self.style.SUCCESS(f"Created {sections} section(s) and {guides} guide(s)."))
