"""
Unit-тесты poster-хелперов enrichment: normalize_image_url, _extract_kp_poster,
parse_poster. Без сети.
"""

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bs4 import BeautifulSoup

from movie_scraper.patches.enrichment import (
    _extract_kp_poster,
    normalize_image_url,
    parse_poster,
)


class TestNormalizeImageUrl(unittest.TestCase):
    def test_protocol_relative(self):
        self.assertEqual(normalize_image_url("//img.kinopoisk.ru/a.jpg"),
                         "https://img.kinopoisk.ru/a.jpg")

    def test_http_upgraded(self):
        self.assertEqual(normalize_image_url("http://example.com/a.jpg"),
                         "https://example.com/a.jpg")

    def test_https_unchanged(self):
        self.assertEqual(normalize_image_url("https://example.com/a.jpg"),
                         "https://example.com/a.jpg")

    def test_strip_whitespace(self):
        self.assertEqual(normalize_image_url("  https://example.com/a.jpg  "),
                         "https://example.com/a.jpg")

    def test_none(self):
        self.assertIsNone(normalize_image_url(None))

    def test_empty_and_blank(self):
        self.assertIsNone(normalize_image_url(""))
        self.assertIsNone(normalize_image_url("   "))

    def test_non_string(self):
        self.assertIsNone(normalize_image_url(123))
        self.assertIsNone(normalize_image_url(["https://a.jpg"]))


class TestExtractKpPoster(unittest.TestCase):
    def test_plain_string(self):
        self.assertEqual(_extract_kp_poster("https://a.jpg"), "https://a.jpg")

    def test_string_http(self):
        self.assertEqual(_extract_kp_poster("http://a.jpg"), "https://a.jpg")

    def test_dict_url(self):
        self.assertEqual(_extract_kp_poster({"url": "https://a.jpg"}), "https://a.jpg")

    def test_dict_preview_url(self):
        self.assertEqual(_extract_kp_poster({"previewUrl": "//a.jpg"}), "https://a.jpg")

    def test_dict_original_url(self):
        self.assertEqual(_extract_kp_poster({"originalUrl": "https://a.jpg"}), "https://a.jpg")

    def test_dict_key_priority(self):
        self.assertEqual(_extract_kp_poster({"previewUrl": "https://p.jpg", "url": "https://u.jpg"}),
                         "https://u.jpg")

    def test_dict_no_keys(self):
        self.assertIsNone(_extract_kp_poster({"foo": "bar"}))

    def test_list_of_dicts(self):
        self.assertEqual(_extract_kp_poster([{"foo": 1}, {"url": "https://a.jpg"}]),
                         "https://a.jpg")

    def test_list_all_empty(self):
        self.assertIsNone(_extract_kp_poster([{"foo": 1}, None]))

    def test_none(self):
        self.assertIsNone(_extract_kp_poster(None))

    def test_empty_string(self):
        self.assertIsNone(_extract_kp_poster(""))


class TestParsePoster(unittest.TestCase):
    def test_img_src(self):
        soup = BeautifulSoup('<html><body><img src="https://a.jpg" alt="постер"></body></html>', "lxml")
        self.assertEqual(parse_poster(soup), "https://a.jpg")

    def test_img_data_src(self):
        soup = BeautifulSoup('<html><body><img data-src="//a.jpg"></body></html>', "lxml")
        self.assertEqual(parse_poster(soup), "https://a.jpg")

    def test_video_poster(self):
        soup = BeautifulSoup('<html><body><video poster="https://v.jpg"></video></body></html>', "lxml")
        self.assertEqual(parse_poster(soup), "https://v.jpg")

    def test_og_image_fallback(self):
        soup = BeautifulSoup(
            '<html><head><meta property="og:image" content="https://og.jpg"></head><body></body></html>',
            "lxml",
        )
        self.assertEqual(parse_poster(soup), "https://og.jpg")

    def test_no_poster(self):
        soup = BeautifulSoup("<html><body><p>нет постера</p></body></html>", "lxml")
        self.assertIsNone(parse_poster(soup))


if __name__ == "__main__":
    unittest.main()