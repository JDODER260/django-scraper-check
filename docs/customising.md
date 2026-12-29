# Make it yours

## Your own page

Copy
[`human.html`](https://github.com/JDODER260/django-scraper-check/blob/main/scraper_check/templates/scraper_check/human.html)
into your templates, change what you like, and name it in `TEMPLATE`. Keep the form with its hidden fields and the box. `contact`
holds [`CONTACT`](settings.md#contact): show it, for who can't do the check. Keep
the words short and kind, too: some of the people who see it are your customers.

The page comes in English, German, Spanish, French, Dutch and Brazilian Portuguese, by the visitor's language if your site
uses Django's `LocaleMiddleware`. [Add yours](contributing.md#a-language).

## Another provider

```python
SCRAPER_CHECK = {"PROVIDER": "hcaptcha", "SITE_KEY": "...", "SECRET_KEY": "...", ...}
```

`"turnstile"` is free, usually asks nothing but a tick, and doesn't need the rest of Cloudflare. `"hcaptcha"` and
`"recaptcha"` (version 2) work the same way.

## Content-Security-Policy

The box's scripts and frames must be allowed. That happens by itself, **on the check page only**, with

* Django's own `SECURE_CSP` (Django 6.0 and newer)
* [django-csp](https://django-csp.readthedocs.io/) 3 and 4 (`CSP_SCRIPT_SRC` and so on, or `CONTENT_SECURITY_POLICY`)

If you write the header yourself:

```python
from scraper_check.csp import with_check

if getattr(request, "asking_if_human", False):
    policy = with_check(policy)         # {"script-src": ["'self'"], ...} in, the same with the provider out
```

## robots.txt

```python
from scraper_check.rules import robots_lines

lines = [*robots_lines(allow=["/llms.txt"]), "", "User-agent: *", "Disallow: /admin/"]
```

It turns away nearly 200 AI crawlers by name, and leaves search engines and link previews alone. The names come from
[ai.robots.txt](https://github.com/ai-robots-txt/ai.robots.txt).

## Your own code

```python
from django.dispatch import receiver
from scraper_check.signals import asked, passed

@receiver(asked)
def somebody_was_asked(request, reason, **kwargs):      # reason: a key of scraper_check.rules.WHY
    statsd.incr(f"scraper_check.asked.{reason}")
```

For a check of your own that everybody gets (a log-in wall, say), `scraper_check.rules.never_asked(request)` tells you who
must be left out of it.
