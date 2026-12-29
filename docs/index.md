# django-scraper-check

An **"Are you human?" page for the visitors who look like scrapers**, and only for them.

Most people never see it. A visitor who does ticks a box once and isn't asked again for 12 hours. **No address is ever
blocked**: everybody gets the check instead, so a real person behind a VPN can go on. Your site doesn't have to be behind
Cloudflare.

```
pip install django-scraper-check
```

[Set it up in ten minutes](install.md){ .md-button .md-button--primary }
[See who is asked](how-it-works.md){ .md-button }

## Why another one

| | |
| --- | --- |
| **It asks, it doesn't block** | Lists of addresses are never quite right. A person on a wrong one loses three seconds, not your site. |
| **It leaves the right ones alone** | Google and Bing (by address, not by name), uptime monitors, your API, people signed in. [Link previews](how-it-works.md#link-previews-and-other-search-engines), mostly. |
| **When it breaks, people get in** | No keys, no lists, a cache or a provider that is down: the page is shown as if there were no check. |
| **Your server tells nobody** | The lists are looked up on your own server. Only whoever is asked meets the provider of the box. |
| **The lists have clear terms** | Everything that is on by default is public domain, MIT, or published by the company it is about for telling its addresses apart. [See them all](lists.md). |

## It learns

The lists know the scrapers the world has seen. With [`LEARN`](learning.md) your site also finds the ones that only it sees,
from its own visits. Recommended if your database is PostgreSQL, MySQL or Oracle.

## What it can't do

A scraper that runs a real browser on a home connection and reads slowly looks like a person, and gets in. So does one with a
new home connection and a fresh cookie for every page. This makes
copying a whole site slow and dear. It doesn't make it impossible, and it isn't a firewall: keep your log-in limits.
