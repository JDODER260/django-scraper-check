"""The AI crawlers' names for robots.txt, from https://github.com/ai-robots-txt/ai.robots.txt (MIT).

    python tools/robots_names.py            what is new there, and what is gone
    python tools/robots_names.py --write    put them in scraper_check/data/names.json

Only names go in, and a person looks at them before they are used. Python's own library is enough.
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

THEIRS = "https://raw.githubusercontent.com/ai-robots-txt/ai.robots.txt/main/robots.json"
OURS = Path(__file__).parents[1] / "scraper_check" / "data" / "names.json"
PLAIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._+-]{1,38}[A-Za-z0-9.-]")

# Search engines and link previews: turning them away hides the site from people.
# And words so common that they would match somebody else.
LEFT_OUT = {
    "applebot", "bravebot", "facebookexternalhit", "kagi-fetcher",
    "code", "dot", "instinct", "lcc", "muse", "nbot", "openai", "operator", "scout", "spider", "yak",
}
ALSO = ("DataForSeoBot", "Geedo")       # not AI, but they copy whole shops


def chosen(theirs):
    found = {}
    for name in (*theirs, *ALSO):
        if PLAIN.fullmatch(name) and not name.startswith("_") and name.lower() not in LEFT_OUT:
            found.setdefault(name.lower(), name)
    return sorted(found.values(), key=str.lower)


def main():
    with urllib.request.urlopen(THEIRS, timeout=30) as answer:
        new = chosen(json.loads(answer.read(5_000_000)))
    data = json.loads(OURS.read_text(encoding="utf-8"))
    old = {name.lower() for name in data["robots"]}
    added = [name for name in new if name.lower() not in old]
    gone = sorted(old - {name.lower() for name in new})
    if "--write" in sys.argv:
        data["robots"] = new
        text = json.dumps(data, indent=2, ensure_ascii=False)
        # Names side by side instead of one a line.
        text = re.sub(r"\[\n\s+(.*?)\n\s+\]", lambda m: _rows(m[1]), text, flags=re.S)
        OURS.write_text(text + "\n", encoding="utf-8", newline="\n")
        print(f"{len(new)} names written")
        return
    if added:
        print("New there, not here:\n" + "\n".join(f"- `{name}`" for name in added))
    if gone:
        print("Here, no longer there:\n" + "\n".join(f"- `{name}`" for name in gone))


def _rows(names):
    rows, row = [], "    "
    for name in re.split(r",\n\s+", names):
        if len(row) + len(name) > 118:
            rows.append(row.rstrip())
            row = "    "
        row += name + ", "
    rows.append(row.rstrip(", "))
    return "[\n" + "\n".join(rows) + "\n  ]"


if __name__ == "__main__":
    main()
