"""Download the address lists the "Are you human?" check goes by, and save them to LISTS_FILE.

Run it once to start, then every week. A list that comes back far too short is refused and the
old file kept; one of the smaller lists being down is only reported. The lists belong to the
people who make them, each with its own terms: they are named below and in the README.
Nothing about this site or its visitors is sent to anybody.
"""
import csv
import io
import json
import re
import urllib.request

from django.core.management.base import BaseCommand, CommandError

from ... import addresses
from ...conf import conf

BIGGEST = 80 * 1024 * 1024      # no list is near this


def _google(text):
    return [p.get("ipv4Prefix") or p.get("ipv6Prefix") for p in json.loads(text)["prefixes"]]


def _aws(text):
    data = json.loads(text)
    return [p["ip_prefix"] for p in data["prefixes"]] + [p["ipv6_prefix"] for p in data["ipv6_prefixes"]]


def _oracle(text):
    return [c["cidr"] for region in json.loads(text)["regions"] for c in region["cidrs"]]


def _lines(text):
    """One address or network a line; a CSV's first column; more after a ; # or , is left out."""
    found = (re.split(r"[;#,]", line, maxsplit=1)[0].strip() for line in text.splitlines())
    return [a for a in found if a[:1].isdigit() or ":" in a]


_AVASTEL = "https://raw.githubusercontent.com/antoinevastel/avastel-bot-ips-lists/master/avastel-proxy-bot-ips-"
_FIREHOL = "https://raw.githubusercontent.com/firehol/blocklist-ipsets/master/"
_X4B = "https://raw.githubusercontent.com/X4BNet/lists_vpn/main/output/"
COUNTRIES = "https://cdn.jsdelivr.net/npm/@ip-location-db/geo-whois-asn-country/geo-whois-asn-country-ipv{}-num.csv"

LISTS = {
    "search": {     # let through; all three are needed
        "Googlebot": ("https://developers.google.com/static/search/apis/ipranges/googlebot.json", _google),
        "Google special crawlers":
            ("https://developers.google.com/static/search/apis/ipranges/special-crawlers.json", _google),
        "Bingbot": ("https://www.bing.com/toolbox/bingbot.json", _google),
    },
    "cloudflare": {
        "Cloudflare IPv4": ("https://www.cloudflare.com/ips-v4", _lines),
        "Cloudflare IPv6": ("https://www.cloudflare.com/ips-v6", _lines),
    },
    "cloud": {
        "Amazon AWS": ("https://ip-ranges.amazonaws.com/ip-ranges.json", _aws),
        "Google Cloud": ("https://www.gstatic.com/ipranges/cloud.json", _google),
        "Oracle Cloud": ("https://docs.oracle.com/en-us/iaas/tools/public_ip_ranges.json", _oracle),
        "DigitalOcean": ("https://digitalocean.com/geo/google.csv", _lines),
        "Linode / Akamai": ("https://geoip.linode.com/", _lines),
        # about 2,000 hosting companies: Azure, Hetzner, OVH, Hostinger...
        "X4BNet datacenters": (_X4B + "datacenter/ipv4.txt", _lines),
        # attacking or spamming now (Spamhaus DROP, DShield and others)
        "FireHOL level 1": (_FIREHOL + "firehol_level1.netset", _lines),
    },
    "scrapers": {
        "GPTBot": ("https://openai.com/gptbot.json", _google),
        "OpenAI search": ("https://openai.com/searchbot.json", _google),
        "ChatGPT": ("https://openai.com/chatgpt-user.json", _google),
        "Perplexity": ("https://www.perplexity.ai/perplexitybot.json", _google),
        "Perplexity user": ("https://www.perplexity.ai/perplexity-user.json", _google),
        "Common Crawl": ("https://index.commoncrawl.org/ccbot.json", _google),
        "Ahrefs": ("https://api.ahrefs.com/v3/public/crawler-ip-ranges", _google),
        # addresses scrapers were seen using, borrowed home connections too
        "Avastel (last day)": (_AVASTEL + "1day.txt", _lines),
        "Avastel ranges (8 days)": (_AVASTEL + "blocklist-8days.txt", _lines),
        # attacking, spamming or abusing websites in the last 2 to 30 days
        "FireHOL level 2": (_FIREHOL + "firehol_level2.netset", _lines),
        "FireHOL level 3": (_FIREHOL + "firehol_level3.netset", _lines),
        "FireHOL abusers (30 days)": (_FIREHOL + "firehol_abusers_30d.netset", _lines),
        "Stop Forum Spam (30 days)": (_FIREHOL + "stopforumspam_30d.ipset", _lines),
    },
    "vpn": {
        "X4BNet VPN servers": (_X4B + "vpn/ipv4.txt", _lines),
        "Tor exits": ("https://check.torproject.org/torbulkexitlist", _lines),
    },
}


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; address list update)"})
    with urllib.request.urlopen(request, timeout=60) as answer:     # noqa: S310 - fixed https addresses above
        return answer.read(BIGGEST).decode("utf-8", "replace")


def home(text, version):
    """HOME_COUNTRIES' rows of a COUNTRIES file (first, last, country, as whole numbers)."""
    wanted = {code.upper() for code in conf.HOME_COUNTRIES}
    down = 64 if version == 6 else 0
    return addresses.joined((int(row[0]) >> down, int(row[1]) >> down)
                            for row in csv.reader(io.StringIO(text)) if len(row) > 2 and row[2] in wanted)


class Command(BaseCommand):
    help = "Download the address lists for the \"Are you human?\" check."

    def handle(self, *args, **options):
        out = conf.LISTS_FILE
        if not out:
            raise CommandError("SCRAPER_CHECK['LISTS_FILE'] isn't set, so there is nowhere to save the lists.")
        groups, sources = {}, {}
        for group, lists in LISTS.items():
            networks = []
            for name, (url, how) in lists.items():
                try:
                    found = how(fetch(url))
                except Exception as e:  # noqa: BLE001 - one list down shouldn't lose the others
                    if group == "search":
                        raise CommandError(f"{name}: {e} (needed, so search engines are never stopped)")
                    self.stderr.write(f"{name}: skipped ({e})")
                    continue
                sources[name] = len(found)
                networks += found
            groups[group] = addresses.spans(networks)
        try:
            groups["home"] = {v: home(fetch(COUNTRIES.format(v)), v) for v in (4, 6)}
        except Exception as e:  # noqa: BLE001
            raise CommandError(f"countries: {e} (the old file is kept)")
        self.refuse_odd(groups)
        sources["Home countries"] = sum(len(rows) for rows in groups["home"].values())
        addresses.save(out, groups, sources)
        for name, n in sources.items():
            self.stdout.write(f"{name}: {n}")
        self.stdout.write(f"Saved {out}")

    @staticmethod
    def refuse_odd(groups):
        """Half a list of a country would send half its people to the check, and so on: refuse those."""
        at_home = sum(last - first + 1 for first, last in groups["home"][4])
        usa = "US" in {code.upper() for code in conf.HOME_COUNTRIES}     # the one whose size is known here
        short = [name for name, bad in {
            "home countries": not at_home or (usa and (at_home < 1_200_000_000 or len(groups["home"][6]) < 10_000)),
            "cloud": len(groups["cloud"][4]) < 1000,
            "search": not groups["search"][4],
        }.items() if bad]
        # A list gone wrong the other way: nobody's list covers a quarter of the internet.
        wide = [g for g in ("cloud", "scrapers", "vpn")
                if sum(b - a + 1 for a, b in groups[g][4]) > 1_100_000_000]
        if short or wide:
            raise CommandError("Came back wrong, the old file is kept: " + ", ".join(short + wide))
