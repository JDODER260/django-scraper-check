"""Who would have been asked? Every rule over the visits of the days before. Nothing is saved, nobody is asked."""
from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings

from ... import addresses, past
from ...conf import conf
from .learn_from_visits import tell

UNTOLD = ("Not tried: the headers a real browser sends, because nobody writes those down.",
          "Not tried either: cookies, sign-ins and passes, because a log doesn't hold them. See --from.")


class Command(BaseCommand):
    help = "Count how many past visitors each rule would have asked, and how many of those look like real people."

    def add_arguments(self, parser):
        source = parser.add_mutually_exclusive_group(required=True)
        source.add_argument("--log", nargs="+", metavar="FILE", help="Access logs of nginx or Apache, .gz too.")
        source.add_argument("--from", dest="source", metavar="my.function", help="A function of yours that yields PastVisit rows.")
        parser.add_argument("--days", type=int, default=7, help="How many days back (7).")
        parser.add_argument("--straight-to", nargs="+", metavar="/PATH/", help="Try these for ASK_STRAIGHT_TO.")
        parser.add_argument("--abroad", action="store_true", help="Try ASK_ABROAD.")

    def handle(self, *args, log, source, days, straight_to, abroad, **options):
        from django.conf import settings

        if not addresses.ready():
            raise CommandError("There are no address lists yet: run manage.py update_address_lists first.")
        for path in straight_to or ():
            # Git Bash on Windows turns /shop/ into C:/Program Files/Git/shop/ on the way here.
            if not path.startswith("/"):
                raise CommandError(f"--straight-to: {path} doesn't start with a /. (In Git Bash, put MSYS_NO_PATHCONV=1 before the command.)")
        tried = {**settings.SCRAPER_CHECK, "ASK_STRAIGHT_TO": straight_to or conf.ASK_STRAIGHT_TO,
                 "ASK_ABROAD": abroad or conf.ASK_ABROAD, "VISITOR_COOKIE": conf.VISITOR_COOKIE or "the visitor's cookie"}
        try:
            with override_settings(SCRAPER_CHECK=tried):
                trial = past.Trial(days).run(past.from_logs(log) if log else past.from_site(source))
        except past.Unreadable as e:
            raise CommandError(str(e)) from None
        tell(self, trial.reader, days)
        self.show(trial)
        for text in UNTOLD[:2 if log else 1]:
            self.stdout.write(text)

    def show(self, trial):
        line = "{:<44}{:>9}{:>9}{:>11}{:>8}{:>8}".format
        self.stdout.write(f"{len(trial.who):,} visitors.\n\n" + line("", "Would be", "By this", "Signed", "", "Looked"))
        self.stdout.write(line("Rule", "asked", "alone", "in", "Passed", "round"))
        for _, words, asked, alone, people in trial.rows():
            if asked:
                self.stdout.write(line(words, f"{asked:,}", f"{alone:,}", *(f"{people[sign]:,}" for sign in past.SIGNS)))
        everybody = [who for who, why in trial.asked.items() if why]
        self.stdout.write(line("Any rule", f"{len(everybody):,}", "", *(f"{n:,}" for n in trial.people(everybody).values())))
        self.stdout.write("\nThe last three are signs of a person: signed in, passed a check, or opened three pages from one another. "
                          "Somebody who opens one link and leaves shows none, and looks the same as a program.")
