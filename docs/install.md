# Set it up

You need Django 2.2 or newer and Python 3.8 or newer (PyPy too). The only other dependency is asgiref, which
Django 3.0 and newer bring along anyway.

It is free and comes with no warranty: you [use it at your own risk](disclaimer.md).

## 1. Install it

```
pip install django-scraper-check
```

## 2. Settings

```python title="settings.py"
INSTALLED_APPS = [
    # ...
    "scraper_check",
]

MIDDLEWARE = [
    # ... sessions and authentication first, then last of all:
    "scraper_check.middleware.ScraperCheckMiddleware",
]

SCRAPER_CHECK = {
    "SITE_KEY": os.environ.get("TURNSTILE_SITE_KEY", ""),
    "SECRET_KEY": os.environ.get("TURNSTILE_SECRET_KEY", ""),
    "LISTS_FILE": BASE_DIR / "address-lists" / "addresses.bin",
    "ADDRESS_HEADER": "HTTP_X_REAL_IP",         # see "The visitor's address"
    "EXEMPT_PATHS": ["/api/", "/webhooks/"],    # see below
}
```

```python title="urls.py (the top one)"
path("", include("scraper_check.urls")),        # adds one address: /human/
```

```
python manage.py migrate
```

## 3. The address lists

```
python manage.py update_address_lists
```

It takes about a minute and saves one file of about 5 MB. **Keep that file out of git**: the lists belong to the people
who make them. Do this again every week, or let the site do it: [Keeping it up to date](updating.md).

## 4. The keys

Make a [Turnstile](https://dash.cloudflare.com/?to=/:account/turnstile) widget for your domain (it's free, and your site
doesn't have to be on Cloudflare), and put its two keys where your server keeps its secrets. **Nobody is asked until both keys
and the lists are there.** hCaptcha and reCAPTCHA work too: [Make it yours](customising.md#another-provider).

## 5. What must never be asked

A phone app, a webhook, a device or a feed reader can't tick a box. Go through your `urls.py` and put the beginning of
every address that isn't a page somebody opens in a browser in `EXEMPT_PATHS`. Forms and other `POST`s are never asked,
and WebSockets don't pass through Django's middleware.

If your server opens its own site by name (a deploy check, say), put its public address in `ALLOW_IPS`.

A few people can't do the check: tell them how to reach you with [`CONTACT`](settings.md#contact).

## 6. Let it learn

Is your database PostgreSQL, MySQL or Oracle? Then turn on [`LEARN`](learning.md): `"LEARN": True`. It finds the scrapers that
no list knows, from your own visits. On SQLite leave it off, unless the site is small.
If your site gives every visitor a cookie with a random value, name it in [`VISITOR_COOKIE`](settings.md#visitor_cookie).

## 7. Look before you leap

Set `"ONLY_WATCH": True` for a few days. Everything is counted, and nobody is asked. Then open the admin,
**Watched addresses > Is it working?**: it shows the address it sees *you* at, what is set up wrong, and who would have
been asked. When that looks right, take the setting out.

```
python manage.py check --deploy
```

also knows the usual mistakes.
