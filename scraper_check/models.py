"""Addresses the traffic watcher caught or the owner let in, how many checks were shown a day, and
(with LEARN) a few days of visits to learn from."""
import ipaddress
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .compat import IntegerChoices, TextChoices, record_number
from .conf import conf


def keep():
    return timedelta(days=conf.KEEP_DAYS)


def _until():
    return timezone.now() + keep()


class WatchedAddress(models.Model):
    """One address (IPv6: its /64) that gets the "Are you human?" page. Never a block."""

    class Reason(TextChoices):
        HIDDEN = "hidden", "Looked for hidden files"
        NO_COOKIE = "nocookie", "Many visits, never keeps the cookie"
        NEIGHBOURS = "network", "Neighbouring addresses, each opening one item"
        MANY_PAGES = "many", "Many pages, never like a browser"
        BY_HAND = "hand", "Added by hand"

    id = record_number()
    network = models.CharField(max_length=43, unique=True,
                               help_text="An address, or a network such as 203.0.113.0/24.")
    reason = models.CharField(max_length=10, choices=Reason.choices, default=Reason.BY_HAND)
    detail = models.CharField(max_length=200, blank=True, help_text="What it asked for.")
    first_seen = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(default=timezone.now)
    until = models.DateTimeField(default=_until, db_index=True,
                                 help_text="Asked until then. Cleared by itself.")
    let_in = models.BooleanField(default=False, help_text="Never ask this address, whatever the lists say.")

    class Meta:
        ordering = ["-last_seen"]
        verbose_name = "watched address"
        verbose_name_plural = "watched addresses"

    def __str__(self):
        return self.network

    def clean(self):
        try:
            net = ipaddress.ip_network(self.network.strip(), strict=False)
        except ValueError:
            raise ValidationError({"network": "Not an address."}) from None
        whole = 24 if net.version == 4 else 64
        if net.version == 4 and net.prefixlen not in (24, 32):
            raise ValidationError({"network": "One address, or a network ending in .0/24."})
        if net.version == 6 and net.prefixlen < whole:
            raise ValidationError({"network": "One address, or a /64 network."})
        if net.version == 6:
            net = net.supernet(new_prefix=64) if net.prefixlen > 64 else net
        self.network = str(net.network_address) if net.prefixlen == net.max_prefixlen else str(net)


class CheckDay(models.Model):
    """How many "Are you human?" pages were shown in a day and why, how many were passed ("passed"),
    and why those were shown ("ok-..."). Only numbers: no address, no visitor."""

    id = record_number()
    day = models.DateField(db_index=True)
    what = models.CharField(max_length=10, help_text="Why it was shown, or \"passed\".")
    times = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [("day", "what")]
        ordering = ["-day", "-times"]
        verbose_name = "checks shown in a day"
        verbose_name_plural = "checks shown each day"

    def __str__(self):
        return f"{self.day} {self.what}: {self.times}"


class Visit(models.Model):
    """One visit worth learning from (learning.py, only with LEARN). It holds no page's address, no
    browser and no name: the page is its pattern in urls.py and a fingerprint."""

    class Kind(IntegerChoices):
        ITEM = 1, "From nowhere to one item"
        PAGE = 2, "From nowhere to another page"
        BROWSING = 3, "Goes round the site"
        PASSED = 4, "Passed the check"
        SIGNED_IN = 5, "Signed in"

    id = record_number()
    at = models.DateTimeField()
    address = models.CharField(max_length=43)
    network = models.CharField(max_length=43, help_text="The 256 addresses it is one of.")
    kind = models.PositiveSmallIntegerField(choices=Kind.choices)
    cookie = models.CharField(max_length=32, blank=True, help_text="A fingerprint of VISITOR_COOKIE.")
    page = models.CharField(max_length=16, blank=True, help_text="A fingerprint: tells pages apart, can't be turned back.")
    route = models.CharField(max_length=200, blank=True, help_text="Its pattern in urls.py.")

    class Meta:
        indexes = [models.Index(fields=["kind", "at"], name="scraper_check_visit_when"),
                   models.Index(fields=["network", "kind"], name="scraper_check_visit_where")]
        verbose_name = "visit to learn from"
        verbose_name_plural = "visits to learn from"

    def __str__(self):
        return f"{self.address} {self.at:%Y-%m-%d %H:%M}"


class CookiePlace(models.Model):
    """A network VISITOR_COOKIE came from lately (hopping.py, only with LEARN). Kept for a day."""

    id = record_number()
    who = models.CharField(max_length=32, help_text="A fingerprint of the cookie: can't be turned back.")
    network = models.CharField(max_length=43)
    at = models.DateTimeField(db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["who", "network"], name="scraper_check_one_place")]
        verbose_name = "place a cookie came from"
        verbose_name_plural = "places cookies came from"

    def __str__(self):
        return f"{self.who[:8]} {self.network}"


class HoppingCookie(models.Model):
    """A cookie that came from too many unrelated networks at once: asked, on any address."""

    who = models.CharField(max_length=32, primary_key=True, help_text="A fingerprint of the cookie: can't be turned back.")
    found = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(db_index=True)
    until = models.DateTimeField(help_text="Asked until then. Passing the check ends it.")

    class Meta:
        ordering = ["-last_seen"]
        verbose_name = "hopping cookie"

    def __str__(self):
        return self.who[:8]


class LastLook(models.Model):
    """When the visits were last looked through: one row, so the site's workers take turns."""

    id = record_number()
    looked_at = models.DateTimeField()
    wide_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "last look through the visits"
        verbose_name_plural = "last look through the visits"

    def __str__(self):
        return f"{self.looked_at:%Y-%m-%d %H:%M}"
