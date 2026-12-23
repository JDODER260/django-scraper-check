"""Cookie hopping (part of LEARN, needs VISITOR_COOKIE): one browser's cookie on many connections.

A program that borrows home connections uses each address once, so there is nothing to notice about
an address. But it often keeps its cookie while it moves on. A person's cookie moves too: from Wi-Fi
to mobile data, from IPv4 to IPv6. Nobody is on PLACES unrelated connections within WINDOW seconds,
though, so a cookie that is gets the check, on whatever address it comes next.

The cookie is what is asked, never its addresses: those belong to people who don't know their
connection is lent out. Passing the check or signing in clears it.

It has to act on the very request that gives the cookie away, whichever worker process gets it, so
this writes to the database at once: one row for a cookie and a network, on the first visit from
there, and then a look every FRESH seconds at most. Only a keyed fingerprint of the cookie is kept.
"""
import ipaddress
import logging
import time
from datetime import timedelta

from django.db import DatabaseError
from django.utils import timezone
from django.utils.crypto import salted_hmac

from . import addresses
from .conf import conf
from .models import CookiePlace, HoppingCookie, keep

log = logging.getLogger(__name__)

PLACES = 3                  # unrelated networks...
WINDOW = 15 * 60            # ...within this many seconds
SHORT = 16                  # a value shorter than this isn't one visitor's own ("yes", "1", "en")
FRESH = 60                  # seconds a cookie that was fine on a network isn't looked up again there
KEPT = timedelta(days=1)    # how long it is remembered where a cookie was

_fine = {}                  # cookie -> (the network it was on last, when that was looked up), by this process


def forget():
    """Start afresh (tests)."""
    _fine.clear()


def fingerprint(value):
    """What is kept instead of the cookie, or "" for a value that can't be one visitor's own."""
    return salted_hmac("scraper_check.cookie", value).hexdigest()[:32] if len(value or "") >= SHORT else ""


def network(address):
    """The addresses next to it: the /24, or for IPv6 one home's /64."""
    return str(ipaddress.ip_network(f"{address}/{24 if address.version == 4 else 64}", strict=False))


def _far(net):
    """Two networks are unrelated when this differs. Wide on purpose: a mobile company moves a phone
    about inside its own ranges, and IPv4 and IPv6 of one connection are never counted together."""
    first = ipaddress.ip_network(net).network_address
    return first.version, int(first) >> (24 if first.version == 4 else 104)


def scattered(places, now):
    """Whether these [(network, when)] are too many unrelated ones at once."""
    far = {_far(net) for net, at in places if at > now - timedelta(seconds=WINDOW)}
    return max((sum(v == version for v, _ in far) for version in (4, 6)), default=0) >= PLACES


def _cookie(request):
    return fingerprint(request.COOKIES.get(conf.VISITOR_COOKIE)) if conf.LEARN and conf.VISITOR_COOKIE else ""


def _put(who, net, now):
    """Write down that it is here now. Whether it was here before."""
    here = CookiePlace.objects.filter(who=who, network=net)
    if here.update(at=now):
        return True
    CookiePlace.objects.bulk_create([CookiePlace(who=who, network=net, at=now)], ignore_conflicts=True)
    return False


def seen(request, address):
    """A visitor nobody signed in or passed for. True if their cookie gets the check."""
    who = _cookie(request)
    if not who:
        return False
    net, relay, now = network(address), addresses.inside("relay", address), timezone.now()
    where, last = _fine.get(who, (None, 0.0))
    # For learning.py: was this cookie on this network before? Else bringing it back proves nothing.
    request.scraper_check_cookie = (who, relay or where == net)
    if where == net and time.monotonic() - last < FRESH:
        return False
    try:
        # First written, then counted: of two workers at the same moment, one sees them both.
        request.scraper_check_cookie = (who, relay or _put(who, net, now))
        if _hopping(who, now):
            _fine.pop(who, None)
            return True
    except DatabaseError:
        log.warning("scraper check: a cookie not looked up", exc_info=True)
        return False
    if len(_fine) > 50_000:
        _fine.clear()
    _fine[who] = (net, time.monotonic())
    return False


def _hopping(who, now):
    row = HoppingCookie.objects.filter(who=who).first()
    if row and row.until > now:
        if now - row.last_seen > timedelta(hours=1):
            HoppingCookie.objects.filter(who=who).update(last_seen=now, until=now + keep())
        return True
    if not scattered(CookiePlace.objects.filter(who=who).values_list("network", "at"), now):
        return False
    HoppingCookie.objects.update_or_create(who=who, defaults={"last_seen": now, "until": now + keep()})
    return True


def gave_cookie(request, value):
    """This visitor was just handed the cookie. The middleware sees that by itself when the cookie is
    set further in. Call this where it is set further out, or the first network goes unnoticed."""
    address = getattr(request, "scraper_check_visitor", (None, None))[0]
    if not (conf.LEARN and conf.VISITOR_COOKIE) or address is None or value == request.COOKIES.get(conf.VISITOR_COOKIE):
        return
    who = fingerprint(value)
    if not who or addresses.inside("relay", address):
        return
    try:
        _put(who, network(address), timezone.now())
    except DatabaseError:
        log.warning("scraper check: a new cookie not kept", exc_info=True)


def trust(request, signed_in=False):
    """A person has this cookie after all. Passing only stops the asking: a program can pay for that,
    so what it did before still protects no network (learning.Look)."""
    who = _cookie(request)
    if not who:
        return
    try:
        CookiePlace.objects.filter(who=who).delete()
        rows = HoppingCookie.objects.filter(who=who)
        rows.delete() if signed_in else rows.update(until=timezone.now())
    except DatabaseError:
        log.warning("scraper check: a cookie not cleared", exc_info=True)


def clean(now, at_once):
    """Forget where cookies were, and the ones that no visit still kept was made with."""
    for rows in (CookiePlace.objects.filter(at__lt=now - KEPT),
                 HoppingCookie.objects.filter(until__lt=now, last_seen__lt=now - timedelta(days=conf.LEARN_DAYS + 1))):
        rows.model.objects.filter(pk__in=list(rows.values_list("pk", flat=True)[:at_once])).delete()
