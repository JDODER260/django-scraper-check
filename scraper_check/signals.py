"""For your own code: from scraper_check.signals import asked, passed

Both get `request` and `reason`: a key of scraper_check.rules.WHY, or "" when it isn't known.
"""
from django.dispatch import Signal

asked = Signal()
passed = Signal()
