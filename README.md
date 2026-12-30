# django-scraper-check

[![PyPI](https://img.shields.io/pypi/v/django-scraper-check)](https://pypi.org/project/django-scraper-check/)
[![Tests](https://github.com/JDODER260/django-scraper-check/actions/workflows/tests.yml/badge.svg)](https://github.com/JDODER260/django-scraper-check/actions/workflows/tests.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-teal)](https://github.com/JDODER260/django-scraper-check/blob/main/LICENSE)

An **"Are you human?" page for the visitors who look like scrapers and AI crawlers**, and only for them.

Most people never see it. A visitor who does ticks a box once and isn't asked again for 12 hours. **No address is ever
blocked**: everybody gets the check instead, so a real person behind a VPN can go on. Your site doesn't have to be behind Cloudflare.

**[Read the documentation](https://jdoder260.github.io/django-scraper-check/)**

```
pip install django-scraper-check
```

## Who is asked

| Reason | What it means |
| --- | --- |
| Says it's a scraper | GPTBot, ClaudeBot, Bytespider, Ahrefs, headless Chrome and others, by the name they give |
| Known scraper | AI companies' crawlers by address, and addresses that programs were seen using lately |
| Rented server | AWS, Google Cloud, Azure, OVH, Hetzner and about 2,700 more networks of hosting companies |
| VPN or Tor | VPN companies' networks and Tor exits |
| Not a real browser | a browser's name without the headers that browser always sends |
| Too many pages at once | more than 60 different pages a minute, or 600 an hour |
| Found by the traffic watcher | asked for `/.env`, `/wp-login.php` and the like, or never keeps a cookie, or was found in your site's own visits ([`LEARN`](https://jdoder260.github.io/django-scraper-check/learning/)) |
| From another country | only if you switch it on |

**Never asked:** people signed in, search engines' real crawlers and uptime monitors (by address, not by name), your API,
webhooks and forms, static files, `robots.txt`, your own server. And if anything is missing or broken, people get in.

## In short

```python
# settings.py
INSTALLED_APPS = [..., "scraper_check"]
MIDDLEWARE = [..., "scraper_check.middleware.ScraperCheckMiddleware"]     # last

SCRAPER_CHECK = {
    "SITE_KEY": os.environ.get("TURNSTILE_SITE_KEY", ""),       # free, from Cloudflare Turnstile
    "SECRET_KEY": os.environ.get("TURNSTILE_SECRET_KEY", ""),   # (hCaptcha and reCAPTCHA work too)
    "LISTS_FILE": BASE_DIR / "address-lists" / "addresses.bin",
    "AUTO_UPDATE": True,                    # new lists every week, by itself (small server? see the docs)
    "ADDRESS_HEADER": "HTTP_X_REAL_IP",     # where your proxy puts the visitor's address
    "EXEMPT_PATHS": ["/api/", "/webhooks/"],
}

# urls.py
path("", include("scraper_check.urls")),
```

```
python manage.py migrate
python manage.py update_address_lists
```

Then open **Watched addresses > Is it working?** in the admin. It shows what is set up wrong, and later which rules stop
programs and which stop people. The [whole guide](https://jdoder260.github.io/django-scraper-check/install/) takes ten
minutes, and the page about [the visitor's address](https://jdoder260.github.io/django-scraper-check/proxies/) is the one
not to skip.

## It learns from your own visits

The lists know the scrapers the world has seen. Set `"LEARN": True` and your site also finds the ones only *it* sees: the
kind that spreads over neighbouring addresses and opens one page from each, and the kind that reads page after page without
ever behaving like a browser. Their addresses then get the check too. If your site gives every visitor a cookie, it also
notices one cookie coming from three unrelated connections within minutes, which is what borrowed home connections look like.

Not sure a rule suits you? `manage.py try_rules` tries them all on the visits you already had, and shows how many of those
asked look like real people.

It is off by default, and **recommended if your database is PostgreSQL, MySQL or Oracle**. On SQLite it is only for a small
site. It can start with what your web server's log already holds:
`python manage.py learn_from_visits --log /var/log/nginx/access.log`. [More](https://jdoder260.github.io/django-scraper-check/learning/)

## Good to know

* Django 2.2 or newer, Python 3.8 or newer (PyPy too), WSGI or ASGI. The only other
  dependency is asgiref, which Django 3.0 and newer bring along anyway.
* **Your server sends nothing about your visitors to anybody.** The lists are looked up on your own server. Only whoever is asked
  meets the provider: the box comes from Cloudflare, hCaptcha or Google, who then see that visitor's address and browser.
* **The lists that are on by default** are in the public domain, under MIT, or published by the company they are about so that
  others can tell its addresses apart. That last kind mostly has no licence beside it. The package itself contains none. [All of them, with their terms](https://jdoder260.github.io/django-scraper-check/lists/).
* The check needs JavaScript and cookies, and a few people can't do it at all. Set
  [`CONTACT`](https://jdoder260.github.io/django-scraper-check/settings/#contact), so that they can reach you.
* A scraper that runs a real browser on a home connection and reads slowly gets in, and so does one with a new connection in a
  different place for every page. This makes copying a whole site slow and
  dear, not impossible.

## Help make it better

Whoever runs this knows things nobody else does: which rule stopped a customer, which scraper walked past. Every report,
name, list and translation helps, and most need no code:
[how to help](https://jdoder260.github.io/django-scraper-check/contributing/).

## Use at your own risk

This comes as it is, with no warranty. You are responsible for your own site and for keeping to the laws that apply to it. As far as
the law allows, the authors aren't liable for anything that comes from using it, including claims somebody makes against you.
[The whole notice](https://github.com/JDODER260/django-scraper-check/blob/main/DISCLAIMER.md).

## Licence

[MIT](https://github.com/JDODER260/django-scraper-check/blob/main/LICENSE), with no warranty. What comes from others is in
[THIRD_PARTY_NOTICES](https://github.com/JDODER260/django-scraper-check/blob/main/THIRD_PARTY_NOTICES.md). This project has
nothing to do with Cloudflare, hCaptcha, Google or any other company named here.
