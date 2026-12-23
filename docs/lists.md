# The address lists

**This package contains no lists.** Your server downloads them from the people who make them, looks visitors up in its own
copy, and tells nobody.

## On by default

Everything here may be used by anybody, companies too: it is in the public domain, under the MIT licence, or published by
the company itself so that others can tell its addresses apart. A test in the package keeps it that way.

<!-- table: on -->
| List | For | Terms |
| --- | --- | --- |
| Googlebot | search | Published by the company itself, for telling its addresses apart |
| Google special crawlers | search | Published by the company itself, for telling its addresses apart |
| Bingbot | search | Published by the company itself, for telling its addresses apart |
| Applebot | search | Published by the company itself, for telling its addresses apart |
| DuckDuckBot | search | Published by the company itself, for telling its addresses apart |
| UptimeRobot | monitors | Published by the company itself, for telling its addresses apart |
| Pingdom IPv4 | monitors | Published by the company itself, for telling its addresses apart |
| Pingdom IPv6 | monitors | Published by the company itself, for telling its addresses apart |
| StatusCake | monitors | Published by the company itself, for telling its addresses apart |
| Cloudflare IPv4 | cloudflare | Published by the company itself, for telling its addresses apart |
| Cloudflare IPv6 | cloudflare | Published by the company itself, for telling its addresses apart |
| iCloud Private Relay | relay | [Published by Apple, for telling its relay's addresses apart](https://developer.apple.com/icloud/prepare-your-network-for-icloud-private-relay/) |
| Amazon AWS | cloud | Published by the company itself, for telling its addresses apart |
| Google Cloud | cloud | Published by the company itself, for telling its addresses apart |
| Oracle Cloud | cloud | Published by the company itself, for telling its addresses apart |
| DigitalOcean | cloud | Published by the company itself, for telling its addresses apart |
| Linode / Akamai | cloud | Published by the company itself, for telling its addresses apart |
| Hosting companies IPv4 | cloud | [Public domain (PDDL 1.0)](https://opendatacommons.org/licenses/pddl/1-0/) |
| Hosting companies IPv6 | cloud | [Public domain (PDDL 1.0)](https://opendatacommons.org/licenses/pddl/1-0/) |
| GPTBot | scrapers | Published by the company itself, for telling its addresses apart |
| OpenAI search | scrapers | Published by the company itself, for telling its addresses apart |
| ChatGPT | scrapers | Published by the company itself, for telling its addresses apart |
| Anthropic | scrapers | Published by the company itself, for telling its addresses apart |
| Perplexity | scrapers | Published by the company itself, for telling its addresses apart |
| Perplexity user | scrapers | Published by the company itself, for telling its addresses apart |
| Mistral | scrapers | Published by the company itself, for telling its addresses apart |
| Common Crawl | scrapers | Published by the company itself, for telling its addresses apart |
| Ahrefs | scrapers | Published by the company itself, for telling its addresses apart |
| Avastel (last day) | scrapers | [MIT](https://github.com/antoinevastel/avastel-bot-ips-lists#-license) |
| Avastel ranges (8 days) | scrapers | [MIT](https://github.com/antoinevastel/avastel-bot-ips-lists#-license) |
| VPN companies IPv4 | vpn | [Public domain (PDDL 1.0)](https://opendatacommons.org/licenses/pddl/1-0/) |
| VPN companies IPv6 | vpn | [Public domain (PDDL 1.0)](https://opendatacommons.org/licenses/pddl/1-0/) |
| Tor exits | vpn | [Published by the Tor Project, for telling its exits apart](https://check.torproject.org/) |
| Countries IPv4 | home | [Public domain (PDDL 1.0)](https://opendatacommons.org/licenses/pddl/1-0/) |
| Countries IPv6 | home | [Public domain (PDDL 1.0)](https://opendatacommons.org/licenses/pddl/1-0/) |
<!-- end -->

*search* and *monitors* are let through, *cloudflare* is its edge, *cloud* is rented servers, *relay* only keeps Safari's relay from
looking like a [cookie that hops](learning.md#a-cookie-that-hops), *home* is `HOME_COUNTRIES`.

"Hosting companies" and "VPN companies" are our own choice: the public-domain table of who runs which network, gone through
with the names in [`names.json`](https://github.com/JDODER260/django-scraper-check/blob/main/scraper_check/data/names.json).
Something missing or wrong there? [It's one line to fix](contributing.md#a-name).

`manage.py update_address_lists --show` prints the ones your site uses, with their addresses and terms.

## Off until you ask for them

These are good lists with conditions. Read them, decide whether your use fits, and only then:

```python
SCRAPER_CHECK = {"LISTS_ON": ["Spamhaus DROP"], ...}
```

<!-- table: off -->
| List | For | Terms |
| --- | --- | --- |
| X4BNet VPN | vpn | [No licence stated](https://github.com/X4BNet/lists_vpn#readme) |
| Spamhaus DROP | scrapers | [Free under its own terms of use; give credit](https://www.spamhaus.org/drop/terms/) |
| Stop Forum Spam (30 days) | scrapers | [Not for selling, nor in software you charge for](https://www.stopforumspam.com/license) |
| FireHOL level 1 | scrapers | [No licence of its own; the lists inside it have theirs, some without commercial use](https://github.com/firehol/blocklist-ipsets#readme) |
| FireHOL level 2 | scrapers | [No licence of its own; the lists inside it have theirs, some without commercial use](https://github.com/firehol/blocklist-ipsets#readme) |
| FireHOL level 3 | scrapers | [No licence of its own; the lists inside it have theirs, some without commercial use](https://github.com/firehol/blocklist-ipsets#readme) |
| FireHOL abusers (30 days) | scrapers | [No licence of its own; the lists inside it have theirs, some without commercial use](https://github.com/firehol/blocklist-ipsets#readme) |
<!-- end -->

X4BNet's list knows more VPN servers than the default ones do, and counts iCloud Private Relay and
much of Cloudflare's WARP as VPNs too.

FireHOL's lists gather other people's, and some of those (DShield's, for one) are for non-commercial use.

## Your own lists

```python
SCRAPER_CHECK = {
    "EXTRA_LISTS": {
        "Partners' crawlers": {"group": "search", "url": "https://partner.example/ips.json", "format": "prefixes"},
        "Ones we collected": {"group": "scrapers", "url": "file:///srv/mysite/ours.txt"},
    },
}
```

* `group`: `search`, `monitors`, `cloudflare`, `relay`, `cloud`, `scrapers` or `vpn`
* `url`: `https://` or `file://`
* `format`: `lines` (the default: one address or network a line, `#` and `;` start a remark) or `prefixes` (the JSON Google
  made up and most others copied)

## When something is wrong with a list

A list that is down is left out and reported. If a needed one is down, or the whole came back far too small or far too wide,
the update is refused and the old file stays in use.
