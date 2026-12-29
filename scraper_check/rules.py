"""Who gets the "Are you human?" page, and why.

why(request) answers with one of WHY's reasons, or None for "let them through". It never
blocks anybody: a person always gets the check, passes it once and goes on.

Asked: a program that says it is a scraper, an address on the lists (addresses.py), one the
traffic watcher caught (watch.py), a cookie that hops (hopping.py), a program borrowing a browser's name without the headers
that browser always sends, whoever goes straight to ASK_STRAIGHT_TO, and anybody opening too many pages at once.

Never asked: anything that isn't somebody opening a page (forms, files, EXEMPT_PATHS), this
server itself, search engines' own crawlers and uptime monitors (by address), people signed in,
and whoever passed the check already.
"""
import hashlib
import logging
import re
import time

from django.conf import settings
from django.http.request import split_domain_port

from . import addresses, hopping, names, passes, signals, site, watch
from .conf import conf
from .models import WatchedAddress

log = logging.getLogger(__name__)

WHY = {
    "pages": "Too many pages at once", "name": "Says it's a scraper", "scraper": "Known scraper",
    "vpn": "VPN or Tor", "cloud": "Rented server", "abroad": "From another country",
    "watcher": "Found by the traffic watcher", "browser": "Not a real browser",
    "hopping": "One cookie on many connections", "direct": "Straight to a page, from nowhere",
}       # at most 7 letters each: CheckDay keeps them as "ok-..." too

MONITORS = re.compile(r"uptimerobot|statuscake|pingdom|site24x7", re.I)
PROGRAMS = re.compile(r"^(curl|wget|python|aiohttp|httpx|go-http-client|axios|node-fetch|undici|java/|libwww|guzzle)", re.I)
# Bots that say so: link previews, other search engines. Their headers prove nothing.
HONEST = re.compile(r"bot|crawl|spider|slurp|preview|externalhit|whatsapp|telegram|discord|slack|embed|duckduck|lighthouse", re.I)
# These send Sec-Fetch-Mode with every page over https; a program that only borrows their name doesn't.
SENDS_FETCH_MODE = re.compile(r"\b(?:Chrome|Firefox)/(\d+)")


def robots_lines(allow=()):
    """robots.txt's part for the AI crawlers. `allow` stays open to them."""
    return ["# AI crawlers: please stay out.",
            *[f"User-agent: {name}" for name in names.current()["robots"]],
            *[f"Allow: {path}" for path in allow], "Disallow: /"]


def is_on():
    """Switched on, and the check itself can work: it has its keys and its lists."""
    return bool(conf.ENABLED and conf.SITE_KEY and conf.SECRET_KEY and addresses.ready())


def _too_many(who, request):
    """Count this page; True once it is over either limit. Only different pages count: some
    pages reload themselves every few seconds, and nobody copies a site by reloading."""
    over = False
    page = hashlib.sha256(request.get_full_path().encode()).hexdigest()[:16]
    if not watch.first_time(f"scraper_check:page:{who}:{page}", 3600):
        return False
    for window, limit in ((60, conf.PAGES_A_MINUTE), (3600, conf.PAGES_AN_HOUR)):
        n = watch.count(f"scraper_check:pages:{window}:{who}:{int(time.time() // window)}", window + 5)
        over = over or n > limit
    return over


def not_a_browser(request):
    """A program: no name, a program's name, or a browser's name without what it always sends."""
    agent = request.META.get("HTTP_USER_AGENT", "")
    if not agent or PROGRAMS.search(agent):
        return True
    if HONEST.search(agent) or not agent.startswith("Mozilla/"):
        return False
    version = SENDS_FETCH_MODE.search(agent)
    return "HTTP_ACCEPT_LANGUAGE" not in request.META or (
        version is not None and int(version[1]) >= 90 and "HTTP_SEC_FETCH_MODE" not in request.META)


def from_nowhere(request):
    """Typed in, a bookmark, or a link in an email or a message: no page before it."""
    return not request.META.get("HTTP_REFERER") and request.META.get("HTTP_SEC_FETCH_SITE", "none") == "none"


def straight_to(path, cookies):
    """Whether ASK_STRAIGHT_TO names this page, for somebody from nowhere with these cookies."""
    if not conf.ASK_STRAIGHT_TO or not path.startswith(tuple(conf.ASK_STRAIGHT_TO)):
        return False
    if conf.VISITOR_COOKIE:
        return conf.VISITOR_COOKIE not in cookies
    return not set(cookies) - {settings.CSRF_COOKIE_NAME}       # the check page itself hands that one out


def on_a_list(address, agent):
    """What the names, the lists and the traffic watcher have on somebody, before looking at what they do."""
    if names.is_scraper(agent):
        return "name"
    if addresses.among(conf.ASK_IPS, address):
        return "scraper"
    for why, group in (("scraper", "scrapers"), ("vpn", "vpn"), ("cloud", "cloud")):
        if addresses.inside(group, address):
            return why
    if addresses.is_cloudflare(address):        # nobody lives there: a program on Cloudflare's own servers
        return "cloud"
    if conf.ASK_ABROAD and addresses.abroad(address):
        return "abroad"
    return "watcher" if watch.verdict(address) == "watched" else None


def _reason(request, address):
    agent = request.META.get("HTTP_USER_AGENT", "")
    if watch.HIDDEN.search(request.path):
        watch.catch(address, WatchedAddress.Reason.HIDDEN, request.path)
        return "watcher"
    honest = HONEST.search(agent)
    hops = not honest and hopping.seen(request, address)    # before the lists: their addresses count as places too
    if _too_many(address, request):
        return "pages"
    reason = on_a_list(address, agent)
    if reason:
        if reason == "watcher":
            watch.seen_again(address)
        return reason
    if hops:
        return "hopping"
    if request.is_secure() and not_a_browser(request):      # browsers send those headers over https only
        return "browser"
    if conf.VISITOR_COOKIE and not honest and watch.never_keeps_cookies(
            address, conf.VISITOR_COOKIE in request.COOKIES, request.path_info, getattr(request, "urlconf", None)):
        return "watcher"
    if not honest and from_nowhere(request) and straight_to(request.path, request.COOKIES):
        return "direct"
    return None


def why(request):
    """The reason this request gets the check, or None. A check that breaks stops nobody."""
    try:
        return _why(request)
    except Exception:       # noqa: BLE001 - the site matters more than who is reading it
        log.exception("scraper check failed")
        return None


def never_asked(request):
    """Whether this is something no check may ever stop. For a site that has a check of its own
    for everybody, and wants to know who must be left out of that."""
    try:
        return _left_alone(request)[0] is not None
    except Exception:       # noqa: BLE001
        log.exception("scraper check failed")
        return False


_told = set()       # what was logged already: once a process is enough


def _warn_once(what, text):
    if what not in _told:
        _told.add(what)
        log.warning(text)


def _hidden_visitors(request):
    """Every visitor looks like this server: say so, because then nobody is ever asked."""
    host = split_domain_port(request.META.get("HTTP_HOST", ""))[0]
    if not settings.DEBUG and host not in ("", "localhost", "127.0.0.1", "[::1]", "testserver") and not conf.ADDRESS_HEADER and (
            "HTTP_X_FORWARDED_FOR" in request.META or "HTTP_X_REAL_IP" in request.META):
        _warn_once("header", "scraper check: visitors come through a proxy, but SCRAPER_CHECK['ADDRESS_HEADER'] isn't set, "
                             "so nobody is asked anything")


def _is_monitor(agent, address):
    """By address. By name only while the lists don't have the monitors' addresses."""
    if addresses.inside("monitors", address):
        return True
    return bool(MONITORS.search(agent)) and not addresses.has("monitors")


def _left_alone(request):
    """Why this is never asked, in words, or None. And the visitor's address, if it was looked at."""
    if request.method not in ("GET", "HEAD"):
        return "not a GET for a page", None
    if site.skipped(request.path):
        return "not a page (EXEMPT_PATHS, static files, robots.txt...)", None
    agent = request.META.get("HTTP_USER_AGENT", "")
    if names.among(conf.ALLOW_NAMES, agent):
        return "its name is in ALLOW_NAMES", None
    address = addresses.visitor(request, conf.ADDRESS_HEADER)
    if address is None:
        return "its address can't be told", None
    if addresses.is_local(address):
        _hidden_visitors(request)
    return let_through(address, agent), address


def let_through(address, agent):
    """Why nobody at this address is ever asked, in words, or None."""
    if addresses.is_local(address):
        return "this server or a private network"
    if addresses.inside("search", address):
        return "a search engine's own crawler"
    if _is_monitor(agent, address):
        return "an uptime monitor"
    if addresses.among(conf.ALLOW_IPS, address):
        return "in ALLOW_IPS"
    if watch.verdict(address) == "let in":
        return "let in by hand (watched addresses)"
    return None


def _why(request):
    """Cheap things first, the sign-in last."""
    if not is_on():
        return None
    never, address = _left_alone(request)
    if never:
        return None
    passed = passes.passed(request)     # what tells this pass from others, or "" without one
    request.scraper_check_visitor = (address, "passed" if passed else None)     # for learning.py
    if passed:
        # Counted by the pass, not the address: a school behind one address shares no limit,
        # and passing again starts a new count.
        over = _too_many(f"pass:{passed}", request)
        return "pages" if over and not site.signed_in(request) else None
    reason = _reason(request, address)
    if reason and site.signed_in(request):
        watch.is_a_person(address, signed_in=True)
        if reason == "hopping":
            hopping.trust(request, signed_in=True)
        return None
    request.scraper_check_visitor = (address, reason)
    return reason


def gave_pass(request, why=""):
    """Somebody just passed the check: their address is a person's. Call it yourself only if you
    show a check of your own. `why` they were asked tells which rule stops real people."""
    watch.tally("passed")
    if why in WHY:
        watch.tally(f"ok-{why}")
    address = addresses.visitor(request, conf.ADDRESS_HEADER)
    if address is not None and not addresses.is_local(address):
        watch.is_a_person(address)
    hopping.trust(request)
    signals.passed.send(sender=None, request=request, reason=why)
