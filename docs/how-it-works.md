# Who is asked, and who isn't

## Asked

| Reason | What it means |
| --- | --- |
| Says it's a scraper | GPTBot, ClaudeBot, Bytespider, Ahrefs, headless Chrome and others, by the name they give |
| Known scraper | the addresses AI companies' crawlers publish, and addresses that programs were seen using lately, borrowed home connections too |
| Rented server | AWS, Google Cloud, Azure, Oracle, DigitalOcean, OVH, Hetzner and about 2,700 more networks of hosting companies |
| A program on Cloudflare's servers | Cloudflare names one of its own addresses as the visitor |
| VPN or Tor | VPN companies' networks and Tor exits |
| Not a real browser | a browser's name without the headers that browser always sends |
| One cookie on many connections | the same visitor cookie from three unrelated networks within 15 minutes ([`LEARN`](learning.md#a-cookie-that-hops)) |
| Straight to a page, from nowhere | only for the addresses you name in [`ASK_STRAIGHT_TO`](settings.md#ask_straight_to) |
| Too many pages at once | more than 60 different pages a minute, or 600 an hour |
| Found by the traffic watcher | asked for `/.env`, `/wp-login.php` and the like, or never keeps a cookie, or was found in your site's own visits ([`LEARN`](learning.md)) |
| From another country | only if you switch it on |

## Never asked

* anything that isn't a `GET` or `HEAD`: forms, APIs, webhooks
* static files, media, `robots.txt`, the sitemap, the favicon, `/.well-known/`, and everything in `EXEMPT_PATHS`
* people signed in
* search engines' own crawlers (Google, Bing, Apple, DuckDuckGo) and uptime monitors (UptimeRobot, Pingdom, StatusCake),
  **by address**: borrowing their names doesn't help a program. It is judged like everybody else, so from a rented server it is
  asked, and from an ordinary home connection it isn't until something else gives it away
* your own server and private networks, and everything in `ALLOW_IPS`
* whoever passed the check in the last 12 hours, unless they open too many pages again
* anybody whose address can't be told for sure

Apple's Private Relay and Cloudflare's WARP carry ordinary people, so they aren't counted as rented servers or VPNs. If you want
more VPNs asked, the relay and much of WARP too, switch on the [X4BNet VPN list](lists.md#off-until-you-ask-for-them).

### Link previews and other search engines

The previews that chat programs and social networks make, and smaller search engines, say honestly who they are. So they are never asked
for missing a browser's headers, for keeping no cookies, or for going straight to a page. But a name is no proof: a scraper
can call itself `Slackbot` too. So **one that comes from a rented server is asked like everybody there**, and its preview then stays
empty. Two ways to change that:

* by address, if the company publishes them. This is the safe one: an [extra list](lists.md#your-own-lists) with the group `search`
* by name: `"ALLOW_NAMES": ["Slackbot", "Discordbot"]`. Every program that types that name gets in too, so name only the ones you need

## What happens then

The visitor gets a small page with a box to tick, in place of the one they asked for (status 403 and `noindex`, so no search
engine keeps it). They tick it and land on the page they wanted. That is kept in their session for `PASS_HOURS`.

For a visitor who isn't asked, all this costs well under a millisecond: the lists are packed numbers in memory, shared by
nobody and looked up by halving.

## When something breaks, people get in

This is on purpose: a check that is down must not take your site with it. No keys, no lists, a cache that is down, a provider
that doesn't answer, a wrong `SECRET_KEY`: each time the page is shown, or whoever presses the button goes on. The log says so, and so does
the admin's *Is it working?* page for the keys and lists. So this keeps copying down. It is no lock: never put it in place of a password.

Use **a pair of keys for each site**. With one pair for several, an answer given on one of them is good on the others.

## The traffic watcher

* **Hidden files.** Nobody's browser asks for `/.env`, or for `/wp-login.php` on a Django site. Once is enough.
* **Never keeps a cookie.** If you name a cookie every visitor gets (`VISITOR_COOKIE`), an address that opens six or more
  pages in a day and hardly ever brings it back is a program.

* **Your own visits.** With [`LEARN`](learning.md) it also finds scrapers that spread over neighbouring addresses.

What it finds is asked until 30 days after it was last seen. An address isn't watched for `KEEP_DAYS` after somebody signed in
there, or for `PASS_HOURS` after somebody passed the check: a program can pay to have that done. Finds are in the admin, where you can let one in for good.
