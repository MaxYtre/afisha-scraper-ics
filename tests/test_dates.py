"""
Unit-тесты корректности дат: year-rollover в parse_first_day_new и
is_future_date (защита от past-date событий в ICS). Без сети.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bs4 import BeautifulSoup

from movie_scraper.patches.parse_first_day_new_fix import parse_first_day_new
from movie_scraper.simple_scraper import is_future_date


def _days_soup(labels):
    links = "".join(f'<a data-test="DAY" aria-label="{lbl}">{lbl}</a>' for lbl in labels)
    return BeautifulSoup(f"<html><body>{links}</body></html>", "lxml")


class TestParseFirstDayNewRollover(unittest.TestCase):
    def test_same_year_future_dates(self):
        soup = _days_soup(["28 декабря", "31 декабря"])
        d, via = parse_first_day_new(soup, today=date(2026, 12, 27))
        self.assertEqual(d, date(2026, 12, 28))
        self.assertEqual(via, "calendar-all")

    def test_january_in_december_rolls_to_next_year(self):
        soup = _days_soup(["5 января", "12 января"])
        d, via = parse_first_day_new(soup, today=date(2026, 12, 27))
        self.assertEqual(d, date(2027, 1, 5))

    def test_past_december_date_not_rolled(self):
        soup = _days_soup(["18 декабря"])
        d, via = parse_first_day_new(soup, today=date(2026, 12, 27))
        self.assertIsNone(d)
        self.assertEqual(via, "miss")

    def test_january_in_march_is_miss(self):
        soup = _days_soup(["5 января"])
        d, via = parse_first_day_new(soup, today=date(2026, 3, 10))
        self.assertIsNone(d)

    def test_mixed_past_and_rollover(self):
        soup = _days_soup(["20 декабря", "3 января"])
        d, via = parse_first_day_new(soup, today=date(2026, 12, 27))
        self.assertEqual(d, date(2027, 1, 3))

    def test_today_is_kept(self):
        soup = _days_soup(["27 декабря"])
        d, via = parse_first_day_new(soup, today=date(2026, 12, 27))
        self.assertEqual(d, date(2026, 12, 27))

    def test_fallback_scan_rollover(self):
        soup = BeautifulSoup("<html><body>Сеансы 5 января и 12 января</body></html>", "lxml")
        d, via = parse_first_day_new(soup, today=date(2026, 12, 27))
        self.assertEqual(d, date(2027, 1, 5))
        self.assertEqual(via, "fallback-scan")

    def test_leap_day_invalid_not_crash(self):
        soup = _days_soup(["29 февраля"])
        d, via = parse_first_day_new(soup, today=date(2027, 12, 27))
        self.assertIsNone(d)

    def test_default_today_param(self):
        soup = _days_soup(["1 января"])
        d, via = parse_first_day_new(soup)
        self.assertTrue(d is None or d >= date.today())


class TestIsFutureDate(unittest.TestCase):
    def test_none(self):
        self.assertFalse(is_future_date(None))

    def test_past(self):
        self.assertFalse(is_future_date(date(2026, 12, 18), today=date(2026, 12, 27)))

    def test_today(self):
        self.assertTrue(is_future_date(date(2026, 12, 27), today=date(2026, 12, 27)))

    def test_future(self):
        self.assertTrue(is_future_date(date(2026, 12, 28), today=date(2026, 12, 27)))

    def test_default_today(self):
        self.assertFalse(is_future_date(date(2000, 1, 1)))
        self.assertTrue(is_future_date(date.today()))


if __name__ == "__main__":
    unittest.main()