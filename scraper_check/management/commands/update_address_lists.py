"""Download the address lists the "Are you human?" check goes by, and save them to LISTS_FILE.

Run it once to start, then every week (or set AUTO_UPDATE and the site does it). Where the lists
come from, and on what terms, is in lists.py. Nothing about this site or its visitors is sent.
"""
from django.core.management.base import BaseCommand, CommandError

from ... import lists, updating
from ...conf import conf


class Command(BaseCommand):
    help = "Download the address lists for the \"Are you human?\" check."

    def add_arguments(self, parser):
        parser.add_argument("--show", action="store_true", help="Only show which lists this site uses, and their terms.")

    def handle(self, *args, show=False, **options):
        if show:
            for name, source in lists.wanted().items():
                self.stdout.write(f"{name} ({source.group})\n    {source.url}\n    {source.terms} {source.terms_url}".rstrip())
            return
        try:
            updating.update(self.stdout.write, self.stderr.write)
        except updating.Refused as e:
            raise CommandError(str(e)) from e
        self.stdout.write(self.style.SUCCESS(f"Saved {conf.LISTS_FILE}"))
