"""
Unit-тесты enrichment (актёры, описание), миграции, CacheDB и film_url.
Без сети.
"""

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bs4 import BeautifulSoup

from movie_scraper.patches import enrichment
from movie_scraper.patches.enrichment import parse_actors_afisha, build_description
from movie_scraper.patches.migration import ensure_enrichment_columns
from movie_scraper.simple_scraper import CacheDB, Film, film_url, parse_is_drama

BASE = "https://www.afisha.ru"


def _make_film(slug, url="https://example.com/movie"):
    f = Film("Тестовый фильм", url, slug)
    f.age_limit = None
    f.country = None
    f.imdb_rating = None
    f.kp_rating = None
    f.avg_price = None
    f.description = None
    f.trailer_url = None
    f.poster_url = None
    f.actors = None
    return f


class TestParseActorsAfisha(unittest.TestCase):
    def _soup(self, payload):
        return BeautifulSoup(
            f'<html><head><script type="application/ld+json">{payload}</script></head></html>',
            "lxml",
        )

    def test_dict_actors(self):
        payload = json.dumps({"@type": "Movie", "actor": [
            {"name": "Иван Иванов"}, {"name": "Пётр Петров"},
            {"name": "Марк Гатчич"}, {"name": "Четвёртый"},
        ]}, ensure_ascii=False)
        self.assertEqual(parse_actors_afisha(self._soup(payload)),
                         ["Иван Иванов", "Пётр Петров", "Марк Гатчич"])

    def test_string_actors(self):
        payload = json.dumps({"actor": ["А", "Б"]}, ensure_ascii=False)
        self.assertEqual(parse_actors_afisha(self._soup(payload)), ["А", "Б"])

    def test_limit(self):
        payload = json.dumps({"actor": [{"name": str(i)} for i in range(5)]})
        self.assertEqual(parse_actors_afisha(self._soup(payload), limit=2), ["0", "1"])

    def test_list_of_nodes(self):
        payload = json.dumps([{"@type": "Film"}, {"actor": [{"name": "Х"}]}])
        self.assertEqual(parse_actors_afisha(self._soup(payload)), ["Х"])

    def test_no_jsonld_returns_none(self):
        soup = BeautifulSoup("<html><body><p>нет</p></body></html>", "lxml")
        self.assertIsNone(parse_actors_afisha(soup))

    def test_broken_json_skipped(self):
        soup = BeautifulSoup(
            '<html><head><script type="application/ld+json">{bad json}</script></head></html>',
            "lxml",
        )
        self.assertIsNone(parse_actors_afisha(soup))

    def test_actor_not_list_skipped(self):
        payload = json.dumps({"actor": {"name": "Один"}})
        self.assertIsNone(parse_actors_afisha(self._soup(payload)))

    def test_entries_without_name_skipped(self):
        payload = json.dumps({"actor": [{"role": "x"}, {"name": "Реальный"}]})
        self.assertEqual(parse_actors_afisha(self._soup(payload)), ["Реальный"])


class TestBuildDescription(unittest.TestCase):
    def test_actors_line(self):
        f = _make_film("999")
        f.actors = ["А", "Б", "В", "Г"]
        desc = build_description(f)
        self.assertIn("В ролях: А, Б, В", desc)
        self.assertNotIn("Г", desc)

    def test_more_url_for_tl_slug(self):
        f = _make_film("tl_123", url="https://perm.ticketland.ru/kino/movie/123/")
        self.assertIn(f.url, build_description(f))

    def test_more_url_for_c5_slug(self):
        f = _make_film("c5_14303", url="https://cinema5.ru/perm/movie/14303-x/")
        self.assertIn(f.url, build_description(f))

    def test_more_url_for_ka_slug(self):
        f = _make_film("ka12345", url="https://www.kinoafisha.info/movies/12345/")
        self.assertIn(f.url, build_description(f))

    def test_more_url_afisha_fallback(self):
        f = _make_film("some-film-2026")
        desc = build_description(f)
        self.assertIn(f"{BASE}/prm/schedule_cinema_product/some-film-2026/", desc)

    def test_full_fields(self):
        f = _make_film("999")
        f.age_limit = "16+"
        f.country = "США"
        f.year = 2025
        f.imdb_rating = 7.5
        f.kp_rating = 8.1
        f.avg_price = 400
        f.description = "Синопсис."
        f.trailer_url = "https://youtu.be/x"
        f.poster_url = "https://cdn/p.jpg"
        desc = build_description(f)
        for fragment in ("16+", "Страна США", "Год: 2025", "IMDb: 7.5", "Кинопоиск: 8.1",
                         "Средняя цена: 400 ₽", "Синопсис.",
                         "Трейлер: https://youtu.be/x", '<img src="https://cdn/p.jpg"'):
            self.assertIn(fragment, desc)
        self.assertNotIn("Постер:", desc)

    def test_year_line_omitted_when_none(self):
        f = _make_film("999")
        f.year = None
        f.country = "США"
        desc = build_description(f)
        self.assertIn("Страна США", desc)
        self.assertNotIn("Год:", desc)

    def test_minimal_film(self):
        desc = build_description(_make_film("999"))
        self.assertIn("Подробнее:", desc)


class TestParseIsDrama(unittest.TestCase):
    def test_tv_drama_link(self):
        soup = BeautifulSoup('<a href="/prm/movie/tv_drama/123/">спектакль</a>', "lxml")
        self.assertTrue(parse_is_drama(soup))

    def test_text_marker(self):
        soup = BeautifulSoup("<p>Это фильм-спектакль по пьесе</p>", "lxml")
        self.assertTrue(parse_is_drama(soup))

    def test_regular_film(self):
        soup = BeautifulSoup('<a href="/prm/movie/drama/1/">Драма</a><p>Фильм</p>', "lxml")
        self.assertFalse(parse_is_drama(soup))

    def test_theatre_genre_link_text_blocked(self):
        soup = BeautifulSoup('<a href="/movie/balley/">Балет</a>', "lxml")
        self.assertTrue(parse_is_drama(soup))

    def test_city_link_with_opera_href_but_city_text_kept(self):
        # Городская ссылка переиспользует product-slug в href (может содержать
        # "opera"), но текст — название города; матчим только текст.
        soup = BeautifulSoup('<a href="/movie/opera-permi-theatre/">Пермь</a>', "lxml")
        self.assertFalse(parse_is_drama(soup))

    def test_festival_genre_link_text_blocked(self):
        soup = BeautifulSoup('<a href="/movie/festival/">Фестиваль</a>', "lxml")
        self.assertTrue(parse_is_drama(soup))


class TestFilmUrl(unittest.TestCase):
    def test_tl_slug(self):
        f = _make_film("tl_1", url="https://perm.ticketland.ru/kino/movie/1/")
        self.assertEqual(film_url(f), f.url)

    def test_c5_slug(self):
        f = _make_film("c5_2", url="https://cinema5.ru/perm/movie/2-x/")
        self.assertEqual(film_url(f), f.url)

    def test_ka_slug(self):
        f = _make_film("ka12345", url="https://www.kinoafisha.info/movies/12345/")
        self.assertEqual(film_url(f), f.url)

    def test_afisha_slug(self):
        f = _make_film("film-2026", url="https://www.afisha.ru/x/")
        self.assertEqual(film_url(f), f"{BASE}/prm/schedule_cinema_product/film-2026/")

    def test_numeric_slug_is_afisha(self):
        f = _make_film("999", url="https://www.afisha.ru/x/")
        self.assertEqual(film_url(f), f"{BASE}/prm/schedule_cinema_product/999/")


class TestMigration(unittest.TestCase):
    OLD_SCHEMA = """
        CREATE TABLE films (
          slug TEXT PRIMARY KEY, title TEXT, country TEXT, rating TEXT,
          description TEXT, age TEXT, url TEXT, updated_at TEXT
        )
    """
    NEW_COLUMNS = {"imdb_rating", "kp_rating", "trailer_url", "poster_url",
                   "year", "is_drama", "actors"}

    def _cols(self, conn):
        return {r[1] for r in conn.execute("PRAGMA table_info(films)")}

    def test_old_schema_migrated(self):
        conn = sqlite3.connect(":memory:")
        conn.execute(self.OLD_SCHEMA)
        conn.commit()
        ensure_enrichment_columns(conn)
        self.assertTrue(self.NEW_COLUMNS.issubset(self._cols(conn)))

    def test_idempotent(self):
        conn = sqlite3.connect(":memory:")
        conn.execute(self.OLD_SCHEMA)
        conn.commit()
        ensure_enrichment_columns(conn)
        ensure_enrichment_columns(conn)
        self.assertTrue(self.NEW_COLUMNS.issubset(self._cols(conn)))

    def test_data_preserved(self):
        conn = sqlite3.connect(":memory:")
        conn.execute(self.OLD_SCHEMA)
        conn.execute("INSERT INTO films VALUES ('s1','Т','Россия','7.0','д','6+','u','now')")
        conn.commit()
        ensure_enrichment_columns(conn)
        row = conn.execute("SELECT slug,title,is_drama,actors FROM films").fetchone()
        self.assertEqual(row, ("s1", "Т", None, None))

    def test_new_schema_noop(self):
        conn = sqlite3.connect(":memory:")
        conn.execute(self.OLD_SCHEMA)
        conn.commit()
        ensure_enrichment_columns(conn)
        before = self._cols(conn)
        ensure_enrichment_columns(conn)
        self.assertEqual(before, self._cols(conn))


class TestCacheDB(unittest.TestCase):
    def test_schema_has_new_columns(self):
        with tempfile.TemporaryDirectory() as td:
            db = CacheDB(Path(td) / "cache.sqlite")
            cols = {r[1] for r in db.conn.execute("PRAGMA table_info(films)")}
            self.assertIn("is_drama", cols)
            self.assertIn("actors", cols)
            db.conn.close()

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            db = CacheDB(Path(td) / "cache.sqlite")
            db.upsert_film(
                "tl_1", "Тест", "США", None, "Описание", "6+",
                "https://perm.ticketland.ru/kino/movie/1/",
                imdb_rating=7.0, kp_rating=8.0, trailer_url=None,
                poster_url="https://cdn/p.jpg", year=2026,
                is_drama=1, actors=json.dumps(["А", "Б"], ensure_ascii=False),
            )
            row = db.get_film_row("tl_1")
            self.assertIsNotNone(row)
            self.assertEqual(len(row), 15)
            (slug, title, country, rating, description, age, url, updated_at,
             imdb_r, kp_r, trl, pst, year_val, is_drama_val, actors_val) = row
            self.assertEqual(slug, "tl_1")
            self.assertEqual(title, "Тест")
            self.assertEqual(country, "США")
            self.assertEqual(url, "https://perm.ticketland.ru/kino/movie/1/")
            self.assertEqual(imdb_r, 7.0)
            self.assertEqual(kp_r, 8.0)
            self.assertEqual(pst, "https://cdn/p.jpg")
            self.assertEqual(year_val, 2026)
            self.assertEqual(is_drama_val, 1)
            self.assertEqual(json.loads(actors_val), ["А", "Б"])
            db.conn.close()

    def test_missing_row(self):
        with tempfile.TemporaryDirectory() as td:
            db = CacheDB(Path(td) / "cache.sqlite")
            self.assertIsNone(db.get_film_row("nope"))
            db.conn.close()


class TestGetTopActorsNoKey(unittest.IsolatedAsyncioTestCase):
    async def test_returns_none_without_key(self):
        with mock.patch.object(enrichment, "KINOPOISK_API_KEY", None):
            result = await enrichment.get_top_actors(None, "Фильм", 2026)
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()