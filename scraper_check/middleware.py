from . import rules, watch
from .views import page


class ScraperCheckMiddleware:
    """Asks rules.why about each request, and shows the check to the ones it names."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        reason = rules.why(request)
        if reason is None:
            return self.get_response(request)
        watch.tally(reason)
        return page(request, request.get_full_path())
