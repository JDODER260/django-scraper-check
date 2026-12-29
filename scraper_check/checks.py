"""What `manage.py check` says about the settings."""
import time

from django.conf import settings
from django.core.checks import Error, Info, Tags, Warning, register
from django.urls import NoReverseMatch, reverse

from . import addresses, learning, lists, site
from .conf import DEFAULTS, conf
from .providers import PROVIDERS

MINE = "scraper_check.middleware.ScraperCheckMiddleware"
BEFORE = ("django.contrib.sessions.middleware.SessionMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware")
OLD = 30        # days
RENAMED = {"TURNSTILE_SITE_KEY": "SITE_KEY", "TURNSTILE_SECRET_KEY": "SECRET_KEY"}


def _settings_problems():
    mine = getattr(settings, "SCRAPER_CHECK", {})
    for name in mine:
        if name not in DEFAULTS:
            yield Error(f"SCRAPER_CHECK has no setting called {name!r}.", id="scraper_check.E001",
                        hint=f"It is called {RENAMED[name]!r} now." if name in RENAMED else None)
    for name, value in mine.items():
        if isinstance(DEFAULTS.get(name), list) and not isinstance(value, (list, tuple, set, frozenset)):
            yield Error(f"SCRAPER_CHECK[{name!r}] is a list: [{value!r}].", id="scraper_check.E008")
    for name in ("ASK_STRAIGHT_TO", "EXEMPT_PATHS", "LEARN_PATHS"):
        for path in mine.get(name, ()) if isinstance(mine.get(name, ()), (list, tuple)) else ():
            if not str(path).startswith("/"):
                yield Error(f"SCRAPER_CHECK[{name!r}]: {path!r} doesn't start with a /.", id="scraper_check.E009")
    order = list(settings.MIDDLEWARE)
    if MINE in order:
        for other in BEFORE:
            if other in order and order.index(other) > order.index(MINE):
                yield Error(f"{MINE} must come after {other}.", id="scraper_check.E002")
    if conf.PROVIDER not in PROVIDERS:
        yield Error(f"SCRAPER_CHECK['PROVIDER'] is one of {', '.join(PROVIDERS)}.", id="scraper_check.E003")
    for wrong in lists.problems():
        yield Error(f"SCRAPER_CHECK's lists: {wrong}", id="scraper_check.E004")
    for name in ("ALLOW_IPS", "ASK_IPS", "TRUSTED_PROXIES"):
        for text in getattr(conf, name):
            if not any(addresses.spans([text]).values()):
                yield Error(f"SCRAPER_CHECK[{name!r}]: {text!r} isn't an address or a network.", id="scraper_check.E005")
    if conf.ADDRESS_HEADER and not conf.ADDRESS_HEADER.startswith("HTTP_"):
        yield Error("SCRAPER_CHECK['ADDRESS_HEADER'] is written the way Django has it: "
                    f"'HTTP_{conf.ADDRESS_HEADER.upper().replace('-', '_')}'.", id="scraper_check.E006")
    if conf.CONTACT and not site.contact():
        yield Warning("SCRAPER_CHECK['CONTACT'] is an email address, a phone number, or a page: '/contact/' or 'https://...'. "
                      "It isn't shown now.", id="scraper_check.W008")
    if "/" in conf.EXEMPT_PATHS:
        yield Warning("SCRAPER_CHECK['EXEMPT_PATHS'] has '/' in it, which every address begins with, so nobody is ever asked.",
                      hint="To switch the check off, set ENABLED to False.", id="scraper_check.W006")
    if conf.ASK_ABROAD and not conf.HOME_COUNTRIES:
        yield Warning("SCRAPER_CHECK['ASK_ABROAD'] is on without any HOME_COUNTRIES, so nobody is asked for being abroad.",
                      id="scraper_check.W007")


@register()
def the_settings(app_configs, **kwargs):
    found = list(_settings_problems())
    if not (conf.ENABLED and conf.SITE_KEY and conf.SECRET_KEY):
        return found
    made = addresses.built(conf.LISTS_FILE) if conf.LISTS_FILE else 0
    if not made:
        found.append(Warning("There are no address lists yet, so nobody is asked anything.",
                             hint="Set SCRAPER_CHECK['LISTS_FILE'] and run: manage.py update_address_lists",
                             id="scraper_check.W001"))
    elif (days := (time.time() - made) / 86400) > OLD:
        found.append(Warning(f"The address lists are {days:.0f} days old. Addresses change hands, so people get asked for nothing.",
                             hint="Run manage.py update_address_lists every week, or set SCRAPER_CHECK['AUTO_UPDATE'].",
                             id="scraper_check.W002"))
    return [*found, *_learning()]


def _learning():
    if learning.database() == "sqlite":
        if conf.LEARN:
            yield Warning("SCRAPER_CHECK['LEARN'] is on with SQLite, which takes one write at a time.",
                          hint="Fine for a small site. For a busy one, move to PostgreSQL or turn LEARN off.",
                          id="scraper_check.W005")
    elif "LEARN" not in getattr(settings, "SCRAPER_CHECK", {}):
        yield Info("Your database can carry SCRAPER_CHECK['LEARN'], so turning it on is recommended.",
                   hint="It finds scrapers that no list knows, from your own visits. Set it to True, or to False to not hear this again.",
                   id="scraper_check.I001")


@register(Tags.urls)
def the_page(app_configs, **kwargs):
    if MINE not in settings.MIDDLEWARE:
        return []
    try:
        reverse("scraper_check:human")
    except NoReverseMatch:
        return [Error("The check has no page of its own, so nobody can be asked.",
                      hint="In urls.py: path('', include('scraper_check.urls'))", id="scraper_check.E007")]
    return []


@register(deploy=True)
def going_live(app_configs, **kwargs):
    found = []
    if not (conf.ENABLED and conf.SITE_KEY and conf.SECRET_KEY):
        return found
    backend = settings.CACHES.get(conf.CACHE, {}).get("BACKEND", "")
    if backend.endswith("DummyCache"):
        found.append(Warning("The cache in SCRAPER_CHECK['CACHE'] keeps nothing, so pages aren't counted.", id="scraper_check.W003"))
    if backend.endswith("LocMemCache"):
        found.append(Info("Every worker process counts pages and missing cookies for itself, so with three workers the limits are about "
                          "three times as high.", hint="Fine with one worker. With more, point SCRAPER_CHECK['CACHE'] at a cache they "
                          "share: Redis, Memcached, or Django's file or database cache.", id="scraper_check.I002"))
    if not conf.CONTACT and DEFAULTS["TEMPLATE"] == conf.TEMPLATE:
        found.append(Info("The check page has no way to reach you, for somebody who can't do the check.",
                          hint="Set SCRAPER_CHECK['CONTACT'] to an email address, a phone number or a page.", id="scraper_check.I003"))
    if conf.ONLY_WATCH:
        found.append(Warning("SCRAPER_CHECK['ONLY_WATCH'] is on: it counts who would be asked, and asks nobody.",
                             id="scraper_check.W004"))
    return found
