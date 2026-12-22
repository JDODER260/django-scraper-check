from django.apps import AppConfig


class ScraperCheckConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "scraper_check"
    verbose_name = "Scraper check"

    def ready(self):
        from . import checks  # noqa: F401 - registers them
