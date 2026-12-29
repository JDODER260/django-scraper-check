"""What is kept about somebody, for when they ask: manage.py kept_about 203.0.113.9 [--cookie ...] [--delete]"""
from django.core.management.base import BaseCommand, CommandError

from ... import addresses, hopping, watch
from ...models import CookiePlace, HoppingCookie, Visit, WatchedAddress


class Command(BaseCommand):
    help = "Show everything the scraper check keeps about an address, and with --delete take it away."

    def add_arguments(self, parser):
        parser.add_argument("address", help="Their internet address.")
        parser.add_argument("--cookie", help="The value of their VISITOR_COOKIE too: its fingerprint is what LEARN keeps.")
        parser.add_argument("--delete", action="store_true", help="Delete it all. This can't be undone.")

    def handle(self, *args, address, cookie=None, delete=False, **options):
        parsed = addresses.parse(address)
        if parsed is None:
            raise CommandError(f"{address!r} isn't an address.")
        who = hopping.fingerprint(cookie)
        name = watch.name(parsed)
        kept = [("Watched address", WatchedAddress.objects.filter(network=name), ("reason", "detail", "first_seen", "last_seen", "let_in")),
                ("Visit", Visit.objects.filter(address=name), ("at", "kind", "route"))]
        if who:
            kept += [("Visit with the cookie", Visit.objects.filter(cookie=who).exclude(address=name), ("at", "address", "route")),
                     ("Place the cookie came from", CookiePlace.objects.filter(who=who), ("network", "at")),
                     ("Hopping cookie", HoppingCookie.objects.filter(who=who), ("found", "last_seen", "until"))]
        total = 0
        for what, rows, fields in kept:
            for row in rows.values_list(*fields):
                total += 1
                self.stdout.write(f"{what}: " + ", ".join(f"{field} {value}" for field, value in zip(fields, row) if value != ""))
        counted = {key: value for key, value in ((key, watch.cache.get(key)) for key in watch.counters(parsed)) if value is not None}
        for key, value in counted.items():
            total += 1
            self.stdout.write(f"In the cache: {key} = {value}")
        around = next((n for n in watch._names(parsed) if n != name and WatchedAddress.objects.filter(network=n).exists()), None)
        if around:
            self.stdout.write(f"{around}, the 256 addresses it is one of, is watched too. That is about no single person, and stays.")
        if not total:
            self.stdout.write(f"Nothing is kept about {name}.")
        elif delete:
            for _, rows, _ in kept:
                rows.delete()
            for key in counted:
                watch.cache.delete(key)
            watch.read_again()
            self.stdout.write(self.style.SUCCESS(f"Deleted: {total}."))
