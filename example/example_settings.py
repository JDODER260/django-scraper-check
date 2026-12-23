"""Only for trying things on your own computer."""
from pathlib import Path

from scraper_check import addresses
from scraper_check.testing import LISTS

HERE = Path(__file__).parent
SECRET_KEY = "only-for-the-example"
DEBUG = True
ROOT_URLCONF = "example_urls"
STATIC_URL = "/static/"
USE_TZ = True
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": HERE / "example.sqlite3"}}
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.messages",
    "django.contrib.sessions", "django.contrib.staticfiles", "scraper_check",
]
MIDDLEWARE = [
    "example_urls.pretend",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "scraper_check.middleware.ScraperCheckMiddleware",
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
SCRAPER_CHECK = {
    "SITE_KEY": "1x00000000000000000000AA",                 # Cloudflare's own keys for testing
    "SECRET_KEY": "1x0000000000000000000000000000000AA",
    "LISTS_FILE": HERE / "addresses.bin",
    "ADDRESS_HEADER": "HTTP_X_REAL_IP",
}
if not addresses.built(SCRAPER_CHECK["LISTS_FILE"]):        # a few made-up addresses; the real ones: update_address_lists
    addresses.save(SCRAPER_CHECK["LISTS_FILE"], {group: addresses.spans(found) for group, found in LISTS.items()})
