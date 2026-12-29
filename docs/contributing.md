# Help make it better

You don't have to write code. Whoever runs this on a real site knows things nobody else does: which rule stopped a customer,
and which scraper walked straight past.

!!! danger "Never post somebody's internet address"
    An issue is public for ever. Say what kind of address it was ("a home connection in Spain", "the network of a hospital").
    The [form for a security problem](https://github.com/JDODER260/django-scraper-check/security/advisories/new) is private.

## A real person was asked

[Tell us](https://github.com/JDODER260/django-scraper-check/issues/new?template=person-asked.yml). `manage.py explain_address`
says which list it was. These come first: a scraper that gets in is a nuisance, a customer who is asked for nothing is a
loss.

## A scraper got through

[Tell us](https://github.com/JDODER260/django-scraper-check/issues/new?template=scraper-got-in.yml) the name it gave (its
User-Agent) and how it behaved.

## Your numbers

```
python manage.py scraper_report
```

prints how many were asked and how many passed, by reason. Read it, and if you like,
[paste it here](https://github.com/JDODER260/django-scraper-check/issues/new?template=numbers.yml). **The package never sends
anything by itself.** A reason with a high share of passes on many sites is a rule that needs changing.

## A name

A new scraper, a hosting company that isn't noticed, or one that's there by mistake: they are plain words in one file,
[`names.json`](https://github.com/JDODER260/django-scraper-check/edit/main/scraper_check/data/names.json). GitHub lets you
change it in the browser and makes the pull request for you.

* `scrapers`: a part of the User-Agent, at least 5 letters, that no browser or search engine has
* `hosting`, `vpn`: whole words of a company's name as the routing tables have it. Look one up at
  [bgp.tools](https://bgp.tools/)
* `not_hosting`: companies whose networks carry ordinary people

Say where you saw it. The tests refuse a name that would hit people's browsers. Sites with `UPDATE_NAMES` have it within a
week of the merge, everybody else with the next release.

## A list

[Suggest one](https://github.com/JDODER260/django-scraper-check/issues/new?template=new-list.yml). To be on by default it
must be free for everybody, companies too, and say so in writing, or be published by the company it is about, for this. "It's on the internet" is not a licence.

## A language

Copy `scraper_check/locale/de` to your language's code, translate the eight sentences in `django.po`, and run
`python tools/translations.py`. If you'd rather not, paste the eight sentences in an issue.

## Code

```
git clone https://github.com/JDODER260/django-scraper-check.git
cd django-scraper-check
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e . --group dev
python manage.py test
ruff check .
```

The tests run on SQLite. `TEST_POSTGRES=localhost python manage.py test` runs them on a PostgreSQL there.

`python example/manage.py migrate`, then `python example/manage.py runserver`, is a little site to try things on, with
Turnstile's test keys.

What we go by:

* **It never blocks an address**, it only asks, and when something breaks, people get in.
* **The server sends nothing** about a site or its visitors to anybody.
* **No dependencies** but Django and its asgiref.
* Plain words, in the pages and in the code.
* A bug comes with a test that fails without the fix.

A new setting goes in `conf.py` and in `docs/settings.md`, a new list in `lists.py` and (with `python tools/lists_table.py`)
in `docs/lists.md`. Tests hold the documentation to that.

## What runs by itself

* Every pull request is tested on all supported versions of Python and Django, and on PostgreSQL.
* Every Monday every list is downloaded. If one is gone or changed its shape, an issue is opened.
* The same job compares the AI crawlers' names with [ai.robots.txt](https://github.com/ai-robots-txt/ai.robots.txt), and
  lists new ones in an issue for a person to look at.

## Making a release

For whoever looks after the project. Once, before the very first release:

1. Make an account at [pypi.org](https://pypi.org/account/register/) and switch on two-factor sign-in.
2. Open [Publishing](https://pypi.org/manage/account/publishing/) in your account, and under *Add a new pending publisher*,
   GitHub, fill in: project name `django-scraper-check`, owner `JDODER260`, repository `django-scraper-check`, workflow
   `release.yml`, environment `pypi`.

Then, every time:

1. Raise the last number of `__version__` in `scraper_check/__init__.py` (0.3.1, 0.3.2...; the others only when the owner says so), and write what changed in `CHANGELOG.md`.
2. Push, and wait for the tests.
3. On GitHub: **Releases > Draft a new release**, a new tag `v` + the version (`v0.2.0`), **Publish release**.

GitHub tests it, builds it and puts it on PyPI. There is no password or token anywhere: PyPI knows this repository
([trusted publishing](https://docs.pypi.org/trusted-publishers/)). A version number can only ever be used once.
