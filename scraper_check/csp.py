"""Letting the check's box through the site's Content-Security-Policy, on the check page only.

It happens by itself with Django's own policy (SECURE_CSP, Django 6.0 on) and with django-csp 4.
Anything else that writes the header can call with_check(policy) when request.asking_if_human.
"""
from django.conf import settings

from .providers import provider


def _values(value):
    if value in (None, False, True):
        return []
    return [value] if isinstance(value, str) else list(value)


def with_check(policy):
    """The same policy, with the provider's scripts and frames let in.

    A policy without script-src (or frame-src) goes by a broader one, so that is copied first:
    a script-src with nothing but the provider in it would shut the site's own scripts out.
    """
    changed = dict(policy)
    for name, broader in (("script-src", ("default-src",)), ("frame-src", ("child-src", "default-src"))):
        found = next((n for n in (name, *broader) if n in policy), None)
        if found is None:
            continue            # nothing is shut out, so there is nothing to let in
        kept = [v for v in _values(policy[found]) if v != "'none'"]
        changed[name] = [*kept, *(host for host in provider().hosts if host not in kept)]
    if "script-src-elem" in policy:
        kept = [v for v in _values(policy["script-src-elem"]) if v != "'none'"]
        changed["script-src-elem"] = [*kept, *provider().hosts]
    return changed


def open_for(response):
    """Tell Django's or django-csp's middleware to use the changed policy for this answer."""
    for setting, note in (("SECURE_CSP", "_csp_config"), ("SECURE_CSP_REPORT_ONLY", "_csp_ro_config")):
        if policy := getattr(settings, setting, None):
            setattr(response, note, with_check(policy))
    for setting, note in (("CONTENT_SECURITY_POLICY", "_csp_replace"),
                          ("CONTENT_SECURITY_POLICY_REPORT_ONLY", "_csp_replace_ro")):
        if policy := (getattr(settings, setting, None) or {}).get("DIRECTIVES"):
            changed = with_check(policy)
            setattr(response, note, {name: changed[name] for name in changed if changed[name] != policy.get(name)})
    return response


def nonce(request):
    """The page's nonce, for a policy that goes by them (django-csp's or Django's)."""
    found = getattr(request, "csp_nonce", None)
    if found is None:
        found = getattr(request, "_csp_nonce", None)
    return "" if found is None else str(found)
