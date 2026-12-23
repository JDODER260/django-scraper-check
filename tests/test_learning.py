"""LEARN: what is written down about visits, what is found in them, and who is left alone."""
import gzip
import unittest
from datetime import timedelta
from io import StringIO
from unittest import mock

import django
from asgiref.sync import sync_to_async
from django.contrib.auth import get_user_model
from django.core.checks import run_checks
from django.core.management import CommandError, call_command
from django.db import DatabaseError
from django.http import HttpResponse
from django.utils import timezone

from scraper_check import addresses, learning, status, watch
from scraper_check.middleware import ScraperCheckMiddleware
from scraper_check.models import LastLook, Visit, WatchedAddress
from scraper_check.testing import CHROME, CLOUD, GOOGLE, HOME, SCRAPER

from .test_page import SiteCase, cloudflare

NET, NEXT_DOOR = "8.20.30.0/24", "8.20.30."
NOWHERE = {**CHROME, "HTTP_SEC_FETCH_SITE": "none"}
Kind, Reason = Visit.Kind, WatchedAddress.Reason


class LearningCase(SiteCase):
    def setUp(self):
        super().setUp()
        self.client.cookies.clear()
        on = self.switch(LEARN=True, VISITOR_COOKIE="")
        on.enable()
        self.addCleanup(on.disable)

    def kept(self, path, address=HOME, **headers):
        """The kinds of visits one request leaves."""
        learning.forget()
        before = set(Visit.objects.values_list("pk", flat=True))
        self.client.get(path, secure=True, HTTP_X_REAL_IP=address, **{**NOWHERE, **headers})
        learning.write()
        return list(Visit.objects.exclude(pk__in=before).values_list("kind", flat=True))

    def visit(self, address, kind=Kind.ITEM, page="1", hours=1.0):
        Visit.objects.create(at=timezone.now() - timedelta(hours=hours), address=address, kind=kind, page=page,
                             network=learning.network(addresses.parse(address)), route="items/<slug>/")

    def neighbours(self, n=3):
        for i in range(n):
            self.visit(f"{NEXT_DOOR}{i}", page=str(i))

    def found(self, **kw):
        look = learning.Look(**kw)
        look.many_pages()
        look.neighbours()
        return {net: reason for net, (reason, _, _) in look.found.items()}


class WrittenDownTests(LearningCase):
    def test_nothing_while_it_is_off(self):
        with self.switch(LEARN=False):
            self.assertEqual(self.kept("/items/a/"), [])

    def test_from_nowhere(self):
        self.assertEqual(self.kept("/items/a/"), [Kind.ITEM])
        self.assertEqual(self.kept("/"), [Kind.PAGE])
        self.assertEqual(self.kept("/about/"), [Kind.PAGE])
        self.assertEqual(self.kept("/fixed/"), [Kind.PAGE])             # its "page" is always the same one

    def test_a_private_link_is_no_item_and_no_address_is_kept(self):
        self.assertEqual(self.kept("/mail/very-secret/"), [Kind.PAGE])
        row = Visit.objects.get()
        self.assertEqual((row.address, row.network, row.route), (HOME, NET, "mail/<token>/"))
        self.assertNotIn("secret", str(vars(row)))

    def test_items_of_your_own(self):
        with self.switch(LEARN_PATHS=["/about/"]):
            self.assertEqual(self.kept("/items/a/"), [Kind.PAGE])
            self.assertEqual(self.kept("/about/us/"), [Kind.ITEM])

    def test_going_round_the_site(self):
        self.assertEqual(self.kept("/items/a/", HTTP_REFERER="http://testserver/", HTTP_HOST="testserver"), [Kind.BROWSING])
        self.assertEqual(self.kept("/items/a/", HTTP_SEC_FETCH_SITE="same-origin"), [Kind.BROWSING])
        self.client.cookies["anything"] = "1"
        self.assertEqual(self.kept("/items/a/"), [Kind.BROWSING])
        with self.switch(VISITOR_COOKIE="seen"):        # then only that one says something
            self.assertEqual(self.kept("/items/a/"), [Kind.ITEM])

    def test_a_link_on_another_site_says_nothing(self):
        self.assertEqual(self.kept("/items/a/", HTTP_REFERER="https://www.google.com/", HTTP_SEC_FETCH_SITE="cross-site"), [])
        self.assertEqual(self.kept("/items/a/", HTTP_SEC_FETCH_SITE="cross-site"), [])

    def test_only_pages_and_only_who_nobody_knows(self):
        for path, address, headers in (("/data/a/", HOME, {}), ("/gone/a/", HOME, {}), ("/api/a/", HOME, {}), ("/items/a/", GOOGLE, {}),
                                       ("/items/a/", CLOUD, {}), ("/items/a/", SCRAPER, {}), ("/items/a/", "127.0.0.1", {}),
                                       ("/items/a/", HOME, {"HTTP_USER_AGENT": "WhatsApp/2.23"})):
            self.client.cookies.clear()
            self.assertEqual(self.kept(path, address, **headers), [], (path, address, headers))

    def test_a_program_asked_for_its_headers_teaches_too(self):
        self.assertEqual(self.kept("/items/a/", HTTP_ACCEPT_LANGUAGE="", HTTP_USER_AGENT="curl/8"), [Kind.ITEM])
        self.assertEqual(self.kept("/nothing-item/", HTTP_USER_AGENT="curl/8"), [Kind.PAGE])

    def test_the_same_visit_is_kept_once_a_day(self):
        for _ in range(3):
            self.open("/items/a/", browser=NOWHERE)
        self.open("/items/b/", browser=NOWHERE)
        self.assertEqual(learning.write(), 2)

    def test_somebody_signed_in(self):
        self.client.force_login(get_user_model().objects.create_user("pat"))
        self.assertEqual(self.kept("/items/a/"), [Kind.SIGNED_IN])
        learning.forget()
        self.open("/", CLOUD, NOWHERE)                                   # on a list, so it was looked up anyway
        learning.write()
        self.assertTrue(Visit.objects.filter(address=CLOUD, kind=Kind.SIGNED_IN).exists())

    def test_passing_the_check(self):
        with cloudflare(True):
            self.answer(HOME)
        learning.write()
        self.assertEqual(Visit.objects.get().kind, Kind.PASSED)

    def test_a_pass_makes_nobody_a_person_going_round(self):
        """Else one paid pass would let a program's whole network off."""
        with cloudflare(True):
            self.answer(HOME)
        self.assertEqual(self.kept("/items/a/"), [])
        self.client.force_login(get_user_model().objects.create_user("pat"))
        self.assertEqual(self.kept("/items/a/"), [Kind.SIGNED_IN])

    def test_a_flood_is_not_kept_whole(self):
        for i in range(learning.WAITING + 50):
            learning._note(addresses.parse(HOME), Kind.ITEM, str(i))
        self.assertEqual(learning.write(), learning.WAITING)

    def test_it_never_breaks_a_page(self):
        with mock.patch.object(learning, "_visit", side_effect=RuntimeError), self.assertLogs("scraper_check", "ERROR"):
            self.assertEqual(self.open("/items/a/", browser=NOWHERE).status_code, 200)

    @unittest.skipIf(django.VERSION < (3, 1), "Django has async pages from 3.1 on")
    async def test_async(self):
        from django.test import AsyncRequestFactory

        async def page(request):
            return HttpResponse("page")

        request = AsyncRequestFactory().get("/items/a/", secure=True, **{
            "x-real-ip": HOME, "user-agent": CHROME["HTTP_USER_AGENT"], "accept-language": "en", "sec-fetch-mode": "navigate"})
        self.assertEqual((await ScraperCheckMiddleware(page)(request)).status_code, 200)
        self.assertEqual(await sync_to_async(learning.write)(), 1)


class FoundTests(LearningCase):
    def test_neighbours_each_opening_one_item(self):
        self.neighbours()
        self.assertEqual(self.found(), {NET: Reason.NEIGHBOURS})

    def test_two_are_not_enough_nor_the_same_page_nor_other_pages(self):
        self.neighbours(2)
        self.assertEqual(self.found(), {})
        for i in range(5):              # a link somebody sent round
            self.visit(f"8.21.30.{i}", page="1")
        for i in range(5):
            self.visit(f"8.22.30.{i}", Kind.PAGE, page=str(i))
        self.assertEqual(self.found(), {})

    def test_too_long_ago(self):
        for i in range(3):
            self.visit(f"{NEXT_DOOR}{i}", page=str(i), hours=24 * 8)
        self.assertEqual(self.found(), {})
        self.assertEqual(self.found(days=9), {NET: Reason.NEIGHBOURS})

    def test_a_network_people_use_is_left_alone(self):
        self.neighbours()
        for kind, hours in ((Kind.BROWSING, 5), (Kind.SIGNED_IN, 24 * 60)):
            self.visit(NEXT_DOOR + "77", kind, "", hours)
            self.assertEqual(self.found(), {}, kind)
            Visit.objects.filter(kind=kind).delete()
        self.visit(NEXT_DOOR + "77", Kind.PASSED, "")
        self.assertEqual(self.found(), {NET: Reason.NEIGHBOURS})        # a program can pay somebody to pass once
        self.visit(NEXT_DOOR + "78", Kind.PASSED, "")
        self.assertEqual(self.found(), {})

    def test_many_pages(self):
        for i in range(learning.MANY):
            self.visit(HOME, Kind.PAGE, str(i), 1 + i / 10)
        self.assertEqual(self.found(), {HOME: Reason.MANY_PAGES})
        self.visit(HOME, Kind.BROWSING, "")
        self.assertEqual(self.found(), {})

    def test_many_pages_are_fewer_where_a_cookie_tells(self):
        for i in range(watch.MANY):
            self.visit(HOME, Kind.PAGE, str(i), 1 + i / 10)
        self.assertEqual(self.found(), {})
        with self.switch(VISITOR_COOKIE="seen"):
            self.assertEqual(self.found(), {HOME: Reason.MANY_PAGES})

    def test_many_at_once_is_a_browser_opening_its_tabs_again(self):
        for i in range(30):
            self.visit(HOME, Kind.PAGE, str(i), 1 + i / 1000)
        self.assertEqual(self.found(), {})

    def test_ipv6_is_a_whole_home(self):
        for i in range(learning.MANY):
            self.visit("2601:547:1:2::1", Kind.PAGE, str(i), 1 + i / 10)
        Visit.objects.update(address="2601:547:1:2::/64")
        self.assertEqual(self.found(), {"2601:547:1:2::/64": Reason.MANY_PAGES})

    def test_who_is_on_a_list_by_now(self):
        for i in range(learning.MANY):
            self.visit(CLOUD, Kind.PAGE, str(i), 1 + i / 10)
            self.visit(GOOGLE, Kind.PAGE, str(i), 1 + i / 10)
        self.assertEqual(self.found(), {})


class AskedTests(LearningCase):
    def test_the_whole_way(self):
        """Three neighbours copy an item each; the fourth is asked, and so is nobody elsewhere."""
        for i in range(3):
            self.assertEqual(self.open(f"/items/{i}/", f"{NEXT_DOOR}{i}", NOWHERE).status_code, 200)
        learning.write()
        self.assertTrue(learning.look_if_due().found)
        self.assertEqual(self.open("/items/9/", NEXT_DOOR + "9", NOWHERE).status_code, 403)
        self.assertEqual(self.open("/items/9/", "8.20.31.9", NOWHERE).status_code, 200)
        row = WatchedAddress.objects.get()
        self.assertEqual((row.network, row.reason), (NET, "network"))
        self.assertIn("3 addresses, 3 pages, such as items/<slug:slug>/", row.detail)

    def test_let_in_stays_let_in(self):
        WatchedAddress.objects.create(network=NET, let_in=True, last_seen=timezone.now() - timedelta(days=5))
        self.neighbours()
        look = learning.Look()
        look.neighbours()
        self.assertEqual(look.save(), 0)
        self.assertTrue(WatchedAddress.objects.get().let_in)
        self.assertEqual(self.open("/items/9/", NEXT_DOOR + "9", NOWHERE).status_code, 200)

    def test_seen_again_lasts_longer(self):
        self.neighbours()
        look = learning.Look()
        look.neighbours()
        look.save()
        WatchedAddress.objects.update(last_seen=timezone.now() - timedelta(days=5), until=timezone.now() + timedelta(days=1))
        self.assertEqual(look.save(), 0)
        self.assertGreater(WatchedAddress.objects.get().until, timezone.now() + timedelta(days=29))

    def test_found_no_more_once_somebody_signs_in_there(self):
        self.neighbours()
        learning.look_if_due()
        self.assertTrue(WatchedAddress.objects.exists())
        self.visit(NEXT_DOOR + "200", Kind.SIGNED_IN, "")
        learning.look_if_due(timezone.now() + timedelta(seconds=200))
        self.assertFalse(WatchedAddress.objects.exists())

    def test_one_added_by_hand_is_yours(self):
        WatchedAddress.objects.create(network=NET)
        self.visit(NEXT_DOOR + "200", Kind.SIGNED_IN, "")
        learning.look_if_due()
        self.assertTrue(WatchedAddress.objects.exists())

    def test_taking_turns(self):
        self.assertIsNotNone(learning.look_if_due())
        self.assertIsNone(learning.look_if_due())
        first = LastLook.objects.get().wide_at
        self.assertIsNotNone(learning.look_if_due(timezone.now() + timedelta(seconds=130)))
        self.assertEqual(LastLook.objects.get().wide_at, first)         # neighbours are looked for less often

    def test_old_visits_go(self):
        self.visit(HOME, hours=24 * 8)
        self.visit(HOME, Kind.SIGNED_IN, "", 24 * 8)
        self.visit(HOME, Kind.SIGNED_IN, "", 24 * 91)
        self.visit(HOME)
        self.assertEqual(learning.clean(), 2)
        self.assertEqual(Visit.objects.count(), 2)


class BesideTests(LearningCase):
    def test_the_thread_writes_and_looks(self):
        self.neighbours(2)
        learning._note(addresses.parse(NEXT_DOOR + "9"), Kind.ITEM, "/items/z/")
        with mock.patch.object(learning, "connections"):       # don't close the test's own
            learning._beside()
        self.assertTrue(WatchedAddress.objects.exists())

    def test_it_starts_by_itself_but_never_in_tests(self):
        with mock.patch.object(learning.threading, "Thread") as thread:
            learning._if_due()
            thread.assert_not_called()
            with mock.patch.object(learning, "mail", object()):
                learning._if_due()
                learning._if_due()
            thread.assert_called_once()
        learning._thread = None

    def test_a_database_that_is_away(self):
        for error, level in ((DatabaseError, "WARNING"), (RuntimeError, "ERROR")):
            with mock.patch.object(learning, "write", side_effect=error), mock.patch.object(learning, "connections"), \
                    self.assertLogs("scraper_check", level):
                learning._beside()


class CommandTests(LearningCase):
    def run_it(self, *args, **kw):
        out = StringIO()
        call_command("learn_from_visits", *args, stdout=out, stderr=out, **kw)
        return out.getvalue()

    def log(self, *rows, name="access.log"):
        """(address, path, referrer, browser, status) each an hour ago."""
        at = (timezone.now() - timedelta(hours=1)).strftime("%d/%b/%Y:%H:%M:%S +0000")
        text = "".join(f'{a} - - [{at}] "GET {p} HTTP/1.1" {s} 512 "{r}" "{u}"\n' for a, p, r, u, s in rows)
        path = self.lists.parent / name
        path.write_bytes(gzip.compress(text.encode()) if name.endswith(".gz") else text.encode())
        return str(path)

    ROWS = [(f"{NEXT_DOOR}{i}", f"/items/{i}/?x=1", "-", CHROME["HTTP_USER_AGENT"], 200) for i in range(3)]

    def test_the_visits_that_are_there(self):
        self.neighbours()
        self.assertIn("nothing saved", self.run_it("--dry-run"))
        self.assertFalse(WatchedAddress.objects.exists())
        self.assertIn("1 of them new", self.run_it())
        self.assertIn("0 of them new", self.run_it())

    def test_forgetting(self):
        self.neighbours()
        self.assertIn("3 visits deleted", self.run_it("--forget"))

    def test_a_log(self):
        rows = [*self.ROWS, ("8.21.30.5", "/wp-login.php", "-", "x", 404), (GOOGLE, "/.env", "-", "x", 404), ("8.22.1.1", "/nothing", "-", "x", 404)]
        for name in ("access.log", "access.log.2.gz"):
            WatchedAddress.objects.all().delete()
            Visit.objects.all().delete()
            out = self.run_it("--log", self.log(*rows, name=name), "--dry-run")
            self.assertIn("6 visits, 6 from the last 7 days, 5 by addresses that no list knows", out)
            self.assertIn("2 found, nothing saved", out)
            self.assertFalse(Visit.objects.exists())
            self.assertIn("2 found, 2 of them new", self.run_it("--log", self.log(*rows, name=name)))
            self.assertFalse(Visit.objects.exists())        # only what was found is kept
            self.assertEqual(dict(WatchedAddress.objects.values_list("network", "reason")), {NET: "network", "8.21.30.5": "hidden"})

    def test_a_log_while_learning_is_off_keeps_no_visits(self):
        with self.switch(LEARN=False):
            self.assertIn("1 of them new", self.run_it("--log", self.log(*self.ROWS)))
        self.assertFalse(Visit.objects.exists())

    def test_the_site_knows_more_than_its_log(self):
        self.visit(NEXT_DOOR + "77", Kind.SIGNED_IN, "", 24 * 40)
        self.visit("8.21.30.5", Kind.SIGNED_IN, "", 24 * 40)
        rows = [*self.ROWS, ("8.21.30.5", "/wp-login.php", "-", "x", 404)]
        self.assertIn("0 found", self.run_it("--log", self.log(*rows)))

    def test_people_in_a_log(self):
        person = (NEXT_DOOR + "9", "/items/5/", "https://testserver/items/", CHROME["HTTP_USER_AGENT"], 200)
        self.assertIn("0 found", self.run_it("--log", self.log(*self.ROWS, person)))
        search = (*person[:2], "https://www.google.com/", *person[3:])
        with self.settings(ALLOWED_HOSTS=["testserver"]):
            Visit.objects.all().delete()
            self.assertIn("1 found", self.run_it("--log", self.log(*self.ROWS, search)))

    def test_logs_that_teach_nothing(self):
        self.assertIn("proxy's address", self.run_it("--log", self.log(("10.0.0.1", "/", "-", "x", 200))))
        bad = self.lists.parent / "bad.log"
        bad.write_text("hello\n")
        for name, words in ((str(bad), "combined"), (str(bad) + "x", "bad.logx")):
            with self.assertRaisesMessage(CommandError, words):
                self.run_it("--log", name)
        with self.switch(LISTS_FILE=""), self.assertRaisesMessage(CommandError, "address lists"):
            addresses.forget()
            self.run_it()


class RecommendedTests(LearningCase):
    def ids(self):
        return {m.id for m in run_checks()}

    def test_recommended_with_a_database_that_can_carry_it(self):
        with mock.patch.object(learning, "database", return_value="sqlite"):
            self.assertIn("scraper_check.W005", self.ids())
        with mock.patch.object(learning, "database", return_value="postgresql"):
            self.assertFalse(self.ids() & {"scraper_check.W005", "scraper_check.I001"})
            with self.switch(LEARN=False):
                self.assertNotIn("scraper_check.I001", self.ids())      # they said no
            from django.conf import settings
            undecided = {k: v for k, v in settings.SCRAPER_CHECK.items() if k != "LEARN"}
            with self.settings(SCRAPER_CHECK=undecided):
                self.assertIn("scraper_check.I001", self.ids())
        with self.settings(SCRAPER_CHECK=undecided), mock.patch.object(learning, "database", return_value="sqlite"):
            self.assertFalse(self.ids() & {"scraper_check.W005", "scraper_check.I001"})

    @mock.patch.object(learning, "database", lambda: "sqlite")
    @mock.patch("scraper_check.providers.secret_is_wrong", return_value=False)
    def test_the_status_page(self, _):
        def says():
            return next((state, words) for state, what, words in status.switches() if what == "Learning from visits")

        self.neighbours()
        self.assertEqual(says()[0], "look")
        self.assertIn("still to come", says()[1])
        learning.look_if_due()
        self.assertRegex(says()[1], r"^1 found so far, hopping cookies need VISITOR_COOKIE, last look 0:00:0\d ago. On SQLite")
        with self.switch(LEARN=False):
            self.assertIn("right for SQLite. Visits from before", says()[1])
            with mock.patch.object(learning, "database", return_value="postgresql"):
                self.assertEqual(says()[0], "look")
                self.assertIn("Recommended with your database", says()[1])

    def test_the_admin(self):
        self.neighbours()
        learning.look_if_due()
        self.client.force_login(get_user_model().objects.create_superuser("owner", "", None))
        for page in ("visit/", "lastlook/", f"visit/{Visit.objects.first().pk}/change/", "watchedaddress/status/"):
            self.assertEqual(self.client.get(f"/admin/scraper_check/{page}").status_code, 200, page)
        self.assertEqual(self.client.get("/admin/scraper_check/visit/add/").status_code, 403)
