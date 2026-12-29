"""The traffic watcher: finds addresses that behave like programs, from what they ask for.

* Hidden files: nobody's browser asks for /.env, or for /wp-login.php on a Django site. One request is enough.
* Never keeps a cookie: MANY page loads in a day, none of them (or hardly any) bringing back
  the cookie the site gave out. Counted in the cache, so there is no visit log to keep or clean.

With LEARN on, learning.py finds more, from many visits together.

What it finds is a WatchedAddress: the check page for KEEP_DAYS after it was last seen, never a
block. Nobody is watched where somebody signed in in the last KEEP_DAYS or passed the check in the
last PASS_HOURS (a program can pay for that), and an address marked "let in" is never asked. Old finds are cleared by themselves.
"""
import ipaddress
import logging
import re
import threading
import time
from datetime import timedelta

from django.core.cache import caches
from django.db import DatabaseError, models
from django.urls import Resolver404, resolve
from django.utils import timezone

from .compat import AT_ONCE
from .conf import conf
from .models import CheckDay, WatchedAddress, keep

log = logging.getLogger(__name__)


class _Cache:
    """The cache to count in, whichever the settings name."""

    def __getattr__(self, name):
        return getattr(caches[conf.CACHE], name)


cache = _Cache()

HIDDEN = re.compile(
    r"(^|/)\.(env|git|aws|ssh|svn|hg|vscode|DS_Store|htpasswd)(\b|$)"
    r"|^/+(wp-(login|admin|includes|config|content)|wordpress|xmlrpc\.php|phpinfo|phpmyadmin|vendor/phpunit"
    r"|actuator/|cgi-bin/|server-status|boaform/|_ignition/)", re.I)

MANY = 6                    # page loads without the cookie in a day...
SPREAD = 10 * 60            # ...over at least this long, so a class arriving together is not one...
MOSTLY = 0.8                # ...and this share of everything the address opened
DAY = 24 * 60 * 60
REFRESH = 60                # seconds the watched addresses are kept in memory

_watched = {}               # network -> (let_in, until, last_seen)
_read = None
_cleaned = None
_tally = {}                 # reason -> checks shown since the last write, once a minute
_tally_lock = threading.Lock()


def name(address):
    """How an address is written in the table: itself, or its /64."""
    if address.version == 4:
        return str(address)
    return str(ipaddress.ip_network((int(address) >> 64 << 64, 64)))


def _names(address):
    yield name(address)
    if address.version == 4:
        yield str(ipaddress.ip_network(f"{address}/24", strict=False))


def _table():
    """The watched addresses, read again once a minute. A database hiccup keeps the last ones."""
    global _watched, _read, _cleaned
    now = time.monotonic()
    if _read is None or now - _read > REFRESH:
        _read = now
        try:
            if _cleaned is None or now - _cleaned > DAY:
                # Some at a time, because a visitor is waiting for this. More than that: the rest in a minute.
                old = list(WatchedAddress.objects.filter(let_in=False, until__lt=timezone.now()).values_list("pk", flat=True)[:AT_ONCE])
                _cleaned = now if len(old) < AT_ONCE else None
                WatchedAddress.objects.filter(pk__in=old).delete()
                CheckDay.objects.filter(day__lt=timezone.now().date() - timedelta(days=366)).delete()
            _write_tally()
            _watched = {row[0]: row[1:] for row in WatchedAddress.objects.values_list(
                "network", "let_in", "until", "last_seen")}
        except DatabaseError:
            log.warning("watched addresses not read", exc_info=True)
    return _watched


def forget():
    """Start afresh (tests)."""
    global _watched, _read, _cleaned, _tally
    _watched, _read, _cleaned, _tally = {}, None, None, {}


def verdict(address):
    """"let in", "watched", or "" for an address nobody has noticed."""
    table, now = _table(), timezone.now()
    found = [table[n] for n in _names(address) if n in table]
    if any(let_in for let_in, _, _ in found):
        return "let in"
    return "watched" if any(until > now for _, until, _ in found) else ""


def _person_key(address):
    return f"scraper_check:person:{name(address)}"


def read_again():
    """The table changed: don't wait for the next minute."""
    global _read
    _read = None


def is_a_person(address, signed_in=False):
    """Somebody signed in or passed the check here: not watched any more, and not again for a while."""
    from . import learning

    learning.person(address, signed_in)
    try:
        if signed_in:
            cache.set(_person_key(address), 1, int(keep().total_seconds()))
        else:       # under a name of its own, so that it never shortens the other
            cache.set(_person_key(address) + ":passed", 1, int(conf.PASS_HOURS * 3600))
        if name(address) in _watched:
            WatchedAddress.objects.filter(network=name(address), let_in=False).exclude(
                reason=WatchedAddress.Reason.BY_HAND).delete()
            read_again()
    except DatabaseError:
        log.warning("watched address not cleared", exc_info=True)


def catch(address, reason, detail=""):
    """Watch this address from now on. True if it is watched."""
    if cache.get(_person_key(address)) or cache.get(_person_key(address) + ":passed"):
        return False
    network, now = name(address), timezone.now()
    try:
        row, new = WatchedAddress.objects.get_or_create(
            network=network, defaults={"reason": reason, "detail": detail[:200]})
        if not new:
            WatchedAddress.objects.filter(pk=row.pk).update(last_seen=now, until=now + keep())
    except DatabaseError:
        log.warning("address not kept", exc_info=True)
        return False
    _watched[network] = (row.let_in, now + keep(), now)
    return not row.let_in


def seen_again(address):
    """A watched address came back: its KEEP_DAYS start again (written down once a day at most)."""
    now = timezone.now()
    for network in _names(address):
        row = _watched.get(network)
        if row and (now - row[2]).total_seconds() > DAY:
            _watched[network] = (row[0], now + keep(), now)
            try:
                WatchedAddress.objects.filter(network=network).update(last_seen=now, until=now + keep())
            except DatabaseError:
                log.warning("watched address not updated", exc_info=True)


def first_time(key, seconds):
    """True the first time in that long. A cache that is down says no, so nothing is counted."""
    try:
        return cache.add(key, 1, seconds)
    except Exception:               # noqa: BLE001 - never fail a page over a counter
        log.warning("visit not counted", exc_info=True)
        return False


def tally(what):
    """One more check page shown (its reason) or "passed", for the owner's daily totals."""
    with _tally_lock:
        _tally[what] = _tally.get(what, 0) + 1


def _write_tally():
    global _tally
    with _tally_lock:
        counted, _tally = _tally, {}
    for what, n in counted.items():
        row, _ = CheckDay.objects.get_or_create(day=timezone.now().date(), what=what)
        CheckDay.objects.filter(pk=row.pk).update(times=models.F("times") + n)


def count(key, seconds):
    """One more; how many there have been. A cache that is down counts nothing."""
    try:
        cache.add(key, 0, seconds)
        return cache.incr(key)
    except ValueError:              # ran out between the two
        cache.set(key, 1, seconds)
        return 1
    except Exception:               # noqa: BLE001 - never fail a page over a counter
        log.warning("visit not counted", exc_info=True)
        return 0


def mostly_without(without, kept, seconds):
    """Page loads without the cookie and with it, over that long: is it a program?"""
    return without >= MANY and seconds >= SPREAD and without >= MOSTLY * (without + kept)


def _pattern(path, urlconf=None):
    """A page's pattern in urls.py, never its own address: that can be a private link."""
    try:
        return "/" + resolve(path, urlconf).route
    except Resolver404:
        return "a page that isn't there"


def counters(address):
    """The names in the cache of everything counted about this address, except which pages it opened (an hour)."""
    now, person = time.time(), _person_key(address)
    days = [f"scraper_check:day:{timezone.now() - timedelta(days=ago):%j}:{name(address)}" for ago in (0, 1)]
    return [person, person + ":passed", *(f"{day}:{what}" for day in days for what in ("first", "kept", "without")),
            *(f"scraper_check:pages:{window}:{address}:{int(now // window) - ago}" for window in (60, 3600) for ago in (0, 1))]


def never_keeps_cookies(address, has_cookie, path, urlconf=None):
    """Count this page load; True once the address is one that never keeps the cookie."""
    base = f"scraper_check:day:{timezone.now():%j}:{name(address)}"
    if has_cookie:
        count(base + ":kept", DAY)
        return False
    first = cache.get_or_set(base + ":first", time.time, DAY)
    without = count(base + ":without", DAY)
    kept = (cache.get(base + ":kept") or 0) if without >= MANY else 0
    return mostly_without(without, kept, time.time() - (first or time.time())) and catch(
        address, WatchedAddress.Reason.NO_COOKIE, f"{without} visits, last to {_pattern(path, urlconf)}")
