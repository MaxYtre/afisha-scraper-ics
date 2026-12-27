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

- 2026-12-27 09:24: новая задача (детали в CHANGELOG.md): (1) cron CI 06:00→22:00 UTC (03:00 Перми, финиш до 05:00); (2) блок спектаклей/фестивалей — `is_festival_title` в base.py, `BLOCKED_SUBGENRES`/`_card_is_drama` в ticketland (фильтрация по карточкам ДО fetch), расширенный `parse_is_drama` по тексту ссылок, reval legacy `is_drama IS NULL` в simple_scraper (targeted UPDATE, imdb/kp не трогаются), keep-логика x3 + reason FESTIVAL_TITLE; (3) `build_description`: `<img>` первым + «Год:» после «Страна», «Постер:» удалена. Тесты **87 OK** (exit 0). Известное ограничение: «Безумный день в Комеди Франсез» [комедия] не ловится. Локальные docs/calendar.ics и data/cache.sqlite НЕ коммитить (в кеше 232 imdb + 470 kp, локальный прогон без ключей затрёт) — перегенерирует CI.

- 2026-12-27: commit 3bd8d09 (фильтр спектаклей/фестивалей + <img>/«Год:» + cron 22:00 UTC) запушен; CI run 52057078119 success, Pages 52058416831 success. Ревью @reviewer — APPROVE (добавлен guard reval для tl_/c5_/kaNNN-слагов). Живой прогон: ICS 13 VEVENT, REVAL исключил globe-dvenadcataya-noch + nureev-shchelkunchik (is_drama=True), «Год:» 12/13, `<img>` 3, «Постер:» 0, спектаклей нет. ticketland cards=0 — сетевой сбой раннера (ClientConnectorError к perm.ticketland.ru), не регрессия; sources_ok=2/3.

- 2026-12-27 14:12: вечерний план П1–П6а выполнен: (1) корректность дат — cache-hit refresh устаревших `next_date` + year-rollover в `parse_first_day_new_fix` + `is_future_date` в keep-условиях (reason `STALE_DATE`); (2) коалесценция poster/year в cache-hit ветках + KP-poster fallback (`normalize_image_url`, `og:image`, `_extract_kp_poster`); (3) `CacheDB.purge_expired` + `vacuum_if_large(2MB)` с diag `[CACHE]`; (4) юнит-тесты в CI (`daily-update.yml`) + починка `test-on-pr.yml`; (5) README: 22:00 UTC + авто-чистка кеша. Тесты **130 OK** (exit 0; +43: test_dates/test_posters/test_cache). П4: ticketland-адаптер оставлен (graceful degradation, sources_ok=2/3). Коммиты 3027b22, 579d8d6, 690f1cf — push ожидается (П3: искусственный прогон). П6b (параметризация города) — не начата.

## Следующий точный шаг
Push в main (после подтверждения пользователя) → наблюдение CI run (П3): (1) в ICS нет событий с прошедшими датами; (2) diag содержит `[DATE] refresh` и `[CACHE] purged=N`; (3) покрытие постером выросло (было 3/13); (4) ticketland — повторится ли cards=0. Затем П6b (город) отдельной сессией.

## Коммиты
- 690f1cf (chore hygiene: cache purge/vacuum, CI unit tests, README) — локально, push ожидается.
- 579d8d6 (feat posters/coalesce) — локально, push ожидается.
- 3027b22 (fix dates: cache-hit refresh, rollover, STALE_DATE) — локально, push ожидается.
- 3bd8d09 (feat: block theatre/festival events...) — последний в origin/main; CI success.

## Ключевые пути
- movie_scraper/sources/{base,ticketland,cinema5,kinoafisha,__init__}.py
- movie_scraper/simple_scraper.py, movie_scraper/patches/{enrichment,migration}.py
- README.md, .github/workflows/daily-update.yml, PLAN.md, STATE.md