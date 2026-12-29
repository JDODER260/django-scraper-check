"""Where the address lists come from, and on what terms.

This package contains no lists: your server downloads them from the people who make them. The
ones that are on by default are in the public domain, under the MIT licence, or published by the
companies they are about so that others can tell their addresses apart (mostly with no licence
beside them). The ones that are off have terms you must read yourself first (no commercial use,
say); name them in LISTS_ON if they suit you.

Groups: "search" (let through), "monitors" (uptime monitors, let through), "cloudflare" (its
edge), "relay" (people behind it change address by themselves), "cloud" (rented servers),
"scrapers", "vpn" and "home" (HOME_COUNTRIES).
"""
import csv
import io
import json
import re
from typing import NamedTuple

from . import addresses, names
from .conf import conf

# ------------------------------------------------------------------ reading them

def prefixes(text):
    """Google's way of writing it, which nearly everybody copied."""
    return [p.get("ipv4Prefix") or p.get("ipv6Prefix") for p in json.loads(text)["prefixes"]]


def aws(text):
    data = json.loads(text)
    return [p["ip_prefix"] for p in data["prefixes"]] + [p["ipv6_prefix"] for p in data["ipv6_prefixes"]]


def oracle(text):
    return [c["cidr"] for region in json.loads(text)["regions"] for c in region["cidrs"]]


def lines(text):
    """One address or network a line; a CSV's first column; more after a ; # or , is left out."""
    found = (re.split(r"[;#,\s]", line.strip(), maxsplit=1)[0] for line in text.splitlines())
    return [a for a in found if a[:1].isdigit() or ":" in a]


def _numbers(text):
    """Rows of ip-location-db's files: first and last address as whole numbers (IPv6: of the /64), and the rest."""
    for row in csv.reader(io.StringIO(text)):
        if len(row) > 2:
            first, last = int(row[0]), int(row[1])
            down = 64 if last >> 32 else 0
            yield down, first >> down, last >> down, row[2:]


def _spans(rows):
    found = {4: [], 6: []}
    for down, first, last in rows:
        found[6 if down else 4].append((first, last))
    return {version: addresses.joined(spans) for version, spans in found.items()}


def at_home(text):
    """HOME_COUNTRIES' part of a file of countries."""
    wanted = {code.upper() for code in conf.HOME_COUNTRIES}
    return _spans((down, a, b) for down, a, b, rest in _numbers(text) if rest[0] in wanted)


def owned_by(kind):
    """A file of networks and who runs them: the part run by such companies (names.json)."""
    def read(text):
        matches = names.company(kind)
        return _spans((down, a, b) for down, a, b, rest in _numbers(text) if matches(rest[-1]))

    return read


# ------------------------------------------------------------------ the lists

class Source(NamedTuple):
    group: str
    url: str
    read: object = lines
    terms: str = "Published by the company itself, for telling its addresses apart; its own terms apply"
    terms_url: str = ""
    on: bool = True
    needed: bool = False


_DB = "https://github.com/sapics/ip-location-db/releases/download/latest/"
_AVASTEL = "https://raw.githubusercontent.com/antoinevastel/avastel-bot-ips-lists/master/avastel-proxy-bot-ips-"
_FIREHOL = "https://raw.githubusercontent.com/firehol/blocklist-ipsets/master/"
_PDDL = ("Public domain (PDDL 1.0)", "https://opendatacommons.org/licenses/pddl/1-0/")
_MIT = ("MIT", "https://github.com/antoinevastel/avastel-bot-ips-lists#-license")
_GATHERED = ("No licence of its own; the lists inside it have theirs, some without commercial use",
             "https://github.com/firehol/blocklist-ipsets#readme")

SOURCES = {
    # let through: by address, because anybody can use their names
    "Googlebot": Source("search", "https://developers.google.com/static/search/apis/ipranges/googlebot.json", prefixes, needed=True),
    "Google special crawlers":
        Source("search", "https://developers.google.com/static/search/apis/ipranges/special-crawlers.json", prefixes, needed=True),
    "Bingbot": Source("search", "https://www.bing.com/toolbox/bingbot.json", prefixes, needed=True),
    "Applebot": Source("search", "https://search.developer.apple.com/applebot.json", prefixes),
    "DuckDuckBot": Source("search", "https://duckduckgo.com/duckduckbot.json", prefixes),
    "UptimeRobot": Source("monitors", "https://uptimerobot.com/inc/files/ips/IPv4andIPv6.txt"),
    "Pingdom IPv4": Source("monitors", "https://my.pingdom.com/probes/ipv4"),
    "Pingdom IPv6": Source("monitors", "https://my.pingdom.com/probes/ipv6"),
    "StatusCake": Source("monitors", "https://app.statuscake.com/Workfloor/Locations.php?format=txt"),
    # Cloudflare's edge: the visitor is whoever it names
    "Cloudflare IPv4": Source("cloudflare", "https://www.cloudflare.com/ips-v4"),
    "Cloudflare IPv6": Source("cloudflare", "https://www.cloudflare.com/ips-v6"),
    # Safari's own relay: people whose address changes by itself (hopping.py)
    "iCloud Private Relay": Source("relay", "https://mask-api.icloud.com/egress-ip-ranges.csv", lines,
                                   "Published by Apple, for telling its relay's addresses apart",
                                   "https://developer.apple.com/icloud/prepare-your-network-for-icloud-private-relay/"),
    # rented servers
    "Amazon AWS": Source("cloud", "https://ip-ranges.amazonaws.com/ip-ranges.json", aws),
    "Google Cloud": Source("cloud", "https://www.gstatic.com/ipranges/cloud.json", prefixes),
    "Oracle Cloud": Source("cloud", "https://docs.oracle.com/en-us/iaas/tools/public_ip_ranges.json", oracle),
    "DigitalOcean": Source("cloud", "https://digitalocean.com/geo/google.csv"),
    "Linode / Akamai": Source("cloud", "https://geoip.linode.com/"),
    "Hosting companies IPv4": Source("cloud", _DB + "iptoasn-asn-ipv4-num.csv", owned_by("hosting"), *_PDDL),
    "Hosting companies IPv6": Source("cloud", _DB + "iptoasn-asn-ipv6-num.csv", owned_by("hosting"), *_PDDL),
    # crawlers that say where they come from
    "GPTBot": Source("scrapers", "https://openai.com/gptbot.json", prefixes),
    "OpenAI search": Source("scrapers", "https://openai.com/searchbot.json", prefixes),
    "ChatGPT": Source("scrapers", "https://openai.com/chatgpt-user.json", prefixes),
    "Anthropic": Source("scrapers", "https://claude.com/crawling/bots.json", prefixes),
    "Perplexity": Source("scrapers", "https://www.perplexity.ai/perplexitybot.json", prefixes),
    "Perplexity user": Source("scrapers", "https://www.perplexity.ai/perplexity-user.json", prefixes),
    "Mistral": Source("scrapers", "https://mistral.ai/mistralai-user-ips.json", prefixes),
    "Common Crawl": Source("scrapers", "https://index.commoncrawl.org/ccbot.json", prefixes),
    "Ahrefs": Source("scrapers", "https://api.ahrefs.com/v3/public/crawler-ip-ranges", prefixes),
    # addresses that programs were seen using lately, borrowed home connections too
    "Avastel (last day)": Source("scrapers", _AVASTEL + "1day.txt", lines, *_MIT),
    "Avastel ranges (8 days)": Source("scrapers", _AVASTEL + "blocklist-8days.txt", lines, *_MIT),
    # VPN servers and Tor
    "VPN companies IPv4": Source("vpn", _DB + "iptoasn-asn-ipv4-num.csv", owned_by("vpn"), *_PDDL),
    "VPN companies IPv6": Source("vpn", _DB + "iptoasn-asn-ipv6-num.csv", owned_by("vpn"), *_PDDL),
    "Tor exits": Source("vpn", "https://check.torproject.org/torbulkexitlist", lines,
                        "Published by the Tor Project, for telling its exits apart", "https://check.torproject.org/"),
    # countries
    "Countries IPv4": Source("home", _DB + "user-country-ipv4-num.csv", at_home, *_PDDL, needed=True),
    "Countries IPv6": Source("home", _DB + "user-country-ipv6-num.csv", at_home, *_PDDL, needed=True),
    # OFF until you have read their terms and named them in LISTS_ON
    "X4BNet VPN": Source("vpn", "https://raw.githubusercontent.com/X4BNet/lists_vpn/main/output/vpn/ipv4.txt", lines,
                         "No licence stated", "https://github.com/X4BNet/lists_vpn#readme", on=False),
    "Spamhaus DROP": Source("scrapers", "https://www.spamhaus.org/drop/drop.txt", lines,
                            "Free under its own terms of use; give credit", "https://www.spamhaus.org/drop/terms/", on=False),
    "Stop Forum Spam (30 days)": Source("scrapers", _FIREHOL + "stopforumspam_30d.ipset", lines,
                                        "Not for selling, nor in software you charge for", "https://www.stopforumspam.com/license", on=False),
    "FireHOL level 1": Source("scrapers", _FIREHOL + "firehol_level1.netset", lines, *_GATHERED, on=False),
    "FireHOL level 2": Source("scrapers", _FIREHOL + "firehol_level2.netset", lines, *_GATHERED, on=False),
    "FireHOL level 3": Source("scrapers", _FIREHOL + "firehol_level3.netset", lines, *_GATHERED, on=False),
    "FireHOL abusers (30 days)": Source("scrapers", _FIREHOL + "firehol_abusers_30d.netset", lines, *_GATHERED, on=False),
}

FORMATS = {"lines": lines, "prefixes": prefixes}


def problems():
    """What is wrong with LISTS_ON, LISTS_OFF and EXTRA_LISTS, in words."""
    found = [f"There is no list called {name!r}." for name in (*conf.LISTS_ON, *conf.LISTS_OFF) if name not in SOURCES]
    found += [f"{name!r} can't be left out: the check needs it." for name in conf.LISTS_OFF
              if name in SOURCES and SOURCES[name].needed]
    for name, extra in conf.EXTRA_LISTS.items():
        if not isinstance(extra, dict) or not {"group", "url"} <= set(extra) <= {"group", "url", "format"}:
            found.append(f"{name!r} needs a group and a url (and may have a format).")
        elif extra["group"] not in addresses.GROUPS or extra["group"] == "home":
            found.append(f"{name!r}: there is no group {extra['group']!r}.")
        elif not str(extra["url"]).startswith(("https://", "file://")):
            found.append(f"{name!r}: only https:// and file:// addresses.")
        elif extra.get("format", "lines") not in FORMATS:
            found.append(f"{name!r}: the format is one of {', '.join(FORMATS)}.")
    return found


def wanted():
    """The lists this site uses, by name."""
    found = {name: source for name, source in SOURCES.items()
             if (source.on or name in conf.LISTS_ON) and (source.needed or name not in conf.LISTS_OFF)
             and (source.group != "home" or conf.HOME_COUNTRIES)}
    for name, extra in conf.EXTRA_LISTS.items():
        found[name] = Source(extra["group"], extra["url"], FORMATS[extra.get("format", "lines")], terms="Your own")
    return found
