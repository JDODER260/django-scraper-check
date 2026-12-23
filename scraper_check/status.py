"""Is it set up right, and is it stopping real people? For the admin's page and the commands."""
from datetime import timedelta

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

from . import __version__, addresses, learning, names, providers, rules, watch
from .conf import conf
from .models import CheckDay, HoppingCookie, LastLook, Visit, WatchedAddress

DAYS = 30
OK, LOOK, WRONG = "ok", "look", "wrong"


def switches():
    """[(ok / look / wrong, what, in words)] about the settings and the lists."""
    age = addresses.age()
    keys = bool(conf.SITE_KEY and conf.SECRET_KEY)
    yield (OK, "Switched on", "yes") if conf.ENABLED else (LOOK, "Switched on", "no: ENABLED is off, so nobody is asked")
    if not keys:
        yield WRONG, "Keys", "SITE_KEY and SECRET_KEY aren't both set, so nobody is asked"
    elif providers.secret_is_wrong():
        yield WRONG, "Keys", f"{conf.PROVIDER} says SECRET_KEY is wrong, so everybody who answers the check gets through"
    else:
        yield OK, "Keys", conf.PROVIDER
    if age is None:
        yield WRONG, "Address lists", "none, so nobody is asked: run manage.py update_address_lists"
    else:
        late = age > 2 * conf.UPDATE_DAYS
        yield LOOK if late else OK, "Address lists", f"{age:.0f} days old" + (": they should be new every week" if late else "")
    if conf.ONLY_WATCH:
        yield LOOK, "Only watching", "ONLY_WATCH is on: it counts, and asks nobody"
    yield _learning()


def _learning():
    simple = learning.database() == "sqlite"
    if not conf.LEARN:
        left = " Visits from before are still kept: manage.py learn_from_visits --forget" if Visit.objects.exists() else ""
        return ((OK, "Learning from visits", "off, which is right for SQLite." + left) if simple else
                (LOOK, "Learning from visits", "off. Recommended with your database: LEARN finds scrapers no list knows." + left))
    looked, reasons = LastLook.objects.first(), WatchedAddress.Reason
    found = WatchedAddress.objects.filter(reason__in=(reasons.NEIGHBOURS, reasons.MANY_PAGES), let_in=False).count()
    hops = f"{HoppingCookie.objects.count():,} hopping cookies" if conf.VISITOR_COOKIE else "hopping cookies need VISITOR_COOKIE"
    last = f"{timezone.now() - looked.looked_at}".split(".")[0] + " ago" if looked else "still to come"
    words = f"{found:,} found so far, {hops}, last look {last}"
    return (LOOK if simple else OK), "Learning from visits", words + (". On SQLite only for a small site" if simple else "")


def about(request):
    """The same, about how this very request came in."""
    address, how = addresses.trace(request, conf.ADDRESS_HEADER)
    if address is None or addresses.is_local(address):
        told = LOOK if settings.DEBUG else WRONG
        yield told, "Your address", (f"{address or 'unknown'} ({how}). On a live site this must be your own internet address, or "
                                     "nobody is ever asked: look at ADDRESS_HEADER and TRUSTED_PROXIES")
    else:
        yield OK, "Your address", f"{address} ({how}). Check that this is really yours"
        inside = addresses.groups_of(address)
        yield OK, "Your address is on", ", ".join(inside) or "no list"
    yield ((OK, "Secure connection", "yes") if request.is_secure() else
           (LOOK if settings.DEBUG else WRONG, "Secure connection",
            "Django thinks this is plain http, so programs with a browser's name aren't noticed: look at SECURE_PROXY_SSL_HEADER"))


def reasons(days=DAYS):
    """[{"why", "asked", "passed", "share"}] over the last days, most asked first."""
    since = timezone.now().date() - timedelta(days=days)
    times = dict(CheckDay.objects.filter(day__gt=since).order_by().values_list("what").annotate(Sum("times")))
    rows = [{"key": key, "why": text, "asked": times.get(key, 0), "passed": times.get(f"ok-{key}", 0)}
            for key, text in rules.WHY.items() if times.get(key)]
    for row in rows:
        row["share"] = round(100 * min(row["passed"], row["asked"]) / row["asked"])
    return sorted(rows, key=lambda row: -row["asked"])


def judge(address, agent=None):
    """What would happen to somebody at this address, as far as the lists and names can tell.
    [(what, answer)], the last one the outcome."""
    found = [("Lists it is on", ", ".join(addresses.groups_of(address)) or "none")]
    noticed = watch.verdict(address)
    found.append(("Traffic watcher", {"let in": "let in by hand", "watched": "caught it"}.get(noticed, "hasn't noticed it")))
    if agent is not None:
        found.append(("Its name", "a scraper's" if names.is_scraper(agent) else "not a scraper's"))
    if not addresses.ready():
        return [*found, ("Outcome", "not asked: there are no lists")]
    if addresses.is_local(address):
        outcome = "not asked: this server or a private network"
    elif addresses.inside("search", address) or addresses.inside("monitors", address):
        outcome = "not asked: a search engine or an uptime monitor"
    elif addresses.among(conf.ALLOW_IPS, address) or noticed == "let in":
        outcome = "not asked: you let it in"
    else:
        why = rules.on_a_list(address, agent or "")
        outcome = f"asked: {rules.WHY[why]}" if why else "not asked, unless it opens too many pages or behaves like a program"
    return [*found, ("Outcome", outcome)]


def report():
    """Plain text to read, and to paste into an issue if you like. Numbers only: no address, no
    visitor, no page, no name of your site."""
    import platform

    import django

    age = addresses.age()
    off = [name for name in ("LISTS_OFF", "LISTS_ON") if getattr(conf, name)]
    lines = [
        f"django-scraper-check {__version__}, Django {django.get_version()}, Python {platform.python_version()}",
        f"Provider: {conf.PROVIDER}. Lists: " + (f"{age:.0f} days old" if age is not None else "none"),
        *(f"{name}: {', '.join(getattr(conf, name))}" for name in off),
        f"Watched addresses now: {WatchedAddress.objects.filter(let_in=False).count()}, "
        f"let in by hand: {WatchedAddress.objects.filter(let_in=True).count()}",
        f"Learning: {'on' if conf.LEARN else 'off'}, database: {learning.database()}",
        "", f"Last {DAYS} days", f"{'Why':<32}{'Asked':>9}{'Passed':>9}{'Share':>8}",
        *(f"{row['why']:<32}{row['asked']:>9,}{row['passed']:>9,}{row['share']:>7}%" for row in reasons()),
    ]
    return "\n".join(lines)
