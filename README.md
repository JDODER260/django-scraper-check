# django-scraper-check

An "Are you human?" page for the visitors who look like scrapers, and only for them.

Most people never see it. A visitor who does gets a [Cloudflare Turnstile](https://developers.cloudflare.com/turnstile/)
box, passes it once, and isn't asked again for 12 hours. **Nobody is ever blocked**, so a real person behind a VPN can
always go on. Your site doesn't have to be behind Cloudflare.

## Who is asked

| Reason | What it means |
| --- | --- |
| Says it's a scraper | GPTBot, ClaudeBot, Bytespider, Ahrefs, headless Chrome and others, by the name they give |
| Known scraper | addresses that scrapers and attackers were seen using, borrowed home connections too |
| Rented server | AWS, Google Cloud, Oracle, DigitalOcean and about 2,000 hosting companies |
| VPN or Tor | VPN servers and Tor exits |
| Not a real browser | a browser's name without the headers that browser always sends |
| Too many pages at once | more than 60 different pages a minute, or 600 an hour |
| Found by the traffic watcher | asked for `/.env`, `/wp-login.php` and the like, or never keeps a cookie |
| From another country | only if you switch it on |

## Who never is

People signed in, Google's and Bing's real crawlers (by address, not by name), uptime monitors, your own server,
anything that isn't a `GET` for a page, static files, `robots.txt`, the sitemap, `/.well-known/`, and every address you
list in `EXEMPT_PATHS`.

If something is missing or broken (no keys, no lists, the cache or Cloudflare is down), people are let through.

## Set it up

You need Django 5.2 or newer and Python 3.12 or newer. There are no other dependencies.

```
pip install git+https://github.com/JDODER260/django-scraper-check.git
```

1. In `settings.py`:

   ```python
   INSTALLED_APPS = [
       # ...
       "scraper_check",
   ]

   MIDDLEWARE = [
       # ... sessions and authentication, then last:
       "scraper_check.middleware.ScraperCheckMiddleware",
   ]

   SCRAPER_CHECK = {
       "TURNSTILE_SITE_KEY": os.environ.get("TURNSTILE_SITE_KEY", ""),
       "TURNSTILE_SECRET_KEY": os.environ.get("TURNSTILE_SECRET_KEY", ""),
       "LISTS_FILE": BASE_DIR / "address-lists" / "addresses.bin",
       "ADDRESS_HEADER": "HTTP_X_REAL_IP",             # see "The visitor's address"
       "EXEMPT_PATHS": ["/api/", "/webhooks/"],        # see "What must never be asked"
   }
   ```

2. In `urls.py`, at the top level: `path("", include("scraper_check.urls"))`. It adds one address, `/human/`.
3. Run `python manage.py migrate`.
4. Run `python manage.py update_address_lists`. It downloads about 25 lists and saves one file of about 7 MB
   (keep that file out of git).
   **Run it every week**, because addresses change hands. For example, in the crontab of the user your site runs as:

   ```
   30 4 * * 0  cd /srv/mysite && venv/bin/python manage.py update_address_lists
   ```

   Running workers pick the new file up by themselves.
5. Make a Turnstile widget for your domain in the Cloudflare dashboard (it's free), and put its two keys where your
   server keeps its secrets. **The check is off until both keys and the lists are there.**

`python manage.py check` tells you about a misspelled setting, middleware in the wrong order or missing lists.

### The visitor's address

This is the one to get right. With a wrong address, everybody looks like the same visitor.

* **Behind nginx or another proxy on the same machine or private network:** say which header it writes the address in.
  With `proxy_set_header X-Real-IP $remote_addr;` that is `"HTTP_X_REAL_IP"`. With `X-Forwarded-For` it is
  `"HTTP_X_FORWARDED_FOR"`, and only the last entry is used, because a visitor can type the others.
  The header is read only when the connection comes from this machine or a private address.
* **Behind Cloudflare's proxy as well:** nothing more to do. `CF-Connecting-IP` is used when the connection really comes
  from Cloudflare, and ignored from anywhere else.
* **No proxy:** leave it empty.

If you leave it empty behind a proxy, every visitor seems to be your own server and nobody is asked.

### What must never be asked

A phone app, a webhook, a device or a feed reader can't answer a check. Go through your `urls.py` and list the start of
every address that isn't a page somebody opens in a browser. Forms and other `POST`s are never asked, and WebSockets
don't pass through Django's middleware.

If your server's address is public and it opens its own site by name (a deploy check, say), put it in `ALLOW_IPS`.

### Content-Security-Policy

The check page needs `https://challenges.cloudflare.com` in `script-src` and `frame-src`. To allow it on that page only,
look at `request.asking_if_human` in your own middleware.

### robots.txt

```python
from scraper_check.rules import robots_lines

lines = [*robots_lines(), "", "User-agent: *", "Disallow: /admin/"]
```

`robots_lines(allow=["/llms.txt"])` keeps some pages open to the AI crawlers.

## Every setting

| Setting | Default | |
| --- | --- | --- |
| `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY` | `""` | without both, nobody is asked |
| `LISTS_FILE` | `""` | where the lists are saved; without that file, nobody is asked |
| `ENABLED` | `True` | the off switch |
| `ADDRESS_HEADER` | `""` | see above |
| `EXEMPT_PATHS` | `[]` | beginnings of addresses that are never asked |
| `ALLOW_IPS`, `ASK_IPS` | `[]` | addresses or networks never asked, or always asked |
| `ASK_ABROAD` | `False` | also ask everybody from outside `HOME_COUNTRIES` |
| `HOME_COUNTRIES` | `["US"]` | two-letter codes; run `update_address_lists` after changing it |
| `VISITOR_COOKIE` | `""` | a cookie **every** visitor gets on their first page, if you have one: who never keeps it is a program |
| `PAGES_A_MINUTE`, `PAGES_AN_HOUR` | `60`, `600` | different pages, so one that reloads itself doesn't count up |
| `PASS_HOURS` | `12` | how long passing counts |
| `CACHE` | `"default"` | which of `CACHES` to count in |
| `SIGNED_IN` | Django's own | dotted path of a function that takes the request and says if this is somebody signed in |
| `TEMPLATE` | `"scraper_check/human.html"` | your own page: copy the one in this package and keep the form |

**The cache.** Django's default in-memory cache holds 300 entries. If your log-in limits or anything else you care about
live there, give the counters a cache of their own, so a flood of visitors can't push the rest out:

```python
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "scrapers": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "scrapers",
                 "OPTIONS": {"MAX_ENTRIES": 20000}},
}
SCRAPER_CHECK = {"CACHE": "scrapers", ...}
```

An in-memory cache is counted by each worker process apart. For exact limits use Redis or Memcached.

## In the admin

* **Checks shown each day**: how many, why, and how many were passed. Many shown and few passed is how it should look.
* **Watched addresses**: what the traffic watcher found. Tick "let in" to never ask one again, or add one by hand.
  They're cleared 30 days after they were last seen.

## Privacy

The lists are looked up on your own server, and no visitor's address is sent to anybody to do it. A watched address is kept
for 30 days with the page it asked for. The daily totals are only numbers. The pass is kept in the visitor's session, so it
sets Django's session cookie. Turnstile runs in the browser of whoever is asked, and Cloudflare sees that visitor. You will
probably want a line about it in your privacy policy.

## The lists

This package contains no lists. Your server downloads them from the people who make them. **Each has its own terms, so read
them before you use this commercially**, and take out any you don't want in
[`update_address_lists.py`](scraper_check/management/commands/update_address_lists.py). They are:

* [X4BNet lists_vpn](https://github.com/X4BNet/lists_vpn): hosting companies and VPN servers
* [FireHOL IP lists](https://github.com/firehol/blocklist-ipsets), which gathers lists from others, among them
  [Stop Forum Spam](https://www.stopforumspam.com/)
* [Avastel bot IP lists](https://github.com/antoinevastel/avastel-bot-ips-lists)
* [ip-location-db](https://github.com/sapics/ip-location-db): countries
* [Tor's exit list](https://check.torproject.org/torbulkexitlist)
* the addresses that Google, Bing, OpenAI, Perplexity, Common Crawl, Ahrefs, Amazon, Oracle, DigitalOcean, Linode and
  Cloudflare publish themselves

## What it can't do

A scraper that runs a real browser on a home connection and reads slowly looks like a person, and gets in. This makes copying
a whole site slow and dear. It doesn't make it impossible.

## Testing your site with it

```python
from scraper_check.testing import CHROME, HOME, SCRAPER, ScraperCheckMixin

class CheckTests(ScraperCheckMixin, TestCase):      # switches it on, with a few made-up lists
    def test_the_app_is_never_asked(self):
        response = self.client.get("/api/things/", secure=True, HTTP_X_REAL_IP=SCRAPER)
        self.assertEqual(response.status_code, 200)
```

To work on the package itself: `pip install -e .`, then `python manage.py test`.

## Licence

MIT. See [LICENSE](LICENSE).
