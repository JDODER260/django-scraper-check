#!/usr/bin/env python
"""A little site to try the check on, with Turnstile's test keys (they always pass).

    python example/manage.py migrate
    python example/manage.py runserver

http://localhost:8000/          an ordinary page
http://localhost:8000/scraper/  the same page as a scraper gets it: the check
"""
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

if __name__ == "__main__":
    import os

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "example_settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)
