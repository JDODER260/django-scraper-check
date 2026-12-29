"""Proxies, content policies, other providers, async, signals, only watching, and the status page."""
import asyncio
import json
from io import StringIO
from unittest import mock

from asgiref.sync import iscoroutinefunction
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.checks import run_checks
from django.core.management import CommandError, call_command
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.utils import timezone

from scraper_check import addresses, checks, csp, hopping, rules, signals, site, status
from scraper_check.middleware import ScraperCheckMiddleware
from scraper_check.models import CheckDay, CookiePlace, Visit, WatchedAddress
from scraper_check.testing import CHROME, CLOUD, CLOUDFLARE, HOME, MONITOR, SCRAPER

from .test_page import SiteCase, cloudflare


class ProxyTests(SiteCase):
    def visitor(self, header="HTTP_X_FORWARDED_FOR", remote="127.0.0.1", **meta):
        found = addresses.visitor(RequestFactory().get("/", REMOTE_ADDR=remote, **meta), header)
        return str(found) if found else None

    def test_forwarded_for_is_read_from_the_right(self):
        for text, expected in ((HOME, HOME), (f"6.6.6.6, {HOME}", HOME), (f"{HOME}, 10.0.0.5", HOME),
                               (f"6.6.6.6, {HOME}, 10.0.0.5, 100.64.0.9", HOME),
                               (f"{HOME}:51234", HOME), ("[2600:1f00::5]:443", "2600:1f00::5"), ("nonsense", "127.0.0.1"), ("", "127.0.0.1")):
            self.assertEqual(self.visitor(HTTP_X_FORWARDED_FOR=text), expected, text)

    def test_a_proxy_with_a_public_address(self):
        balancer = "35.191.0.0/16"
        self.assertEqual(self.visitor(remote="35.191.0.9", HTTP_X_FORWARDED_FOR=HOME), "35.191.0.9")
        with self.switch(TRUSTED_PROXIES=[balancer]):
            self.assertEqual(self.visitor(remote="35.191.0.9", HTTP_X_FORWARDED_FOR=f"6.6.6.6, {HOME}, 35.191.0.8"), HOME)
            self.assertIsNone(self.visitor(remote="35.191.0.9"))
            self.assertEqual(self.visitor(remote=HOME, HTTP_X_FORWARDED_FOR="6.6.6.6"), HOME)

    def test_cloudflare_through_the_chain(self):
        self.assertEqual(self.visitor(HTTP_X_FORWARDED_FOR=f"{HOME}, {CLOUDFLARE}", HTTP_CF_CONNECTING_IP=HOME), HOME)
        self.assertEqual(self.visitor(HTTP_X_FORWARDED_FOR=SCRAPER, HTTP_CF_CONNECTING_IP=HOME), SCRAPER)

    def test_a_proxy_nobody_told_us_about_is_logged(self):
        rules._told.clear()
        with override_settings(ALLOWED_HOSTS=["*"]), self.switch(ADDRESS_HEADER=""), self.assertLogs("scraper_check", "WARNING") as logged:
            for _ in range(3):
                self.client.get("/", HTTP_HOST="shop.example", HTTP_X_FORWARDED_FOR=HOME, **CHROME)
        self.assertEqual(len(logged.output), 1)
        self.assertIn("ADDRESS_HEADER", logged.output[0])


class MonitorTests(SiteCase):
    def test_by_name_only_while_there_are_no_addresses_of_them(self):
        monitor = {"HTTP_USER_AGENT": "UptimeRobot/2.0"}
        self.assertEqual(self.open("/", CLOUD, monitor).status_code, 403)
        self.assertEqual(self.open("/", MONITOR, monitor).status_code, 200)
        with mock.patch("scraper_check.addresses.has", return_value=False):
            self.assertEqual(self.open("/", CLOUD, monitor).status_code, 200)
        with self.switch(ALLOW_NAMES=["MyMonitor"]):
            self.assertEqual(self.open("/", CLOUD, {"HTTP_USER_AGENT": "MyMonitor/1"}).status_code, 200)


class CachingTests(SiteCase):
    def test_an_ordinary_page_can_still_be_cached(self):
        self.assertNotIn("Cookie", self.open("/").get("Vary", ""))


class ProviderTests(SiteCase):
    def test_the_others(self):
        for name, box, field in (("hcaptcha", "h-captcha", "h-captcha-response"), ("recaptcha", "g-recaptcha", "g-recaptcha-response")):
            with self.switch(PROVIDER=name), cloudflare(True) as asked:
                self.client.cookies.pop("sessionid", None)
                self.assertContains(self.open("/", SCRAPER), f'class="{box}"', status_code=403)
                sent = {"next": "/", field: "token"}
                self.assertEqual(self.client.post("/human/", sent, secure=True, HTTP_X_REAL_IP=SCRAPER, **CHROME).status_code, 302)
                self.assertIn("siteverify", asked.call_args.args[0])
                self.assertNotIn(SCRAPER.encode(), asked.call_args.args[1])     # nobody's address is sent along
                self.assertEqual(self.open("/", SCRAPER).status_code, 200)


class PolicyTests(SiteCase):
    HOST = "https://challenges.cloudflare.com"

    def test_what_is_let_in(self):
        for policy, scripts in (
            ({"script-src": ["'self'"]}, ["'self'", self.HOST]),
            ({"default-src": ["'self'"]}, ["'self'", self.HOST]),
            ({"default-src": ["'none'"]}, [self.HOST]),
            ({"script-src": "'self'"}, ["'self'", self.HOST]),
            ({"script-src": ["'self'", self.HOST]}, ["'self'", self.HOST]),
        ):
            before = json.dumps(policy)
            self.assertEqual(csp.with_check(policy)["script-src"], scripts, policy)
            self.assertEqual(json.dumps(policy), before)
        self.assertEqual(csp.with_check({"img-src": ["'self'"]}), {"img-src": ["'self'"]})

    def test_django_csp_3(self):
        hosts = ["https://challenges.cloudflare.com"]
        with override_settings(MIDDLEWARE=[*settings.MIDDLEWARE, "tests.old_csp.CSPMiddleware"], CSP_SCRIPT_SRC=("'self'",)):
            self.assertEqual(self.open("/", SCRAPER)._csp_replace,
                             {"script-src": ["'self'", *hosts], "frame-src": ["'self'", *hosts]})
            self.assertFalse(hasattr(self.open("/"), "_csp_replace"))
        self.assertFalse(hasattr(self.open("/", SCRAPER), "_csp_replace"))

    def test_django_csp(self):
        with override_settings(CONTENT_SECURITY_POLICY={"DIRECTIVES": {"default-src": ["'self'"], "img-src": ["*"]}}):
            self.assertEqual(self.open("/", SCRAPER)._csp_replace,
                             {"script-src": ["'self'", self.HOST], "frame-src": ["'self'", self.HOST]})

    def test_djangos_own(self):
        try:
            from django.utils.csp import CSP
        except ImportError:
            self.skipTest("Django 6.0 and newer")
        from django.conf import settings

        with override_settings(SECURE_CSP={"default-src": [CSP.SELF], "script-src": [CSP.SELF, CSP.NONCE]},
                               MIDDLEWARE=["django.middleware.csp.ContentSecurityPolicyMiddleware", *settings.MIDDLEWARE]):
            shown, page = self.open("/", SCRAPER), self.open("/")
            self.assertIn(f"{self.HOST};", shown["Content-Security-Policy"] + ";")
            self.assertRegex(shown["Content-Security-Policy"], r"'nonce-[\w-]+'")
            self.assertContains(shown, 'nonce="', status_code=403)
            self.assertNotIn("cloudflare", page["Content-Security-Policy"])


class AsyncTests(SiteCase):
    def test_under_asgi(self):
        async def view(request):
            return HttpResponse("the page")

        middleware = ScraperCheckMiddleware(view)
        self.assertTrue(iscoroutinefunction(middleware))
        for address, expected in ((HOME, None), (SCRAPER, "name")):
            with mock.patch("scraper_check.middleware.answer", return_value=expected and HttpResponse(status=403)):
                response = asyncio.run(middleware(RequestFactory().get("/", HTTP_X_REAL_IP=address)))
            self.assertEqual(response.status_code, 403 if expected else 200)


class SignalAndWatchingTests(SiteCase):
    def test_signals(self):
        heard = []

        def hear(sender, request, reason, **kwargs):
            heard.append(reason)

        def broken(sender, **kwargs):
            raise RuntimeError

        for signal in (signals.asked, signals.passed):
            signal.connect(hear)
            self.addCleanup(signal.disconnect, hear)
        self.open("/", SCRAPER)
        with cloudflare(True):
            self.answer()
        self.assertEqual(heard, ["scraper", ""])
        signals.asked.connect(broken)
        self.addCleanup(signals.asked.disconnect, broken)
        self.client.cookies.pop("sessionid")
        with self.assertLogs("scraper_check", "ERROR"):
            self.assertEqual(self.open("/", CLOUD).status_code, 403)

    def test_only_watching(self):
        with self.switch(ONLY_WATCH=True):
            self.assertEqual(self.open("/", SCRAPER).status_code, 200)
            self.assertIn("scraper_check.W004", {p.id for p in run_checks(include_deployment_checks=True)})
        from scraper_check import watch

        self.assertEqual(watch._tally, {"scraper": 1})

    def test_a_page_that_cannot_be_drawn_stops_nobody(self):
        with self.switch(TEMPLATE="nowhere.html"), self.assertLogs("scraper_check", "ERROR"):
            self.assertEqual(self.open("/", SCRAPER).status_code, 200)


class StatusTests(SiteCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(get_user_model().objects.create_superuser("boss", "", None))
        asking = cloudflare(False, "invalid-input-response")
        asking.start()
        self.addCleanup(asking.stop)

    def test_a_wrong_secret_key_is_told(self):
        def keys():
            return next((state, words) for state, what, words in status.switches() if what == "Keys")

        self.assertEqual(keys()[0], status.OK)
        with cloudflare(False, "invalid-input-secret"):
            self.assertEqual(keys()[0], status.WRONG)
            self.assertIn("SECRET_KEY is wrong", keys()[1])
        with mock.patch("scraper_check.providers.urllib.request.urlopen", side_effect=OSError):
            self.assertEqual(keys()[0], status.OK)

    def test_which_rule_stops_real_people(self):
        self.client.logout()
        self.assertContains(self.open("/", SCRAPER), 'name="why" value="scraper"', status_code=403)
        with cloudflare(True):
            for why in ("scraper", "made-up"):
                self.client.post("/human/", {"next": "/", "why": why, "cf-turnstile-response": "t"}, secure=True, HTTP_X_REAL_IP=SCRAPER, **CHROME)
        from scraper_check import watch

        watch._write_tally()
        self.assertEqual({d.what: d.times for d in CheckDay.objects.all()}, {"scraper": 1, "passed": 2, "ok-scraper": 1})
        self.assertEqual(status.reasons()[0]["share"], 100)

    def test_the_page(self):
        response = self.open("/admin/scraper_check/watchedaddress/status/")
        self.assertContains(response, HOME)
        self.assertNotContains(response, "is-wrong")
        self.assertContains(self.open("/admin/scraper_check/watchedaddress/"), "Is it working?")
        self.assertContains(self.open("/admin/scraper_check/checkday/"), "Is it working?")
        self.assertContains(self.client.get("/admin/scraper_check/watchedaddress/status/"), "is-wrong")     # no header, no https
        for asked, answer in ((SCRAPER, "Known scraper"), (HOME, "not asked"), ("what", "an address")):
            self.assertContains(self.client.post("/admin/scraper_check/watchedaddress/status/", {"address": asked}), answer)
        self.client.logout()
        self.assertEqual(self.open("/admin/scraper_check/watchedaddress/status/").status_code, 302)
        self.client.force_login(get_user_model().objects.create_user("helper", is_staff=True))
        self.assertEqual(self.open("/admin/scraper_check/watchedaddress/status/").status_code, 403)

    def test_the_commands(self):
        said = StringIO()
        call_command("explain_address", SCRAPER, stdout=said)
        self.assertIn("asked: Known scraper", said.getvalue())
        call_command("explain_address", HOME, "--name", "GPTBot/1", stdout=said)
        self.assertIn("Says it's a scraper", said.getvalue())
        with self.assertRaises(CommandError):
            call_command("explain_address", "nonsense")
        CheckDay.objects.create(what="cloud", times=40, day=status.timezone.now().date())
        said = StringIO()
        call_command("scraper_report", stdout=said)
        self.assertRegex(said.getvalue(), r"Rented server\s+40\s+0\s+0%")
        self.assertNotRegex(said.getvalue(), r"\d+\.\d+\.\d+\.\d+")


class MoreChecksTests(SiteCase):
    def problems(self, **changed):
        with self.switch(**changed):
            return {p.id[14:] for p in run_checks(include_deployment_checks=True) if p.id.startswith("scraper_check")} - {"I002", "I003"}

    def test_each(self):
        for expected, changed in (
            ("E001", {"TURNSTILE_SITE_KEY": "x"}), ("E003", {"PROVIDER": "dice"}), ("E004", {"LISTS_ON": ["x"]}),
            ("E005", {"ALLOW_IPS": ["home"]}), ("E008", {"ASK_STRAIGHT_TO": "/items/"}),
            ("E009", {"EXEMPT_PATHS": ["api/"]}), ("W006", {"EXEMPT_PATHS": ["/"]}), ("W008", {"CONTACT": "somewhere"}),
            ("W007", {"ASK_ABROAD": True, "HOME_COUNTRIES": []}), ("E006", {"ADDRESS_HEADER": "X-Real-IP"}),
        ):
            self.assertEqual(self.problems(**changed), {expected})
        addresses.save(self.lists, {"search": addresses.spans([HOME])}, built=5)
        self.assertEqual(self.problems(), {"W002"})
        with override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}}):
            self.assertIn("W003", self.problems())

    def test_every_worker_counting_for_itself_is_told_when_going_live(self):
        def told(**deploy):
            return "scraper_check.I002" in {p.id for p in run_checks(**deploy)}

        self.assertTrue(told(include_deployment_checks=True))
        self.assertFalse(told())
        with self.settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "counts"}}):
            self.assertFalse(told(include_deployment_checks=True))
        with override_settings(ROOT_URLCONF="tests.no_urls"):
            self.assertIn("E007", self.problems())


    def test_no_settings_at_all(self):
        with override_settings():
            del settings.SCRAPER_CHECK
            run_checks(include_deployment_checks=True)
            with mock.patch("scraper_check.checks.learning.database", return_value="postgresql"):
                self.assertEqual([p.id for p in checks._learning()], ["scraper_check.I001"])


class ContactTests(SiteCase):
    """Somebody who can't do the check must be able to say so."""

    def test_on_the_check_page(self):
        for said, link in (("help@shop.example", '<a href="mailto:help@shop.example">help@shop.example</a>'),
                           ("(717) 555-0100", '<a href="tel:7175550100">(717) 555-0100</a>'),
                           ("tel:+1 717 555 0100", '<a href="tel:+17175550100">+1 717 555 0100</a>'),
                           ("/contact/", '<a href="/contact/">Contact us</a>'),
                           ("https://shop.example/hi?a=1&b=2", '<a href="https://shop.example/hi?a=1&amp;b=2">Contact us</a>')):
            with self.switch(CONTACT=said):
                self.assertContains(self.open("/", SCRAPER), link, status_code=403)
        for said in ("", "somewhere", "javascript:alert(1)", "//evil.example/", "a@b.example?x"):
            with self.switch(CONTACT=said):
                self.assertNotContains(self.open("/", SCRAPER), "do this check?", status_code=403)

    def test_that_page_is_never_asked(self):
        with self.switch(CONTACT="/contact/?from=check"):
            self.assertContains(self.open("/contact/", SCRAPER), "the page")
            self.assertEqual(self.open("/contact/us/", SCRAPER).status_code, 403)


class KeptAboutTests(SiteCase):
    def told(self, *args):
        said = StringIO()
        call_command("kept_about", *args, stdout=said)
        return said.getvalue()

    def test_shown_and_deleted(self):
        cookie = "a-long-enough-cookie-value"
        self.assertIn("Nothing is kept", self.told(HOME))
        self.open("/.env")
        WatchedAddress.objects.create(network="8.20.30.0/24")
        WatchedAddress.objects.create(network=SCRAPER)
        for address in (HOME, "8.1.1.1"):
            Visit.objects.create(at=timezone.now(), address=address, network="8.20.30.0/24", kind=Visit.Kind.PAGE)
        Visit.objects.create(at=timezone.now(), address="8.1.1.2", network="8.1.1.0/24", kind=Visit.Kind.PAGE, cookie=hopping.fingerprint(cookie))
        CookiePlace.objects.create(who=hopping.fingerprint(cookie), network="8.1.1.0/24", at=timezone.now())
        self.open("/a/", HOME)
        rules.gave_pass(RequestFactory().get("/", HTTP_X_REAL_IP=HOME))
        WatchedAddress.objects.create(network=HOME)
        said = self.told(HOME)
        for part in ("Watched address: reason hand", "Visit: at", ":passed = 1", "8.20.30.0/24, the 256"):
            self.assertIn(part, said)
        self.assertIn("Place the cookie came from", self.told(HOME, "--cookie", cookie))
        self.assertIn("Deleted", self.told(HOME, "--cookie", cookie, "--delete"))
        self.assertNotIn("Visit", self.told(HOME, "--cookie", cookie))
        self.assertEqual({row.network for row in WatchedAddress.objects.all()}, {"8.20.30.0/24", SCRAPER})
        self.assertEqual([v.address for v in Visit.objects.all()], ["8.1.1.1"])     # somebody else's
        with self.assertRaises(CommandError):
            self.told("home")


class TranslationTests(SimpleTestCase):
    def test_the_page_speaks_other_languages(self):
        from django.utils.translation import gettext, override

        for language in ("de", "es", "fr", "nl", "pt-br"):
            with override(language):
                self.assertNotEqual(gettext("Are you human?"), "Are you human?", language)


class SitemapTests(SiteCase):
    def test_only_real_sitemaps_are_left_alone(self):
        for path, left in (("/sitemap.xml", True), ("/sitemap-shop.xml", True), ("/sitemaps/shop.xml.gz", True), ("/sitemaps/.env", False),
                           ("/sitemap-of-secrets/", False)):
            self.assertEqual(site.skipped(path), left, path)
        self.assertEqual(self.open("/sitemaps/.env").status_code, 403)
