"""The rules: who is asked, who never is, and whose address it goes by."""
import threading
from datetime import timedelta
from importlib import import_module
from unittest import mock

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.utils import timezone

from scraper_check import addresses, passes, rules, site, watch
from scraper_check.conf import conf
from scraper_check.models import CheckDay, WatchedAddress
from scraper_check.testing import ABROAD, CHROME, CLOUD, CLOUD6, CLOUDFLARE, GOOGLE, HOME, LISTED, MONITOR, SCRAPER, ScraperCheckMixin

PAGE = "/some-page/"


class RulesCase(ScraperCheckMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.pass_id, self.member = "", False
        for module, name, value in ((passes, "passed", lambda r: self.pass_id), (site, "signed_in", lambda r: self.member)):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def request(self, address=HOME, path=PAGE, method="get", secure=True, cookie=True, **headers):
        meta = {"REMOTE_ADDR": "127.0.0.1", conf.ADDRESS_HEADER: address, **CHROME, **headers}
        request = getattr(RequestFactory(), method)(path, secure=secure, **{k: v for k, v in meta.items() if v is not None})
        if cookie:
            request.COOKIES["seen"] = "1"
        return request

    def why(self, *args, **kwargs):
        return rules.why(self.request(*args, **kwargs))


class WhoIsAskedTests(RulesCase):
    def test_an_ordinary_visitor_is_not(self):
        self.assertIsNone(self.why(HOME))
        self.assertIsNone(self.why(ABROAD))

    def test_addresses_on_the_lists_are(self):
        self.assertEqual([self.why(a) for a in LISTED], ["cloud", "scraper", "vpn", "cloud"])

    def test_from_abroad_only_where_it_is_switched_on(self):
        with self.switch(ASK_ABROAD=True):
            self.assertEqual(self.why(ABROAD), "abroad")
            self.assertIsNone(self.why(HOME))

    def test_programs_that_say_so(self):
        for agent in ("GPTBot/1.2", "Mozilla/5.0 (compatible; Bytespider; x)", "Mozilla/5.0 HeadlessChrome/120.0"):
            self.assertEqual(self.why(HTTP_USER_AGENT=agent), "name", agent)

    def test_programs_without_a_browsers_headers(self):
        self.assertEqual(self.why(HTTP_USER_AGENT="curl/8.5.0"), "browser")
        self.assertEqual(self.why(HTTP_USER_AGENT=None), "browser")
        self.assertEqual(self.why(HTTP_SEC_FETCH_MODE=None), "browser")
        self.assertEqual(self.why(HTTP_ACCEPT_LANGUAGE=None), "browser")

    def test_real_browsers_that_send_less(self):
        safari = "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 Version/15.0 Safari/604.1"
        old = "Mozilla/5.0 (Windows NT 6.1) AppleWebKit/537.36 Chrome/79.0.3945.88 Safari/537.36"
        for agent in (safari, old, "Mozilla/5.0 (compatible; DuckDuckBot/1.1)", "WhatsApp/2.23"):
            self.assertIsNone(self.why(HTTP_USER_AGENT=agent, HTTP_SEC_FETCH_MODE=None), agent)
        self.assertIsNone(self.why(secure=False, HTTP_SEC_FETCH_MODE=None))    # only sent over https

    def test_never_asked(self):
        self.assertIsNone(self.why(GOOGLE, HTTP_USER_AGENT="Mozilla/5.0 (compatible; Googlebot/2.1)"))
        self.assertIsNone(self.why(MONITOR, HTTP_USER_AGENT="Mozilla/5.0+(compatible; UptimeRobot/2.0)"))
        self.assertEqual(self.why(CLOUD, HTTP_USER_AGENT="Mozilla/5.0+(compatible; UptimeRobot/2.0)"), "cloud")  # a borrowed name
        self.assertIsNone(self.why(CLOUD, method="post"))
        self.assertIsNone(self.why(CLOUD, path="/api/thing/"))
        with self.switch(ALLOW_IPS=["3.10.0.0/16", CLOUD6]):
            for address in (CLOUD, CLOUD6):
                self.assertIsNone(self.why(address, HTTP_USER_AGENT="curl/8.5.0"), address)

    def test_what_no_check_may_ever_stop(self):
        """For a site that asks everybody, and only wants to know who must be left out of that."""
        self.assertTrue(rules.never_asked(self.request(GOOGLE)))
        self.assertTrue(rules.never_asked(self.request(CLOUD, method="post")))
        self.assertTrue(rules.never_asked(self.request(CLOUD, "/api/me")))
        self.assertTrue(rules.never_asked(self.request(MONITOR, HTTP_USER_AGENT="UptimeRobot/2.0")))
        self.assertFalse(rules.never_asked(self.request(HOME)))
        self.assertFalse(rules.never_asked(self.request(CLOUD)))
        with mock.patch.object(addresses, "visitor", side_effect=OSError), self.assertLogs("scraper_check", "ERROR"):
            self.assertFalse(rules.never_asked(self.request(GOOGLE)))

    def test_only_the_name_of_googlebot_is_not_enough(self):
        self.assertEqual(self.why(CLOUD, HTTP_USER_AGENT="Mozilla/5.0 (compatible; Googlebot/2.1)"), "cloud")

    def test_link_previews_by_name_only_where_you_say_so(self):
        slack = "Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)"
        self.assertEqual(self.why(CLOUD, HTTP_USER_AGENT=slack), "cloud")
        self.assertIsNone(self.why(HOME, HTTP_USER_AGENT=slack))
        with self.switch(ALLOW_NAMES=["Slackbot"]):
            self.assertIsNone(self.why(CLOUD, HTTP_USER_AGENT=slack))

    def test_the_servers_own_health_check(self):
        request = RequestFactory().get("/", REMOTE_ADDR="127.0.0.1", HTTP_USER_AGENT="curl/8.5.0", secure=True)
        self.assertIsNone(rules.why(request))

    def test_members_are_never_asked(self):
        self.member = True
        for address in LISTED:
            self.assertIsNone(self.why(address))

    def test_whoever_passed_is_not_asked_again(self):
        self.pass_id = "abc"
        for address in LISTED:
            self.assertIsNone(self.why(address))

    def test_off_without_keys_or_lists_or_with_the_switch(self):
        for off in ({"SITE_KEY": ""}, {"SECRET_KEY": ""}, {"ENABLED": False}, {"LISTS_FILE": ""}):
            with self.switch(**off):
                addresses.forget()
                self.assertIsNone(self.why(CLOUD), off)

    def test_your_own_lists_in_the_settings(self):
        with self.switch(ALLOW_IPS=[SCRAPER], ASK_IPS=["8.20.30.0/24"]):
            self.assertIsNone(self.why(SCRAPER))
            self.assertEqual(self.why(CLOUD), "cloud")
            self.assertEqual(self.why(HOME), "scraper")
            self.assertIsNone(self.why("8.20.31.1"))


class WhoseAddressTests(RulesCase):
    def address(self, **meta):
        found = addresses.visitor(RequestFactory().get("/", **meta), conf.ADDRESS_HEADER)
        return None if found is None else str(found)

    def test_what_a_visitor_types_themselves_is_ignored(self):
        self.assertEqual(self.why(CLOUD, HTTP_CF_CONNECTING_IP=HOME), "cloud")
        self.assertEqual(self.address(REMOTE_ADDR=CLOUD, **{conf.ADDRESS_HEADER: HOME}), CLOUD)
        self.assertEqual(self.address(REMOTE_ADDR="127.0.0.1", **{conf.ADDRESS_HEADER: f"{HOME}, {CLOUD}"}), CLOUD)

    def test_behind_cloudflare_it_is_the_one_cloudflare_names(self):
        self.assertEqual(self.why(CLOUDFLARE, HTTP_CF_CONNECTING_IP=SCRAPER), "scraper")
        self.assertIsNone(self.why(CLOUDFLARE, HTTP_CF_CONNECTING_IP=HOME))

    def test_a_program_on_cloudflares_own_servers(self):
        for worker in (CLOUDFLARE, "2a06:98c0:3600::103"):
            self.assertEqual(self.why(CLOUDFLARE, HTTP_CF_CONNECTING_IP=worker), "cloud", worker)
        self.assertIsNone(self.why("2a06:98c0:3600::103"))
        with self.switch(ASK_IPS=["2a06:98c0:3600::/48"]):      # a site that isn't behind Cloudflare
            self.assertEqual(self.why("2a06:98c0:3600::103"), "scraper")
            self.assertIsNone(self.why(CLOUDFLARE))
            self.assertIsNone(self.why(CLOUDFLARE, HTTP_CF_CONNECTING_IP=HOME))

    def test_a_site_that_is_not_behind_cloudflare(self):
        with self.switch(BEHIND_CLOUDFLARE=False):
            self.assertEqual(self.why(CLOUDFLARE, HTTP_CF_CONNECTING_IP=HOME), "cloud")     # it says it is somebody else
            self.assertEqual(self.why(CLOUDFLARE), "cloud")
            self.assertIsNone(self.why(HOME))

    def test_a_server_on_a_socket_file_has_no_address_of_its_own(self):
        """gunicorn says "" there, and uvicorn nothing: only the proxy can be on the other end."""
        for request in (self.request(CLOUD, REMOTE_ADDR=""), self.request(CLOUD)):
            if request.META["REMOTE_ADDR"]:
                del request.META["REMOTE_ADDR"]
            self.assertEqual(rules.why(request), "cloud")

    def test_cloudflare_is_never_judged_for_somebody_it_does_not_name(self):
        for made_up in (None, "", "nonsense", "10.0.0.1"):
            self.assertIsNone(self.why(CLOUDFLARE, HTTP_USER_AGENT="curl/8", HTTP_CF_CONNECTING_IP=made_up), made_up)
        self.assertFalse(WatchedAddress.objects.exists())

    def test_odd_ways_of_writing_an_address(self):
        self.assertEqual(self.address(REMOTE_ADDR=f"::ffff:{CLOUD}"), CLOUD)
        self.assertEqual(self.address(REMOTE_ADDR="::1", **{conf.ADDRESS_HEADER: CLOUD6}), CLOUD6)
        self.assertIsNone(self.address(REMOTE_ADDR=""))
        self.assertIsNone(rules.why(RequestFactory().get(PAGE, REMOTE_ADDR="", secure=True)))


class TooManyPagesTests(RulesCase):
    def open(self, n, start=0, **kwargs):
        return [self.why(path=f"/page/{i}/", **kwargs) for i in range(start, start + n)]

    def test_more_than_sixty_pages_a_minute(self):
        with mock.patch.object(rules.time, "time", return_value=1_000_000.0):
            self.assertEqual(set(self.open(conf.PAGES_A_MINUTE)), {None})
            self.assertEqual(self.open(1, start=100), ["pages"])

    def test_one_page_reloading_itself_never_counts_up(self):
        self.assertEqual({self.why(path="/tv/") for _ in range(conf.PAGES_A_MINUTE * 3)}, {None})

    def test_passing_the_check_really_lets_them_go_on(self):
        with mock.patch.object(rules.time, "time", return_value=1_000_000.0):
            self.open(conf.PAGES_A_MINUTE + 5)
            self.pass_id = "one"
            self.assertEqual(set(self.open(conf.PAGES_A_MINUTE, start=200)), {None})
            # Too many again: asked again, and passing again (a new pass) goes on again.
            self.assertEqual(self.open(1, start=900), ["pages"])
            self.pass_id = "two"
            self.assertEqual(self.open(1, start=901), [None])

    def test_a_member_is_not_asked_for_opening_many(self):
        self.member = True
        with mock.patch.object(rules.time, "time", return_value=1_000_000.0):
            self.assertEqual(set(self.open(conf.PAGES_A_MINUTE + 5)), {None})
            self.pass_id = "one"
            self.assertEqual(set(self.open(conf.PAGES_A_MINUTE + 5)), {None})

    def test_a_cache_that_is_down_stops_nobody(self):
        with mock.patch.object(watch, "cache") as broken:
            broken.add.side_effect = broken.incr.side_effect = ConnectionError
            broken.get.return_value = None
            broken.get_or_set.side_effect = ConnectionError
            with self.assertLogs("scraper_check", "WARNING"):
                self.assertEqual(set(self.open(3) + self.open(3, cookie=False)), {None})


class TrafficWatcherTests(RulesCase):
    def test_looking_for_hidden_files(self):
        for path in ("/.env", "/app/.git/config", "/wp-login.php", "/.aws/credentials", "/xmlrpc.php"):
            WatchedAddress.objects.all().delete()
            watch.forget()
            self.assertEqual(self.why(path=path), "watcher", path)
            row = WatchedAddress.objects.get()
            self.assertEqual((row.network, row.reason, row.detail), (HOME, "hidden", path))
            self.assertEqual(self.why(), "watcher")         # and from then on, every page

    def test_ordinary_addresses_that_look_a_little_like_it(self):
        for path in ("/environment/", "/shop/wp-table/", "/.well-known/thing", "/blog/git-for-chess/"):
            self.assertIsNone(self.why(path=path), path)
        self.assertFalse(WatchedAddress.objects.exists())

    def test_never_keeps_the_cookie(self):
        clock = [1_000_000.0]
        with mock.patch.object(watch.time, "time", side_effect=lambda: clock[0]):
            answers = []
            for i in range(watch.MANY):
                answers.append(self.why(path=f"/p/{i}/", cookie=False))
                clock[0] += 200
        self.assertEqual(answers, [None] * (watch.MANY - 1) + ["watcher"])
        row = WatchedAddress.objects.get()
        self.assertEqual((row.reason, row.detail), ("nocookie", f"{watch.MANY} visits, last to /^.*$"))

    def test_the_last_page_is_kept_as_its_pattern(self):
        """Its own address can be a private link."""
        self.assertEqual(watch._pattern("/mail/a-secret-token/"), "/mail/<token>/")
        self.assertEqual(watch._pattern("/mail/a-secret-token/", "tests.no_urls"), "a page that isn't there")

    def test_the_old_ones_are_taken_out(self):
        shorten = import_module("scraper_check.migrations.0004_no_page_addresses").shorten
        WatchedAddress.objects.create(network=HOME, reason="nocookie", detail="6 visits, last /mail/a-secret-token/")
        WatchedAddress.objects.create(network=SCRAPER, reason="hidden", detail="/.env")
        shorten(apps, mock.Mock(connection=connection))
        self.assertEqual({row.detail for row in WatchedAddress.objects.all()}, {"6 visits", "/.env"})

    def test_a_class_arriving_together_is_not_that(self):
        for i in range(watch.MANY * 3):
            self.assertIsNone(self.why(path=f"/p/{i}/", cookie=False))

    def test_a_house_where_most_keep_it_is_not_that(self):
        clock = [1_000_000.0]
        with mock.patch.object(watch.time, "time", side_effect=lambda: clock[0]):
            for i in range(watch.MANY * 2):
                self.assertIsNone(self.why(path=f"/a/{i}/", cookie=True))
                self.assertIsNone(self.why(path=f"/b/{i}/", cookie=False))
                clock[0] += 200

    def test_link_previews_never_keep_cookies_and_that_is_fine(self):
        clock = [1_000_000.0]
        with mock.patch.object(watch.time, "time", side_effect=lambda: clock[0]):
            for i in range(watch.MANY * 2):
                self.assertIsNone(self.why(path=f"/p/{i}/", cookie=False, HTTP_USER_AGENT="facebookexternalhit/1.1"))
                clock[0] += 200

    def test_ipv6_is_kept_as_the_whole_home(self):
        self.why("2600:aa:bb:cc:1::1", path="/.env")
        self.assertEqual(WatchedAddress.objects.get().network, "2600:aa:bb:cc::/64")
        self.assertEqual(self.why("2600:aa:bb:cc:ffff::2"), "watcher")
        self.assertIsNone(self.why("2600:aa:bb:cd::2"))

    def test_a_member_or_a_pass_there_clears_it(self):
        self.why(path="/.env")
        self.member = True
        self.assertIsNone(self.why())
        self.member = False
        self.assertIsNone(self.why())
        self.assertFalse(WatchedAddress.objects.exists())
        self.why(path="/.env")                      # and it isn't watched again while somebody is known there
        self.assertIsNone(self.why())

        self.why(SCRAPER, path="/.env")
        rules.gave_pass(self.request(SCRAPER))
        self.assertFalse(WatchedAddress.objects.exists())

    def test_a_pass_counts_for_hours_and_a_sign_in_for_days(self):
        """A program can pay for one pass."""
        with mock.patch.object(watch, "cache") as cache:
            watch.is_a_person(addresses.parse(HOME), signed_in=True)
            watch.is_a_person(addresses.parse(HOME))
        self.assertEqual([call.args[2] for call in cache.set.call_args_list], [30 * 86400, 12 * 3600])
        self.assertNotEqual(*[call.args[0] for call in cache.set.call_args_list])       # one never shortens the other
        rules.gave_pass(self.request())
        self.why(path="/.env")
        self.assertFalse(WatchedAddress.objects.exists())
        watch.cache.delete(watch._person_key(addresses.parse(HOME)) + ":passed")        # hours later
        self.why(path="/.env")
        self.assertTrue(WatchedAddress.objects.exists())

    def test_old_finds_go_a_few_at_a_time(self):
        for i in range(5):
            WatchedAddress.objects.create(network=f"8.9.9.{i}", until=timezone.now() - timedelta(minutes=1))
        with mock.patch.object(watch, "AT_ONCE", 3):
            left = []
            for _ in range(2):
                watch.read_again()
                self.why()
                left.append(WatchedAddress.objects.count())
        self.assertEqual(left, [2, 0])

    def test_many_threads_counting(self):
        threads = [threading.Thread(target=lambda: [watch.tally("cloud") for _ in range(2000)]) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(watch._tally, {"cloud": 16000})

    def test_the_owner_can_let_one_in_or_add_one(self):
        WatchedAddress.objects.create(network=SCRAPER, let_in=True)
        WatchedAddress.objects.create(network="8.20.30.0/24")
        self.assertIsNone(self.why(SCRAPER))
        self.assertEqual(self.why(HOME), "watcher")
        rules.gave_pass(self.request(HOME))         # by hand stays until the owner takes it off
        self.assertEqual(self.why(HOME), "watcher")

    def test_after_thirty_days_it_is_forgotten(self):
        self.why(path="/.env")
        WatchedAddress.objects.update(until=timezone.now() - timedelta(minutes=1))
        WatchedAddress.objects.create(network=SCRAPER, let_in=True, until=timezone.now() - timedelta(days=9))
        watch.forget()
        self.assertIsNone(self.why())
        self.assertEqual([row.network for row in WatchedAddress.objects.all()], [SCRAPER])

    def test_coming_back_starts_the_thirty_days_again(self):
        self.why(path="/.env")
        WatchedAddress.objects.update(last_seen=timezone.now() - timedelta(days=2), until=timezone.now() + timedelta(days=1))
        watch.forget()
        self.assertEqual(self.why(), "watcher")
        self.assertGreater(WatchedAddress.objects.get().until, timezone.now() + timedelta(days=29))

    def test_what_can_be_typed_in_by_hand(self):
        for typed, kept in ((" 8.8.8.8 ", "8.8.8.8"), ("8.8.8.0/24", "8.8.8.0/24"), ("2600:a:b:c::9", "2600:a:b:c::/64")):
            row = WatchedAddress(network=typed)
            row.full_clean()
            self.assertEqual(row.network, kept)
        for wrong in ("home", "8.0.0.0/8", "2600::/32"):
            with self.assertRaises(ValidationError):
                WatchedAddress(network=wrong).full_clean()

    def test_the_days_totals(self):
        for what in ("cloud", "cloud", "passed"):
            watch.tally(what)
        self.why()
        self.assertEqual({d.what: d.times for d in CheckDay.objects.all()}, {"cloud": 2, "passed": 1})


class ListFileTests(ScraperCheckMixin, SimpleTestCase):
    def later(self):
        addresses._looked = float("-inf")       # as if ten minutes went by

    def test_a_new_file_is_picked_up_and_a_broken_one_is_not(self):
        cloud, home = addresses.parse(CLOUD), addresses.parse(HOME)
        self.assertTrue(addresses.inside("cloud", cloud))
        addresses.save(self.lists, {"cloud": addresses.spans([HOME])}, built=5)
        self.assertTrue(addresses.inside("cloud", cloud))       # not looked at yet
        self.later()
        self.assertTrue(addresses.inside("cloud", home))
        self.assertFalse(addresses.inside("cloud", cloud))
        addresses.save(self.lists, {"cloud": addresses.spans([CLOUD])}, built=9)
        whole = self.lists.read_bytes()
        for broken in (whole[:-3], b"", b"<html>"):
            self.lists.write_bytes(broken)
            self.later()
            self.assertTrue(addresses.inside("cloud", home), broken[:9])

    def test_no_file(self):
        self.lists.unlink()
        addresses.forget()
        self.assertFalse(addresses.ready())
        self.assertFalse(addresses.inside("cloud", addresses.parse(CLOUD)))
        self.assertFalse(addresses.abroad(addresses.parse(ABROAD)))
        self.assertTrue(addresses.is_cloudflare(addresses.parse("172.67.1.1")))

    def test_edges_of_a_network(self):
        for text, listed in (("11.22.33.0", True), ("11.22.33.255", True), ("11.22.32.255", False), ("11.22.34.0", False)):
            self.assertEqual(addresses.inside("scrapers", addresses.parse(text)), listed, text)
