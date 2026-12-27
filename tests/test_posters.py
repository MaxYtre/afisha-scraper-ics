"""
Unit-тесты poster-хелперов enrichment: normalize_image_url, _extract_kp_poster,
parse_poster. Без сети.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bs4 import BeautifulSoup

from movie_scraper.patches.enrichment import (
    _extract_kp_poster,
    normalize_image_url,
    parse_poster,
)
from movie_scraper.simple_scraper import Film, backfill_posters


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


class TestBackfillPosters(unittest.IsolatedAsyncioTestCase):
    """backfill_posters: KP-повтор для cache-hit фильмов без постера
    (cache-строка получает свежий updated_at каждый прогон, enrich_film
    для них уже никогда не выполняет)."""

    def _film(self, slug, poster=None):
        f = Film(title=f"Фильм {slug}", url=f"/u/{slug}", slug=slug)
        f.country = "США"
        f.poster_url = poster
        return f

    async def _run(self, films, cache_hit_slugs, kp_result=None, kp_error=None):
        class FakeDB:
            def __init__(self):
                self.calls = []

            def upsert_film(self, *a, **kw):
                self.calls.append((a, kw))

        async def fake_kp(session, title, year, diag=None):
            if kp_error:
                raise kp_error
            return ("", None, kp_result)

        db = FakeDB()
        diag = []
        import movie_scraper.simple_scraper as ss
        with mock.patch.object(ss, "get_original_title_from_kp", fake_kp), \
                mock.patch.object(ss.asyncio, "sleep", new=mock.AsyncMock()):
            filled = await backfill_posters(None, films, db, diag, cache_hit_slugs)
        return filled, db, diag

    async def test_backfills_missing_poster(self):
        f = self._film("s1")
        filled, db, diag = await self._run([f], {"s1"}, kp_result="https://kp/p.jpg")
        self.assertEqual(filled, 1)
        self.assertEqual(f.poster_url, "https://kp/p.jpg")
        self.assertEqual(len(db.calls), 1)
        self.assertEqual(db.calls[0][1]["poster_url"], "https://kp/p.jpg")
        self.assertTrue(any("poster backfilled s1" in d for d in diag))

    async def test_skips_film_with_poster(self):
        f = self._film("s1", poster="https://old/p.jpg")
        filled, db, diag = await self._run([f], {"s1"}, kp_result="https://kp/p.jpg")
        self.assertEqual(filled, 0)
        self.assertEqual(f.poster_url, "https://old/p.jpg")
        self.assertEqual(db.calls, [])

    async def test_skips_non_cache_hit(self):
        f = self._film("s1")
        filled, db, diag = await self._run([f], set(), kp_result="https://kp/p.jpg")
        self.assertEqual(filled, 0)
        self.assertIsNone(f.poster_url)
        self.assertEqual(db.calls, [])

    async def test_cap_and_deferred(self):
        import movie_scraper.simple_scraper as ss
        films = [self._film(f"s{i}") for i in range(ss.POSTER_BACKFILL_CAP + 5)]
        filled, db, diag = await self._run(films, {f.slug for f in films}, kp_result="https://kp/p.jpg")
        self.assertEqual(filled, ss.POSTER_BACKFILL_CAP)
        self.assertEqual(len(db.calls), ss.POSTER_BACKFILL_CAP)
        self.assertTrue(any(f"deferred=5" in d for d in diag))

    async def test_kp_error_logged(self):
        f = self._film("s1")
        filled, db, diag = await self._run([f], {"s1"}, kp_error=ValueError("boom"))
        self.assertEqual(filled, 0)
        self.assertIsNone(f.poster_url)
        self.assertTrue(any("poster backfill error s1" in d for d in diag))

    async def test_kp_no_poster_no_upsert(self):
        f = self._film("s1")
        filled, db, diag = await self._run([f], {"s1"}, kp_result=None)
        self.assertEqual(filled, 0)
        self.assertEqual(db.calls, [])


if __name__ == "__main__":
    unittest.main()