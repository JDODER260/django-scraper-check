"""Downloading the lists: by `manage.py update_address_lists`, or by the site itself (AUTO_UPDATE)."""
import contextlib
import logging
import os
import threading
import time
import urllib.request
from pathlib import Path

from . import addresses, lists, names
from .conf import conf

log = logging.getLogger(__name__)

BIGGEST = 80 * 1024 * 1024      # no list is near this
TRY_AGAIN = 6 * 60 * 60         # seconds before a failed update by the site itself is tried again
CUT_OFF = 30 * 60               # one that never finished, because the site was restarted in the middle


class Refused(Exception):
    """The new lists aren't good enough to use. The old file is kept."""


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; address list update)"})     # noqa: S310
    with urllib.request.urlopen(request, timeout=60) as answer:     # noqa: S310 - https (or the owner's own file)
        whole = answer.read(BIGGEST + 1)
    if len(whole) > BIGGEST:
        raise ValueError("far too big")
    return whole.decode("utf-8", "replace")


def _new_names(say, warn):
    if conf.UPDATE_NAMES:
        try:
            names.save(fetch(names.URL))
            say("Newest names: saved")
        except Exception as e:  # noqa: BLE001 - the ones we have are fine
            warn(f"Newest names: skipped ({e})")


def update(say=lambda text: None, warn=log.warning):
    """Download every list and save the file; how many addresses or networks each list had.

    One list being down is only reported, unless it is a needed one. A pile that came back
    far too small or too wide is refused, and the old file kept.
    """
    if not conf.LISTS_FILE:
        raise Refused("SCRAPER_CHECK['LISTS_FILE'] isn't set, so there is nowhere to save the lists.")
    if wrong := lists.problems():
        raise Refused(" ".join(wrong))
    _new_names(say, warn)
    rows = {group: {4: [], 6: []} for group in addresses.GROUPS}
    sources, last_fetched = {}, (None, None)
    for name, source in sorted(lists.wanted().items(), key=lambda item: item[1].url):     # one download for two lists
        try:
            if last_fetched[0] != source.url:
                last_fetched = (None, None)
                last_fetched = (source.url, fetch(source.url))
            found = source.read(last_fetched[1])
            spans = found if isinstance(found, dict) else addresses.spans(found)
        except Exception as e:  # noqa: BLE001 - one list down shouldn't lose the others
            if source.needed:
                raise Refused(f"{name}: {e} (needed; the old file is kept)") from e
            warn(f"{name}: skipped ({e})")
            continue
        sources[name] = sum(len(part) for part in spans.values())
        for version, part in spans.items():
            rows[source.group][version] += part
    groups = {group: {version: addresses.joined(part) for version, part in both.items()} for group, both in rows.items()}
    refuse_odd(groups)
    addresses.save(conf.LISTS_FILE, groups, sources)
    for name in lists.wanted():
        if name in sources:
            say(f"{name}: {sources[name]:,}")
    return sources


def refuse_odd(groups):
    """Half a list of a country would send half its people to the check, and so on: refuse those."""
    def size(group):
        return sum(last - first + 1 for first, last in groups[group][4])

    usa = "US" in {code.upper() for code in conf.HOME_COUNTRIES}     # the one whose size is known here
    wrong = [name for name, bad in {
        "home countries": conf.HOME_COUNTRIES and (not size("home") or usa and (size("home") < 1_200_000_000 or len(groups["home"][6]) < 10_000)),
        "cloud": len(groups["cloud"][4]) < 1000,
        "search": not groups["search"][4],
    }.items() if bad]
    # Gone wrong the other way: nobody's list covers a quarter of the internet.
    wrong += [group for group in ("cloud", "scrapers", "vpn") if size(group) > 1_100_000_000]
    # Let through without a look, so these must stay small.
    wrong += [group for group in ("search", "monitors") if size(group) > 20_000_000]
    if wrong:
        raise Refused("Came back wrong, the old file is kept: " + ", ".join(wrong))


# ------------------------------------------------------------------ by the site itself

def _our_turn(lock):
    """One worker at a time, and after a failure not again for a while."""
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
        if lock.exists() and time.time() - lock.stat().st_mtime > (TRY_AGAIN if lock.stat().st_size else CUT_OFF):
            lock.unlink(missing_ok=True)
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        return True
    except OSError:
        return False


def _in_background(lock):
    try:
        update()
        addresses.look_again()
        lock.unlink(missing_ok=True)
        log.info("scraper check: new address lists")
    except Exception as e:      # noqa: BLE001 - tried again in TRY_AGAIN; the old lists still work
        log.warning("scraper check: the address lists were not updated: %s", e)
        with contextlib.suppress(OSError):
            lock.write_text("failed", encoding="ascii")


def if_old():
    """Start an update beside the site's work, if the lists are missing or old and it was asked for."""
    if not (conf.AUTO_UPDATE and conf.ENABLED and conf.LISTS_FILE):
        return None
    if time.time() - addresses.built(conf.LISTS_FILE) < conf.UPDATE_DAYS * 86400:
        return None
    lock = Path(conf.LISTS_FILE).with_suffix(".updating")
    if not _our_turn(lock):
        return None
    thread = threading.Thread(target=_in_background, args=(lock,), name="scraper-check-lists", daemon=True)
    thread.start()
    return thread
