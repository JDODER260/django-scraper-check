"""Turn every django.po into the django.mo that Django reads:  python tools/translations.py

    --check     only say whether they are up to date
Needs Babel (it is in the "dev" group). The .mo files are in git, so that installing needs nothing.
"""
import io
import sys
from pathlib import Path

from babel.messages.mofile import read_mo, write_mo
from babel.messages.pofile import read_po

LOCALE = Path(__file__).parents[1] / "scraper_check" / "locale"


def words(catalog):
    return {message.id: message.string for message in catalog if message.id}


def main():
    first, wrong = None, []
    for source in sorted(LOCALE.glob("*/LC_MESSAGES/django.po")):
        with source.open("rb") as f:
            catalog = read_po(f, locale=source.parts[-3])
        found = words(catalog)
        first = first or set(found)
        if set(found) != first or not all(found.values()):
            wrong.append(f"{source.parts[-3]}: a sentence is missing")
        compiled = source.with_suffix(".mo")
        if "--check" in sys.argv:
            if not compiled.exists() or words(read_mo(io.BytesIO(compiled.read_bytes()))) != found:
                wrong.append(f"{source.parts[-3]}: run python tools/translations.py")
        else:
            with compiled.open("wb") as f:
                write_mo(f, catalog)
    if wrong:
        sys.exit("\n".join(wrong))


if __name__ == "__main__":
    main()
