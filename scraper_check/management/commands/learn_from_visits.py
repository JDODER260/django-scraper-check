"""Look through the visits for scrapers now, or learn from the web server's own log of the days before."""
import gzip
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import router, transaction
from django.http.request import validate_host
from django.utils import timezone

from ... import addresses, learning, rules, site, watch
from ...conf import conf
from ...models import Visit, WatchedAddress

# The "combined" log nginx and Apache write unless told otherwise.
LINE = re.compile(r'^(\S+) \S+ .*?\[([^\]]+)\] "(\S+) (\S+)[^"]*" (\d{3}) \S+ "([^"]*)" "([^"]*)"')


class Command(BaseCommand):
    help = "Find scrapers in the site's own visits (LEARN), or in the web server's access log."

    def add_arguments(self, parser):
        parser.add_argument("--log", nargs="+", metavar="FILE", default=[], help="Access logs of nginx or Apache, .gz too.")
        parser.add_argument("--days", type=int, help="How many days back. LEARN_DAYS unless told.")
        parser.add_argument("--dry-run", action="store_true", help="Only show what would be found.")
        parser.add_argument("--forget", action="store_true", help="Delete every visit kept, and nothing else.")

    def handle(self, *args, log, days, dry_run, forget, **options):
        if forget:
            self.stdout.write(f"{Visit.objects.all().delete()[0]:,} visits deleted.")
            return
        if not addresses.ready():
            raise CommandError("There are no address lists yet, so search engines can't be told from scrapers: "
                               "run manage.py update_address_lists first.")
        days = days or conf.LEARN_DAYS
        with transaction.atomic(using=router.db_for_write(Visit)):
            looks = [learning.Look(days=days)]
            if log:
                self.read(log, days)
            looks[0].neighbours()
            for back in range(days if log else 1):
                looks[0].many_pages(looks[0].now - timedelta(days=back))
            looks[0].found.update(self.hidden if log else {})
            if log and (dry_run or not conf.LEARN):
                transaction.set_rollback(True, using=router.db_for_write(Visit))    # the visits aren't kept
        found = looks[0].found
        for net, (reason, detail, _) in sorted(found.items()):
            self.stdout.write(f"{net}: {WatchedAddress.Reason(reason).label} ({detail})")
        new = 0 if dry_run else looks[0].save()
        self.stdout.write(f"{len(found):,} found" + (", nothing saved." if dry_run else f", {new:,} of them new."))

    def read(self, files, days):
        """The log's visits into the table, as if they had been seen on the day."""
        self.hidden, self.seen, since = {}, Counter(), timezone.now() - timedelta(days=days)
        known, hosts = {}, settings.ALLOWED_HOSTS
        learning.forget()
        for name in files:
            opener = gzip.open if name.endswith(".gz") else open
            try:
                with opener(Path(name), "rt", encoding="utf-8", errors="replace") as lines:
                    for text in lines:
                        self.line(text, since, known, hosts)
                        if len(learning._waiting) >= 2000:
                            learning.write()
            except OSError as e:
                raise CommandError(f"{name}: {e}") from None
        learning.write()
        if not self.seen["read"]:
            raise CommandError("Nothing in there could be read. This needs the \"combined\" log format, with the browser's name last.")
        self.stdout.write(f"{self.seen['read']:,} lines, {self.seen['recent']:,} from the last {days} days, "
                          f"{self.seen['unknown']:,} by addresses that no list knows.")
        if self.seen["proxy"] > self.seen["recent"] / 2:
            self.stderr.write("Most of them come from a proxy's address, not the visitor's. The log has to be written with the "
                              "visitor's own (nginx: the realip module) before it can teach anything.")

    def line(self, text, since, known, hosts):
        parts = LINE.match(text)
        address = parts and addresses.parse(parts[1])
        if not address:
            return
        self.seen["read"] += 1
        try:
            at = datetime.strptime(parts[2], "%d/%b/%Y:%H:%M:%S %z")
        except ValueError:
            return
        if not settings.USE_TZ:
            at = timezone.make_naive(at)
        if at < since:
            return
        self.seen["recent"] += 1
        _, _, method, target, status, referer, agent = parts.groups()
        if address not in known:
            known[address] = bool(rules.let_through(address, "") or rules.on_a_list(address, ""))
            if addresses.is_local(address) or addresses.inside("cloudflare", address):
                known[address] = "proxy"
        if known[address]:
            self.seen["proxy"] += known[address] == "proxy"
            return
        self.seen["unknown"] += 1
        path = unquote(urlsplit(target).path)
        if watch.HIDDEN.search(path):
            self.hidden[watch.name(address)] = (WatchedAddress.Reason.HIDDEN, path[:200], at)
            return
        if method != "GET" or status != "200" or site.skipped(path) or rules.names.is_scraper(agent) or rules.HONEST.search(agent):
            return
        if referer in ("", "-"):
            learning._from_nowhere_to(address, path, at=at)
        elif not hosts or validate_host((urlsplit(referer).hostname or "").lower(), hosts):
            learning._note(address, Visit.Kind.BROWSING, at=at)
