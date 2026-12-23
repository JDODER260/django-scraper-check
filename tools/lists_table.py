"""The table in docs/lists.md, from scraper_check/lists.py:  python tools/lists_table.py"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).parents[1]
sys.path.insert(0, str(HERE))
os.environ["DJANGO_SETTINGS_MODULE"] = "tests.settings"
from scraper_check.lists import SOURCES  # noqa: E402

START, END = "<!-- table: {} -->", "<!-- end -->"


def rows(on):
    out = ["| List | For | Terms |", "| --- | --- | --- |"]
    for name, source in SOURCES.items():
        if source.on is on:
            terms = f"[{source.terms}]({source.terms_url})" if source.terms_url else source.terms
            out.append(f"| {name} | {source.group} | {terms} |")
    return "\n".join(out)


def main():
    page = HERE / "docs" / "lists.md"
    text = page.read_text(encoding="utf-8")
    for which, on in (("on", True), ("off", False)):
        start = START.format(which)
        before, rest = text.split(start)
        text = f"{before}{start}\n{rows(on)}\n{END}{rest.split(END, 1)[1]}"
    page.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
