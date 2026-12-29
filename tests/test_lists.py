"""Getting the lists and the names: what is taken, what is refused, and who may update them when."""
import json
import os
import re
import time
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase

from scraper_check import addresses, lists, names, updating
from scraper_check.testing import CLOUDFLARE, GOOGLE, HOME, MONITOR, ScraperCheckMixin

OWNERS = """67108864,67109119,64500,EXAMPLE-VPN - Mullvad VPN AB
83886080,83886335,64501,"GOOD-HOSTING-AS Good Hosting, Inc."
100663296,100663551,64502,COMCAST-7922 - Comcast Cable Communications, LLC
117440512,117440767,64503,AKAMAI-ASN1 Akamai International B.V.
"""


class UpdateCase(ScraperCheckMixin, SimpleTestCase):
    USA = "\n".join(f"{(n << 24)},{(n << 24) + 0xFFFFFF},US" for n in range(1, 160, 2)) + "\n16777216,16777217,IE\n"
    USA6 = "\n".join(f"{n << 80},{(n << 80) + 5},US" for n in range(10_001))

    def answer(self, url):
        if "user-country-ipv4" in url:
            return self.USA
        if "user-country-ipv6" in url:
            return self.USA6
        if "iptoasn" in url:
            return OWNERS if "ipv4" in url else f"{42 << 112},{(42 << 112) + 9},64501,GOOD-HOSTING-AS\n"
        if "aws" in url:
            return json.dumps({"prefixes": [{"ip_prefix": f"3.{n // 256}.{n % 256}.7/32"} for n in range(1500)], "ipv6_prefixes": []})
        if "oracle" in url:
            return json.dumps({"regions": [{"cidrs": [{"cidr": "129.1.0.0/16"}]}]})
        if url == names.URL:
            return names.PACKAGED.read_text(encoding="utf-8")
        if url.endswith((".json", "ranges")):
            return json.dumps({"prefixes": [{"ipv4Prefix": "66.249.64.0/27"}, {"ipv6Prefix": "2001:4860::/64"}]})
        return "# a note\n198.51.100.7 ; seen today\n203.0.113.0/24,US,,\n9.8.7.6\n"

    def fetching(self, answer=None):
        return mock.patch("scraper_check.updating.fetch", side_effect=answer or self.answer)

    def run_it(self, answer=None):
        said = StringIO()
        with self.fetching(answer):
            call_command("update_address_lists", stdout=said, stderr=said)
        addresses.forget()
        return said.getvalue()


class UpdateTests(UpdateCase):
    def test_the_weekly_job(self):
        self.assertIn("Hosting companies IPv4: 1", self.run_it())
        for group, address in (("cloud", "203.0.113.9"), ("scrapers", "198.51.100.7"), ("vpn", "198.51.100.7"), ("search", GOOGLE),
                               ("cloud", "5.0.0.9"), ("cloud", "2a::1"), ("vpn", "4.0.0.9"), ("monitors", MONITOR)):
            self.assertTrue(addresses.inside(group, addresses.parse(address)), (group, address))

    def test_people_at_home_and_private_relays_are_no_hosting_company(self):
        self.run_it()
        for address in ("6.0.0.9", "7.0.0.9"):
            self.assertEqual(addresses.groups_of(addresses.parse(address)), ["home"] if address[0] == "7" else [], address)

    def test_companies_with_host_in_their_name(self):
        hosting = names.company("hosting")
        for owner in ("HOSTKEY-USA - HOSTKEY", "KVCNET-2009 - KVCHOSTING.COM LLC", "DIMENOC - HostDime.com, Inc.",
                      "PebbleHost PebbleHost Ltd", "TZULO - tzulo, inc.", "HURRICANE - Hurricane Electric LLC"):
            self.assertTrue(hosting(owner), owner)
        for owner in ("COMCAST-7922 - Comcast Cable Communications, LLC", "ATT-INTERNET4 - AT&T Enterprises, LLC",
                      "T-MOBILE-AS21928 - T-Mobile USA, Inc.", "TWC-11427-TEXAS - Charter Communications Inc",
                      "SPACEX-STARLINK - Space Exploration Technologies Corporation", "AFRIHOST SP (PTY) LTD",
                      "AKAMAI-ASN1 Akamai International B.V.", "FIBERHOST-ASN FIBERHOST S.A.", "CLOUDFLARENET - Cloudflare, Inc."):
            self.assertFalse(hosting(owner), owner)

    def test_another_country_is_home(self):
        with self.switch(HOME_COUNTRIES=["ie"]):
            self.run_it(lambda url: "855769088,855834623,IE\n1,2,US\n" if "user-country-ipv4" in url else self.answer(url))
            self.assertFalse(addresses.abroad(addresses.parse("51.2.1.1")))
            self.assertTrue(addresses.abroad(addresses.parse(HOME)))

    def test_no_home_country(self):
        with self.switch(HOME_COUNTRIES=[], ASK_ABROAD=True):
            self.assertNotIn("Countries IPv4", self.run_it())
            addresses.forget()
            self.assertTrue(addresses.ready())
            self.assertFalse(addresses.abroad(addresses.parse(HOME)))

    def test_nowhere_to_save_them(self):
        with self.switch(LISTS_FILE=""), self.assertRaises(CommandError):
            self.run_it()

    def test_wrong_lists_are_refused_and_the_old_file_kept(self):
        before = self.lists.read_bytes()
        for wrong in (
            lambda url: "0.0.0.0/0" if "avastel" in url else self.answer(url),              # everybody a scraper
            lambda url: "8.0.0.0/7" if "uptimerobot" in url else self.answer(url),          # half the world let through
            lambda url: 1 / 0 if "googlebot" in url else self.answer(url),                  # no Google
            lambda url: "1,2,US\n" if "user-country-ipv4" in url else self.answer(url),     # half the USA
        ):
            with self.assertRaises(CommandError):
                self.run_it(wrong)
            self.assertEqual(self.lists.read_bytes(), before)

    def test_one_small_list_being_down_is_fine(self):
        said = self.run_it(lambda url: 1 / 0 if "torproject" in url or "cloudflare" in url or "applebot" in url else self.answer(url))
        self.assertIn("Tor exits: skipped", said)
        self.assertTrue(addresses.is_cloudflare(addresses.parse(CLOUDFLARE)))

    def test_one_download_for_two_lists(self):
        with self.fetching() as fetched:
            updating.update()
        urls = [call.args[0] for call in fetched.call_args_list]
        self.assertEqual(len(urls), len(set(urls)))

    def test_more_lists_fewer_lists_and_your_own(self):
        with self.switch(LISTS_ON=["Spamhaus DROP"], LISTS_OFF=["Tor exits"],
                         EXTRA_LISTS={"Office": {"group": "vpn", "url": "https://lists.example/vpn.txt"}}):
            used = lists.wanted()
            self.assertIn("Spamhaus DROP", used)
            self.assertNotIn("Tor exits", used)
            self.assertIn("Office: 3", self.run_it())
        said = StringIO()
        call_command("update_address_lists", "--show", stdout=said)
        self.assertIn("opendatacommons.org", said.getvalue())
        self.assertNotIn("Spamhaus", said.getvalue())

    def test_mistakes_in_those_settings(self):
        for wrong in ({"LISTS_ON": ["Nobody's"]}, {"LISTS_OFF": ["Googlebot"]}, {"EXTRA_LISTS": {"A": "https://x"}},
                      {"EXTRA_LISTS": {"A": {"group": "cloud", "url": "http://plain.example"}}},
                      {"EXTRA_LISTS": {"A": {"group": "home", "url": "https://x.example"}}},
                      {"EXTRA_LISTS": {"A": {"group": "cloud", "url": "https://x.example", "format": "xml"}}}):
            with self.switch(**wrong), self.assertRaises(CommandError):
                self.run_it()


class LicenceTests(SimpleTestCase):
    """What is on by default must be free for everybody, companies too. See docs/lists.md."""

    def test_only_free_lists_are_on(self):
        free = ("Published by", "Public domain", "MIT")
        for name, source in lists.SOURCES.items():
            self.assertTrue(source.url.startswith("https://"), name)
            self.assertEqual(source.on, source.terms.startswith(free), name)
            if not source.terms.startswith("Published by the company"):
                self.assertTrue(source.terms_url, name)

    def test_the_package_brings_no_addresses(self):
        for path in Path(addresses.__file__).parent.rglob("*"):
            self.assertNotIn(path.suffix, (".bin", ".netset", ".ipset", ".csv", ".txt"), path)


class AutoUpdateTests(UpdateCase):
    def setUp(self):
        super().setUp()
        self.lock = self.lists.with_suffix(".updating")

    def age(self, days):
        addresses.save(self.lists, {"search": addresses.spans([GOOGLE])}, built=time.time() - days * 86400)
        addresses.forget()

    def test_off_unless_asked_for(self):
        self.age(99)
        self.assertIsNone(updating.if_old())

    def test_old_lists_are_replaced_by_the_site_itself(self):
        with self.switch(AUTO_UPDATE=True), self.fetching():
            self.age(3)
            self.assertIsNone(updating.if_old())
            self.age(8)
            thread = updating.if_old()
            thread.join(30)
        self.assertLess(time.time() - addresses.built(self.lists), 60)
        self.assertFalse(self.lock.exists())

    def test_no_lists_yet(self):
        self.lists.unlink()
        with self.switch(AUTO_UPDATE=True), self.fetching():
            self.assertFalse(addresses.ready())         # looking is what starts it
            for _ in range(300):
                if not self.lock.exists() and self.lists.exists():
                    break
                time.sleep(0.1)
            self.assertTrue(addresses.ready())          # used at once, not in ten minutes
        self.assertTrue(addresses.built(self.lists))

    def test_another_worker_sees_the_first_lists_soon(self):
        kept = self.lists.read_bytes()
        self.lists.unlink()
        self.assertFalse(addresses.ready())
        self.lists.write_bytes(kept)
        self.assertFalse(addresses.ready())
        with mock.patch.object(addresses.time, "monotonic", return_value=time.monotonic() + addresses.RECHECK_NONE + 1):
            self.assertTrue(addresses.ready())

    def test_cut_off_by_a_restart_is_tried_again_sooner(self):
        self.age(8)
        self.lock.touch()
        with self.switch(AUTO_UPDATE=True), self.fetching():
            self.assertIsNone(updating.if_old())
            before = time.time() - updating.CUT_OFF - 60
            os.utime(self.lock, (before, before))
            updating.if_old().join(30)
        self.assertFalse(self.lock.exists())

    def test_one_worker_at_a_time_and_a_failure_waits(self):
        self.age(8)
        with self.switch(AUTO_UPDATE=True), self.fetching(lambda url: 1 / 0), self.assertLogs("scraper_check", "WARNING"):
            updating.if_old().join(30)
            self.assertTrue(self.lock.exists())
            self.assertIsNone(updating.if_old())        # not again right away
            long_ago = time.time() - updating.TRY_AGAIN - 60
            os.utime(self.lock, (long_ago, long_ago))
            updating.if_old().join(30)


class NamesTests(ScraperCheckMixin, SimpleTestCase):
    def test_what_is_a_scraper(self):
        for agent in ("Mozilla/5.0 (compatible; GPTBot/1.2; +https://openai.com/gptbot)", "ClaudeBot/1.0", "Scrapy/2.11",
                      "Mozilla/5.0 (X11; Linux x86_64) HeadlessChrome/143.0.0.0 Safari/537.36"):
            self.assertTrue(names.is_scraper(agent), agent)
        for agent in names.INNOCENT:
            self.assertFalse(names.is_scraper(agent), agent)

    def test_the_packaged_names_are_in_order(self):
        found = names.packaged()
        self.assertGreater(len(found["robots"]), 100)
        for kind in names.KINDS:
            lowered = [name.lower() for name in found[kind]]
            self.assertEqual(len(lowered), len(set(lowered)), kind)

    def test_what_may_not_be_in_a_names_file(self):
        good = {kind: ["goodname"] for kind in names.KINDS}
        self.assertEqual(names.checked(good), good)
        for wrong in ([], {}, {**good, "scrapers": ["chrome"]}, {**good, "scrapers": ["googlebot"]}, {**good, "scrapers": ["bot"]},
                      {**good, "scrapers": [".*bot(a|b)"]}, {**good, "robots": ["a\nDisallow: /"]}, {**good, "hosting": ["verizon"]},
                      {**good, "robots": ["x" * 90]}, {**good, "robots": [5]}, {**good, "scrapers": ["goodname"] * 700}):
            with self.assertRaises(ValueError):
                names.checked(wrong)

    def test_newer_names_only_when_asked_for_and_only_good_ones(self):
        path = names.downloaded_path()
        path.write_text(json.dumps({**names.packaged(), "scrapers": ["brandnewbot"]}), encoding="utf-8")
        self.assertFalse(names.is_scraper("BrandNewBot/1"))
        with self.switch(UPDATE_NAMES=True):
            names.forget()
            self.assertTrue(names.is_scraper("BrandNewBot/1"))
            path.write_text('{"scrapers": ["mozilla"]}', encoding="utf-8")
            names.forget()
            self.assertFalse(names.is_scraper("Mozilla/5.0"))
            with self.assertRaises(ValueError):
                names.save('{"scrapers": ["mozilla"]}')

    def test_names_of_your_own(self):
        with self.switch(ASK_NAMES=["OddThing"]):
            self.assertTrue(names.is_scraper("oddthing/2.0"))


class DocsTests(SimpleTestCase):
    """What the documentation says exists, and what exists is in it."""
    DOCS = Path(__file__).parents[1] / "docs"

    def text(self, name):
        return (self.DOCS / name).read_text(encoding="utf-8")

    def test_every_setting(self):
        from scraper_check.conf import DEFAULTS

        documented = set(re.findall(r"^### `(\w+)`", self.text("settings.md"), re.M))
        self.assertEqual(documented, set(DEFAULTS))

    def test_every_list(self):
        text = self.text("lists.md")
        for name, source in lists.SOURCES.items():
            self.assertIn(f"| {name} |", text)
            if source.terms_url:
                self.assertIn(source.terms_url, text)

    def test_every_system_check(self):
        import scraper_check.checks as checks

        ids = set(re.findall(r"scraper_check\.([EWI]\d+)", Path(checks.__file__).read_text(encoding="utf-8")))
        self.assertEqual(ids, set(re.findall(r"^\| `scraper_check\.([EWI]\d+)`", self.text("troubleshooting.md"), re.M)))
