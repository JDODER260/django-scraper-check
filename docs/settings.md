# Every setting

All of them go in one dictionary, and all of them have a default:

```python
SCRAPER_CHECK = {"SITE_KEY": "...", "SECRET_KEY": "...", "LISTS_FILE": "..."}
```

`manage.py check` tells you about a misspelled one.

## The check

### `ENABLED`
Default `True`. The off switch.

### `PROVIDER`
Default `"turnstile"`. Who draws the box: `"turnstile"` (Cloudflare), `"hcaptcha"` or `"recaptcha"` (Google, version 2, the
box to tick).

### `SITE_KEY`
Default `""`. The provider's public key for your domain. Without both keys, nobody is asked.

### `SECRET_KEY`
Default `""`. Its secret key. Keep it out of git.

### `PASS_HOURS`
Default `12`. How long passing counts.

### `ONLY_WATCH`
Default `False`. `True` counts and logs who would be asked, and asks nobody. For trying it out.

### `TEMPLATE`
Default `"scraper_check/human.html"`. [Your own page](customising.md#your-own-page).

### `CONTACT`
Default `""`. How to reach you, for somebody who can't do the check: an email address, a phone number, or a page such as
`"/contact/"`. The check page then says *Can't do this check?* with a link. A page of your own site named here is never asked.
**Set it**: [some people can't get past any check](legal.md#people-who-cant-do-the-check).

## Who the visitor is

### `ADDRESS_HEADER`
Default `""`. The header your proxy writes the visitor's address in, the way Django names it: `"HTTP_X_REAL_IP"` or
`"HTTP_X_FORWARDED_FOR"`. [Read this first](proxies.md).

### `TRUSTED_PROXIES`
Default `[]`. Addresses or networks of proxies of yours that reach the site from a public address. Private ones are known
already.

### `BEHIND_CLOUDFLARE`
Default `True`: a connection from Cloudflare is a visitor of theirs, whom they name in `CF-Connecting-IP`. `False`, if your site
isn't behind Cloudflare: whoever comes from there is a program on its servers, and is asked.

### `SIGNED_IN`
Default `"scraper_check.site.is_authenticated"`. The dotted path of a function that takes the request and says whether this
is somebody signed in, if your site doesn't use Django's own accounts.

### `VISITOR_COOKIE`
Default `""`. A cookie **every** visitor gets on their first page, if your site has one. Who never brings it back is a
program. Leave it empty if only some visitors get it: the others would be asked.

Its value has to be different for every visitor and at least 16 characters long, like a random id. Then
[`LEARN`](learning.md#a-cookie-that-hops) also notices one cookie on many connections. A cookie that says `yes` is only good for
the first. Hand it out with your real pages, not with the check page.

## Who is asked

### `ALLOW_IPS`
Default `[]`. Addresses or networks that are never asked: the office, your own server's public address.

### `ASK_IPS`
Default `[]`. Addresses or networks that are always asked.

### `ALLOW_NAMES`
Default `[]`. Parts of a User-Agent that are never asked, for a monitor or a partner without fixed addresses. Anybody can
type a name, so pick one nobody would guess.

### `ASK_NAMES`
Default `[]`. Parts of a User-Agent that are always asked, besides the ones the package knows.

### `EXEMPT_PATHS`
Default `[]`. Beginnings of addresses that are never asked: `["/api/", "/webhooks/", "/feed/"]`. Not `"/"`: everything begins
with that.

### `ASK_ABROAD`
Default `False`. `True` also asks everybody from outside `HOME_COUNTRIES`. For a business that only serves one country.
[Think of the law](legal.md#asking-by-country) before you do.

### `HOME_COUNTRIES`
Default `["US"]`. Two-letter codes. Run `update_address_lists` after changing it. `[]` if you don't need it: the lists
of countries are then not downloaded.

### `ASK_STRAIGHT_TO`
Default `[]`. Beginnings of addresses where a visitor is asked at once if they come from nowhere: no page before it, and no
cookie of yours (`VISITOR_COOKIE`, or any at all if you haven't named one). `["/shop/item/", "/search/"]`

Scrapers go through a list of addresses, so they open your deepest pages first. People mostly come in through the front page,
a search engine or a link on another site, and none of those are asked.

!!! warning "This can ask real people"
    Somebody who opens a link from an email, a message, a PDF or a bookmark comes from nowhere too. They get the check once,
    and go on. Leave out pages whose links you send around yourself, and
    [count first](learning.md#who-would-have-been-asked): `manage.py try_rules --from ... --straight-to /shop/item/`

### `PAGES_A_MINUTE`
Default `60`. Different pages one visitor may open in a minute. A page that reloads itself doesn't count up.

### `PAGES_AN_HOUR`
Default `600`. The same for an hour.

## The lists

### `LISTS_FILE`
Default `""`. Where the lists are saved. The site must be able to read it, and to write it with `AUTO_UPDATE`. Without that
file, nobody is asked.

### `AUTO_UPDATE`
Default `False`. `True`: a running site downloads new lists by itself once they are `UPDATE_DAYS` old.
[More](updating.md).

### `UPDATE_DAYS`
Default `7`.

### `UPDATE_NAMES`
Default `False`. `True`: the update also fetches the newest names of scrapers and hosting companies from this project's
GitHub page. [What that means](updating.md#newer-names).

### `LISTS_OFF`
Default `[]`. Lists to leave out, by their names on [this page](lists.md).

### `LISTS_ON`
Default `[]`. Lists to add from the ones that are off. Read their terms first.

### `EXTRA_LISTS`
Default `{}`. [Lists of your own](lists.md#your-own-lists).

## Learning from visits

[What it does](learning.md).

### `LEARN`
Default `False`. `True`: also find scrapers in the site's own visits, and (with `VISITOR_COOKIE`) one cookie on many
connections. Recommended with PostgreSQL, MySQL and Oracle, not with
SQLite on a busy site. Run `migrate` first. With `VISITOR_COOKIE`, each new visitor means a row in the database.

### `LEARN_DAYS`
Default `7`. How many days of visits are kept and looked through.

### `LEARN_PATHS`
Default `[]`. Beginnings of the addresses that show one thing: `["/shop/item/", "/articles/"]`. Empty: every address with a
changing part in `urls.py` (`shop/<slug>/`), except the ones whose part looks like a private link (`<token>`, `<uidb64>`, a
UUID). Set it if your pages all go through one catch-all address, as in Wagtail or flatpages.

## Keeping count

### `CACHE`
Default `"default"`. Which of `CACHES` to count in. Django's in-memory cache holds 300 entries, so if your log-in limits
live there too, give the counters one of their own, and a flood of visitors can't push the rest out:

```python
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "scrapers": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "scrapers",
                 "OPTIONS": {"MAX_ENTRIES": 20000}},
}
SCRAPER_CHECK = {"CACHE": "scrapers", ...}
```

Each worker process counts for itself in an in-memory cache. With
three workers, 60 pages a minute is really about 180, and a program without cookies is noticed later. For exact limits use a
cache they share: Redis, Memcached, or Django's file or database cache.

Every different page an address opens is one entry for an hour, so a flood of visitors fills the cache: another reason to
give it one of its own, with a limit.

### `KEEP_DAYS`
Default `30`. How long an address the traffic watcher caught is kept after it was last seen.
