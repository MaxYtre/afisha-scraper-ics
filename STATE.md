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

- 2026-12-27 14:35: hotfix ticketland (`_text()` коэрсия dict/int полей `name`/`subgenres`/`minAge`; краш `AttributeError: 'dict' object has no attribute 'strip'` на искусственном прогоне, сайт снова отвечает). Тесты **136 OK** (+6 TestTicketlandDictFields). Искусственный прогон (run 52087451033, CI-коммит 3c87ada) — success: ICS 12 VEVENT без прошедших дат, `[DATE] refresh` ×19, `[CACHE] purged=1684 vacuum=0 size=1314816`. Открытый вопрос: постеры 2/12 — KP-fallback не сработал (нет [KP]-строк в diag; проверить KINOPOISK_API_KEY в CI-secrets и вызов enrichment для cache-hit строк).

- 2026-12-27 15:00: poster backfill — причина постеров 2/12 найдена: cache-hit строки не устаревают (upsert обновляет updated_at каждый прогон) → enrich_film никогда не переисполняется. Фикс: `backfill_posters()` (cap 20/прогон, только cache-hit slug, KP-повтор, diag `[KP] poster backfilled`). Tесты **142 OK** (+6). KP-ключ в CI-secrets есть и проброшен в env — не при чём.

- 2026-12-27 15:12: аудит @reviewer по 3482363+82e184f — APPROVE_WITH_COMMENTS, критичных нет, галлюцинаций нет (сигнатуры/атрибуты проверены). Закрыты minor+nit в fd698d3: `_text()` исключает bool; `image` коэрсится через isinstance(dict); не-list `subgenres`/`genres` → []. Тесты **145 OK** (+3).

## Следующий точный шаг
Push трёх локальных коммитов (3482363, 82e184f, fd698d3) после явного подтверждения пользователя → проверка CI run: ticketland не падает, в diag есть `[KP] poster backfilled`, покрытие постерами растёт. Затем П6b (город) отдельной сессией.

## Коммиты
- (local ×3) 3482363 fix(ticketland) + 82e184f feat(posters) + fd698d3 fix(ticketland hardening) — push ожидается.
- 3c87ada (action: docs+cache после искусственного прогона) — CI-коммит, в origin/main.
- f715b38 (docs memory), 690f1cf (hygiene), 579d8d6 (posters/coalesce), 3027b22 (fix dates) — запушены (e51d3b7..f715b38); CI run 52087451033 success.
- 3bd8d09 (feat: block theatre/festival events...) — предыдущий в origin/main.

## Ключевые пути
- movie_scraper/sources/{base,ticketland,cinema5,kinoafisha,__init__}.py
- movie_scraper/simple_scraper.py, movie_scraper/patches/{enrichment,migration}.py
- README.md, .github/workflows/daily-update.yml, PLAN.md, STATE.md