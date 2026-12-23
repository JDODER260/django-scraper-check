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


def _ask(token):
    sent = urllib.parse.urlencode({"secret": conf.SECRET_KEY, "response": token}).encode()
    with urllib.request.urlopen(provider().verify_url, sent, timeout=5) as answer:      # noqa: S310 - fixed https addresses
        return json.load(answer)


def _bad_secret(answer):
    return any("secret" in code for code in answer.get("error-codes") or [])


def secret_is_wrong():
    """Asks the provider, with a token that is no good either way. None if it can't be asked."""
    try:
        return _bad_secret(_ask("just-looking"))
    except (OSError, ValueError):
        return None


def verify(request):
    """True if the provider says so, or can't be asked: a person must always be able to go on.

    The visitor's address isn't sent along. None of them needs it.
    """
    who = provider()
    token = request.POST.get(who.field, "")
    if not token or len(token) > 8192:
        return False
    try:
        answer = _ask(token)
    except (OSError, ValueError):
        log.warning("%s could not check a visitor; letting them through", conf.PROVIDER, exc_info=True)
        return True
    if answer.get("success"):
        return True
    if _bad_secret(answer):
        log.error("SCRAPER_CHECK['SECRET_KEY'] is wrong, so everybody who answers the check gets through: %s", answer["error-codes"])
        return True
    return False
