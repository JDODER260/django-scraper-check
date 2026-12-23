"""Numbers about how the check does on this site, to read or to share. It sends nothing to anybody."""
from django.core.management.base import BaseCommand

from ... import status

SHARE = "https://github.com/JDODER260/django-scraper-check/issues/new?template=numbers.yml"


class Command(BaseCommand):
    help = "Show how many were asked and how many passed, by reason. Only numbers, and nothing is sent."

    def handle(self, *args, **options):
        self.stdout.write(status.report())
        self.stdout.write(f"\nNothing was sent. If you'd like to help make the rules better, paste this at\n{SHARE}")
