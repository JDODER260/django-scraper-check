# Learning from your visits

The lists know the scrapers the world has seen. They can't know the one that found your site last night. Some
spread over a whole network and open **one page from each address**, so no single visit looks odd. Many visits together do.

```python title="settings.py"
SCRAPER_CHECK = {..., "LEARN": True}
```

```
python manage.py migrate
```

That is all. It then looks through the last days' visits every other minute, and what it finds gets the check page like
everything else here. Nobody is blocked.

## Should I turn it on?

| Your database | |
| --- | --- |
| PostgreSQL, MySQL, Oracle | **Yes, it's recommended** |
| SQLite, a small site | You can. A few thousand visits a day are nothing |
| SQLite, a busy site | Leave it off |

It is off by default because SQLite takes one write at a time: while the visits are written or cleaned up, everything else that
wants to write waits. `manage.py check` and *Is it working?* in the admin tell you which of these you are.

Measured on one desktop computer, with learning writing and looking without a pause. (On a site it rests: visits are written
every 30 seconds, and looked through every two to fifteen minutes.)

| | SQLite | PostgreSQL |
| --- | --- | --- |
| Looking for neighbours among 200,000 visits | 0.7 seconds | 0.1 seconds |
| The same among a million | 4.9 seconds | 0.7 seconds |
| Longest your site's own saves waited meanwhile, 200,000 visits | 0.6 seconds | 0.01 seconds |
| The same with a million | 3 seconds | 0.02 seconds |

The visitor doesn't wait for any of it: a page takes less than a tenth of a millisecond longer.

## What it looks for

* **Neighbours.** Three or more addresses next to each other (the same first three numbers), each going straight to a *different*
  single item, from nowhere: no link, no cookie, no page before it. All 256 get the check.
* **Many pages, never like a browser.** An address that opens 12 different pages in a day and never once brings a cookie back
  or comes from another page of yours. (6, if you have a `VISITOR_COOKIE`.)

**Left alone:** a network where anybody goes round your site or signed in, or where two people passed the check; everything the
lists know already; link previews; and what you let in by hand. A link that many people get and open is one page, so that is no
sign of anything either.

"A single item" is an address with a changing part in `urls.py`, like `shop/<slug>/`. If yours all go through one catch-all, as
in Wagtail, name them in [`LEARN_PATHS`](settings.md#learn_paths).

**What still gets by:** a scraper on home connections in unrelated places, each used once. Nothing tells such a visit from
somebody opening a link in a message, and a rule that tried would stop real people.

A find lasts `KEEP_DAYS` after the last visit. A network is dropped soon after somebody signs in there. All of them are under
**Watched addresses** in the admin.

## What is kept

Not every page view. Only what says something, and each of these once a day:

* a page opened from nowhere: the address, the time, the page's *pattern* in `urls.py` and a fingerprint that tells pages
  apart. The page's own address isn't kept, because it can hold a secret
* "somebody goes round the site from here", "signed in here", "passed the check here": the address and the time, not who

Visits go after `LEARN_DAYS` (7), the last two after 90 days. Mention it in your
[privacy policy](legal.md#words-for-your-privacy-policy). To delete all of it: `python manage.py learn_from_visits --forget`.

## Start with what you already have

Your web server has been writing visits down all along. Give it the log, and it knows on the first day what it would have
learned in a week:

```
python manage.py learn_from_visits --log /var/log/nginx/access.log* --dry-run
python manage.py learn_from_visits --log /var/log/nginx/access.log* --days 14
```

It reads the usual "combined" format of nginx and Apache, `.gz` files too. With `--dry-run` it only shows what it would find.
It works on any database, with `LEARN` on or off: the log is read into a database of its own in memory, so your site isn't held
up, and only the finds are kept.

!!! warning "Whose address is in the log?"
    Behind Cloudflare or a load balancer, many logs hold the *proxy's* address on every line. The command says so when it sees
    it. Have the log written with the visitor's own (in nginx, the `realip` module) before you use it.

## If nothing happens

* The visits are written by a thread beside the requests. uWSGI needs `enable-threads = true` for that.
* Where no thread may run at all, leave `LEARN` off and run `python manage.py learn_from_visits --log ...` from cron every night.
* Like the rest of the check it waits for the keys and the lists. With `ONLY_WATCH` it learns, and asks nobody.
