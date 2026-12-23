"""Visits from before: out of the web server's log, or out of the site's own page views.

For `learn_from_visits` (what do they give away?) and `try_rules` (who would have been asked?).
They are looked through in a database of their own in memory, so the site's isn't held up.
"""
import gzip
import re
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple, Optional
from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.db import connections
from django.db.backends.sqlite3.base import DatabaseWrapper
from django.http.request import validate_host
from django.utils import timezone
from django.utils.module_loading import import_string

from . import addresses, hopping, learning, names, rules, site, watch
from .conf import conf
from .models import HoppingCookie, Visit, keep

SCRATCH = "scraper_check_past"
# The "combined" log nginx and Apache write unless told otherwise.
LINE = re.compile(r'^(\S+) \S+ .*?\[([^\]]+)\] "(\S+) (\S+)[^"]*" (\d{3}) \S+ "([^"]*)" "([^"]*)"')


class PastVisit(NamedTuple):
    """One request from before. `cookie`: the VISITOR_COOKIE it brought; `given`: the one it was
    handed, on a first visit. None = nobody wrote that down."""
    at: datetime
    address: str
    path: str
    referer: str = ""
    agent: str = ""
    cookie: Optional[str] = None
    given: str = ""
    signed_in: bool = False
    passed: bool = False        # this is where they passed a check
    method: str = "GET"
    status: int = 200


class Unreadable(Exception):
    """Nothing can be learned from that."""


def from_logs(files):
    for name in files:
        opener = gzip.open if str(name).endswith(".gz") else open
        try:
            with opener(Path(name), "rt", encoding="utf-8", errors="replace") as lines:
                for text in lines:
                    parts = LINE.match(text)
                    if not parts:
                        continue
                    address, at, method, target, status, referer, agent = parts.groups()
                    try:
                        at = datetime.strptime(at, "%d/%b/%Y:%H:%M:%S %z")
                    except ValueError:
                        continue
                    yield PastVisit(at if settings.USE_TZ else timezone.make_naive(at), address, unquote(urlsplit(target).path),
                                    "" if referer == "-" else referer, "" if agent == "-" else agent, method=method, status=int(status))
        except OSError as e:
            raise Unreadable(f"{name}: {e}") from None


def from_site(path):
    """What a function of the site's own yields, named by its dotted path."""
    try:
        yield from import_string(path)()
    except ImportError as e:
        raise Unreadable(str(e)) from None


class Reader:
    """Goes through past visits the way the check sees them. `seen` counts what was in there."""

    def __init__(self, days):
        self.since, self.seen, self.hosts = timezone.now() - timedelta(days=days), Counter(), settings.ALLOWED_HOSTS
        self._address, self._never, self._listed = {}, {}, {}

    def read(self, visits):
        """(visit, its address) for those of the last days whose address can be told."""
        for visit in visits:
            if visit.address not in self._address:
                self._address[visit.address] = addresses.parse(visit.address)
            address = self._address[visit.address]
            if address is None:
                continue
            self.seen["read"] += 1
            if visit.at >= self.since:
                self.seen["recent"] += 1
                self.seen["proxy"] += addresses.is_local(address) or addresses.inside("cloudflare", address)
                yield visit, address

    def behind_a_proxy(self):
        return self.seen["proxy"] > self.seen["recent"] / 2

    def never_asked(self, visit, address):
        if address not in self._never:
            self._never[address] = bool(rules.let_through(address, "") or addresses.inside("cloudflare", address))
        return (self._never[address] or visit.method not in ("GET", "HEAD") or site.skipped(visit.path)
                or names.among(conf.ALLOW_NAMES, visit.agent) or bool(rules.let_through(address, visit.agent)))

    def listed(self, address):
        """The list this address is on, whatever it calls itself."""
        if address not in self._listed:
            self._listed[address] = rules.on_a_list(address, "")
        return self._listed[address]

    def from_here(self, visit):
        """Whether it came from another page of this site."""
        return bool(visit.referer) and validate_host((urlsplit(visit.referer).hostname or "").lower(), self.hosts or [".localhost"])

    def note(self, visit, address, who="", known=False):
        """Write it down as learning.py would have (which see). `known`: this cookie was on this network before."""
        kinds = Visit.Kind
        if visit.signed_in or visit.passed:
            learning._note(address, kinds.SIGNED_IN if visit.signed_in else kinds.PASSED, at=visit.at)
        elif visit.method != "GET" or visit.status not in (200, 403) or rules.HONEST.search(visit.agent):
            return
        elif known or self.from_here(visit):
            learning._note(address, kinds.BROWSING, at=visit.at, cookie=who)
        elif not visit.referer:
            learning._from_nowhere_to(address, visit.path, at=visit.at)


@contextmanager
def scratch():
    """A database in memory with the tables a look needs."""
    connections[SCRATCH] = DatabaseWrapper({        # all of it, since how Django fills in the rest changed over the years
        "ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:", "USER": "", "PASSWORD": "", "HOST": "", "PORT": "",
        "ATOMIC_REQUESTS": False, "AUTOCOMMIT": True, "CONN_MAX_AGE": 0, "CONN_HEALTH_CHECKS": False, "OPTIONS": {},
        "TIME_ZONE": None, "TEST": {"CHARSET": None, "COLLATION": None, "MIGRATE": True, "MIRROR": None, "NAME": None},
    }, SCRATCH)
    learning.forget()
    try:
        with connections[SCRATCH].schema_editor() as tables:
            tables.create_model(Visit)
            tables.create_model(HoppingCookie)
        yield SCRATCH
    finally:
        learning.forget()
        connections[SCRATCH].close()
        del connections[SCRATCH]


class Cookies:
    """hopping.py's work, on past visits and in memory."""

    def __init__(self):
        self.places, self.hopping = defaultdict(dict), {}

    def was(self, who, address, at):
        """Written down; whether it was on this network before."""
        if not who or addresses.inside("relay", address):
            return bool(who)
        net, places = hopping.network(address), self.places[who]
        known = net in places and at - places[net] < hopping.KEPT
        places[net] = at
        return known

    def hops(self, who, at):
        if who not in self.hopping and hopping.scattered(self.places[who].items(), at):
            self.hopping[who] = at
            HoppingCookie.objects.using(SCRATCH).create(who=who, last_seen=at, until=at + keep())
        return who in self.hopping


# ------------------------------------------------------------------ learn_from_visits

def finds(visits, days):
    """(what they give away: learning.Look.found, the Reader)"""
    reader, cookies, hidden = Reader(days), Cookies(), {}
    with scratch():
        for visit, address in reader.read(visits):
            if reader.never_asked(visit, address) or reader.listed(address):
                continue
            reader.seen["unknown"] += 1
            if watch.HIDDEN.search(visit.path):
                hidden[watch.name(address)] = ("hidden", visit.path[:200], visit.at)
                continue
            if names.is_scraper(visit.agent):
                continue
            who = hopping.fingerprint(visit.cookie or visit.given)
            known = cookies.was(who, address, visit.at) and bool(visit.cookie)
            if visit.cookie and who:
                cookies.hops(who, visit.at)
            reader.note(visit, address, who, known)
            if len(learning._waiting) >= 2000:
                learning.write(using=SCRATCH)
        learning.write(using=SCRATCH)
        look = learning.Look(days=days, using=SCRATCH)
        look.neighbours()
        for back in range(days):
            look.many_pages(look.now - timedelta(days=back))
    return {**look.found, **hidden}, reader


# ------------------------------------------------------------------ try_rules

RULES = {**{key: rules.WHY[key] for key in ("name", "scraper", "vpn", "cloud", "abroad")},
         "browser": "Not a real browser (by its name alone)", "pages": rules.WHY["pages"], "hidden": "Looked for hidden files",
         "nocookie": "Many visits, never keeps the cookie", "watched": "On your list of watched addresses",
         "network": "Neighbouring addresses (LEARN)", "many": "Many pages, never like a browser (LEARN)",
         "hopping": "One cookie on many connections (LEARN)", "direct": "Straight to a page (ASK_STRAIGHT_TO)"}
SIGNS = ("signed in", "passed", "looked round")


class Trial:
    """Every rule over past visits in the order they came, each knowing only what came before.
    `asked`: visitor -> the rules that would have asked them. `signs`: visitor -> SIGNS of a person."""

    def __init__(self, days, look_every=timedelta(hours=1)):
        self.reader, self.cookies, self.look_every = Reader(days), Cookies(), look_every
        self.days, self.who, self.asked, self.signs = days, set(), defaultdict(set), defaultdict(set)
        self._pages, self._own, self._passed = defaultdict(set), set(), {}
        self._windows, self._without, self._found, self._people, self._next = {}, {}, {}, {}, None

    def run(self, visits):
        with scratch():
            for visit, address in sorted(self.reader.read(visits), key=lambda pair: pair[0].at):
                self._look(visit.at)
                who = visit.cookie or visit.given or f"{address} {visit.agent}"
                self.who.add(who)
                self._person(who, visit, address)
                if not self.reader.never_asked(visit, address):
                    self._judge(who, visit, address)
        return self

    def _person(self, who, visit, address):
        if visit.signed_in:
            self.signs[who].add("signed in")
        if visit.passed:
            self.signs[who].add("passed")
        if visit.method != "GET" or visit.status != 200 or len(pages := self._pages[who, address]) > 2 and (who, address) in self._own:
            return
        pages.add(hash(visit.path))
        if self.reader.from_here(visit):
            self._own.add((who, address))
        if len(pages) > 2 and (who, address) in self._own:
            self.signs[who].add("looked round")

    def _judge(self, who, visit, address):
        cookie = hopping.fingerprint(visit.cookie or visit.given)
        known = self.cookies.was(cookie, address, visit.at) and bool(visit.cookie)
        if visit.passed:
            self._passed[who] = visit.at
        if visit.signed_in or visit.passed:
            self.reader.note(visit, address)
            self._people[watch.name(address)] = visit.at + keep()       # as watch.is_a_person
            self._found.pop(watch.name(address), None)
            return
        if who in self._passed and visit.at - self._passed[who] < timedelta(hours=conf.PASS_HOURS):
            return
        listed = "name" if names.is_scraper(visit.agent) else self.reader.listed(address)
        listed = "watched" if listed == "watcher" else listed
        now = {listed, *self._behaviour(visit, address)} - {None}
        if visit.cookie and cookie and self.cookies.hops(cookie, visit.at):
            now.add("hopping")
        if visit.cookie is not None and not visit.referer and not rules.HONEST.search(visit.agent) and rules.straight_to(
                visit.path, {conf.VISITOR_COOKIE: 1} if visit.cookie else {}):
            now.add("direct")
        if now:
            self.asked[who] |= now
        if not listed and "hidden" not in now:
            self.reader.note(visit, address, cookie, known and "hopping" not in now)

    def _behaviour(self, visit, address):
        """What the address did, up to now."""
        at, one, net = visit.at, watch.name(address), hopping.network(address)
        person = one in self._people and self._people[one] > at
        if watch.HIDDEN.search(visit.path):
            yield "hidden"
            if not person:
                self._found[one] = ("hidden", at + keep())
        if not visit.agent or rules.PROGRAMS.search(visit.agent):
            yield "browser"
        for seconds, limit in ((60, conf.PAGES_A_MINUTE), (3600, conf.PAGES_AN_HOUR)):
            key, window = (one, seconds), int(at.timestamp() // seconds)
            if self._windows.get(key, (None,))[0] != window:
                self._windows[key] = (window, set())
            pages = self._windows[key][1]
            pages.add(hash(visit.path))
            if len(pages) > limit:
                yield "pages"
        if visit.cookie is not None and not rules.HONEST.search(visit.agent):
            first, without, kept = self._without.get((one, at.date()), (at, 0, 0))
            self._without[one, at.date()] = (first, without + (not visit.cookie), kept + bool(visit.cookie))
            if not visit.cookie and not person and watch.mostly_without(without + 1, kept, (at - first).total_seconds()):
                self._found.setdefault(one, ("nocookie", at + keep()))
        for name in (one, net):
            reason, until = self._found.get(name, (None, at))
            if until > at:
                yield reason

    def _look(self, at):
        """LEARN looks every other minute; here a find counts from the next `look_every`."""
        if self._next is None:
            self._next = at + self.look_every
        if at < self._next and len(learning._waiting) < 2000:
            return
        learning.write(using=SCRATCH)
        if at < self._next:
            return
        self._next = at + self.look_every
        look = learning.Look(at, using=SCRATCH)
        look.neighbours()
        look.many_pages()
        for name, (reason, _, last) in look.found.items():
            self._found[name] = (str(reason), last + keep())

    def rows(self):
        """[(rule, visitors asked, of them asked by no other rule, {sign: how many})]"""
        for key, words in RULES.items():
            asked = [who for who, reasons in self.asked.items() if key in reasons]
            alone = sum(len(self.asked[who]) == 1 for who in asked)
            yield key, words, len(asked), alone, self.people(asked)

    def people(self, asked):
        """How many of them show each sign, the strongest one only."""
        best = Counter(next((sign for sign in SIGNS if sign in self.signs[who]), None) for who in asked if who in self.signs)
        return {sign: best[sign] for sign in SIGNS}
