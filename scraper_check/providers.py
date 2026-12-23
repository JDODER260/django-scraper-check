"""Who draws the check, and asking them whether it was passed.

The three work alike: a script draws a box in a <div>, the form then carries a token, and the
server asks "was this token good?" with the secret key.
"""
import json
import logging
import urllib.parse
import urllib.request
from typing import NamedTuple

from .conf import conf

log = logging.getLogger(__name__)


class Provider(NamedTuple):
    script: str
    css_class: str
    field: str
    verify_url: str
    hosts: tuple        # what a Content-Security-Policy must allow, for scripts and frames


PROVIDERS = {
    "turnstile": Provider(
        "https://challenges.cloudflare.com/turnstile/v0/api.js", "cf-turnstile", "cf-turnstile-response",
        "https://challenges.cloudflare.com/turnstile/v0/siteverify", ("https://challenges.cloudflare.com",)),
    "hcaptcha": Provider(
        "https://js.hcaptcha.com/1/api.js", "h-captcha", "h-captcha-response",
        "https://api.hcaptcha.com/siteverify", ("https://hcaptcha.com", "https://*.hcaptcha.com")),
    "recaptcha": Provider(
        "https://www.google.com/recaptcha/api.js", "g-recaptcha", "g-recaptcha-response",
        "https://www.google.com/recaptcha/api/siteverify",
        ("https://www.google.com/recaptcha/", "https://www.gstatic.com/recaptcha/")),
}


def provider():
    return PROVIDERS[conf.PROVIDER]


def verify(request):
    """True if the provider says so, or can't be asked: a person must always be able to go on.

    The visitor's address isn't sent along. None of them needs it.
    """
    who = provider()
    token = request.POST.get(who.field, "")
    if not token or len(token) > 8192:
        return False
    sent = urllib.parse.urlencode({"secret": conf.SECRET_KEY, "response": token}).encode()
    try:
        with urllib.request.urlopen(who.verify_url, sent, timeout=5) as answer:     # noqa: S310 - fixed https addresses
            answer = json.load(answer)
    except (OSError, ValueError):
        log.warning("%s could not check a visitor; letting them through", conf.PROVIDER, exc_info=True)
        return True
    if answer.get("success"):
        return True
    codes = answer.get("error-codes") or []
    if any("secret" in code for code in codes):
        log.error("SCRAPER_CHECK['SECRET_KEY'] is wrong: %s", codes)
        return True
    return False
