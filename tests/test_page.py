"""The check through a whole site: shown, passed, not passed, and everything it leaves alone."""
import json
import time
import urllib.error
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.checks import run_checks
from django.test import Client, SimpleTestCase, TestCase, override_settings

from scraper_check import rules
from scraper_check.models import CheckDay, WatchedAddress
from scraper_check.testing import CHROME, GOOGLE, HOME, LISTED, MONITOR, SCRAPER, ScraperCheckMixin

URLOPEN = "scraper_check.providers.urllib.request.urlopen"
CHECK = "cf-turnstile"


def cloudflare(success, *codes):
    answer = mock.MagicMock()
    answer.__enter__.return_value.read.return_value = json.dumps({"success": success, "error-codes": codes}).encode()
    return mock.patch(URLOPEN, return_value=answer)


class SiteCase(ScraperCheckMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client.cookies["seen"] = "1"

    def open(self, path, address=HOME, browser=CHROME):
        return self.client.get(path, secure=True, HTTP_X_REAL_IP=address, **browser)

    def answer(self, address=SCRAPER, token="token", next="/shop/?a=1"):
        return self.client.post("/human/", {"next": next, "cf-turnstile-response": token}, secure=True, HTTP_X_REAL_IP=address, **CHROME)


class PageTests(SiteCase):
    def test_a_visitor_from_home_never_sees_it(self):
        self.assertContains(self.open("/shop/"), "the page")

    def test_a_scraper_sees_it_instead_of_the_page(self):
        for address in LISTED:
            response = self.open("/shop/?a=1&b=<", address)
            self.assertContains(response, CHECK, status_code=403)
            self.assertContains(response, 'value="/shop/?a=1&amp;b=%3C"', status_code=403)
            self.assertNotContains(response, "the page", status_code=403)
            self.assertIn("no-store", response["Cache-Control"])
            self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")

    def test_passing_once_is_enough_for_twelve_hours(self):
        with cloudflare(True):
            self.assertRedirects(self.answer(), "/shop/?a=1", fetch_redirect_response=False)
        self.assertContains(self.open("/", SCRAPER), "the page")
        for hours, status in ((11.9, 200), (12.1, 403)):
            with mock.patch("scraper_check.passes.time.time", return_value=time.time() + hours * 3600):
                self.assertEqual(self.open("/", SCRAPER).status_code, status)

    def test_not_passing(self):
        with cloudflare(False, "invalid-input-response"):
            self.assertContains(self.answer(), "finish. Wait", status_code=403)
        with mock.patch(URLOPEN) as asked:
            for nothing in ("", "x" * 9000):
                self.assertEqual(self.answer(token=nothing).status_code, 403)
        asked.assert_not_called()
        self.assertEqual(self.open("/", SCRAPER).status_code, 403)

    def test_when_the_check_itself_is_broken_people_go_on(self):
        for broken in (mock.patch(URLOPEN, side_effect=urllib.error.URLError("down")), cloudflare(False, "invalid-input-secret")):
            self.client.cookies.pop("sessionid", None)
            with broken, self.assertLogs("scraper_check.providers", "WARNING"):
                self.assertEqual(self.answer().status_code, 302)
            self.assertEqual(self.open("/", SCRAPER).status_code, 200)

    def test_it_only_sends_people_on_within_the_site(self):
        for wrong in ("https://evil.example/", "//evil.example", "javascript:alert(1)"):
            with cloudflare(True):
                self.assertEqual(self.answer(next=wrong).url, "/")

    def test_its_own_address(self):
        self.assertContains(self.open("/human/", SCRAPER), CHECK)
        with self.switch(ENABLED=False):
            self.assertRedirects(self.open("/human/?next=/shop/"), "/shop/", fetch_redirect_response=False)

    def test_the_form_needs_its_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        self.assertEqual(strict.post("/human/", {"cf-turnstile-response": "t"}).status_code, 403)

    def test_too_many_pages_uses_up_a_pass(self):
        with cloudflare(True), self.switch(PAGES_A_MINUTE=3), mock.patch.object(rules.time, "time", return_value=time.time()):
            self.answer(HOME)
            self.assertEqual([self.open(f"/{n}/").status_code for n in range(4)], [200, 200, 200, 403])
            self.answer(HOME)
            self.assertEqual(self.open("/9/").status_code, 200)


class LeftAloneTests(SiteCase):
    def test_what_is_not_a_page(self):
        for path in ("/api/things/", "/static/site.css", "/robots.txt", "/sitemap.xml", "/favicon.ico", "/.well-known/assetlinks.json"):
            self.assertNotEqual(self.open(path, SCRAPER, {}).status_code, 403, path)
        self.assertEqual(self.client.post("/shop/", secure=True, HTTP_X_REAL_IP=SCRAPER).status_code, 200)

    def test_search_engines_monitors_and_this_server(self):
        self.assertEqual(self.open("/", GOOGLE, {"HTTP_USER_AGENT": "Mozilla/5.0 (compatible; Googlebot/2.1)"}).status_code, 200)
        self.assertEqual(self.open("/", MONITOR, {"HTTP_USER_AGENT": "Mozilla/5.0+(compatible; UptimeRobot/2.0)"}).status_code, 200)
        self.assertEqual(self.client.get("/", REMOTE_ADDR="127.0.0.1", HTTP_USER_AGENT="curl/8").status_code, 200)

    def test_people_signed_in(self):
        self.client.force_login(get_user_model().objects.create_user("pat"))
        self.assertEqual(self.open("/", SCRAPER).status_code, 200)

    def test_your_own_idea_of_signed_in(self):
        with self.switch(SIGNED_IN="tests.test_page.has_a_badge"):
            self.assertEqual(self.open("/", SCRAPER).status_code, 403)
            self.client.cookies["badge"] = "1"
            self.assertEqual(self.open("/", SCRAPER).status_code, 200)

    @override_settings(STATIC_URL="https://files.example/", MEDIA_URL="/")
    def test_files_kept_elsewhere_exempt_nothing_here(self):
        self.assertEqual(self.open("/", SCRAPER).status_code, 403)

    def test_a_check_that_breaks_stops_nobody(self):
        with mock.patch("scraper_check.rules.addresses.visitor", side_effect=OSError), self.assertLogs("scraper_check", "ERROR"):
            self.assertEqual(self.open("/", SCRAPER).status_code, 200)


class AdminAndSettingsTests(SiteCase):
    def test_the_admin_pages(self):
        self.client.force_login(get_user_model().objects.create_superuser("boss", "", None))
        row = WatchedAddress.objects.create(network=HOME)
        CheckDay.objects.create(day="2026-01-02", what="cloud", times=3)
        self.assertContains(self.open("/admin/scraper_check/watchedaddress/"), HOME)
        self.assertContains(self.open("/admin/scraper_check/checkday/"), "Rented server")
        self.client.post("/admin/scraper_check/watchedaddress/", {"action": "let_them_in", "_selected_action": [row.pk]})
        row.refresh_from_db()
        self.assertTrue(row.let_in)

    def problems(self):
        return {found.id for found in run_checks() if found.id.startswith("scraper_check")}

    def test_manage_py_check(self):
        self.assertEqual(self.problems(), set())
        with self.switch(ALOW_IPS=[]):
            self.assertEqual(self.problems(), {"scraper_check.E001"})
        with self.switch(LISTS_FILE="nowhere.bin"):
            self.assertEqual(self.problems(), {"scraper_check.W001"})
        with override_settings(MIDDLEWARE=["scraper_check.middleware.ScraperCheckMiddleware",
                                           "django.contrib.sessions.middleware.SessionMiddleware",
                                           "django.contrib.auth.middleware.AuthenticationMiddleware",
                                           "django.contrib.messages.middleware.MessageMiddleware"]):
            self.assertIn("scraper_check.E002", self.problems())


class RobotsTests(SimpleTestCase):
    def test_the_lines(self):
        lines = rules.robots_lines(allow=["/llms.txt"])
        self.assertIn("User-agent: GPTBot", lines)
        self.assertEqual(lines[-2:], ["Allow: /llms.txt", "Disallow: /"])


def has_a_badge(request):
    return "badge" in request.COOKIES
