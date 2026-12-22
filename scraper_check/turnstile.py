"""Asking Cloudflare whether a check was passed."""
import json
import logging
import urllib.parse
import urllib.request

from .conf import conf

log = logging.getLogger(__name__)

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def verify(request):
    """True if Cloudflare says so, or can't be asked: a person must always be able to go on.

    The visitor's address isn't sent along. Cloudflare doesn't need it.
    """
    token = request.POST.get("cf-turnstile-response", "")
    if not token or len(token) > 2048:
        return False
    sent = urllib.parse.urlencode({"secret": conf.TURNSTILE_SECRET_KEY, "response": token}).encode()
    try:
        with urllib.request.urlopen(VERIFY_URL, sent, timeout=5) as answer:     # noqa: S310 - fixed https address
            answer = json.load(answer)
    except (OSError, ValueError):
        log.warning("Cloudflare could not check a visitor; letting them through", exc_info=True)
        return True
    if answer.get("success"):
        return True
    codes = answer.get("error-codes") or []
    if any("secret" in code for code in codes):
        log.error("The Turnstile secret key is wrong: %s", codes)
        return True
    return False
