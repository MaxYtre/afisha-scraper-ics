# STATE

## Цель
Мультиисточниковый календарь фильмов (Пермь) с отказоустойчивостью, фильтром спектаклей, топ-3 актёров в описании, лайт-README.

## Готово
- Research источников завершён; фикстуры HTML в temp (`ticketland_perm/movie`, `cinema5_perm/movie`).
- Этап 0: baseline `docs/diag.txt` (16 фильмов, SUMMARY candidates_processed=16).
- Этап 1: `sources/base.py` (протокол, normalize_title, is_foreign_country, SourceStatus, build_registry), `sources/ticketland.py`, `sources/cinema5.py`, `KinoafishaAdapter` + city-параметр в `kinoafisha.py`, `sources/__init__.py`. Парсеры проверены на фикстурах (TL cards=19, C5 cards=9, страницы фильмов: country/actors/age/date/poster).
- Этап 2: `simple_scraper.py` — реестр вместо KA-блока, `Film.is_drama/actors`, CacheDB-колонки `is_drama/actors` (CREATE+SELECT+upsert), `parse_is_drama`, KP-fallback актёров в главном цикле и для адаптеров, `film_url` (tl_/c5_/kaNNN), `CITY` env, SUMMARY `sources_ok=X/Y`.
- Этап 3: `enrichment.py` — `parse_actors_afisha` (JSON-LD), `get_top_actors` (KP search→card→profession), `enrich_film` + actors, `build_description` («В ролях», more_url по источнику); `migration.py` — `is_drama`, `actors`.
- Smoke-тесты зелёные (py_compile 8 файлов, миграция на старой схеме, parse_actors, build_description TL/afisha, film_url, parse_is_drama).
- `daily-update.yml`: SUMMARY с sources_ok. README.md — лайт-версия (~1.9 КБ).

- Тесты: tests/test_sources.py (40) + tests/test_enrichment_migration.py (31) — `python -m unittest discover -s tests` → 71 OK (exit 0). CHANGELOG.md создан.

- Ревью: субагент @reviewer вернул пустой ответ (инфраструктура после рестарта) — проведён само-аудит: секреты только через GitHub secrets (daily-update.yml:82-84), импорты workflow совместимы (scrape/write_ics/write_index/write_diag/BASE/film_url существуют), CacheDB 15 колонок согласованы (тест round-trip), keep-логика согласована во всех 3 ветках (simple_scraper.py:285,323,393), миграция идемпотентна (тест). Критичных замечаний нет.

- Коммит 029cf0f запушен в origin/main (по явному запросу пользователя); экшн Daily Cinema Calendar Update (run 51965551563) — success, закоммитил docs+cache (1dae009), Pages deploy ok.
- Итог прогона: SUMMARY candidates_processed=21 sources_ok=2/3 (KA 12→2, TL 20→6, C5 8→0 empty — легитимно: все РФ/дубли); ICS 21 VEVENT (baseline 16), 5 событий с «В ролях», 429=0 403=0.

- 2026-12-26 13:30: исправлены битые ссылки (user получил 404 по `raw.githubusercontent.com/MaxYtre/movie/development/...`): RAW_ICS_URL → env+Pages-default (simple_scraper.py:42), docs/index.html:5, pyproject.toml:74-77, settings.py:90 UA, README.md:5. Тесты 71 OK. Pages/raw URL проверены — 200.

## Следующий точный шаг
Задача завершена. Опционально: мониторинг плановых прогонов (06:00 UTC) на стабильность sources_ok; после push — проверить, что экшн перегенерировал index.html с корректной ссылкой.

## Коммиты
- 50352b5 (action: docs+cache после фикса ссылок) — последний в origin/main; фикс ссылок = 7f694b7, экшн success, живая страница проверялась (link ok, ICS 200).

## Ключевые пути
- movie_scraper/sources/{base,ticketland,cinema5,kinoafisha,__init__}.py
- movie_scraper/simple_scraper.py, movie_scraper/patches/{enrichment,migration}.py
- README.md, .github/workflows/daily-update.yml, PLAN.md, STATE.md