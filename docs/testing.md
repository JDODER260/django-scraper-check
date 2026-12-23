# Testing

The keys aren't set in your tests, so nothing changes in them: nobody is asked. To try your own rules, switch it on with a
few made-up lists:

```python
from django.test import TestCase
from scraper_check.testing import CHROME, HOME, SCRAPER, ScraperCheckMixin

class CheckTests(ScraperCheckMixin, TestCase):
    def test_the_app_is_never_asked(self):
        response = self.client.get("/api/things/", secure=True, HTTP_X_REAL_IP=SCRAPER)
        self.assertEqual(response.status_code, 200)

    def test_a_scraper_is(self):
        response = self.client.get("/", secure=True, HTTP_X_REAL_IP=SCRAPER, **CHROME)
        self.assertEqual(response.status_code, 403)

    def test_a_customer_is_not(self):
        response = self.client.get("/", secure=True, HTTP_X_REAL_IP=HOME, **CHROME)
        self.assertEqual(response.status_code, 200)
```

`HTTP_X_REAL_IP` is whatever your `ADDRESS_HEADER` is. `with self.switch(ASK_ABROAD=True):` changes a setting for a moment.

On your own computer, use the providers' test keys. Turnstile's always pass: `1x00000000000000000000AA` and
`1x0000000000000000000000000000000AA`. Your own computer is never asked, but `/human/` always shows the page.
