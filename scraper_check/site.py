"""What the check needs to know about the site it is on, from the settings."""
from django.conf import settings
from django.urls import NoReverseMatch, reverse
from django.utils.module_loading import import_string

from .conf import conf

NOT_PAGES = ("/robots.txt", "/favicon", "/.well-known/")


def is_authenticated(request):
    """The usual answer to "is this somebody signed in?" """
    user = getattr(request, "user", None)
    return user is not None and user.is_authenticated


def signed_in(request):
    return import_string(conf.SIGNED_IN)(request)


def _files():
    # A bare "/" would exempt the whole site. An address on another host never comes here.
    return [url for url in (settings.STATIC_URL, settings.MEDIA_URL) if url and url.startswith("/") and url != "/"]


def skipped(path):
    """Whether this address isn't a page somebody opens."""
    if path.startswith((*NOT_PAGES, *_files(), *conf.EXEMPT_PATHS)):
        return True
    if path.startswith("/sitemap") and path.endswith((".xml", ".xml.gz", ".txt")):     # not /sitemaps/.env
        return True
    try:
        return path == reverse("scraper_check:human")
    except NoReverseMatch:
        return False
