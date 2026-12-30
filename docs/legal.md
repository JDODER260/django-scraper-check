# Privacy and the law

!!! warning "This isn't legal advice"
    It is what we know and how the package is built. The laws depend on where you and your visitors are. For anything that
    matters, ask a lawyer.

## The lists' terms

What is on by default is in the public domain, under MIT, or published by the company itself so that others can tell its
addresses apart. That last kind mostly has no licence beside it: it is made for this, but check the company's own terms if it
matters to you. What has conditions is off until you switch it on, and then keeping to them is up to you. [All of them, with their
terms](lists.md).

* Don't put the downloaded file in a public repository, and don't sell it. Using a list and handing it on are different
  things.
* Names in the lists are the names of companies and programs, used only to say who they are. This project has nothing to do
  with Cloudflare, Google, hCaptcha or anybody else named in it.

## What is kept about visitors

In many places an internet address counts as personal data. This is all there is:

| What | Where | How long |
| --- | --- | --- |
| Counters of pages opened, by address | your cache | up to a day |
| "Somebody signed in here", by address, not who | your cache | `KEEP_DAYS` |
| "Somebody passed here", by address, not who | your cache | `PASS_HOURS` |
| Watched addresses, with the hidden file they asked for or the pattern of their last page in `urls.py` | your database | `KEEP_DAYS` after last seen |
| With [`LEARN`](learning.md): visits that say something, with the address and the pattern of the page in `urls.py`, never the page's own address or the browser | your database | `LEARN_DAYS` |
| With `LEARN` and `VISITOR_COOKIE`: a keyed fingerprint of the visitor cookie, with the networks it came from. A cookie that came from too many at once is remembered longer | your database | 1 day; `KEEP_DAYS` |
| With `LEARN`: "somebody signed in here" or "passed here", by address, not who | your database | 90 days |
| That somebody passed | their own session | `PASS_HOURS`, then ignored |
| Daily numbers, without addresses | your database | a year |

No address is sent to anybody to look it up, and none is sent to the provider by your server. But the box on the check page
comes from Cloudflare, hCaptcha or Google, so whoever is asked connects to them, and they see that visitor's address and
browser.

### When somebody asks what you have about them, or wants it gone

```
python manage.py kept_about 203.0.113.9                 # shows it all
python manage.py kept_about 203.0.113.9 --delete        # and takes it away
```

With `--cookie` and the value of their `VISITOR_COOKIE` it finds the fingerprint too. Be sure that the address is theirs: many
people can share one. Your web server's own log isn't part of this.

### Cookies

The pass sets Django's session cookie. It is there to protect the site, which most cookie laws treat as strictly necessary.
Google's reCAPTCHA goes further with cookies than the other two, and has been the subject of complaints in the EU. Turnstile or
hCaptcha is the easier choice there.

## Words for your privacy policy

Change them to fit:

> **Keeping automated copying off this site.** We compare visitors' internet addresses with lists of servers, VPNs and
> automated programs. The comparison happens on our own server. If yours is on one, or if it opens a great many pages, we show a
> short check before the page. The check is provided by Cloudflare (Turnstile), which then receives your internet address and
> information about your browser; see Cloudflare's privacy policy. We keep addresses that behave like automated programs for
> 30 days. *(With `LEARN`:)* To recognise them we keep a short record of visits for 7 days, and for 90 days that somebody
> signed in or passed the check from an address, without saying who. *(With `VISITOR_COOKIE`:)* We also keep, for a day, a scrambled form
> of the cookie our site gives you and the networks it came from, to notice one program using many connections. We do this to protect the site, which is our legitimate interest. No address is shut out because of it. If the check
> doesn't work for you, contact us and we'll help you another way.

Turnstile and the others have terms of their own, which you agree to when you make the keys. If you make an *invisible*
Turnstile widget, Cloudflare requires you to link its
[Turnstile privacy addendum](https://www.cloudflare.com/turnstile-privacy-policy/) in your privacy policy. It's a good idea with
the others too.

*Legitimate interest* doesn't come by itself. Under the GDPR you weigh your reason against your visitors' privacy, and write down
how you came out. `LEARN` with `VISITOR_COOKIE` follows a cookie from network to network, so think that one through first.

## Asking by country

`ASK_ABROAD` is off by default. It doesn't turn anybody away, and it shouldn't be used to: the EU, for one, has rules against
shutting out customers from its other countries. Put all the countries you sell to in `HOME_COUNTRIES`.

## People who can't do the check

A check can stop somebody who is blind or uses an old browser. Turnstile usually needs only a tick, or nothing. But
without JavaScript or cookies nobody gets past it, and in many places a site must work for people with a disability (the ADA in
the USA, the EAA in the EU). So set [`CONTACT`](settings.md#contact): the page then says how to reach you. And let people in by hand when they ask (*Watched addresses > let in*).

## No warranty

The package is under the [MIT licence](https://github.com/JDODER260/django-scraper-check/blob/main/LICENSE): use it for
anything, at your own risk. It can ask a person for nothing, and it can miss a scraper. Keeping to the law on your site is up to
you, and the authors aren't liable for what comes of using it: [Use at your own risk](disclaimer.md).

What it uses of others is in
[THIRD_PARTY_NOTICES](https://github.com/JDODER260/django-scraper-check/blob/main/THIRD_PARTY_NOTICES.md).
