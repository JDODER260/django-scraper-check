from django.contrib import admin
from django.http import HttpResponse, JsonResponse
from django.urls import include, path, re_path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("scraper_check.urls")),
    path("items/<slug:slug>/", lambda request, slug: HttpResponse("an item")),
    path("fixed/", lambda request, page: HttpResponse("a page"), {"page": "fixed"}),
    path("mail/<token>/", lambda request, token: HttpResponse("a private link")),
    path("data/<slug:slug>/", lambda request, slug: JsonResponse({})),
    path("gone/<slug:slug>/", lambda request, slug: HttpResponse("gone", status=404)),
    re_path(r"^.*$", lambda request: HttpResponse("the page")),
]
