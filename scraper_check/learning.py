"""Learning from the site's own visits (LEARN): finds the scrapers no list knows yet.

A scraper that spreads over a network opens one page from each address, so no single request gives
it away. Many visits together do. (One on home connections all over the place is only noticed when
it keeps its cookie: hopping.py.) This keeps a few days of them and looks through them every other minute for

* neighbours: NEIGHBOURS or more addresses next to each other (the same first three numbers),
  each going straight to a different single item, from nowhere, and leaving
* many pages: an address that opens MANY different pages in a day and never once behaves like a
  browser going round a site

What it finds is a WatchedAddress like the traffic watcher's others: the check page, never a
block. A network where anybody goes round the site, signed in, or where two people passed the
check, is left alone, and so is all that the lists know already.

A visit is only written down when it says something: once a day for "a person goes round the
site from here", and the pages opened from nowhere. Writing and looking happen beside the
requests, in a thread now and then, so no visitor waits for it. No address of a page is kept,
because those can hold secrets: only its pattern in urls.py and a fingerprint.
"""
import ipaddress
import logging
import re
import threading
import time
import uuid
from collections import deque
from datetime import timedelta

from django.conf import settings
from django.core import mail
from django.db import DatabaseError, connections, router
from django.db.models import Count, Max, Min
from django.urls import Resolver404, resolve
from django.utils import timezone
from django.utils.crypto import salted_hmac

from . import hopping, rules, site, watch
from .compat import AT_ONCE, from_the_address
from .conf import conf
from .models import HoppingCookie, LastLook, Visit, WatchedAddress, keep

log = logging.getLogger(__name__)

WRITE = 30                  # seconds visits wait in memory before they are written
WAITING = 5000              # at most this many wait: a flood is not worth more
EVERY = 120                 # seconds between looks
WIDE_EVERY = 900            # the look for neighbours reads all the days: less often
NEIGHBOURS = 3
MANY = 12                   # pages in a day; watch.MANY where VISITOR_COOKIE says for sure who keeps cookies
PEOPLE_DAYS = 90            # how long it is remembered that somebody signed in or passed
CLEAN = 5000                # old visits deleted at a time
ASKED = ("browser", "pages", "hopping", "direct")       # asked for what they did: still worth learning from
# Links that belong to one person (a new password, an invoice): everybody opens those from their mail, from nowhere.
PRIVATE = re.compile(r"token|uid|key|sign|secret|hash|code", re.I)

_waiting = deque(maxlen=WAITING)
_told = {}                  # what was written down already today, by this process
_day = None
_next_write = 0.0
_thread = None
_starting = threading.Lock()


def forget():
    """Start afresh (tests)."""
    global _day, _next_write
    _waiting.clear()
    _told.clear()
    _day, _next_write = None, 0.0
    hopping.forget()


# ------------------------------------------------------------------ writing visits down

network = hopping.network


def one_item(path, match):
    """Whether this is the page of one thing (an article, a product), which nobody types by hand."""
    if conf.LEARN_PATHS:
        return path.startswith(tuple(conf.LEARN_PATHS))
    parts = from_the_address(match)         # without what urls.py always passes along: path("about/", view, {"page": "about"})
    return bool(match.args or parts) and not any(
        PRIVATE.search(name) or isinstance(value, uuid.UUID) for name, value in parts.items())


def _note(address, kind, path="", route="", at=None, cookie=""):
    """Keep a visit, unless the same was kept today."""
    global _day
    at = at or timezone.now()
    if at.date() != _day or len(_told) > 100_000:
        _day = at.date()
        _told.clear()
    page = salted_hmac("scraper_check.page", path).hexdigest()[:16] if path else ""
    key = (address, kind, page or cookie)
    if key not in _told:
        _told[key] = True
        _waiting.append(Visit(at=at, address=watch.name(address), network=network(address), kind=kind,
                              page=page, route=route[:200], cookie=cookie))


def person(address, signed_in):
    """Somebody signed in or passed the check from here."""
    if conf.LEARN:
        _note(address, Visit.Kind.SIGNED_IN if signed_in else Visit.Kind.PASSED)


def _signed_in(request):
    """Not looked up for a visitor without a session: a page that looks at the session can't be kept by a cache."""
    if conf.SIGNED_IN == "scraper_check.site.is_authenticated" and settings.SESSION_COOKIE_NAME not in request.COOKIES:
        return False
    return site.signed_in(request)


def _browsing(request):
    """Signs of a browser going round the site: it brings a cookie back, or comes from another page of ours.
    VISITOR_COOKIE counts from the second time on the same network: a program that hops brings it everywhere."""
    if not conf.VISITOR_COOKIE and request.COOKIES:
        return True
    if conf.VISITOR_COOKIE in request.COOKIES and _cookie(request)[1]:
        return True
    host = request.META.get("HTTP_HOST", "")
    return request.META.get("HTTP_SEC_FETCH_SITE") == "same-origin" or bool(
        host and request.META.get("HTTP_REFERER", "").split("/")[2:3] == [host])


def _cookie(request):
    """(its fingerprint, whether it was on this network before)"""
    return getattr(request, "scraper_check_cookie", ("", True))


def visit(request, response):
    """Called by the middleware after every request."""
    if not conf.LEARN:
        return
    try:
        if conf.VISITOR_COOKIE in response.cookies:
            hopping.gave_cookie(request, response.cookies[conf.VISITOR_COOKIE].value)
        _visit(request, response)
        _if_due()
    except Exception:       # noqa: BLE001 - never fail a page over this
        log.exception("scraper check: visit not kept")


def _visit(request, response):
    address, reason = getattr(request, "scraper_check_visitor", (None, None))
    if address is None or request.method != "GET" or (reason and reason not in (*ASKED, "passed")):
        return              # never asked, or on a list already
    if (response.status_code != 200 and reason not in ASKED) or not response.get("Content-Type", "").startswith("text/html"):
        return
    if (address, Visit.Kind.SIGNED_IN, "") in _told and _day == timezone.now().date():
        return
    if _signed_in(request):
        _note(address, Visit.Kind.SIGNED_IN)
    elif reason == "passed":
        return              # a program can pay for a pass: that alone makes nobody a person
    elif reason not in ("browser", "hopping") and _browsing(request):      # the check page gave a program its cookie itself
        _note(address, Visit.Kind.BROWSING, cookie=_cookie(request)[0])
    elif rules.from_nowhere(request) and not rules.HONEST.search(request.META.get("HTTP_USER_AGENT", "")):
        _from_nowhere_to(address, request.path, request.resolver_match)


def _from_nowhere_to(address, path, match=None, at=None):
    try:
        match = match or resolve(path)
    except Resolver404:
        return
    kind = Visit.Kind.ITEM if path != "/" and one_item(path, match) else Visit.Kind.PAGE
    _note(address, kind, path, match.route, at)


def write(using=None):
    """Everything that waits, into the database."""
    rows = []
    while _waiting:
        rows.append(_waiting.popleft())
    if rows:
        Visit.objects.using(using).bulk_create(rows, batch_size=AT_ONCE)
    return len(rows)


# ------------------------------------------------------------------ looking through them

class Look:
    """One look through the visits. `found`: address or network -> (reason, detail, last seen).
    `using`: another database than the site's own to look in."""

    def __init__(self, now=None, days=None, using=None):
        self.visits, self.hopping = Visit.objects.using(using), HoppingCookie.objects.using(using)
        self.now = now or timezone.now()
        self.since = self.now - timedelta(days=days or conf.LEARN_DAYS)
        self.found = {}

    def many_pages(self, day=None):
        """`day`: the day to look at, the last one unless told."""
        end = day or self.now
        many = watch.MANY if conf.VISITOR_COOKIE else MANY
        rows = (self.visits.filter(kind__in=(Visit.Kind.ITEM, Visit.Kind.PAGE), at__gt=end - timedelta(days=1), at__lte=end)
                .order_by().values_list("address", "network").annotate(pages=Count("page", distinct=True), first=Min("at"), last=Max("at"))
                .filter(pages__gte=many))
        rows = [row for row in rows if (row[4] - row[3]).total_seconds() >= watch.SPREAD]
        people = self.known_people([row[0] for row in rows])
        for address, _, pages, _, last in rows:
            if address not in people and self._unknown(address):
                self.found[address] = (WatchedAddress.Reason.MANY_PAGES, f"{pages} pages in a day, never like a browser", last)

    def neighbours(self):
        rows = list(self.visits.filter(kind=Visit.Kind.ITEM, at__gt=self.since, at__lte=self.now)
                    .order_by().values_list("network")
                    .annotate(who=Count("address", distinct=True), pages=Count("page", distinct=True), last=Max("at"), route=Max("route"))
                    .filter(who__gte=NEIGHBOURS, pages__gte=NEIGHBOURS))
        spared = self.spared([row[0] for row in rows])
        for net, who, pages, last, route in rows:
            if net not in spared:
                self.found[net] = (WatchedAddress.Reason.NEIGHBOURS, f"{who} addresses, {pages} pages, such as {route}", last)

    def _people(self, networks):
        """{(kind, address, network)} of everybody known to be a person there."""
        found, hopping_ones = set(), self.hopping.values("who")
        for start in range(0, len(networks), 500):
            rows = self.visits.filter(network__in=networks[start:start + 500])
            found.update(rows.filter(kind=Visit.Kind.BROWSING, at__gt=self.since)
                         .exclude(cookie__in=hopping_ones).values_list("kind", "address", "network"))
            found.update(rows.filter(kind__in=(Visit.Kind.SIGNED_IN, Visit.Kind.PASSED), at__gt=self.now - timedelta(days=PEOPLE_DAYS))
                         .values_list("kind", "address", "network"))
        return found

    def known_people(self, names):
        """The ones of these single addresses that people use."""
        nets = {network(ipaddress.ip_network(name)[0]) for name in names}
        return {address for _, address, _ in self._people(list(nets))} & set(names)

    def spared(self, networks):
        """The networks people use too. One who passed the check isn't enough: a program can pay for that once."""
        people, passed = self._people(networks), {}
        for kind, address, net in people:
            if kind == Visit.Kind.PASSED:
                passed.setdefault(net, set()).add(address)
        return {net for kind, _, net in people if kind != Visit.Kind.PASSED} | {n for n, who in passed.items() if len(who) > 1}

    @staticmethod
    def _unknown(address):
        """Whether neither the lists nor the settings say anything about it (they may be newer than the visit)."""
        first = ipaddress.ip_network(address)[0]
        return not rules.let_through(first, "") and not rules.on_a_list(first, "")

    def save(self):
        """Watch what was found. How many are new."""
        new = 0
        for net, (reason, detail, last) in self.found.items():
            until = last + keep()
            if until < self.now:
                continue
            row, created = WatchedAddress.objects.get_or_create(
                network=net, defaults={"reason": reason, "detail": detail[:200], "last_seen": last, "until": until})
            new += created
            if not created and not row.let_in and row.last_seen < last:
                WatchedAddress.objects.filter(pk=row.pk).update(last_seen=last, until=max(until, row.until))
        nets = list(WatchedAddress.objects.filter(reason=WatchedAddress.Reason.NEIGHBOURS, let_in=False).values_list("network", flat=True))
        WatchedAddress.objects.filter(network__in=self.spared(nets), reason=WatchedAddress.Reason.NEIGHBOURS, let_in=False).delete()
        watch.read_again()
        return new


def clean(now=None):
    """Delete visits that are too old, a limited number at a time. How many."""
    now, people = now or timezone.now(), (Visit.Kind.SIGNED_IN, Visit.Kind.PASSED)
    old = Visit.objects.filter(at__lt=now - timedelta(days=conf.LEARN_DAYS)).exclude(kind__in=people)
    hopping.clean(now, CLEAN)
    older = Visit.objects.filter(kind__in=people, at__lt=now - timedelta(days=PEOPLE_DAYS))
    return sum(Visit.objects.filter(pk__in=list(rows.values_list("pk", flat=True)[:CLEAN])).delete()[0] for rows in (old, older))


def look_if_due(now=None):
    """One worker at a time takes the turn. The look, or None when it was just done."""
    now = now or timezone.now()
    row, first = LastLook.objects.get_or_create(pk=1, defaults={"looked_at": now})
    if not first and not LastLook.objects.filter(pk=1, looked_at__lte=now - timedelta(seconds=EVERY)).update(looked_at=now):
        return None
    look = Look(now)
    look.many_pages()
    if not row.wide_at or row.wide_at <= now - timedelta(seconds=WIDE_EVERY):
        look.neighbours()
        LastLook.objects.filter(pk=1).update(wide_at=now)
    new = look.save()
    if new:
        log.info("scraper check: %s new addresses or networks to ask", new)
    clean(now)
    return look


# ------------------------------------------------------------------ beside the requests

def database():
    """The kind of database visits go to: "sqlite", "postgresql"..."""
    return connections[router.db_for_write(Visit)].vendor


def _beside():
    try:
        write()
        look_if_due()
    except DatabaseError:
        log.warning("scraper check: visits not written or looked through", exc_info=True)
    except Exception:       # noqa: BLE001 - a thread of ours must not end in silence
        log.exception("scraper check: learning stopped with an error")
    finally:
        connections[router.db_for_write(Visit)].close()       # this thread's own


def _if_due():
    global _next_write, _thread
    if time.monotonic() < _next_write or hasattr(mail, "outbox") or not _starting.acquire(blocking=False):      # outbox: tests are running
        return
    try:
        now = time.monotonic()
        if now < _next_write or (_thread and _thread.is_alive()):
            return
        _next_write = now + WRITE
        _thread = threading.Thread(target=_beside, name="scraper-check-learning", daemon=True)
        _thread.start()
    finally:
        _starting.release()
