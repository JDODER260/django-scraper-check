# Something's wrong

Open the admin's **Is it working?** page first. It finds most of these by itself.

## Nobody is ever asked

1. Both keys and the lists must be there: `manage.py check`.
2. The visitor's address must be right. If the page shows `127.0.0.1` or a `10.` address for you, see
   [The visitor's address](proxies.md).
3. Signed in? You're never asked then. Try a private window through a VPN, or `curl https://your.site/`.

## Somebody real is asked over and over

* Their browser keeps no cookies, or your `SESSION_COOKIE_DOMAIN` or `SESSION_COOKIE_SECURE` doesn't fit the site.
* They open more than `PAGES_A_MINUTE` pages. A page that loads parts of itself by `GET` counts each: put those in
  `EXEMPT_PATHS`.
* `manage.py explain_address` with their address says which list they are on. Let them in under *Watched addresses*, and
  [tell us](contributing.md#a-real-person-was-asked) if the list is ours.

## The box doesn't show up

* The browser's console says *Refused to load the script*: that's your
  [Content-Security-Policy](customising.md#content-security-policy).
* The box says the domain is wrong: add it to the widget where you made the keys.
* Your static files aren't served: the page is plain but still works.

## The app, a webhook or a feed stopped working

It opens an address with `GET` that isn't in [`EXEMPT_PATHS`](settings.md#exempt_paths).

## Every page of the cache in front of the site is a check page

It isn't: the check is sent with `no-store` and status 403. But a cache that ignores both will keep it. Tell it to heed
`Cache-Control`.

## What `manage.py check` says

| | |
| --- | --- |
| `scraper_check.E001` | a setting that doesn't exist |
| `scraper_check.E002` | the middleware must come after sessions and authentication |
| `scraper_check.E003` | a provider that doesn't exist |
| `scraper_check.E004` | something wrong with `LISTS_ON`, `LISTS_OFF` or `EXTRA_LISTS` |
| `scraper_check.E005` | not an address or a network |
| `scraper_check.E006` | `ADDRESS_HEADER` is written Django's way, `HTTP_X_REAL_IP` |
| `scraper_check.E007` | `scraper_check.urls` isn't in your `urls.py` |
| `scraper_check.E008` | a setting that must be a list is something else, such as `"/api/"` without its brackets |
| `scraper_check.E009` | an address in `ASK_STRAIGHT_TO`, `EXEMPT_PATHS` or `LEARN_PATHS` that doesn't start with a `/` |
| `scraper_check.W001` | no lists yet |
| `scraper_check.W002` | lists over 30 days old |
| `scraper_check.W003` | a cache that keeps nothing (with `--deploy`) |
| `scraper_check.W004` | `ONLY_WATCH` is still on (with `--deploy`) |
| `scraper_check.W005` | `LEARN` is on with SQLite: fine for a small site only |
| `scraper_check.W006` | `"/"` in `EXEMPT_PATHS`: every address begins with it, so nobody is asked |
| `scraper_check.W007` | `ASK_ABROAD` is on, but `HOME_COUNTRIES` is empty |
| `scraper_check.W008` | `CONTACT` isn't an email address, a phone number or a page |
| `scraper_check.I003` | the check page doesn't say how to reach you: set [`CONTACT`](settings.md#contact) (with `--deploy`) |
| `scraper_check.I002` | every worker counts for itself: fine with one worker (with `--deploy`) |
| `scraper_check.I001` | your database can carry [`LEARN`](learning.md), so it's recommended. Set it to `True` or `False` and this goes away |
