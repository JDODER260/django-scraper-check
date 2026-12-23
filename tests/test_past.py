"""try_rules, and learning from page views the site kept itself."""
from datetime import timedelta
from io import StringIO

from django.core.management import CommandError, call_command
from django.utils import timezone

from scraper_check import past
from scraper_check.models import HoppingCookie, Visit, WatchedAddress
from scraper_check.testing import ABROAD, CHROME, CLOUD, GOOGLE, HOME, SCRAPER

from .test_learning import NET, NEXT_DOOR, LearningCase

AGENT = CHROME["HTTP_USER_AGENT"]
START = (timezone.now() - timedelta(days=2)).replace(hour=1, minute=0, second=0, microsecond=0)     # not across a minute or a day
VISITS = []


def visits():
    """What a site's own function looks like."""
    return iter(VISITS)


class PastCase(LearningCase):
    def setUp(self):
        super().setUp()
        VISITS.clear()

    def add(self, address, path="/", minutes=0.0, who="", new=False, **more):
        VISITS.append(past.PastVisit(START + timedelta(minutes=minutes), address, path, agent=more.pop("agent", AGENT),
                                     cookie="" if new else who * 32, given=who * 32 if new else "", **more))

    def trial(self, **changed):
        with self.switch(VISITOR_COOKIE="visitor", **changed):
            return past.Trial(7).run(visits())

    def rules(self, who, **changed):
        return self.trial(**changed).asked.get(who * 32, set())


class TrialTests(PastCase):
    def test_the_lists_and_names(self):
        for who, address, agent in (("a", CLOUD, AGENT), ("b", SCRAPER, AGENT), ("c", HOME, "GPTBot/1.0"), ("d", GOOGLE, AGENT),
                                    ("e", HOME, AGENT), ("f", ABROAD, AGENT), ("g", HOME, "curl/8")):
            self.add(address, who=who, new=True, agent=agent)
        asked = self.trial(ASK_ABROAD=True).asked
        self.assertEqual({who[0]: why for who, why in asked.items() if why},
                         {"a": {"cloud"}, "b": {"scraper"}, "c": {"name"}, "f": {"abroad"}, "g": {"browser"}})

    def test_hopping_from_the_third_connection(self):
        self.add(HOME, who="a", new=True)
        self.add("24.1.1.1", who="a", minutes=1)
        self.assertEqual(self.rules("a"), set())
        self.add("73.1.1.1", who="a", minutes=2)
        self.assertEqual(self.rules("a"), {"hopping"})
        self.assertFalse(HoppingCookie.objects.exists())

    def test_straight_to(self):
        self.add(HOME, "/items/a/", who="a", new=True)
        self.add(HOME, "/items/a/", who="b", new=True, referer="https://www.google.com/")
        asked = self.trial(ASK_STRAIGHT_TO=["/items/"]).asked
        self.assertEqual({who[0] for who, why in asked.items() if why == {"direct"}}, {"a"})

    def test_neighbours_are_asked_from_then_on(self):
        for i in range(3):
            self.add(f"{NEXT_DOOR}{i}", f"/items/{i}/", i, who=str(i), new=True)
        self.add(NEXT_DOOR + "9", "/items/9/", 30, who="8", new=True)
        self.add(NEXT_DOOR + "9", "/items/9/", 90, who="9", new=True)
        asked = self.trial().asked
        self.assertEqual({who[0]: why for who, why in asked.items() if why}, {"9": {"network"}})

    def test_never_a_cookie_hidden_files_and_too_many(self):
        for i in range(8):
            self.add(HOME, "/", i * 3, who=str(i), new=True)
        self.add("8.40.1.1", "/.env", who="a", new=True)
        self.add("8.40.1.1", "/", 5, who="b", new=True)
        for i in range(12):
            self.add("8.41.1.1", f"/{i}/", i / 100, who="c")
        asked = {who[0]: why for who, why in self.trial(PAGES_A_MINUTE=10).asked.items() if why}
        self.assertEqual(asked, {"5": {"nocookie"}, "6": {"nocookie"}, "7": {"nocookie"}, "a": {"hidden"}, "b": {"hidden"}, "c": {"pages"}})

    def test_people(self):
        """Signed in: never asked. Passed: not for PASS_HOURS. Neither is their address watched."""
        self.add(CLOUD, who="a", signed_in=True)
        self.add(CLOUD, who="b", passed=True)
        self.add(CLOUD, minutes=60, who="b")
        self.assertEqual({w: why for w, why in self.trial().asked.items() if why}, {})
        self.add(CLOUD, minutes=60 * 13, who="b")
        for i, path in enumerate(("/", "/x/", "/y/")):
            self.add(CLOUD, path, i, who="c", referer="https://testserver/" if i else "")
        with self.settings(ALLOWED_HOSTS=["testserver"]):
            trial = self.trial()
        self.assertEqual({w[0] for w, why in trial.asked.items() if why}, {"b", "c"})
        self.assertEqual({w[0]: signs for w, signs in trial.signs.items()}, {"a": {"signed in"}, "b": {"passed"}, "c": {"looked round"}})
        cloud = next(row for row in trial.rows() if row[0] == "cloud")
        self.assertEqual(cloud[2:], (2, 2, {"signed in": 0, "passed": 1, "looked round": 1}))


class CommandTests(PastCase):
    def run_it(self, command, *args):
        out = StringIO()
        call_command(command, *args, stdout=out, stderr=out)
        return out.getvalue()

    def test_try_rules(self):
        self.add(CLOUD, who="a", new=True)
        self.add(HOME, "/items/a/", who="b", new=True)
        self.add(ABROAD, who="c", new=True)
        out = self.run_it("try_rules", "--from", "tests.test_past.visits", "--straight-to", "/items/", "--abroad")
        self.assertIn("3 visitors", out)
        for row in (r"Rented server +1 +1 +0 +0 +0", r"Straight to a page .* +1 +1 +0 +0 +0", r"From another country +1", r"Any rule +3 +0"):
            self.assertRegex(out, row)
        self.assertFalse(WatchedAddress.objects.exists() or Visit.objects.exists())

    def test_a_log_cannot_tell_everything(self):
        log = self.lists.parent / "access.log"
        at = START.strftime("%d/%b/%Y:%H:%M:%S +0000")
        log.write_text(f'{CLOUD} - - [{at}] "GET /items/a/ HTTP/1.1" 200 5 "-" "{AGENT}"\n' * 2)
        out = self.run_it("try_rules", "--log", str(log), "--straight-to", "/items/")
        self.assertRegex(out, r"Rented server +1")
        self.assertNotIn("Straight to a page", out)
        self.assertIn("a log doesn't hold them", out)

    def test_learning_from_the_sites_own(self):
        for i in range(3):
            self.add(f"{NEXT_DOOR}{i}", f"/items/{i}/", i, who=str(i), new=True)
        self.assertIn("1 of them new", self.run_it("learn_from_visits", "--from", "tests.test_past.visits"))
        self.assertEqual(WatchedAddress.objects.get().network, NET)
        WatchedAddress.objects.all().delete()
        self.add(NEXT_DOOR + "8", who="8", minutes=5, signed_in=True)
        self.assertIn("0 found", self.run_it("learn_from_visits", "--from", "tests.test_past.visits"))

    def test_what_cannot_be_read(self):
        for command in ("try_rules", "learn_from_visits"):
            with self.assertRaisesMessage(CommandError, "Nothing in there"):
                self.run_it(command, "--from", "tests.test_past.visits")
            with self.assertRaisesMessage(CommandError, "nowhere"):
                self.run_it(command, "--from", "nowhere.visits")
        with self.assertRaisesMessage(CommandError, "start with a /"):
            self.run_it("try_rules", "--log", "x.log", "--straight-to", "C:/Program Files/Git/items/")
        with self.assertRaisesMessage(CommandError, "x.log"):
            self.run_it("try_rules", "--log", "x.log")
