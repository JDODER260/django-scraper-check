"""Names: of scrapers, of hosting and VPN companies, and of the AI crawlers for robots.txt.

They are plain text in data/names.json, so anybody can add one without touching the code. Being
in that file accuses nobody of anything: it only means "a program that collects pages" or "a
company that rents out servers", and all that follows is a check a person passes in a second.

With UPDATE_NAMES the weekly update also downloads the newest names.json from this package's
page on GitHub. What comes from there is treated as a stranger's: names only, never code or
patterns, not too many, and none that a real browser, a search engine or a link preview has.
"""
import json
import logging
import re
import time
from functools import lru_cache
from pathlib import Path

from .conf import conf

log = logging.getLogger(__name__)

URL = "https://raw.githubusercontent.com/JDODER260/django-scraper-check/main/scraper_check/data/names.json"
PACKAGED = Path(__file__).parent / "data" / "names.json"
KINDS = ("scrapers", "hosting", "vpn", "not_hosting", "robots")
MOST = 600                  # names of one kind
PLAIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._/+&-]{1,38}[A-Za-z0-9.-]")
RECHECK = 600

_WEBKIT = "AppleWebKit/537.36 (KHTML, like Gecko)"
#: Who a name of a scraper may never match: people's browsers, search engines, link previews, monitors.
INNOCENT = (
    f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {_WEBKIT} Chrome/143.0.0.0 Safari/537.36",
    f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {_WEBKIT} Chrome/143.0.0.0 Safari/537.36 Edg/143.0.0.0",
    f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {_WEBKIT} Chrome/142.0.0.0 Safari/537.36 OPR/127.0.0.0",
    f"Mozilla/5.0 (X11; Linux x86_64) {_WEBKIT} Chrome/143.0.0.0 Safari/537.36",
    f"Mozilla/5.0 (Linux; Android 10; K) {_WEBKIT} Chrome/143.0.0.0 Mobile Safari/537.36",
    f"Mozilla/5.0 (Linux; Android 14; SM-S921B) {_WEBKIT} SamsungBrowser/29.0 Chrome/136.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:146.0) Gecko/20100101 Firefox/146.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.1 Safari/605.1.15",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.1 "
    "Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15 "
    "(Applebot/0.1; +http://www.apple.com/go/applebot)",
    "Mozilla/5.0 (compatible; DuckDuckBot/1.1; +http://duckduckgo.com/duckduckbot.html)",
    "Mozilla/5.0 (compatible; YandexBot/3.0; +http://yandex.com/bots)",
    "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
    "Twitterbot/1.0", "WhatsApp/2.24.1 A", "TelegramBot (like TwitterBot)", "Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)",
    "Mozilla/5.0 (compatible; Discordbot/2.0; +https://discordapp.com)",
    "LinkedInBot/1.0 (compatible; Mozilla/5.0; Apache-HttpClient +http://www.linkedin.com)",
    "Mozilla/5.0+(compatible; UptimeRobot/2.0; http://www.uptimerobot.com/)",
    "Pingdom.com_bot_version_1.4_(http://www.pingdom.com/)",
)
#: Hundreds of small companies: HostDime, Hostkey, PebbleHost, KVCHosting, vexxhost. Home internet companies
#: that are named like that (Afrihost) are under "not_hosting".
HOST_IN_IT = re.compile(r"(?<![a-z0-9])(?:host[a-z0-9]*|[a-z0-9]+hosts?|[a-z0-9]*hosting[a-z0-9]*)(?![a-z0-9])", re.I)
_NO_COMPANIES = ("comcast", "verizon", "t-mobile", "charter", "vodafone", "orange", "telekom", "at&t")


def checked(data):
    """The names, or a ValueError saying what is wrong with them."""
    if not isinstance(data, dict) or not all(isinstance(data.get(kind), list) for kind in KINDS):
        raise ValueError("not a list of names")
    for kind in KINDS:
        if len(data[kind]) > MOST:
            raise ValueError(f"too many names in {kind}")
        for name in data[kind]:
            if not isinstance(name, str) or not PLAIN.fullmatch(name):
                raise ValueError(f"not a plain name in {kind}: {str(name)[:60]!r}")
    for name in data["scrapers"]:
        if len(name) < 5 or any(name.lower() in agent.lower() for agent in INNOCENT):
            raise ValueError(f"{name!r} would match people's browsers or a search engine")
    for name in (*data["hosting"], *data["vpn"]):
        if any(name.lower() in home or home in name.lower() for home in _NO_COMPANIES):
            raise ValueError(f"{name!r} would match people's home connections")
    return {kind: list(data[kind]) for kind in KINDS}


@lru_cache(maxsize=1)
def packaged():
    return checked(json.loads(PACKAGED.read_text(encoding="utf-8")))


def downloaded_path():
    return Path(conf.LISTS_FILE).with_name("names.json") if conf.LISTS_FILE else None


_seen = {"looked": None, "changed": None, "names": None}


def current():
    """The packaged names, or newer downloaded ones."""
    if not conf.UPDATE_NAMES:
        return packaged()
    now = time.monotonic()
    if _seen["looked"] is None or now - _seen["looked"] > RECHECK:
        _seen["looked"] = now
        try:
            changed = downloaded_path().stat().st_mtime
            if changed != _seen["changed"]:
                _seen["changed"] = changed
                _seen["names"] = checked(json.loads(downloaded_path().read_text(encoding="utf-8")))
        except (OSError, ValueError, AttributeError):
            pass                # none yet, or a bad one: what we have is better
    return _seen["names"] or packaged()


def forget():
    _seen.update(looked=None, changed=None, names=None)


def save(text):
    """Keep a downloaded names.json, if there is nothing wrong with it."""
    data = checked(json.loads(text))
    path = downloaded_path()
    part = path.with_suffix(".names-part")
    part.write_text(json.dumps(data), encoding="utf-8")
    part.replace(path)
    forget()
    return data


@lru_cache(maxsize=16)
def _pattern(names):
    return re.compile("|".join(re.escape(name) for name in names), re.I) if names else None


def among(names, agent):
    """Whether one of these names is in a browser's name."""
    pattern = _pattern(tuple(names))
    return bool(pattern and pattern.search(agent))


def is_scraper(agent):
    return among(current()["scrapers"], agent) or among(conf.ASK_NAMES, agent)


def company(kind):
    """A function that says whether the owner of a network (as the routing tables name it) is one of these."""
    def words(names):
        return re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(n) for n in names) + r")(?![a-z0-9])", re.I)

    found = current()
    yes, no = words(found[kind]), words(found["not_hosting"])
    also = HOST_IN_IT if kind == "hosting" else None

    @lru_cache(maxsize=None)
    def matches(owner):
        plain = re.sub(r"[-_,]", " ", owner)
        return bool(yes.search(plain) or (also and also.search(plain))) and not no.search(plain)

    return matches
