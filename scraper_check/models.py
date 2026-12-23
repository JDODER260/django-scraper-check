"""Addresses the traffic watcher caught or the owner let in, and how many checks were shown a day."""
import ipaddress
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .conf import conf


def keep():
    return timedelta(days=conf.KEEP_DAYS)


def _until():
    return timezone.now() + keep()


class WatchedAddress(models.Model):
    """One address (IPv6: its /64) that gets the "Are you human?" page. Never a block."""

    class Reason(models.TextChoices):
        HIDDEN = "hidden", "Looked for hidden files"
        NO_COOKIE = "nocookie", "Many visits, never keeps the cookie"
        BY_HAND = "hand", "Added by hand"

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
