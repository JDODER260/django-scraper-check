"""One cookie on many connections (hopping.py), and ASK_STRAIGHT_TO."""
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import DatabaseError
from django.http import HttpResponse
from django.test import RequestFactory
from django.utils import timezone

from scraper_check import addresses, hopping, learning, rules
from scraper_check.middleware import ScraperCheckMiddleware
from scraper_check.models import CheckDay, CookiePlace, HoppingCookie, Visit
from scraper_check.testing import CHROME, HOME, SCRAPER

from .test_learning import NOWHERE, Kind, LearningCase
from .test_page import cloudflare

A, B, C, D = "8.20.30.40", "24.20.30.40", "73.20.30.40", "98.20.30.40"        # homes that have nothing to do with each other
COOKIE = "0123456789abcdef0123456789abcdef"


class HoppingCase(LearningCase):
    def setUp(self):
        super().setUp()
        named = self.switch(VISITOR_COOKIE="visitor")
        named.enable()
        self.addCleanup(named.disable)
        self.client.cookies["visitor"] = COOKIE

    def go(self, *homes, path="/items/a/", **headers):
        """The status each of these addresses gets, one after another with the same cookie, each at another worker process."""
        found = []
        for address in homes:
            hopping.forget()
            found.append(self.client.get(path, secure=True, HTTP_X_REAL_IP=address, **{**NOWHERE, **headers}).status_code)
        return found


class CookieTests(HoppingCase):
    def test_the_third_connection_is_asked_at_once(self):
        self.assertEqual(self.go(A, B, C, D, A), [200, 200, 403, 403, 403])
        self.assertEqual(HoppingCookie.objects.count(), 1)

    def test_back_on_an_earlier_connection_within_one_process(self):
        found = [self.client.get("/items/a/", secure=True, HTTP_X_REAL_IP=ip, **NOWHERE).status_code for ip in (A, B, C, A, B)]
        self.assertEqual(found, [200, 200, 403, 403, 403])

    def test_the_first_visit_counts_when_the_cookie_is_handed_out(self):
        """No cookie on the first address, the cookie on the second, and the third is asked."""
        def page(request):
            response = HttpResponse("page")
            if "visitor" not in request.COOKIES:
                response.set_cookie("visitor", COOKIE)
            return response

        found, middleware = [], ScraperCheckMiddleware(page)
        for address, cookies in ((A, {}), (B, {"visitor": COOKIE}), (C, {"visitor": COOKIE})):
            request = RequestFactory().get("/items/a/", secure=True, REMOTE_ADDR=address, **NOWHERE)
            request.COOKIES = cookies
            found.append(middleware(request).status_code)
        self.assertEqual(found, [200, 200, 403])

    def test_a_cookie_handed_out_further_out(self):
        request = RequestFactory().get("/", secure=True, REMOTE_ADDR=A, **NOWHERE)
        hopping.gave_cookie(request, COOKIE)                    # the check wasn't there: nobody it asks
        self.assertFalse(CookiePlace.objects.exists())
        self.assertIsNone(rules.why(request))
        hopping.gave_cookie(request, COOKIE)
        self.assertEqual(self.go(B, C), [200, 403])

    def test_phones_and_slow_travellers_are_fine(self):
        phone = (A, B, "2601:547:1:2::9", "2607:fb90:1:2::9", A, B)       # Wi-Fi and mobile data, each with both kinds
        self.assertEqual(self.go(*phone), [200] * 6)
        self.assertEqual(self.go("8.21.1.1", "8.99.1.1", "24.80.1.1"), [200] * 3)        # moved about inside a company's own ranges
        CookiePlace.objects.update(at=timezone.now() - timedelta(seconds=hopping.WINDOW + 5))
        self.assertEqual(self.go(C), [200])

    def test_apples_relay_is_no_place(self):
        lists = {**addresses.read(self.lists)[0]}
        relay = ["98.0.0.0/8", "99.0.0.0/8", "100.0.0.0/10"]
        with mock.patch.object(addresses, "_load", return_value={
                **lists, "relay.4": tuple(zip(*addresses.spans(relay)[4]))}):
            self.assertEqual(self.go("98.1.1.1", "99.1.1.1", "100.1.1.1", A, B), [200] * 5)
            self.assertEqual(CookiePlace.objects.count(), 2)
            self.assertEqual(self.go(C, "98.1.1.1"), [403, 403])

    def test_an_address_on_a_list_counts_as_a_place(self):
        self.assertEqual(self.go(SCRAPER, A, B), [403, 200, 403])

    def test_a_value_everybody_has_is_not_somebodys_cookie(self):
        self.client.cookies["visitor"] = "yes"
        self.assertEqual(self.go(A, B, C, D), [200] * 4)
        self.assertFalse(CookiePlace.objects.exists())

    def test_only_with_learn_and_the_cookie_named(self):
        for off in ({"LEARN": False}, {"VISITOR_COOKIE": ""}):
            with self.switch(**off):
                self.assertEqual(self.go(A, B, C), [200] * 3)
        self.assertFalse(CookiePlace.objects.exists())

    def test_the_cookie_itself_is_not_kept(self):
        self.go(A, B, C)
        for row in (*CookiePlace.objects.all(), *HoppingCookie.objects.all()):
            self.assertNotIn(COOKIE, str(vars(row)))
        self.assertEqual(len(hopping.fingerprint(COOKIE)), 32)
        with self.settings(SECRET_KEY="another"):
            self.assertNotEqual(hopping.fingerprint(COOKIE), HoppingCookie.objects.get().who)

    def test_passing_ends_it_and_signing_in_forgets_it(self):
        self.go(A, B, C)
        with cloudflare(True):
            self.answer(C)
        self.assertLessEqual(HoppingCookie.objects.get().until, timezone.now())
        self.assertEqual(self.go(D), [200])
        self.client.cookies.pop("sessionid")
        self.assertEqual(self.go(A, B, C), [200, 200, 403])         # counted afresh
        self.client.force_login(get_user_model().objects.create_user("pat"))
        self.assertEqual(self.go(A), [200])
        self.assertFalse(HoppingCookie.objects.exists())

    def test_two_workers_at_the_same_moment(self):
        """The other one wrote its row between our writing and our counting."""
        self.go(A)
        put = hopping._put

        def both(who, net, now):
            put(who, hopping.network(addresses.parse(B)), now)
            return put(who, net, now)

        with mock.patch.object(hopping, "_put", both):
            self.assertEqual(self.go(C), [403])

    def test_the_database_is_asked_once_a_minute_for_a_person(self):
        self.go(A)
        self.client.get("/", secure=True, HTTP_X_REAL_IP=A, **CHROME)
        with mock.patch.object(hopping, "_put") as put:
            self.client.get("/", secure=True, HTTP_X_REAL_IP=A, **CHROME)
            put.assert_not_called()

    def test_a_database_that_is_away_stops_nobody_and_no_other_rule(self):
        with mock.patch.object(hopping, "_put", side_effect=DatabaseError), self.assertLogs("scraper_check", "WARNING"):
            self.assertEqual(self.go(A, SCRAPER), [200, 403])

    def test_forgotten_after_a_while(self):
        self.go(A, B, C)
        now = timezone.now()
        CookiePlace.objects.update(at=now - timedelta(days=2))
        HoppingCookie.objects.update(until=now - timedelta(days=1))
        learning.clean()
        self.assertFalse(CookiePlace.objects.exists())
        self.assertTrue(HoppingCookie.objects.exists())             # visits with it may still be there
        HoppingCookie.objects.update(last_seen=now - timedelta(days=9))
        learning.clean()
        self.assertFalse(HoppingCookie.objects.exists())

    def test_seen_again_lasts_longer(self):
        self.go(A, B, C)
        old = timezone.now() - timedelta(days=20)
        HoppingCookie.objects.update(last_seen=old, until=timezone.now() + timedelta(days=1))
        self.assertEqual(self.go(D), [403])
        self.assertGreater(HoppingCookie.objects.get().until, timezone.now() + timedelta(days=29))


class NoPersonTests(HoppingCase):
    """A cookie that hops must not make its networks look like people's."""

    def kinds(self):
        learning.write()
        return sorted(Visit.objects.values_list("kind", flat=True))

    def test_a_cookie_counts_from_the_second_time_on_a_network(self):
        self.go(A)
        self.assertEqual(self.kinds(), [Kind.ITEM])
        learning._told.clear()
        self.go(A)
        self.assertEqual(self.kinds(), [Kind.ITEM, Kind.BROWSING])

    def test_neighbours_are_found_although_their_cookie_hops(self):
        for i in range(3):
            self.client.cookies["visitor"] = f"{i}" * 32
            self.go(B, D, path="/nothing/")                          # each of them on two other connections first
            self.go(f"8.20.30.{i}", path=f"/items/{i}/", HTTP_REFERER="http://testserver/", HTTP_HOST="testserver")
            learning._from_nowhere_to(addresses.parse(f"8.20.30.{i}"), f"/items/{i}/")
        learning.write()
        self.assertEqual(self.found(), {"8.20.30.0/24": "network"})

    def test_what_it_did_before_it_was_noticed_protects_nothing(self):
        """Written by another process after the cookie was found, too."""
        who = hopping.fingerprint(COOKIE)
        self.neighbours()
        self.visit("8.20.30.99", Kind.BROWSING, "")
        Visit.objects.filter(kind=Kind.BROWSING).update(cookie=who)
        self.assertEqual(self.found(), {})
        self.go(B, C, D)
        self.assertEqual(self.found(), {"8.20.30.0/24": "network"})
        with cloudflare(True):
            self.answer(D)
        self.assertEqual(self.found(), {"8.20.30.0/24": "network"})        # one paid pass changes nothing


class StraightTests(LearningCase):
    def setUp(self):
        super().setUp()
        on = self.switch(LEARN=False, ASK_STRAIGHT_TO=["/items/"], VISITOR_COOKIE="visitor")
        on.enable()
        self.addCleanup(on.disable)

    def asked(self, path="/items/a/", address=HOME, **headers):
        response = self.client.get(path, secure=True, HTTP_X_REAL_IP=address, **{**NOWHERE, **headers})
        return response.status_code == 403

    def test_from_nowhere(self):
        self.assertTrue(self.asked())
        self.assertFalse(self.asked("/"))
        with self.switch(ASK_STRAIGHT_TO=[]):
            self.assertFalse(self.asked())

    def test_from_somewhere(self):
        self.assertFalse(self.asked(HTTP_REFERER="https://www.google.com/"))
        self.assertFalse(self.asked(HTTP_SEC_FETCH_SITE="cross-site"))       # webmail: a link, without saying from where
        self.assertFalse(self.asked(HTTP_USER_AGENT="WhatsApp/2.23"))
        self.client.cookies["visitor"] = COOKIE
        self.assertFalse(self.asked())

    def test_the_check_pages_own_cookie_lets_nobody_in(self):
        with self.switch(VISITOR_COOKIE=""):
            self.assertTrue(self.asked())
            self.assertIn("csrftoken", self.client.cookies)
            self.assertTrue(self.asked())
            self.client.cookies["anything"] = "1"
            self.assertFalse(self.asked())

    def test_signed_in_or_passed(self):
        with cloudflare(True):
            self.answer(HOME)
        self.assertFalse(self.asked())
        self.client.cookies.clear()
        self.assertTrue(self.asked())
        self.client.force_login(get_user_model().objects.create_user("pat"))
        self.assertFalse(self.asked())

    def test_they_teach_too(self):
        with self.switch(LEARN=True):
            self.assertEqual(self.kept("/items/a/"), [Kind.ITEM])


class ReasonTests(LearningCase):
    def test_every_reason_fits_where_the_days_are_counted(self):
        """SQLite takes a longer one, PostgreSQL doesn't."""
        for reason in rules.WHY:
            self.assertLessEqual(len(f"ok-{reason}"), CheckDay._meta.get_field("what").max_length, reason)
