"""Stands in for django-csp 3, which goes by the end of its name."""


class CSPMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)
