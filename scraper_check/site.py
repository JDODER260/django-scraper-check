"""What the check needs to know about the site it is on, from the settings."""
import re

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


def contact():
    """CONTACT as {"href", "text"}, or None. The text is empty for a page: the template has words for that."""
    said = str(conf.CONTACT or "").strip()
    if re.fullmatch(r"/(?!/)\S*|https?://\S+", said):
        return {"href": said, "text": ""}
    plain = re.sub(r"^(mailto|tel):", "", said)
    if re.fullmatch(r"[^@\s/:?]+@[^@\s/:?]+", plain):
        return {"href": f"mailto:{plain}", "text": plain}
    if re.fullmatch(r"\+?[\d\s().-]{5,}", plain):
        return {"href": "tel:" + re.sub(r"[^\d+]", "", plain), "text": plain}
    return None


def skipped(path):
    """Whether this address isn't a page somebody opens, or is the one for who can't do the check."""
    if path.startswith((*NOT_PAGES, *_files(), *conf.EXEMPT_PATHS)):
        return True
    if conf.CONTACT and path == re.split(r"[?#]", str(conf.CONTACT))[0]:
        return True
    if path.startswith("/sitemap") and path.endswith((".xml", ".xml.gz", ".txt")):     # not /sitemaps/.env
        return True
    try:
        return path == reverse("scraper_check:human")
    except NoReverseMatch:
        return False
