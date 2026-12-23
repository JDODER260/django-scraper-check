# Keeping it up to date

Addresses change hands. A list from half a year ago asks people for nothing and misses the scrapers. **Update every week.**

## Let the site do it

```python
SCRAPER_CHECK = {"AUTO_UPDATE": True, ...}
```

When the lists are a week old, one worker downloads new ones on the side, while the site goes on working. All
workers pick them up within ten minutes, with no restart. If it fails, it is tried again six hours later, and the old
lists stay in use. The folder of `LISTS_FILE` must be writable for the site.

This suits a server with a normal disk. The work takes under a minute and a few hundred MB of memory for that time, so on
a very small server use one of the ways below. On platforms that throw the disk away at every deploy, run
`update_address_lists` in the build step as well.

## Or run it yourself

=== "cron"

    As the user your site runs as (`crontab -e`):

    ```
    30 4 * * 0  cd /srv/mysite && venv/bin/python manage.py update_address_lists
    ```

=== "systemd"

    ```ini title="/etc/systemd/system/address-lists.service"
    [Service]
    Type=oneshot
    User=mysite
    WorkingDirectory=/srv/mysite
    ExecStart=/srv/mysite/venv/bin/python manage.py update_address_lists
    ```

    ```ini title="/etc/systemd/system/address-lists.timer"
    [Timer]
    OnCalendar=Sun 04:30
    RandomizedDelaySec=1h
    Persistent=true

    [Install]
    WantedBy=timers.target
    ```

=== "Celery"

    ```python
    @shared_task
    def update_address_lists():
        from scraper_check.updating import update
        update()
    ```

`manage.py check` warns when the lists are over 30 days old.

## The package itself

New scrapers turn up all the time, so each release brings new names. Let
[Dependabot](https://docs.github.com/en/code-security/dependabot) tell you about one:

```yaml title=".github/dependabot.yml"
version: 2
updates:
  - package-ecosystem: pip
    directory: "/"
    schedule: {interval: weekly}
```

## Newer names

With `"UPDATE_NAMES": True`, the weekly update also fetches the newest
[`names.json`](https://github.com/JDODER260/django-scraper-check/blob/main/scraper_check/data/names.json) from this project's
GitHub page, so a scraper somebody reports on Monday can be known to your site by the weekend, with no release in between.

It is off by default, because it means trusting this project's page every week and not only when you upgrade. What comes from
there is treated as a stranger's: plain names only, never code or patterns, not too many, and the whole file is refused if a
name in it would match a real browser, a search engine or a link preview. The worst a wrong name can do is show somebody the
check.
