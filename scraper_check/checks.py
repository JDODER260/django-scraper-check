"""What `manage.py check` says about the settings."""
from pathlib import Path

from django.conf import settings
from django.core.checks import Error, Warning, register

from .conf import DEFAULTS, conf

MINE = "scraper_check.middleware.ScraperCheckMiddleware"
BEFORE = ("django.contrib.sessions.middleware.SessionMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware")


@register()
def the_settings(app_configs, **kwargs):
    found = [Error(f"SCRAPER_CHECK has no setting called {name!r}.", id="scraper_check.E001")
             for name in getattr(settings, "SCRAPER_CHECK", {}) if name not in DEFAULTS]
    order = list(settings.MIDDLEWARE)
    if MINE in order:
        found += [Error(f"{MINE} must come after {other}.", id="scraper_check.E002")
                  for other in BEFORE if other in order and order.index(other) > order.index(MINE)]
    if conf.ENABLED and conf.TURNSTILE_SITE_KEY and conf.TURNSTILE_SECRET_KEY and not (
            conf.LISTS_FILE and Path(conf.LISTS_FILE).is_file()):
        found.append(Warning("There are no address lists yet, so nobody is asked anything.",
                             hint="Set SCRAPER_CHECK['LISTS_FILE'] and run: manage.py update_address_lists",
                             id="scraper_check.W001"))
    return found
