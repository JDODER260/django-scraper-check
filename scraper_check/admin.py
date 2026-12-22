from django.contrib import admin

from .models import CheckDay, WatchedAddress


@admin.register(WatchedAddress)
class WatchedAddressAdmin(admin.ModelAdmin):
    """What the traffic watcher caught. "Let in" = never asked; an address can be added by hand too."""
    list_display = ("network", "reason", "detail", "first_seen", "last_seen", "until", "let_in")
    list_filter = ("let_in", "reason")
    search_fields = ("network", "detail")
    readonly_fields = ("first_seen", "last_seen")
    actions = ["let_them_in"]

    @admin.action(description="Let these in: never ask them")
    def let_them_in(self, request, queryset):
        self.message_user(request, f"{queryset.update(let_in=True)} let in. It takes up to a minute.")


@admin.register(CheckDay)
class CheckDayAdmin(admin.ModelAdmin):
    """Many shown and hardly any passed is what it should look like: programs don't pass."""
    list_display = ("day", "why", "times")
    list_filter = ("what",)
    date_hierarchy = "day"

    @admin.display(description="What")
    def why(self, row):
        from .rules import WHY

        return WHY.get(row.what, "Passed the check" if row.what == "passed" else row.what)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
