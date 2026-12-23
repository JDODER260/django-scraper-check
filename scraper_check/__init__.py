"""An "Are you human?" page for scrapers. Never a block."""

__version__ = "0.3.3"

import django  # noqa: E402

if django.VERSION < (3, 2):         # later ones find it by themselves
    default_app_config = "scraper_check.apps.ScraperCheckConfig"
