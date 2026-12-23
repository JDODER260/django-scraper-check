from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse
from django.urls import path
from django.utils.translation import gettext as _

from . import addresses, status
from .models import CheckDay, CookiePlace, HoppingCookie, LastLook, Visit, WatchedAddress


@admin.register(WatchedAddress)
class WatchedAddressAdmin(admin.ModelAdmin):
    """What the traffic watcher caught. "Let in" = never asked; an address can be added by hand too."""
    change_list_template = "admin/scraper_check/change_list.html"
    list_display = ("network", "reason", "detail", "first_seen", "last_seen", "until", "let_in")
    list_filter = ("let_in", "reason")
    search_fields = ("network", "detail")
    readonly_fields = ("first_seen", "last_seen")
    actions = ["let_them_in"]

    def let_them_in(self, request, queryset):
        self.message_user(request, f"{queryset.update(let_in=True)} let in. It takes up to a minute.")

    let_them_in.short_description = "Let these in: never ask them"

    def get_urls(self):
        return [path("status/", self.admin_site.admin_view(self.status), name="scraper_check_status"), *super().get_urls()]

    def status(self, request):
        """Whether it is set up right, as this very request shows it, and which rules stop real people."""
        if not self.has_view_permission(request):
            raise PermissionDenied
        asked_for = request.POST.get("address", "").strip()[:60]
        address = addresses.parse(asked_for)
        return TemplateResponse(request, "admin/scraper_check/status.html", {
            **self.admin_site.each_context(request), "title": _("Is the scraper check working?"),
            "rows": [*status.switches(), *status.about(request)], "reasons": status.reasons(), "days": status.DAYS,
            "asked_for": asked_for, "verdict": status.judge(address) if address else None})


@admin.register(CheckDay)
class CheckDayAdmin(admin.ModelAdmin):
    """Many shown and hardly any passed is what it should look like: programs don't pass."""
    change_list_template = "admin/scraper_check/change_list.html"
    list_display = ("day", "why", "times")
    list_filter = ("what",)
    date_hierarchy = "day"

    def why(self, row):
        from .rules import WHY

        if row.what.startswith("ok-"):
            return f"Passed, asked for: {WHY.get(row.what[3:], row.what[3:])}"
        return WHY.get(row.what, "Passed the check" if row.what == "passed" else row.what)

    why.short_description = "What"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Visit)
class VisitAdmin(ReadOnly):
    """What LEARN goes by. Deleted by itself after LEARN_DAYS."""
    list_display = ("at", "address", "kind", "route")
    list_filter = ("kind",)
    search_fields = ("address", "network")
    show_full_result_count = False


@admin.register(HoppingCookie)
class HoppingCookieAdmin(ReadOnly):
    """Delete one to stop asking it."""
    list_display = ("who", "found", "last_seen", "until")


@admin.register(CookiePlace)
class CookiePlaceAdmin(ReadOnly):
    list_display = ("who", "network", "at")
    search_fields = ("who", "network")
    show_full_result_count = False


@admin.register(LastLook)
class LastLookAdmin(ReadOnly):
    list_display = ("looked_at", "wide_at")
