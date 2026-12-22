"""Showing the "Are you human?" page, and sending whoever passes it on."""
from django.shortcuts import redirect, render
from django.utils.cache import add_never_cache_headers
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from . import passes, rules, turnstile
from .conf import conf


def page(request, next_url, error="", status=403):
    """The check itself. 403 so no search engine or cache keeps it as the page that was asked for."""
    request.asking_if_human = True          # for a site whose content policy must let Cloudflare's box in
    response = render(request, conf.TEMPLATE, {
        "next": next_url, "error": error, "site_key": conf.TURNSTILE_SITE_KEY}, status=status)
    response["X-Robots-Tag"] = "noindex, nofollow"
    add_never_cache_headers(response)
    response._has_been_logged = True        # it isn't an error, so Django needn't log it as one
    return response


@require_http_methods(["GET", "HEAD", "POST"])
def human(request):
    """The check's own address: the form posts here, and passing goes on to the page they wanted."""
    next_url = request.POST.get("next") or request.GET.get("next") or "/"
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        next_url = "/"
    if not rules.is_on():
        return redirect(next_url)
    if request.method != "POST":
        return page(request, next_url, status=200)
    if not turnstile.verify(request):
        return page(request, next_url, _("The check didn't finish. Wait for the green tick, then press the button again."))
    passes.give_pass(request)
    return redirect(next_url)
