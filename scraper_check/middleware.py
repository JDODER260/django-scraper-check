import logging

from asgiref.sync import iscoroutinefunction, markcoroutinefunction, sync_to_async

from . import learning, rules, signals, watch
from .conf import conf
from .views import page

log = logging.getLogger(__name__)


def answer(request):
    """The check page for the visitors rules.why names, or None for everybody else."""
    reason = rules.why(request)
    if reason is None:
        return None
    try:
        watch.tally(reason)
        for receiver, result in signals.asked.send_robust(sender=None, request=request, reason=reason):
            if isinstance(result, Exception):
                log.error("scraper check: %r failed", receiver, exc_info=result)
        if conf.ONLY_WATCH:
            log.info("scraper check would ask: %s", reason)
            return None
        return page(request, request.get_full_path(), why=reason)
    except Exception:       # noqa: BLE001 - a page that can't be drawn must not take the site with it
        log.exception("scraper check page failed")
        return None


class ScraperCheckMiddleware:
    """Shows the check to the requests rules.why names. Works under WSGI and ASGI."""

    sync_capable = True
    async_capable = True

    def __init__(self, get_response):
        self.get_response = get_response
        self.is_async = iscoroutinefunction(get_response)
        if self.is_async:
            markcoroutinefunction(self)

    def __call__(self, request):
        if self.is_async:
            return self.later(request)
        response = answer(request) or self.get_response(request)
        learning.visit(request, response)
        return response

    async def later(self, request):
        # The rules use the cache, the session and now and then the database.
        response = await sync_to_async(answer, thread_sensitive=True)(request) or await self.get_response(request)
        if conf.LEARN:
            await sync_to_async(learning.visit, thread_sensitive=True)(request, response)
        return response
