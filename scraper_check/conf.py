"""Every setting, with what it is when you leave it out: settings.SCRAPER_CHECK = {...}"""
from django.conf import settings

DEFAULTS = {
    "ENABLED": True,
    # Who draws the check: "turnstile", "hcaptcha" or "recaptcha". The two keys come from them.
    # Without both keys, nobody is ever asked.
    "PROVIDER": "turnstile",
    "SITE_KEY": "",
    "SECRET_KEY": "",
    # Where the address lists are saved. Without that file, nobody is ever asked.
    "LISTS_FILE": "",
    # True = a running site downloads new lists by itself once they are UPDATE_DAYS old.
    # Leave it False if `manage.py update_address_lists` runs from cron or the like.
    "AUTO_UPDATE": False,
    "UPDATE_DAYS": 7,
    # True = also download the newest names of scrapers from this package's own page on GitHub.
    "UPDATE_NAMES": False,
    # Lists (by the names in lists.py) to leave out, or to add from the ones that are off.
    "LISTS_OFF": [],
    "LISTS_ON": [],
    # Lists of your own: {"The office VPN": {"group": "vpn", "url": "https://..."}}
    "EXTRA_LISTS": {},
    # The header your own proxy writes the visitor's address in, as Django names it: "HTTP_X_REAL_IP",
    # or "HTTP_X_FORWARDED_FOR", which is read from the right. Empty when there is no proxy.
    "ADDRESS_HEADER": "",
    # Proxies of yours with public addresses (a load balancer, a CDN). Private ones needn't be here.
    "TRUSTED_PROXIES": [],
    # False = Cloudflare isn't in front of this site, so whoever comes from there is a program on its servers,
    # and the header it names visitors in (CF-Connecting-IP) is made up.
    "BEHIND_CLOUDFLARE": True,
    # True = count and log who would be asked, but show the check to nobody.
    "ONLY_WATCH": False,
    # True = also ask everybody from outside HOME_COUNTRIES. Update the lists after changing those.
    "ASK_ABROAD": False,
    "HOME_COUNTRIES": ["US"],
    # Addresses or networks: never asked (your own server's, the office's), and always asked.
    "ALLOW_IPS": [],
    "ASK_IPS": [],
    # Parts of a browser's name (User-Agent): always asked, and never asked. Anybody can type
    # a name, so a name in ALLOW_NAMES is a way in for whoever reads your settings.
    "ASK_NAMES": [],
    "ALLOW_NAMES": [],
    # Beginnings of addresses that aren't pages: an API, webhooks, downloads. Never asked.
    "EXEMPT_PATHS": [],
    # A cookie EVERY visitor gets on their first page, if your site has one: who never keeps it is a program.
    "VISITOR_COOKIE": "",
    # Beginnings of addresses where a visitor with no cookie and no page before it is asked at once. It can
    # ask real people who open a link from an email or a message.
    "ASK_STRAIGHT_TO": [],
    # Different pages one visitor may open before being asked (again).
    "PAGES_A_MINUTE": 60,
    "PAGES_AN_HOUR": 600,
    "PASS_HOURS": 12,
    # Days an address the traffic watcher caught is kept after it was last seen.
    "KEEP_DAYS": 30,
    # True = also learn from the site's own visits: finds scrapers that no list knows: ones that spread
    # over neighbouring addresses, and (with VISITOR_COOKIE) one cookie on many connections. Meant for PostgreSQL, MySQL or Oracle rather than SQLite.
    "LEARN": False,
    # Days of visits to learn from.
    "LEARN_DAYS": 7,
    # Beginnings of the addresses that show one thing, like "/shop/item/". Empty = every address with a
    # changing part in urls.py, except the ones that look like private links.
    "LEARN_PATHS": [],
    # Which of settings.CACHES to count in. One of its own is best.
    "CACHE": "default",
    # Called with the request: True for people who are never asked.
    "SIGNED_IN": "scraper_check.site.is_authenticated",
    "TEMPLATE": "scraper_check/human.html",
    # For who can't do the check: an email address, a phone number, or a page ("/contact/", never asked). Shown on the check page.
    "CONTACT": "",
}


class Conf:
    def __getattr__(self, name):
        try:
            return getattr(settings, "SCRAPER_CHECK", {}).get(name, DEFAULTS[name])
        except KeyError:
            raise AttributeError(name) from None


conf = Conf()
