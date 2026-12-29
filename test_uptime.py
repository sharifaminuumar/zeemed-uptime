"""python -m unittest   (no network, no Slack)"""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import uptime

NOW = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)


def broken():
    raise OSError("no answer")


class Pages(unittest.TestCase):
    def setUp(self):
        self.state, self.sent = {}, []
        patch = mock.patch.object(uptime.time, "sleep")
        patch.start()
        self.addCleanup(patch.stop)

    def check(self, minutes, home=lambda: None, product=lambda: None):
        uptime.check_pages(self.state, NOW + timedelta(minutes=minutes), self.sent.append,
                           (("Home page", home), ("Product page", product)))

    def test_one_message_when_down_and_one_when_back(self):
        self.check(0)
        self.assertEqual(self.sent, [])
        for minutes in (5, 10, 15):
            self.check(minutes, product=broken)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("Product page: no answer", self.sent[0])
        self.assertNotIn("Home page", self.sent[0])
        self.check(20)
        self.check(25)
        self.assertEqual(len(self.sent), 2)
        self.assertIn("back up*, after about 15 minutes", self.sent[1])
        self.check(30, home=broken)  # a new outage is reported again
        self.assertEqual(len(self.sent), 3)

    def test_a_single_hiccup_is_not_an_outage(self):
        self.assertIsNone(uptime.problem_with(mock.Mock(side_effect=[OSError("x"), None])))

    def test_a_message_slack_refused_is_tried_again(self):
        with self.assertRaises(SystemExit):
            uptime.check_pages(self.state, NOW, mock.Mock(side_effect=SystemExit), (("Home page", broken),))
        self.check(5, home=broken)
        self.assertEqual(len(self.sent), 1)

    def test_a_wrong_page_or_an_empty_sitemap_counts_as_down(self):
        with mock.patch.object(uptime, "fetch", return_value="<html>Domain for sale</html>"):
            self.assertIn("not the shop's", uptime.problem_with(uptime.open_home))
            self.assertIn("no product page", uptime.problem_with(uptime.open_product))


class Expiry(unittest.TestCase):
    def setUp(self):
        self.state, self.sent = {}, []

    def on(self, days_left, find=None, expiry=NOW + timedelta(days=100)):
        uptime.check_expiry(self.state, expiry - timedelta(days=days_left), self.sent.append, "domain",
                            find or (lambda: expiry), ("The domain", "Renew it."))

    def test_warns_a_month_before_and_once_per_step(self):
        for days in (31, 30, 29, 15, 14, 13):
            self.on(days)
        self.assertEqual([m.split("*")[1] for m in self.sent],
                         ["The domain runs out in 30 day(s)", "The domain runs out in 14 day(s)"])

    def test_a_renewal_stops_the_warnings_until_next_year(self):
        self.on(10)
        self.on(375, expiry=NOW + timedelta(days=465))
        self.on(30, expiry=NOW + timedelta(days=465))
        self.assertEqual(len(self.sent), 2)

    def test_the_last_known_date_is_used_when_the_lookup_fails(self):
        self.on(40)
        self.on(20, find=broken)
        self.assertEqual(len(self.sent), 1)

    def test_it_is_looked_up_once_a_day(self):
        find = mock.Mock(return_value=NOW + timedelta(days=100))
        self.on(50, find)
        self.on(50, find)
        self.assertEqual(find.call_count, 1)


class Domain(unittest.TestCase):
    def test_the_date_comes_from_the_endings_own_registry(self):
        replies = {uptime.REGISTRIES: '{"services": [[["com"], ["https://x.invalid/"]], [["shop"], ["https://r.invalid/rdap/"]]]}',
                   "https://r.invalid/rdap/domain/a.shop":
                       '{"events": [{"eventAction": "registration", "eventDate": "2020-01-01T00:00:00Z"},'
                       ' {"eventAction": "expiration", "eventDate": "2027-07-03T23:59:59.0Z"}]}'}
        with mock.patch.object(uptime, "fetch", side_effect=replies.__getitem__):
            with mock.patch.object(uptime, "DOMAIN", "a.shop"):
                self.assertEqual(uptime.domain_expiry(), datetime(2027, 7, 3, 23, 59, 59, tzinfo=timezone.utc))
            with mock.patch.object(uptime, "DOMAIN", "a.zz"), self.assertRaisesRegex(ValueError, "no public record"):
                uptime.domain_expiry()


class Schedule(unittest.TestCase):
    def test_sixty_days_are_counted_from_the_last_change(self):
        with mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "a/b"}), \
                mock.patch.object(uptime, "fetch", return_value='{"pushed_at": "2027-01-01T08:00:00Z"}'):
            self.assertEqual(uptime.schedule_expiry(), datetime(2027, 3, 2, 8, tzinfo=timezone.utc))


class Main(unittest.TestCase):
    def run_main(self, **env):
        with mock.patch.dict(os.environ, env, clear=True), tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(uptime, "problem_with", return_value="HTTP 500"), \
                mock.patch.object(uptime, "domain_expiry", return_value=NOW + timedelta(days=9999)), \
                mock.patch.object(uptime, "certificate_expiry", return_value=NOW + timedelta(days=9999)), \
                mock.patch.object(uptime.urllib.request, "urlopen") as opened:
            path = os.path.join(folder, "state", "uptime.json")
            uptime.main(path)
            uptime.main(path)
            saved = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None
            return saved, opened.call_count

    def test_state_is_kept_between_runs(self):
        saved, posts = self.run_main(SLACK_WEBHOOK_URL="https://slack.invalid/x")
        self.assertTrue(saved["down_since"])
        self.assertEqual(posts, 1)

    def test_no_secret_means_no_checks_but_a_test_says_so(self):
        self.assertEqual(self.run_main(), (None, 0))
        with self.assertRaises(SystemExit):
            self.run_main(TEST_MESSAGE="true")


if __name__ == "__main__":
    unittest.main()
