"""Record today's download totals for every linked app (admin: App downloads). The homepage's stats request already
does this once a day; run this from a scheduler if you want it at a fixed time."""
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Save today's all-time download total for each active linked app (from its GitHub releases)."

    def handle(self, *args, **options):
        from core.views import snapshot_all_apps
        for name, result in snapshot_all_apps().items():
            self.stdout.write(f'{name}: {result}')
