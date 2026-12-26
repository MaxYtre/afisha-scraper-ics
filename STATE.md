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

## Следующий точный шаг
Отчёт пользователю. Коммит — только по явному запросу. Опционально: полный сетевой прогон simple_scraper для end-to-end проверки.

## Коммиты
- a3cebe3 (ka-diag probe comments) — последний; изменения ещё не закоммичены.

## Ключевые пути
- movie_scraper/sources/{base,ticketland,cinema5,kinoafisha,__init__}.py
- movie_scraper/simple_scraper.py, movie_scraper/patches/{enrichment,migration}.py
- README.md, .github/workflows/daily-update.yml, PLAN.md, STATE.md