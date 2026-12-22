"""Who gets the "Are you human?" page, and why.

why(request) answers with one of WHY's reasons, or None for "let them through". It never
blocks anybody: a person always gets the check, passes it once and goes on.

Asked: a program that says it is a scraper, an address on the lists (addresses.py), one the
traffic watcher caught (watch.py), a program borrowing a browser's name without the headers
that browser always sends, and anybody opening too many pages at once.

Never asked: anything that isn't somebody opening a page (forms, files, EXEMPT_PATHS), this
server itself, Google's and Bing's own crawlers, uptime monitors, people
signed in, and whoever passed the check already.
"""
import hashlib
import logging
import re
import time

from . import addresses, passes, site, watch
from .conf import conf
from .models import WatchedAddress

log = logging.getLogger(__name__)

WHY = {
    "pages": "Too many pages at once", "name": "Says it's a scraper", "scraper": "Known scraper",
    "vpn": "VPN or Tor", "cloud": "Rented server", "abroad": "From another country",
    "watcher": "Found by the traffic watcher", "browser": "Not a real browser",
}

# Scrapers that say who they are. Google and Bing are let through by address before this.
SCRAPER_NAMES = re.compile(
    r"geedo|gptbot|chatgpt-user|oai-searchbot|claudebot|claude-web|anthropic-ai|ccbot|bytespider|perplexity|amazonbot|"
    r"meta-externala|meta-externalf|diffbot|imagesift|omgili|cohere-|timpibot|youbot|ai2bot|petalbot|scrapy|dataforseo|"
    r"img2dataset|semrush|ahrefs|mj12bot|dotbot|blexbot|serpstat|barkrowler|zoominfo|headlesschrome", re.I)
MONITORS = re.compile(r"uptimerobot|statuscake|pingdom|site24x7", re.I)
PROGRAMS = re.compile(r"^(curl|wget|python|aiohttp|httpx|go-http-client|axios|node-fetch|undici|java/|libwww|guzzle)", re.I)
# Bots that say so: link previews, other search engines. Their headers prove nothing.
HONEST = re.compile(r"bot|crawl|spider|slurp|preview|externalhit|whatsapp|telegram|discord|slack|embed|duckduck|lighthouse", re.I)
# These send Sec-Fetch-Mode with every page over https; a program that only borrows their name doesn't.
SENDS_FETCH_MODE = re.compile(r"\b(?:Chrome|Firefox)/(\d+)")

#: The AI crawlers robots.txt turns away by name.
AI_CRAWLERS = (
    "GPTBot", "ChatGPT-User", "OAI-SearchBot", "ClaudeBot", "Claude-Web", "anthropic-ai", "CCBot", "Bytespider",
    "PerplexityBot", "Perplexity-User", "Amazonbot", "Applebot-Extended", "Google-Extended", "Meta-ExternalAgent",
    "Meta-ExternalFetcher", "FacebookBot", "Diffbot", "ImagesiftBot", "Omgilibot", "cohere-ai", "Timpibot", "YouBot",
    "AI2Bot", "PetalBot", "DataForSeoBot", "img2dataset", "Geedo",
)


def robots_lines(allow=()):
    """robots.txt's part for the AI crawlers. `allow` stays open to them."""
    return ["# AI crawlers and price scrapers: please stay out.",
            *[f"User-agent: {name}" for name in AI_CRAWLERS],
            *[f"Allow: {path}" for path in allow], "Disallow: /"]


def is_on():
    """Switched on, and the check itself can work: it has its keys and its lists."""
    return bool(conf.ENABLED and conf.TURNSTILE_SITE_KEY and conf.TURNSTILE_SECRET_KEY and addresses.ready())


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


def _reason(request, address):
    agent = request.META.get("HTTP_USER_AGENT", "")
    if watch.HIDDEN.search(request.path):
        watch.catch(address, WatchedAddress.Reason.HIDDEN, request.path)
        return "watcher"
    if _too_many(address, request):
        return "pages"
    if SCRAPER_NAMES.search(agent):
        return "name"
    if addresses.among(conf.ASK_IPS, address):
        return "scraper"
    for why, group in (("scraper", "scrapers"), ("vpn", "vpn"), ("cloud", "cloud")):
        if addresses.inside(group, address):
            return why
    if conf.ASK_ABROAD and addresses.abroad(address):
        return "abroad"
    if watch.verdict(address) == "watched":
        watch.seen_again(address)
        return "watcher"
    if request.is_secure() and not_a_browser(request):      # browsers send those headers over https only
        return "browser"
    if conf.VISITOR_COOKIE and not HONEST.search(agent) and watch.never_keeps_cookies(
            address, conf.VISITOR_COOKIE in request.COOKIES, request.path):
        return "watcher"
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
        return _left_alone(request) is True
    except Exception:       # noqa: BLE001
        log.exception("scraper check failed")
        return False


def _left_alone(request):
    """True for what is never asked, else the visitor's address."""
    if request.method not in ("GET", "HEAD") or site.skipped(request.path):
        return True
    if MONITORS.search(request.META.get("HTTP_USER_AGENT", "")):
        return True
    address = addresses.visitor(request, conf.ADDRESS_HEADER)
    if address is None or addresses.is_local(address) or addresses.inside("search", address):
        return True
    if addresses.among(conf.ALLOW_IPS, address):
        return True
    return True if watch.verdict(address) == "let in" else address


def _why(request):
    """Cheap things first, the sign-in last."""
    if not is_on():
        return None
    address = _left_alone(request)
    if address is True:
        return None
    passed = passes.passed(request)     # what tells this pass from others, or "" without one
    if passed:
        # Counted by the pass, not the address: a school behind one address shares no limit,
        # and passing again starts a new count.
        over = _too_many(f"pass:{passed}", request)
        return "pages" if over and not site.signed_in(request) else None
    reason = _reason(request, address)
    if reason and site.signed_in(request):
        watch.is_a_person(address)
        return None
    return reason


def gave_pass(request):
    """Somebody just passed the check: their address is a person's. Call it yourself only if you
    show a check of your own."""
    watch.tally("passed")
    address = addresses.visitor(request, conf.ADDRESS_HEADER)
    if address is not None and not addresses.is_local(address):
        watch.is_a_person(address)
