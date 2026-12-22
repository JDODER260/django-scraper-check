"""Every setting, with what it is when you leave it out: settings.SCRAPER_CHECK = {...}"""
from django.conf import settings

DEFAULTS = {
    # Cloudflare Turnstile's two keys for your domain. Without both, nobody is ever asked.
    "TURNSTILE_SITE_KEY": "",
    "TURNSTILE_SECRET_KEY": "",
    # Where `manage.py update_address_lists` saves the lists. Without that file, nobody is ever asked.
    "LISTS_FILE": "",
    "ENABLED": True,
    # The header your own proxy writes the visitor's address in, as Django names it: "HTTP_X_REAL_IP",
    # or "HTTP_X_FORWARDED_FOR" (whose last entry is used). Empty when there is no proxy.
    "ADDRESS_HEADER": "",
    # True = also ask everybody from outside HOME_COUNTRIES. Run update_address_lists after changing those.
    "ASK_ABROAD": False,
    "HOME_COUNTRIES": ["US"],
    # Addresses or networks: never asked (your own server's, the office's), and always asked.
    "ALLOW_IPS": [],
    "ASK_IPS": [],
    # Beginnings of addresses that aren't pages: an API, webhooks, downloads. Never asked.
    "EXEMPT_PATHS": [],
    # A cookie EVERY visitor gets on their first page, if your site has one: who never keeps it is a program.
    "VISITOR_COOKIE": "",
    # Different pages one visitor may open before being asked (again).
    "PAGES_A_MINUTE": 60,
    "PAGES_AN_HOUR": 600,
    "PASS_HOURS": 12,
    # Which of settings.CACHES to count in. One of its own is best (see the README).
    "CACHE": "default",
    # Called with the request: True for people who are never asked.
    "SIGNED_IN": "scraper_check.site.is_authenticated",
    "TEMPLATE": "scraper_check/human.html",
}


class Conf:
    def __getattr__(self, name):
        try:
            return getattr(settings, "SCRAPER_CHECK", {}).get(name, DEFAULTS[name])
        except KeyError:
            raise AttributeError(name) from None


conf = Conf()
