# What changed

## 0.3.5

* a plain [Use at your own risk](https://jdoder260.github.io/django-scraper-check/disclaimer/) notice, which also comes with the package.
  The licence is still MIT

## 0.3.4

After updating, run `migrate`.

**Fixed**

* the traffic watcher wrote down the last page of a visitor who never keeps cookies, which can be a private link. It keeps the page's
  pattern in `urls.py` now, and `migrate` takes the old ones out
* passing the check once kept an address out of the traffic watcher for `KEEP_DAYS`. It is `PASS_HOURS` now, because a
  program can pay for one pass. Signing in still counts for `KEEP_DAYS`
* `HOME_COUNTRIES` can be empty. Before, every update of the lists was refused then
* the daily numbers are right with many threads, and old finds are cleared a few at a time, so no visitor waits for it

**New**

* `CONTACT`: an email address, a phone number or a page, shown on the check page for people who can't do the check
* `BEHIND_CLOUDFLARE`: set it to `False` if your site isn't, and programs on Cloudflare's servers can't pass for somebody else
* `manage.py kept_about <address>` shows everything kept about somebody, and `--delete` takes it away
* `manage.py check` tells you about `"/"` in `EXEMPT_PATHS`, and `ASK_ABROAD` without `HOME_COUNTRIES`

**Said more exactly** in the documentation: link previews from rented servers are asked, and how to change that; the companies' own lists
mostly come without a licence; the box on the check page does connect to its provider; and what happens when something breaks.

## 0.3.3

* works on every Django from 2.2 to 6.1. Django itself no longer fixes security holes in its old versions, so upgrade when
  you can: this only means the check needn't wait for it
* works with django-csp 3 as well as 4

## 0.3.2

* works on Python 3.8 to 3.15, PyPy and the free-threaded Python 3.14, with Django 4.2 to 6.1. It needed Python 3.12 and
  Django 5.2 before. Nothing else changed

## 0.3.1

After updating, run `update_address_lists`.

**Fixed**

* a program running on Cloudflare's own servers is asked. It was never looked at. If your site isn't behind Cloudflare, name
  those addresses in `ASK_IPS`, which works for them now too
* a site that fetches its first lists by itself uses them seconds later, not up to ten minutes
* an update cut off by a restart is tried again after half an hour, not six

**New**

* the admin's status page asks your provider whether `SECRET_KEY` is right. With a wrong one everybody who answers the check
  gets through, and only the log said so
* the list `X4BNet VPN`, off until you name it in `LISTS_ON`: more VPN servers, iCloud Private Relay and much of Cloudflare's
  WARP
* `check --deploy` says when every worker counts for itself
* tested on Python 3.15

## 0.3.0

After updating, run `migrate`, then `update_address_lists`.

**It learns from your own visits**, with `LEARN` (off by default, recommended with PostgreSQL, MySQL and Oracle): scrapers
that spread over neighbouring addresses, one page from each, and programs that never behave like a browser. It can start from
your web server's log: `manage.py learn_from_visits --log`.

**It follows a cookie that hops**, with `LEARN` and `VISITOR_COOKIE`: scrapers on borrowed home connections use each address once,
but often keep their cookie. The third unrelated connection within 15 minutes gets the check, on that very request. Such a cookie
no longer makes the networks it touches look like people's.

**It counts before you switch something on**: `manage.py try_rules` tries every rule on past visits, from your web server's log or
your own page views, and shows how many of those asked look like real people.

**New**

* `ASK_STRAIGHT_TO`: pages where a visitor from nowhere is asked at once. Off by default, because it can ask people who open a
  link from an email
* iCloud Private Relay's addresses are known, so a cookie on them never counts as hopping
* the system checks notice a setting that should be a list, and an address in one that doesn't start with a `/`

**Different**

* many more hosting companies are known by name: about 2,700 networks

**Fixed**

* only real sitemap files are left alone. A program asking for `/sitemaps/.env` got by

## 0.2.0

The first release on PyPI.

**Lists that anybody may use.** Everything on by default is now public domain, MIT, or published by the company it is about.
X4BNet, FireHOL and Stop Forum Spam are gone from the defaults, because their terms are missing or don't allow every use.
Hosting and VPN companies are now picked out of the public-domain routing table by name, and countries come from a table
that is still being updated.

**New**

* `AUTO_UPDATE`: a running site keeps its lists fresh by itself. `UPDATE_NAMES`: newer names between releases
* *Is it working?* in the admin: what is set up wrong, the address it sees you at, and which rules stop real people
* `manage.py explain_address` and `manage.py scraper_report`
* `ONLY_WATCH`, to try it without asking anybody
* `TRUSTED_PROXIES`: load balancers and CDNs with public addresses, and `X-Forwarded-For` through several proxies
* hCaptcha and reCAPTCHA besides Turnstile (`PROVIDER`)
* works under ASGI without a detour
* signals: `asked` and `passed`
* the content policy of Django 6 and django-csp opens for the check page by itself
* `LISTS_ON`, `LISTS_OFF`, `EXTRA_LISTS`, `ALLOW_NAMES`, `ASK_NAMES`, `KEEP_DAYS`
* German, Spanish, French, Dutch and Brazilian Portuguese
* `robots_lines()` knows nearly 200 AI crawlers

**Different**

* `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY` are now `SITE_KEY` and `SECRET_KEY`
* uptime monitors are let through by address, no longer by a name anybody can type
* `scraper_check.turnstile` is now `scraper_check.providers`
* run `migrate`, then `update_address_lists`

**Fixed**

* every page got `Vary: Cookie`, so caches in front of a site kept fewer of them
* `100.64.0.0/10`, which some hosting platforms use inside, was taken for a visitor
* a check page that couldn't be drawn was an error page. Now the visitor gets in

## 0.1.0

The first version, on GitHub only.
