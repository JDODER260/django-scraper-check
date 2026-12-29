# The visitor's address

This is the one thing to get right. With a wrong address every visitor looks like the same one, or like your own server,
and then **nobody is asked and nothing tells you**. So look at it: the admin's *Is it working?* page shows the address it
sees you at. It must be your own internet address.

=== "nginx on the same server"

    ```nginx
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
    ```

    ```python
    SCRAPER_CHECK = {"ADDRESS_HEADER": "HTTP_X_REAL_IP", ...}
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    ```

=== "Cloudflare, then nginx"

    The same as nginx. When the connection really comes from Cloudflare, `CF-Connecting-IP` is used. From
    anywhere else that header is made up, and ignored.

    **Not behind Cloudflare?** Set `"BEHIND_CLOUDFLARE": False`. Programs can run on Cloudflare's servers too, and might then
    say in that header that they are somebody else.

=== "A platform or a load balancer"

    Heroku, Render, Fly, Railway, an AWS or Google load balancer:

    ```python
    SCRAPER_CHECK = {"ADDRESS_HEADER": "HTTP_X_FORWARDED_FOR", ...}
    ```

    If the balancer reaches your site from a *public* address, say so, or it is taken for the visitor:

    ```python
    "TRUSTED_PROXIES": ["35.191.0.0/16", "130.211.0.0/22"],     # Google's load balancers, for example
    ```

=== "Another CDN"

    Put the addresses its servers use in `TRUSTED_PROXIES`, and the header it names the visitor in in
    `ADDRESS_HEADER` (`"HTTP_FASTLY_CLIENT_IP"`, say).

=== "No proxy"

    Leave `ADDRESS_HEADER` empty.

## How it is worked out

1. Who connected? (Nobody named: your server listens on a socket file, where only your own proxy gets in, so go on to 2. If
   programs can reach that server past your proxy, they can type the header themselves.) If that isn't this server, a private network or one of `TRUSTED_PROXIES`, it is the visitor. Headers
   are ignored, because anybody can type them.
2. Otherwise the header is read **from the right**, past your own proxies, to the first address that isn't one of them.
   Anything further left is only what the visitor typed.
3. If that is Cloudflare's address (and `BEHIND_CLOUDFLARE` is on), `CF-Connecting-IP` says who the visitor is. If it says one of Cloudflare's own, that is
   a program running there, and it is asked.

## Secure connections

Programs that borrow a browser's name are noticed over https only, because browsers send the headers that give them away
only there. If Django thinks your https site is plain http, set
[`SECURE_PROXY_SSL_HEADER`](https://docs.djangoproject.com/en/stable/ref/settings/#secure-proxy-ssl-header). The admin page
tells you.
