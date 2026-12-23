from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path

from scraper_check.testing import SCRAPER


def pretend(get_response):
    """Whoever opens /scraper/ comes from a scraper's address, as a proxy would say it."""
    def middleware(request):
        if request.path.startswith("/scraper/"):
            request.META["HTTP_X_REAL_IP"] = SCRAPER
        return get_response(request)

    return middleware


def page(request):
    return HttpResponse('<h1>The page</h1><p><a href="/">As yourself</a> | <a href="/scraper/">As a scraper</a> | '
                        '<a href="/admin/scraper_check/watchedaddress/status/">Is it working?</a></p>')


urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("scraper_check.urls")),
    path("", page),
    path("scraper/", page),
]
