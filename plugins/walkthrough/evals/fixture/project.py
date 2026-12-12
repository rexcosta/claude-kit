"""The files of the test project of the walkthrough test cases: a small weather client that gets a rate limiter.

`COMMITS` gives the commits of the branch `add-rate-limit` on top of `BASE`. Each commit is (message, {path: text}).
A commit gives the full text of each file that it adds or changes. Python 3.9, standard library only."""

BASE_README = '''# weather-client

A small Python client for the weather service.

## Use

```python
import client

print(client.current("Lisbon"))
print(client.forecast("Lisbon", days=5))
```

## Tests

```bash
python3 -m unittest discover -s tests
```
'''

BASE_SETTINGS = '''"""The settings of the weather client."""

BASE_URL = "https://weather.example.com/v1"
TIMEOUT = 10  # seconds
'''

BASE_CLIENT = '''"""A small client for the weather service."""
import json
import urllib.parse
import urllib.request

import settings

_open = urllib.request.urlopen  # the tests replace this


def get(path, params=None):
    """Get a path of the service, and return its JSON data."""
    url = settings.BASE_URL + path
    if params:
        url += "?" + urllib.parse.urlencode(sorted(params.items()))
    with _open(url, timeout=settings.TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8"))


def current(city):
    """The weather in a city now."""
    return get("/current", {"city": city})


def forecast(city, days=3):
    """The forecast for a city, for a number of days."""
    if not 1 <= days <= 14:
        raise ValueError("days must be from 1 to 14")
    return get("/forecast", {"city": city, "days": days})
'''

BASE_TEST_CLIENT = '''import io
import json
import unittest

import client


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class ClientCase(unittest.TestCase):
    def setUp(self):
        self.urls = []
        self._open = client._open
        client._open = self.open
        self.addCleanup(setattr, client, "_open", self._open)

    def open(self, url, timeout=None):
        self.urls.append(url)
        return FakeResponse(json.dumps({"ok": True}).encode("utf-8"))


class TestGet(ClientCase):
    def test_get_returns_the_json_data(self):
        self.assertEqual(client.get("/current"), {"ok": True})
        self.assertEqual(self.urls, ["https://weather.example.com/v1/current"])

    def test_get_sorts_the_parameters(self):
        client.get("/forecast", {"days": 2, "city": "Porto"})
        self.assertEqual(self.urls, ["https://weather.example.com/v1/forecast?city=Porto&days=2"])


class TestForecast(ClientCase):
    def test_forecast_refuses_too_many_days(self):
        with self.assertRaises(ValueError):
            client.forecast("Porto", days=15)
        self.assertEqual(self.urls, [])


if __name__ == "__main__":
    unittest.main()
'''

BASE = ("Add the weather client", {"README.md": BASE_README, "settings.py": BASE_SETTINGS, "client.py": BASE_CLIENT,
                                  "tests/test_client.py": BASE_TEST_CLIENT, ".gitignore": "__pycache__/\n"})

# ---- Commit 1: the limiter and its tests ----

LIMITER = '''"""A token bucket that limits how often the client calls the service."""
import time


class TokenBucket:
    """A bucket of tokens. Each request takes one token, and the bucket fills again with time."""

    def __init__(self, rate, capacity, clock=time.monotonic):
        if rate <= 0 or capacity < 1:
            raise ValueError("rate must be more than 0, and capacity must be 1 or more")
        self.rate = rate            # tokens for each second
        self.capacity = capacity    # the most tokens that the bucket holds
        self._clock = clock
        self._tokens = float(capacity)
        self._last = clock()

    def _refill(self):
        """Add the tokens for the time since the last call."""
        now = self._clock()
        self._tokens = min(self.capacity, self._tokens + (now - self._last) * self.rate)
        self._last = now

    def take(self, tokens=1):
        """Take tokens if the bucket has them. Return True if it took them."""
        self._refill()
        if tokens > self._tokens:
            return False
        self._tokens -= tokens
        return True

    def wait_time(self, tokens=1):
        """The seconds until the bucket has the tokens. 0 if it has them now."""
        self._refill()
        missing = tokens - self._tokens
        return max(0.0, missing / self.rate)


def per_minute(requests, burst=None):
    """A bucket for a number of requests each minute. `burst` is the capacity (default: the requests)."""
    return TokenBucket(requests / 60.0, burst if burst is not None else requests)
'''

TEST_LIMITER = '''import unittest

import limiter


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def tick(self, seconds):
        self.now += seconds


class TestTake(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.bucket = limiter.TokenBucket(rate=2, capacity=3, clock=self.clock)

    def test_a_full_bucket_gives_its_capacity(self):
        self.assertEqual([self.bucket.take() for _ in range(4)], [True, True, True, False])

    def test_the_bucket_fills_with_time(self):
        for _ in range(3):
            self.bucket.take()
        self.clock.tick(0.5)
        self.assertTrue(self.bucket.take())
        self.assertFalse(self.bucket.take())

    def test_the_bucket_does_not_fill_above_its_capacity(self):
        self.clock.tick(60)
        self.assertEqual([self.bucket.take() for _ in range(4)], [True, True, True, False])

    def test_take_refuses_more_tokens_than_it_has(self):
        self.assertFalse(self.bucket.take(4))
        self.assertTrue(self.bucket.take(3))


class TestWaitTime(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.bucket = limiter.TokenBucket(rate=2, capacity=3, clock=self.clock)

    def test_no_wait_when_the_bucket_has_tokens(self):
        self.assertEqual(self.bucket.wait_time(), 0.0)

    def test_the_wait_for_one_token(self):
        for _ in range(3):
            self.bucket.take()
        self.assertEqual(self.bucket.wait_time(), 0.5)
        self.clock.tick(0.25)
        self.assertEqual(self.bucket.wait_time(), 0.25)


class TestPerMinute(unittest.TestCase):
    def test_the_rate_and_the_capacity(self):
        bucket = limiter.per_minute(120)
        self.assertEqual((bucket.rate, bucket.capacity), (2.0, 120))
        self.assertEqual(limiter.per_minute(120, burst=5).capacity, 5)

    def test_bad_values(self):
        with self.assertRaises(ValueError):
            limiter.TokenBucket(rate=0, capacity=1)
        with self.assertRaises(ValueError):
            limiter.TokenBucket(rate=1, capacity=0)


if __name__ == "__main__":
    unittest.main()
'''

# ---- Commit 2: the client uses the limiter ----

SETTINGS_2 = BASE_SETTINGS + '''REQUESTS_PER_MINUTE = 60
BURST = 10  # the requests that can go at once
'''

CLIENT_2 = BASE_CLIENT.replace('''import json
import urllib.parse
''', '''import json
import time
import urllib.parse
''').replace('''import settings

_open = urllib.request.urlopen  # the tests replace this
''', '''import limiter
import settings

_open = urllib.request.urlopen  # the tests replace this
_sleep = time.sleep  # the tests replace this
_bucket = limiter.per_minute(settings.REQUESTS_PER_MINUTE, settings.BURST)


def set_limit(requests_per_minute, burst=None):
    """Change the limit of the requests. The new bucket starts full."""
    global _bucket
    _bucket = limiter.per_minute(requests_per_minute, burst)
''').replace('''        url += "?" + urllib.parse.urlencode(sorted(params.items()))
''', '''        url += "?" + urllib.parse.urlencode(sorted(params.items()))
    wait = _bucket.wait_time()
    if wait:
        _sleep(wait)
    _bucket.take()
''')

TEST_CLIENT_2 = BASE_TEST_CLIENT.replace('''        self.addCleanup(setattr, client, "_open", self._open)
''', '''        self.addCleanup(setattr, client, "_open", self._open)
        self.sleeps = []
        self._sleep = client._sleep
        client._sleep = self.sleeps.append
        self.addCleanup(setattr, client, "_sleep", self._sleep)
        client.set_limit(600)
''').replace('''

if __name__ == "__main__":
''', '''

class TestLimit(ClientCase):
    def test_get_does_not_wait_below_the_limit(self):
        client.set_limit(60, burst=2)
        client.get("/current")
        client.get("/current")
        self.assertEqual(self.sleeps, [])

    def test_get_waits_when_the_limit_is_reached(self):
        client.set_limit(60, burst=1)
        client.get("/current")
        client.get("/current")
        self.assertEqual(len(self.sleeps), 1)
        self.assertAlmostEqual(self.sleeps[0], 1.0, places=1)
        self.assertEqual(len(self.urls), 2)


if __name__ == "__main__":
''')

README_2 = BASE_README.replace('''## Tests
''', '''## Rate limit

The client sends at most 60 requests each minute, and at most 10 at once. When the limit is
reached, `client.get()` waits (`TokenBucket.wait_time()` gives the seconds). To change the
limit, call `client.set_limit(requests_per_minute, burst)`.

## Tests
''')

# ---- Commit 3: a rename in many places ----


def _rename(text):
    return text.replace("wait_time", "delay").replace("TestWaitTime", "TestDelay")


LIMITER_3 = _rename(LIMITER)
TEST_LIMITER_3 = _rename(TEST_LIMITER).replace("class TestDelay", "class TestDelay")
CLIENT_3 = _rename(CLIENT_2)
README_3 = _rename(README_2)

COMMITS = [
    ("Add a token bucket limiter\n\nThe bucket holds tokens that fill again with time. A request takes one token.",
     {"limiter.py": LIMITER, "tests/test_limiter.py": TEST_LIMITER}),
    ("Limit the requests of the client\n\nget() takes a token for each request, and waits when the bucket is empty.",
     {"settings.py": SETTINGS_2, "client.py": CLIENT_2, "tests/test_client.py": TEST_CLIENT_2, "README.md": README_2}),
    ("Rename wait_time to delay",
     {"limiter.py": LIMITER_3, "tests/test_limiter.py": TEST_LIMITER_3, "client.py": CLIENT_3, "README.md": README_3}),
]

BRANCH = "add-rate-limit"
