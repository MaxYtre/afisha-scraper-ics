"""
Unit-тесты мультиисточевого скрейпера (без сети):
base-хелперы, реестр, парсеры ticketland/cinema5, адаптер kinoafisha (mock).
"""

import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from movie_scraper.sources import cinema5, ticketland
from movie_scraper.sources.base import (
    SourceAdapter,
    SourceStatus,
    build_registry,
    is_festival_title,
    is_foreign_country,
    normalize_title,
)
from movie_scraper.sources.kinoafisha import KinoafishaAdapter


def _d(offset_days: int) -> date:
    return date.today() + timedelta(days=offset_days)


def _iso_t(offset_days: int) -> str:
    return _d(offset_days).isoformat() + "T19:00"


class TestNormalizeTitle(unittest.TestCase):
    def test_lowercases_and_strips_guillemets(self):
        self.assertEqual(normalize_title("«Мэри Поппинс»"), "мэри поппинс")

    def test_removes_quotes_and_parentheses(self):
        self.assertEqual(normalize_title('Film "X" (Part)'), "film x part")

    def test_year_in_parens_kept_as_text(self):
        # Фактическое поведение: скобки удаляются, но год остаётся текстом.
        self.assertEqual(normalize_title("Чужой (2024)"), "чужой 2024")

    def test_collapses_whitespace(self):
        self.assertEqual(normalize_title("  Один   два\t\tтри  "), "один два три")

    def test_empty_and_none(self):
        self.assertEqual(normalize_title(None), "")
        self.assertEqual(normalize_title(""), "")


class TestIsForeignCountry(unittest.TestCase):
    def test_russia_is_not_foreign(self):
        self.assertFalse(is_foreign_country("Россия"))

    def test_usa_is_foreign(self):
        self.assertTrue(is_foreign_country("США"))

    def test_none_and_empty_are_not_foreign(self):
        self.assertFalse(is_foreign_country(None))
        self.assertFalse(is_foreign_country(""))

    def test_ussr_part_makes_country_not_foreign(self):
        # Фактическое поведение: любая часть, содержащая СССР/Rossия/РФ, -> False.
        self.assertFalse(is_foreign_country("СССР, Франция"))

    def test_multi_part_with_russia_is_not_foreign(self):
        self.assertFalse(is_foreign_country("Россия, США"))

    def test_multi_part_fully_foreign(self):
        self.assertTrue(is_foreign_country("США; Франция"))


class TestIsFestivalTitle(unittest.TestCase):
    def test_theatre_prefix_blocked(self):
        self.assertTrue(is_festival_title("TheatreHD: Гамлет"))
        self.assertTrue(is_festival_title("Большой театр: Щелкунчик"))
        self.assertTrue(is_festival_title("Арт-лекторий: Джотто"))
        self.assertTrue(is_festival_title("театр в кино: МАМТ: Снежная королева"))

    def test_festival_substring_blocked(self):
        self.assertTrue(is_festival_title("Зальцбургский фестиваль: Кармен"))
        self.assertTrue(is_festival_title("Кинофестиваль «Окно в Европу»"))

    def test_serial_substring_blocked(self):
        self.assertTrue(is_festival_title("Сериал «Твин Пикс»"))

    def test_regular_title_kept(self):
        self.assertFalse(is_festival_title("Призрак оперы"))
        self.assertFalse(is_festival_title("Один дома"))
        self.assertFalse(is_festival_title("Мороз"))

    def test_empty_and_none(self):
        self.assertFalse(is_festival_title(None))
        self.assertFalse(is_festival_title(""))
        self.assertFalse(is_festival_title("   "))

    def test_prefix_is_case_insensitive_and_stripped(self):
        self.assertTrue(is_festival_title("  globe: Двенадцатая ночь  "))


class TestSourceStatusLine(unittest.TestCase):
    def test_ok_line_format(self):
        st = SourceStatus(name="ticketland", cards=5, kept=2, status="ok")
        self.assertEqual(
            st.line(), "SOURCE name=ticketland cards=5 kept=2 status=ok"
        )

    def test_fail_line_with_error(self):
        st = SourceStatus(name="cinema5", cards=0, kept=0, status="fail",
                          last_error="boom")
        self.assertEqual(
            st.line(),
            "SOURCE name=cinema5 cards=0 kept=0 status=fail err=boom",
        )

    def test_default_status_pending(self):
        st = SourceStatus(name="kinoafisha")
        self.assertEqual(
            st.line(), "SOURCE name=kinoafisha cards=0 kept=0 status=pending"
        )


class TestBuildRegistry(unittest.TestCase):
    def test_returns_three_adapters_in_order(self):
        reg = build_registry("perm")
        self.assertEqual(len(reg), 3)
        self.assertEqual([a.name for a in reg],
                         ["kinoafisha", "ticketland", "cinema5"])

    def test_adapters_match_protocol_and_have_callable_collect(self):
        for adapter in build_registry("perm"):
            self.assertIsInstance(adapter, SourceAdapter)
            self.assertTrue(callable(adapter.collect))
            self.assertIsInstance(adapter.name, str)

    def test_city_propagated_to_adapters(self):
        for adapter in build_registry("ekb"):
            self.assertEqual(adapter.city, "ekb")


TL_STATE = {
    "search": {
        "cards": [
            {"productType": "movie", "id": 123, "name": "Тест",
             "url": "/kino/movie/9/", "year": 2026, "minAge": "6+",
             "image": {"path": "https://cdn/x.jpg"}},
            {"productType": "show", "id": 5, "name": "Шоу",
             "url": "/kino/show/5/"},
            {"productType": "movie", "id": 7, "name": "Без урла", "url": ""},
            {"productType": "movie", "id": 8, "name": "   ",
             "url": "/kino/movie/8/"},
            {"productType": "movie", "id": 9, "name": "Без года",
             "url": "/kino/movie/9b", "minAge": "18+"},
            {"productType": "movie", "id": 10, "name": "Битый год",
             "url": "/kino/movie/10", "year": "abc"},
        ]
    }
}


class TestTicketlandParseInitialState(unittest.TestCase):
    def test_parses_json_with_trailing_junk(self):
        html = ('<html><script>window.__INITIAL_STATE__='
                + json.dumps(TL_STATE, ensure_ascii=False)
                + ';var junk=1;</script></html>')
        state = ticketland.parse_initial_state(html)
        self.assertIsInstance(state, dict)
        assert state is not None  # narrowing for type checker
        self.assertEqual(state["search"]["cards"][0]["id"], 123)

    def test_missing_marker_returns_none(self):
        self.assertIsNone(ticketland.parse_initial_state("<html></html>"))

    def test_broken_json_returns_none(self):
        html = '<script>window.__INITIAL_STATE__={"a": }</script>'
        self.assertIsNone(ticketland.parse_initial_state(html))


class TestCardIsDrama(unittest.TestCase):
    def test_blocked_subgenre(self):
        self.assertTrue(ticketland._card_is_drama({"name": "Гамлет", "subgenres": ["спектакль"]}))
        self.assertTrue(ticketland._card_is_drama({"name": "Щелкунчик", "genres": ["балет"]}))
        self.assertTrue(ticketland._card_is_drama({"name": "Тоска", "subgenres": ["опера"]}))
        self.assertTrue(ticketland._card_is_drama({"name": "Снежная королева", "subgenres": ["театр в кино"]}))

    def test_festival_substring_subgenre(self):
        self.assertTrue(ticketland._card_is_drama({"name": "Кармен", "subgenres": ["фестивальный показ"]}))

    def test_theatre_name_prefix(self):
        self.assertTrue(ticketland._card_is_drama({"name": "Большой театр: Щелкунчик"}))
        self.assertTrue(ticketland._card_is_drama({"name": "Арт-лекторий: Джотто"}))

    def test_regular_film_kept(self):
        self.assertFalse(ticketland._card_is_drama({"name": "Мороз", "subgenres": ["драма"]}))
        self.assertFalse(ticketland._card_is_drama({"name": "Один дома", "genres": ["семейный", "комедия"]}))
        self.assertFalse(ticketland._card_is_drama({"name": "Призрак оперы", "subgenres": ["мелодрама", "фэнтези"]}))

    def test_empty_card(self):
        self.assertFalse(ticketland._card_is_drama({}))


class TestTicketlandParseMovieCards(unittest.TestCase):
    def test_cards_get_is_drama_key(self):
        cards = ticketland.parse_movie_cards(TL_STATE)
        for c in cards:
            self.assertIn("is_drama", c)
            self.assertIsInstance(c["is_drama"], bool)

    def test_filters_and_fields(self):
        cards = ticketland.parse_movie_cards(TL_STATE)
        # остаются только productType=movie с непустым url и title
        self.assertEqual([c["movie_id"] for c in cards], ["123", "9", "10"])
        first = cards[0]
        self.assertEqual(first["slug"], "tl_123")
        self.assertEqual(first["title"], "Тест")
        self.assertEqual(first["url"], "/kino/movie/9/")
        self.assertEqual(first["year"], 2026)
        self.assertEqual(first["poster_url"], "https://cdn/x.jpg")
        self.assertEqual(first["age_limit"], "6+")
        self.assertIsNone(first["country"])

    def test_year_coerced_or_none(self):
        cards = {c["movie_id"]: c for c in ticketland.parse_movie_cards(TL_STATE)}
        self.assertIsNone(cards["9"]["year"])   # year отсутствует
        self.assertIsNone(cards["10"]["year"])  # year="abc" -> None
        self.assertIsNone(cards["9"]["poster_url"])  # нет блока image

    def test_age_limit_missing_is_none(self):
        cards = {c["movie_id"]: c for c in ticketland.parse_movie_cards(TL_STATE)}
        self.assertIsNone(cards["10"]["age_limit"])

    def test_empty_state(self):
        self.assertEqual(ticketland.parse_movie_cards(None), [])
        self.assertEqual(ticketland.parse_movie_cards({}), [])
        self.assertEqual(ticketland.parse_movie_cards({"search": {}}), [])


class TestTicketlandDictFields(unittest.TestCase):
    """CI 2026-12-27: сайт начал слать name/subgenres/minAge не-строками —
    AttributeError: 'dict' object has no attribute 'strip'. Коэрсия через _text()."""

    def _state(self, card):
        return {"search": {"cards": [card]}}

    def test_dict_name_coerced(self):
        cards = ticketland.parse_movie_cards(self._state({
            "id": 1, "productType": "movie", "url": "/kino/movie/1/",
            "name": {"ru": "Тест"}, "minAge": 18,
        }))
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["title"], "Тест")
        self.assertEqual(cards[0]["age_limit"], "18")

    def test_dict_minAge_coerced(self):
        cards = ticketland.parse_movie_cards(self._state({
            "id": 2, "productType": "movie", "url": "/u/",
            "name": "Ф", "minAge": {"name": "18+"},
        }))
        self.assertEqual(cards[0]["age_limit"], "18+")

    def test_dict_subgenres_mark_drama(self):
        self.assertTrue(ticketland._card_is_drama({"name": "Гамлет", "subgenres": [{"name": "спектакль"}]}))
        self.assertTrue(ticketland._card_is_drama({"name": "Х", "genres": [{"name": "фестивальный показ"}]}))

    def test_dict_name_festival_prefix(self):
        self.assertTrue(ticketland._card_is_drama({"name": {"ru": "Большой театр: Щелкунчик"}}))

    def test_unsupported_name_shape_skipped_not_crash(self):
        self.assertEqual(ticketland.parse_movie_cards(self._state({
            "id": 3, "productType": "movie", "url": "/u/", "name": ["Ф"],
        })), [])

    def test_str_fields_unchanged(self):
        cards = ticketland.parse_movie_cards(self._state({
            "id": 4, "productType": "movie", "url": "/u/",
            "name": "Обычный фильм", "minAge": "12+", "subgenres": ["драма"],
        }))
        self.assertEqual(cards[0]["title"], "Обычный фильм")
        self.assertEqual(cards[0]["age_limit"], "12+")
        self.assertFalse(cards[0]["is_drama"])

    def test_image_list_no_crash(self):
        cards = ticketland.parse_movie_cards(self._state({
            "id": 5, "productType": "movie", "url": "/u/", "name": "Ф",
            "image": [{"path": "https://x.jpg"}],
        }))
        self.assertEqual(len(cards), 1)
        self.assertIsNone(cards[0]["poster_url"])

    def test_bool_minAge_not_coerced(self):
        cards = ticketland.parse_movie_cards(self._state({
            "id": 6, "productType": "movie", "url": "/u/", "name": "Ф", "minAge": True,
        }))
        self.assertIsNone(cards[0]["age_limit"])

    def test_int_subgenres_no_crash(self):
        self.assertFalse(ticketland._card_is_drama({"name": "Ф", "subgenres": 5}))


TL_PAGE = """<html><head>
<meta property="og:description" content="OG описание фильма">
</head><body>
<div data-field="Страна"><dl><dd>США</dd></dl></div>
<div data-field="В главных ролях"><dl><dd>Иван Иванов. Пётр Петров. Марк Гатчич. Четвёртый лишний</dd></dl></div>
<time datetime="{past}">прошлый сеанс</time>
<time datetime="{later}">позже</time>
<time datetime="{next}">скоро</time>
</body></html>""".format(past=_iso_t(-10), later=_iso_t(5), next=_iso_t(1))


class TestTicketlandParseMoviePage(unittest.TestCase):
    def test_country_actors_description_next_date(self):
        out = ticketland.parse_movie_page(TL_PAGE)
        self.assertEqual(out["country"], "США")
        self.assertEqual(out["actors"],
                         ["Иван Иванов", "Пётр Петров", "Марк Гатчич"])
        self.assertEqual(out["description"], "OG описание фильма")
        self.assertEqual(out["next_date"], _d(1))  # минимальная >= сегодня

    def test_meta_description_fallback(self):
        html = ('<html><head><meta name="description" content="META описание">'
                '</head><body></body></html>')
        out = ticketland.parse_movie_page(html)
        self.assertEqual(out["description"], "META описание")

    def test_empty_og_falls_back_to_meta_name(self):
        html = ('<html><head>'
                '<meta property="og:description" content="   ">'
                '<meta name="description" content="META">'
                '</head><body></body></html>')
        out = ticketland.parse_movie_page(html)
        self.assertEqual(out["description"], "META")

    def test_long_description_truncated(self):
        html = ('<html><head><meta property="og:description" content="'
                + "x" * 350 + '"></head><body></body></html>')
        out = ticketland.parse_movie_page(html)
        self.assertEqual(len(out["description"]), 303)
        self.assertTrue(out["description"].endswith("..."))

    def test_no_dates_gives_none(self):
        out = ticketland.parse_movie_page("<html><body><p>без сеансов</p></body></html>")
        self.assertIsNone(out["next_date"])
        self.assertIsNone(out["country"])
        self.assertIsNone(out["actors"])

    def test_only_past_dates_gives_none(self):
        html = '<html><body><time datetime="%s">past</time></body></html>' % _iso_t(-3)
        self.assertIsNone(ticketland.parse_movie_page(html)["next_date"])

    def test_age_not_parsed_from_page_comes_from_card(self):
        # Фактическое поведение: parse_movie_page НЕ парсит возраст из
        # data-field; age_limit приходит из minAge карточки списка ("6+").
        page_out = ticketland.parse_movie_page(TL_PAGE)
        self.assertNotIn("age_limit", page_out)
        cards = ticketland.parse_movie_cards(TL_STATE)
        entry = dict(cards[0])
        entry.update(page_out)
        self.assertEqual(entry["age_limit"], "6+")


C5_LIST = """<html><body>
<a href="/perm/movie/14303-elki-13" title="Элки 13">Элки 13</a>
<a href="/perm/movie/14304-second" title="Второй">Второй</a>
<a href="/perm/movie/14303-elki-13" title="Элки 13">дубль</a>
<a href="/other/movie/1" title="Чужой город">нет</a>
<a href="/perm/movie/noid-slug" title="Без числа">нет</a>
<a href="/perm/movie/14305-no-title">без title</a>
</body></html>"""


class TestCinema5ParseList(unittest.TestCase):
    def test_cards_dedup_and_filters(self):
        cards = cinema5.parse_list(C5_LIST, "perm")
        self.assertEqual(len(cards), 2)
        self.assertEqual([c["movie_id"] for c in cards], ["14303", "14304"])

    def test_card_fields(self):
        cards = cinema5.parse_list(C5_LIST, "perm")
        first = cards[0]
        self.assertEqual(first["slug"], "c5_14303")
        self.assertEqual(first["title"], "Элки 13")
        self.assertEqual(first["url"],
                         "https://cinema5.ru/perm/movie/14303-elki-13")

    def test_other_city_ignored(self):
        self.assertEqual(cinema5.parse_list(C5_LIST, "ekb"), [])


C5_PAGE = """<html><head>
<meta property="og:image" content="https://cdn/poster.jpg">
</head><body>
<h1>Элки 13</h1>
<div class="movie-info">США, 1 час 32 минуты, комедия</div>
<div class="actors-row">
  <div class="w-40">В главных ролях</div>
  <div class="w-60">Том Хэнкс, Роб Райт, Гэри Синиз, ЛишнийActor</div>
</div>
<div class="line-clamp-3">Краткое описание фильма о эльках.</div>
<div class="rating border-2">12+</div>
<button data-cb-date="{past}">прошлый</button>
<button data-cb-date="{later}">позже</button>
<button data-cb-date="{next}">скоро</button>
</body></html>""".format(past=_d(-3).isoformat(), later=_d(7).isoformat(),
                         next=_d(1).isoformat())


class TestCinema5ParseMoviePage(unittest.TestCase):
    def test_full_page(self):
        out = cinema5.parse_movie_page(C5_PAGE)
        self.assertEqual(out["country"], "США")  # до первой запятой
        self.assertEqual(out["actors"],
                         ["Том Хэнкс", "Роб Райт", "Гэри Синиз"])
        self.assertEqual(out["description"], "Краткое описание фильма о эльках.")
        self.assertEqual(out["age_limit"], "12+")
        self.assertEqual(out["next_date"], _d(1))
        self.assertEqual(out["poster_url"], "https://cdn/poster.jpg")

    def test_empty_page_all_none(self):
        out = cinema5.parse_movie_page(
            "<html><body><p>пусто</p></body></html>")
        for key in ("description", "country", "actors", "age_limit",
                    "next_date", "poster_url"):
            self.assertIsNone(out[key], key)

    def test_only_past_showtimes_gives_none(self):
        html = '<html><body><span data-cb-date="%s">x</span></body></html>' % _d(-1).isoformat()
        self.assertIsNone(cinema5.parse_movie_page(html)["next_date"])


class TestKinoafishaAdapterSkipTitles(unittest.IsolatedAsyncioTestCase):
    ENTRY = {
        "movie_id": "1",
        "slug": "ka1",
        "title": "Тест",
        "url": "https://www.kinoafisha.info/movies/1/",
        "year": 2026,
        "country": "США",
        "poster_url": None,
        "description": None,
        "age_limit": None,
        "next_date": date.today(),
    }

    def _entry(self):
        return dict(self.ENTRY)

    async def test_collect_enriches_entry(self):
        entry = self._entry()
        with mock.patch(
            "movie_scraper.sources.kinoafisha.collect_kinoafisha_films",
            new=mock.AsyncMock(return_value=[entry]),
        ) as m:
            adapter = KinoafishaAdapter("perm")
            diag = []
            res = await adapter.collect(None, 10, 0.0, "perm", diag=diag)
        m.assert_awaited_once()
        self.assertEqual(m.await_args.kwargs["city"], "perm")
        self.assertEqual(len(res), 1)
        self.assertIsNone(res[0]["actors"])
        self.assertFalse(res[0]["is_drama"])
        self.assertEqual(res[0]["source_url"], self.ENTRY["url"])

    async def test_collect_skips_duplicate_titles(self):
        entry = self._entry()
        with mock.patch(
            "movie_scraper.sources.kinoafisha.collect_kinoafisha_films",
            new=mock.AsyncMock(return_value=[entry]),
        ):
            adapter = KinoafishaAdapter("perm")
            diag = []
            res = await adapter.collect(
                None, 10, 0.0, "perm", diag=diag,
                skip_titles={normalize_title("Тест")},
            )
        self.assertEqual(res, [])
        self.assertTrue(any("SKIP" in d and "DUP" in d for d in diag), diag)

    async def test_collect_keeps_other_titles(self):
        entry = self._entry()
        with mock.patch(
            "movie_scraper.sources.kinoafisha.collect_kinoafisha_films",
            new=mock.AsyncMock(return_value=[entry]),
        ):
            adapter = KinoafishaAdapter("perm")
            res = await adapter.collect(
                None, 10, 0.0, "perm",
                skip_titles={normalize_title("Другой фильм")},
            )
        self.assertEqual(len(res), 1)


if __name__ == "__main__":
    unittest.main()