"""Look through the visits for scrapers now, or learn from the days before: from the web server's log or the site's page views."""
from django.core.management.base import BaseCommand, CommandError

from ... import addresses, learning, past
from ...conf import conf
from ...models import CookiePlace, HoppingCookie, Visit, WatchedAddress


class Command(BaseCommand):
    help = "Find scrapers in the site's own visits (LEARN), in the web server's access log, or in page views the site kept."

    def add_arguments(self, parser):
        parser.add_argument("--log", nargs="+", metavar="FILE", default=[], help="Access logs of nginx or Apache, .gz too.")
        parser.add_argument("--from", dest="source", metavar="my.function", help="A function of yours that yields PastVisit rows.")
        parser.add_argument("--days", type=int, help="How many days back. LEARN_DAYS unless told.")
        parser.add_argument("--dry-run", action="store_true", help="Only show what would be found.")
        parser.add_argument("--forget", action="store_true", help="Delete every visit and cookie kept, and nothing else.")

    def handle(self, *args, log, source, days, dry_run, forget, **options):
        if forget:
            gone = Visit.objects.all().delete()[0]
            for model in (CookiePlace, HoppingCookie):
                model.objects.all().delete()
            self.stdout.write(f"{gone:,} visits deleted.")
            return
        if not addresses.ready():
            raise CommandError("There are no address lists yet, so search engines can't be told from scrapers: "
                               "run manage.py update_address_lists first.")
        days = days or conf.LEARN_DAYS
        look = learning.Look(days=days)
        if log or source:
            found = self.found_in(past.from_logs(log) if log else past.from_site(source), days)
            people = look.spared([net for net in found if net.endswith("/24")]) | look.known_people(
                [net for net in found if not net.endswith("/24")])
            look.found = {net: why for net, why in found.items() if net not in people}      # the site knows more than its log
        else:
            look.neighbours()
            look.many_pages()
        found = look.found
        for net, (reason, detail, _) in sorted(found.items()):
            self.stdout.write(f"{net}: {WatchedAddress.Reason(reason).label} ({detail})")
        new = 0 if dry_run else look.save()
        self.stdout.write(f"{len(found):,} found" + (", nothing saved." if dry_run else f", {new:,} of them new."))

    def found_in(self, visits, days):
        try:
            found, reader = past.finds(visits, days)
        except past.Unreadable as e:
            raise CommandError(str(e)) from None
        tell(self, reader, days)
        return found


def tell(command, reader, days):
    """What was in there."""
    seen = reader.seen
    if not seen["read"]:
        raise CommandError("Nothing in there could be read. A log needs the \"combined\" format, with the browser's name last.")
    command.stdout.write(f"{seen['read']:,} visits, {seen['recent']:,} from the last {days} days"
                         + (f", {seen['unknown']:,} by addresses that no list knows." if seen["unknown"] else "."))
    if reader.behind_a_proxy():
        command.stderr.write("Most of them come from a proxy's address, not the visitor's. The log has to be written with the "
                             "visitor's own (nginx: the realip module) before it can teach anything.")
