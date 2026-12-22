"""Remembering who passed the check, in their session."""
import secrets
import time

from . import rules
from .conf import conf

SESSION_KEY = "scraper_check_pass"


def passed(request):
    """What tells this visitor's pass from another's, or "" without one (or with one run out)."""
    held = request.session.get(SESSION_KEY)
    try:
        return str(held["id"]) if time.time() < float(held["until"]) else ""
    except (TypeError, KeyError, ValueError):
        return ""


def give_pass(request):
    request.session[SESSION_KEY] = {"id": secrets.token_hex(8), "until": time.time() + conf.PASS_HOURS * 3600}
    rules.gave_pass(request)
