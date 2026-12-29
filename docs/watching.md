# Is it working?

## In the admin

**Watched addresses > Is it working?** shows

* what is set up wrong, and the address the site sees *you* at
* who was asked in the last 30 days, and **how many of them passed, by reason**
* whether any address you type in would be asked, and why

Programs don't pass. So a reason with many asked and few passed does its job, and a reason with a high share of passes
stops real people. If that is "Rented server", your customers may sit behind a company network: put it in `ALLOW_IPS`.

**Watched addresses** are the traffic watcher's finds. Tick *let in* to never ask one again, or add one by hand.
**Checks shown each day** are the daily numbers.

## On the command line

```
python manage.py explain_address 203.0.113.9 --name "curl/8.5"
python manage.py scraper_report
python manage.py learn_from_visits --dry-run      # what LEARN would find now
python manage.py try_rules --log access.log      # who would each rule have asked?
python manage.py kept_about 203.0.113.9          # what is kept about them; --delete takes it away
```

`scraper_report` prints the numbers and sends nothing. They hold no address, no page and no name of your site, so if you
like, [share them](contributing.md#your-numbers): it is how we learn which rules stop people.

## In the log

The logger is `scraper_check`. It says when the keys are wrong, when the provider is down, when lists couldn't be updated,
and when visitors come through a proxy nobody told it about.
