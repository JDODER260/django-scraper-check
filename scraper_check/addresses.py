"""Whose address is this? The lists the "Are you human?" check goes by.

The lists are one packed file of address ranges: rented servers ("cloud"), known
scrapers and attackers ("scrapers"), VPN servers and Tor ("vpn"), every address used
in HOME_COUNTRIES ("home"), Google's and Bing's own crawlers ("search") and Cloudflare's
edge ("cloudflare"). `manage.py update_address_lists` downloads them and saves the file
to LISTS_FILE; run it once to start and then every week. Every worker picks a new file
up within ten minutes, with no restart.

The lists are read the first time a visitor has to be judged, so a worker process or a
manage.py command never carries them. IPv6 is kept as /64 networks (one home or one
server), which is all anybody needs to tell visitors apart.
"""
import ipaddress
import json
import struct
import sys
import threading
import time
from array import array
from bisect import bisect_right
from functools import lru_cache
from pathlib import Path

from .conf import conf

GROUPS = ("cloud", "scrapers", "vpn", "home", "search", "cloudflare")
MAGIC = b"ADDRLST1"
RECHECK = 600       # seconds between looks for a newer file

#: Cloudflare's edge, from https://www.cloudflare.com/ips/ : used when a file has none.
CLOUDFLARE = (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18",
    "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17",
    "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
    "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32",
    "2a06:98c0::/29", "2c0f:f248::/32",
)

_lock = threading.Lock()
_lists = None           # {"cloud.4": (firsts, lasts), ...}
_built = 0              # when the lists in memory were made
_looked = 0.0


# ------------------------------------------------------------------ the packed file

def spans(networks):
    """{4: [[first, last], ...], 6: [...]} for a pile of addresses and networks, joined up."""
    found = {4: [], 6: []}
    for text in networks:
        try:
            net = ipaddress.ip_network(str(text or "").strip(), strict=False)
        except ValueError:
            continue
        first, last = int(net.network_address), int(net.broadcast_address)
        if net.version == 6:
            first, last = first >> 64, last >> 64
        found[net.version].append((first, last))
    return {version: joined(rows) for version, rows in found.items()}


def joined(rows):
    out = []
    for first, last in sorted(rows):
        if out and first <= out[-1][1] + 1:
            if last > out[-1][1]:
                out[-1][1] = last
        else:
            out.append([first, last])
    return out


def _little_endian(numbers):
    if sys.byteorder != "little":
        numbers = array(numbers.typecode, numbers)
        numbers.byteswap()
    return numbers


def save(path, groups, sources=None, built=None):
    """Write {"cloud": {4: spans, 6: spans}, ...}: whole, then swapped in, so never half a file."""
    counts, body = {}, []
    for group in GROUPS:
        for version, code in ((4, "I"), (6, "Q")):
            rows = (groups.get(group) or {}).get(version) or []
            counts[f"{group}.{version}"] = len(rows)
            for side in (0, 1):
                body.append(_little_endian(array(code, [row[side] for row in rows])).tobytes())
    head = json.dumps({"built": int(built or time.time()), "sources": sources or {}, "counts": counts}).encode()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    with part.open("wb") as f:
        f.write(MAGIC + struct.pack("<I", len(head)) + head)
        for piece in body:
            f.write(piece)
    part.replace(path)


def _head(f):
    if f.read(len(MAGIC)) != MAGIC:
        raise ValueError("not an address list")
    return json.loads(f.read(struct.unpack("<I", f.read(4))[0]))


def built(path):
    """When a file's lists were made; 0 if there is no good file there."""
    try:
        with Path(path).open("rb") as f:
            return int(_head(f)["built"])
    except (OSError, ValueError, KeyError, struct.error):
        return 0


def read(path):
    """({"cloud.4": (firsts, lasts), ...}, the file's first part). A short or odd file is a ValueError."""
    found = {}
    with Path(path).open("rb") as f:
        head = _head(f)
        for group in GROUPS:
            for version, code in ((4, "I"), (6, "Q")):
                key = f"{group}.{version}"
                sides = []
                for _ in (0, 1):
                    numbers = array(code)
                    size = head["counts"].get(key, 0) * numbers.itemsize
                    piece = f.read(size)
                    if len(piece) != size:
                        raise ValueError("half a file")
                    numbers.frombytes(piece)
                    sides.append(_little_endian(numbers))
                found[key] = tuple(sides)
    return found, head


def _load():
    global _lists, _built, _looked
    now = time.monotonic()
    if _lists is not None and now - _looked < RECHECK:
        return _lists
    with _lock:
        if _lists is not None and now - _looked < RECHECK:
            return _lists
        _looked = now
        made = built(conf.LISTS_FILE) if conf.LISTS_FILE else 0
        if made and (_lists is None or made != _built):
            try:
                _lists, _built = read(conf.LISTS_FILE)[0], made
            except (OSError, ValueError, KeyError, struct.error):
                pass            # a bad new file: what we have is better
        if _lists is None:
            _lists = {}
    return _lists


def ready():
    """Whether there are lists. Without them Google's crawler can't be told from somebody
    using its name, so then nobody is asked anything."""
    return bool(_load().get("search.4", ((),))[0])


def forget():
    """Read the files again next time (tests, and after an update)."""
    global _lists, _built, _looked
    with _lock:
        _lists, _built, _looked = None, 0, 0.0


# ------------------------------------------------------------------ asking

def parse(text):
    """The address as ipaddress has it (an IPv4 one dressed as IPv6 undressed), or None."""
    try:
        address = ipaddress.ip_address(str(text or "").strip())
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


def _inside(rows, address):
    if not rows or not rows[0]:
        return False
    number = int(address) if address.version == 4 else int(address) >> 64
    i = bisect_right(rows[0], number) - 1
    return i >= 0 and number <= rows[1][i]


def inside(group, address):
    return _inside(_load().get(f"{group}.{address.version}"), address)


@lru_cache(maxsize=8)
def _typed_in(networks):
    return spans(networks)


def among(networks, address):
    """Whether it is in a setting's list of addresses and networks."""
    return _inside(tuple(zip(*_typed_in(tuple(networks))[address.version])), address)


_EDGE = {f"{v}": tuple(zip(*rows)) for v, rows in spans(CLOUDFLARE).items()}


def is_cloudflare(address):
    return _inside(_EDGE[str(address.version)], address) or inside("cloudflare", address)


def abroad(address):
    """Outside HOME_COUNTRIES. False too when it can't be told (no list of them)."""
    rows = _load().get(f"home.{address.version}")
    return bool(rows and rows[0]) and not _inside(rows, address)


def is_local(address):
    """This computer or a private network: nginx's neighbours, the deploy's own check, tests."""
    return address.is_loopback or address.is_private or address.is_link_local or address.is_unspecified


def visitor(request, header):
    """The visitor's real address, or None when it can't be told for sure.

    `header` is where this site's nginx puts the address that connected to it
    ("HTTP_X_REAL_IP", or "HTTP_X_FORWARDED_FOR", whose last entry is the one nginx
    added: anything before that is only what the visitor typed). It is read only when
    the connection comes from this server itself, where nginx runs.

    When that address is Cloudflare's, the visitor is the one Cloudflare names in
    CF-Connecting-IP; from anywhere else that header is made up and ignored. Cloudflare's
    own addresses are never judged: that would be judging everybody at once.
    """
    address = parse(request.META.get("REMOTE_ADDR"))
    if address is None or is_local(address):
        passed_on = parse((request.META.get(header) or "").split(",")[-1])
        address = passed_on or address
    if address is None or is_local(address):
        return address
    if is_cloudflare(address):
        address = parse(request.META.get("HTTP_CF_CONNECTING_IP"))
        if address is None or is_local(address) or is_cloudflare(address):
            return None
    return address
