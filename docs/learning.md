# Learning from your visits

The lists know the scrapers the world has seen. They can't know the one that found your site last night. Some
spread over a whole network and open **one page from each address**, so no single visit looks odd. Many visits together do.
Others borrow people's home connections, and give themselves away by taking their cookie along.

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

The visitor doesn't wait for any of it: a page takes less than a tenth of a millisecond longer. The one thing done while they
wait is looking up [their cookie](#a-cookie-that-hops), once a minute for each visitor: about 1.5 thousandths of a second on
PostgreSQL, 4 on SQLite.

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

### A cookie that hops

Needs [`VISITOR_COOKIE`](settings.md#visitor_cookie). A program that borrows home connections uses each address once, so nothing
can be learned about the address. But many keep their cookie while they move on. The same cookie from **three unrelated networks
within 15 minutes** gets the check, on that very request and on any address it comes from next, for `KEEP_DAYS`.

* All worker processes share this through the database, so it works from the third connection on, whichever answers.
* It is the cookie that is asked. The addresses are left alone: they belong to people who don't know their connection is lent out.
* *Unrelated* is wide: another first number (`73.`, `98.`). A mobile company moves a phone about inside its own ranges, so
  that doesn't count. Nor do Wi-Fi and mobile data, IPv4 and IPv6 of one connection, or iCloud Private Relay.
* Passing the check or signing in ends it.
* A returning cookie counts as "somebody goes round the site" only from the second time on the same network. Otherwise a
  hopping cookie would make every network it touches look like people's.

Somebody whose VPN switches servers every few minutes is asked too, once.

??? note "If your cookie is set by a middleware above this one"
    Then the check can't see it being handed out, the first connection isn't counted, and it takes four instead of three. Tell it:

    ```python
    from scraper_check.hopping import gave_cookie

    response.set_cookie("visitor", value)
    gave_cookie(request, value)
    ```

**What still gets by:** a scraper on home connections in unrelated places that throws its cookie away each time. Nothing tells
such a visit from somebody opening a link in a message. If they all go to the same kind of page,
[`ASK_STRAIGHT_TO`](settings.md#ask_straight_to) stops them, and some people with them.

A find lasts `KEEP_DAYS` after the last visit. A network is dropped soon after somebody signs in there. All of them are under
**Watched addresses** in the admin.

## What is kept

Not every page view. Only what says something, and each of these once a day:

* a page opened from nowhere: the address, the time, the page's *pattern* in `urls.py` and a fingerprint that tells pages
  apart. The page's own address isn't kept, because it can hold a secret
* "somebody goes round the site from here", "signed in here", "passed the check here": the address and the time, not who. The
  first one has a fingerprint of the visitor cookie with it
* the networks a visitor cookie came from in the last day, and the cookies that hopped. The cookie itself is never kept, only a
  fingerprint made with your `SECRET_KEY`, which can't be turned back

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
If your site keeps its own page views, those are better: they know about cookies and sign-ins. See
[below](#from-your-own-page-views). It works on any database, with `LEARN` on or off: the log is read into a database of its own in memory, so your site isn't held
up, and only the finds are kept.

!!! warning "Whose address is in the log?"
    Behind Cloudflare or a load balancer, many logs hold the *proxy's* address on every line. The command says so when it sees
    it. Have the log written with the visitor's own (in nginx, the `realip` module) before you use it.

## Who would have been asked?

Before you switch a rule on, try it on the visits you already had. This saves nothing and asks nobody:

```
python manage.py try_rules --log /var/log/nginx/access.log* --days 14
python manage.py try_rules --from mysite.visits.past --days 30 --straight-to /shop/item/ --abroad
```

```
                                             Would be  By this     Signed          Looked
Rule                                            asked    alone         in  Passed   round
Rented server                                     500      400          0       1       2
One cookie on many connections (LEARN)             20       10          0       0       0
Straight to a page (ASK_STRAIGHT_TO)              100       25          0       0       1
Any rule                                          600                   0       1       3
```

Each rule is tried by itself, over the visits in the order they came, knowing only what came before. *By this alone* is what you
would lose without it. The last three columns are visitors who look like **real people**: they signed in, passed a check, or
opened three pages one from another. A rule with many of those isn't for your site. Somebody who opens one link and leaves shows
no sign, and looks the same as a program, so read a zero as "no sign of a person", not as "nobody".

`--straight-to` and `--abroad` try those two without changing your settings. What nobody wrote down can't be tried: a log holds
no cookies, sign-ins or passes, and nothing holds the headers a browser sent.

### From your own page views

If your site keeps its visits in a table, write a function that yields them, and name it with `--from`. `learn_from_visits` takes
it too:

```python title="mysite/visits.py"
from scraper_check.past import PastVisit

def past():
    for view in PageView.objects.order_by("at").iterator():
        yield PastVisit(at=view.at, address=view.ip, path=view.path, referer=view.referrer, agent=view.user_agent,
                        cookie=view.cookie_brought, given=view.cookie_given,
                        signed_in=view.user_id is not None, passed=view.passed_the_check, status=view.status)
```

`cookie` is the visitor cookie the request *brought* (`""` for none), `given` the one it was handed on a first visit. Leave both
out if you don't know, and only the rules that need them stay at nothing. Leave out what isn't a page.

It all goes through memory: 200,000 visits took a minute and up to 0.7 gigabytes. Run it on another computer with a copy, not on
a small server.

## If nothing happens

* The visits are written by a thread beside the requests. uWSGI needs `enable-threads = true` for that.
* Where no thread may run at all, leave `LEARN` off and run `python manage.py learn_from_visits --log ...` from cron every night.
* Like the rest of the check it waits for the keys and the lists. With `ONLY_WATCH` it learns, and asks nobody.
