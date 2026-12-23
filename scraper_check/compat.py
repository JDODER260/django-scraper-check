"""What the oldest Django versions don't have yet."""
import enum

import django
from django.db import models

try:
    from django.utils.http import url_has_allowed_host_and_scheme
except ImportError:         # before Django 3.0
    from django.utils.http import is_safe_url as url_has_allowed_host_and_scheme  # noqa: F401

try:
    TextChoices, IntegerChoices = models.TextChoices, models.IntegerChoices
except AttributeError:      # before Django 3.0
    class _WithChoices(enum.EnumMeta):
        @property
        def choices(cls):
            return [(member.value, member.label) for member in cls]

    class TextChoices(str, enum.Enum, metaclass=_WithChoices):
        def __new__(cls, value, label):
            member = str.__new__(cls, value)
            member._value_, member.label = value, label
            return member

        def __str__(self):
            return self.value

    class IntegerChoices(int, enum.Enum, metaclass=_WithChoices):
        def __new__(cls, value, label):
            member = int.__new__(cls, value)
            member._value_, member.label = value, label
            return member

        def __str__(self):
            return str(self.value)


AT_ONCE = 1000 if django.VERSION >= (3, 1) else 100       # rows written in one go: older ones ask SQLite for more than it can take


def record_number():
    """The `id` the migrations make. Named in every model, since DEFAULT_AUTO_FIELD came with Django 3.2."""
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def from_the_address(match):
    """What the page's address held for urls.py, without what a path() always passes along."""
    if hasattr(match, "captured_kwargs"):       # Django 4.1 on
        return match.captured_kwargs
    return {name: value for name, value in match.kwargs.items() if f"<{name}>" in match.route or f":{name}>" in match.route}
