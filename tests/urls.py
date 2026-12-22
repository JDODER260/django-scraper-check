from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path, re_path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("scraper_check.urls")),
    re_path(r"^.*$", lambda request: HttpResponse("the page")),
]
