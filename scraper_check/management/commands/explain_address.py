"""Would this address be asked, and why? manage.py explain_address 203.0.113.9 [--name "curl/8"]"""
from django.core.management.base import BaseCommand, CommandError

from ... import addresses, status


class Command(BaseCommand):
    help = "Say whether an address would get the \"Are you human?\" check, and why."

    def add_arguments(self, parser):
        parser.add_argument("address")
        parser.add_argument("--name", help="The browser's name (User-Agent) it used.")

    def handle(self, *args, address, name=None, **options):
        parsed = addresses.parse(address)
        if parsed is None:
            raise CommandError(f"{address!r} isn't an address.")
        for what, answer in status.judge(parsed, name):
            self.stdout.write(f"{what}: {answer}")
