"""For tests, yours too: a tiny set of address lists, and what a real browser sends."""
import shutil
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import override_settings

from . import addresses, names

HOME = "8.20.30.40"             # a home in the USA
ABROAD = "51.37.1.2"            # a home in Ireland, on no list
CLOUD = "3.10.20.30"
SCRAPER = "11.22.33.7"
VPN = "9.9.8.1"
GOOGLE = "66.249.64.5"
CLOUDFLARE = "104.16.1.1"
MONITOR = "9.8.7.6"
CLOUD6 = "2600:1f00:1:2::5"
LISTED = (CLOUD, SCRAPER, VPN, CLOUD6)

LISTS = {
    "cloud": ["3.0.0.0/9", "2600:1f00::/24", "66.249.64.0/20"],      # Google's crawlers are in a cloud list too
    "scrapers": ["11.22.33.0/24", "8.30.0.9"],
    "vpn": ["9.9.8.0/24"],
    "home": ["3.0.0.0/8", "8.0.0.0/8", "9.0.0.0/8", "66.0.0.0/8", "104.0.0.0/8", "2600::/12"],
    "search": ["66.249.64.0/27"],
    "monitors": ["9.8.7.6"],
}
CHROME = {
    "HTTP_USER_AGENT": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/143.0.0.0 Safari/537.36",
    "HTTP_ACCEPT_LANGUAGE": "en-US,en;q=0.9", "HTTP_SEC_FETCH_MODE": "navigate",
}


class ScraperCheckMixin:
    """Switches the check on, with LISTS for its lists and nothing remembered. It clears the cache
    the check counts in."""

    def switch(self, **changed):
        """SCRAPER_CHECK with these changed: with self.switch(ASK_ABROAD=True): ..."""
        return override_settings(SCRAPER_CHECK={**settings.SCRAPER_CHECK, **changed})

    def setUp(self):
        super().setUp()
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.lists = folder / "addresses.bin"
        addresses.save(self.lists, {g: addresses.spans(n) for g, n in LISTS.items()}, built=32_503_680_000)
        on = override_settings(SCRAPER_CHECK={
            **getattr(settings, "SCRAPER_CHECK", {}), "SITE_KEY": "site-key", "SECRET_KEY": "secret-key",
            "ENABLED": True, "ASK_ABROAD": False, "ALLOW_IPS": [], "ASK_IPS": [], "LISTS_FILE": str(self.lists)})
        on.enable()
        self.addCleanup(self.forget)
        self.addCleanup(on.disable)
        self.forget()

    @staticmethod
    def forget():
        from . import learning, watch  # here, so that settings can use the samples above

        addresses.forget()
        names.forget()
        watch.forget()
        learning.forget()
        watch.cache.clear()
