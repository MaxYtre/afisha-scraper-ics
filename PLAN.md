# План: мультиисточник + фильтр спектаклей + актёры + README

Контекст-факты (проверено по коду): дедупликация уже есть через `normalize_title` + `known_titles` в `scrape()` (simple_scraper.py:320-331); адаптеры источников возвращают plain dicts и не импортируют simple_scraper (контракт в sources/kinoafisha.py); `film_url()` special-case'ит только slug-префикс `ka` (simple_scraper.py:374-377); `KINOPOISK_API_KEY` уже прокинут в CI (daily-update.yml:84) и используется в enrichment.py:15,77 — но неизвестно, задан ли сам secret; кэш — свой `CacheDB` (sqlite, TTL 15 дней), миграции через `ensure_enrichment_columns`.

Research: afisha.yandex.ru — 403 антибот, исключён. Список кинотеатров Перми на afisha.ru подтверждён (Синема Парк Семья, Синема Парк Планета, Киномакс, Синема 5 Эспланада и др.).

## Этап 0. Базовая фиксация (0.5 ч)
- [ ] Зафиксировать baseline: прогнать `python -m movie_scraper.simple_scraper` локально с `MOVIE_SCRAPER_MAX_FILMS=10`, сохранить `docs/diag.txt` как эталон.
  - Проверка: diag.txt содержит `SUMMARY candidates_processed=…`, ICS валиден.

## Этап 1. Реестр источников + 3 новых адаптера (ядро задачи, ~1 день)
- [ ] Создать `movie_scraper/sources/base.py`: протокол `SourceAdapter` (`name`, `async collect(session, max_films, rate_min, city, diag) -> List[dict]` — тот же контракт, что `collect_kinoafisha_films`) + `SourceStatus` (ok/error, cards, kept, last_error) + `build_registry(city) -> List[SourceAdapter]`.
  - Файлы: sources/base.py (новый), sources/__init__.py (экспорт реестра).
- [ ] Адаптеры по образцу kinoafisha.py (backoff, минимальные заголовки, rate-limit sleep, diag-строки):
  - `sources/kinoteatr.py` — kinoteatr.ru/raspisanie-kinoteatrov/{city}/ (сеть «Синема Парк»);
  - `sources/cinema5.py` — cinema5.ru/{city} («Синема 5»);
  - `sources/ticketland.py` — perm.ticketland.ru/kino/ + разбивка по датам /kino/{month}/{day}/ (только кино-события).
  - URI-шаблоны по городам: `{city}` — параметр адаптера (пока только perm).
  - Риски: антибот/DDoS-Guard на новых сайтах (проверить с datacenter IP до влива в CI!); отличия разметки; ticketland может отдавать 72 события без разбивки по фильмам; пагинация/ленивая загрузка.
- [ ] Интеграция в `simple_scraper.scrape()`: заменить прямой вызов `collect_kinoafisha_films` на цикл по реестру: каждый источник в отдельном `try/except` → при падении запись `[SRC] name FAILED err=…` в diag и продолжение (календарь не пустеет); общий `known_titles`-дедуп расширить на все источники (+ сопоставление по году, где есть).
  - Файлы: simple_scraper.py (строки ~320-360).
- [ ] Slug/URL по источникам: префиксы slug (`kp_` kinoteatr, `c5_` cinema5, `tl_` ticketland); расширить `film_url()` и «Подробнее» в `build_description` (сейчас жёстко `/prm/schedule_cinema_product/{slug}/`, enrichment.py:292) — передавать в описание готовый URL фильма.
  - Риски: коллизии slug между источниками; у ticketland slug может отсутствовать — генерировать из ID события.
- [ ] Health-check в diag/summary: строка `SOURCE name=cards=N kept=M status=ok|fail|empty` на источник; в `SUMMARY` добавить `sources_ok=X/Y`.
  - Проверка: unit-тесты парсеров на HTML-фикстурах (по образцу `parse_cards`); CLI-прогон: в diag.txt по строке на каждый источник; симуляция падения (битый URL через env) → остальные источники дают события.
  - Затронутые контракты: dict-контракт адаптеров (title/url/slug/year/country/poster_url/description/age_limit/next_date + новый `source_url`), `stats`-словарь.

## Этап 2. Фильтрация фильм-спектаклей (~0.5 дня)
- [ ] Парсер признака: в simple_scraper.py (или patches/) функция `is_drama(soup) -> bool` по странице `/movie/{slug}/`: жанровые ссылки вида `/movie/tv_drama/` и текст жанра «фильм-спектакль»/«спектакль». Префикс «Globe:» НЕ использовать как признак (можно как diag-подсказку).
- [ ] Применить в keep-логике (simple_scraper.py:306-309 и кэш-ветка 269-275): `IS_DRAMA` → `stats["reasons"]`, фильм отбрасывается.
- [ ] Кэш: колонка `is_drama INTEGER` через `migration.ensure_enrichment_columns` + поле в `CacheDB` films и в класс `Film`, иначе старые записи TTL=15 дней будут проходить без фильтра.
  - Риски: вариативность жанровой разметки; спектакли могут попадать в общий список кинотеатров с другим лейблом; ложное отсечение настоящих фильмов (жанр «драма» ≠ «фильм-спектакль» — матчить точно); у адаптеров этапов 1 признака жанра может не быть — фильтровать там, где есть данные.
  - Проверка: unit-тест на фикстуре страницы `globe-dvenadcataya-noch-219085`; CLI-прогон → в ICS нет «Двенадцатая ночь», в diag `REASON … IS_DRAMA`.

## Этап 3. Топ-3 актёров в описание (~0.5 дня)
- [ ] Primary — парсинг afisha.ru: блок «Участники» на `/movie/{slug}/` (ссылки `/people/...` с ролью «Актер»; режиссёра не включать): `parse_actors(soup) -> List[str]` (до 3).
- [ ] Fallback — Kinopoisk.dev `staff`: в enrichment.py функция `get_top_actors(session, title, year)` — переиспользовать паттерн `get_original_title_from_kp` (поиск по названию → запрос карточки со списком актёров, сортировка по рейтингу, limit 3). Перед реализацией уточнить актуальную схему поля (`staff` vs `roles`) через context7/docs API — не угадывать.
- [ ] Подключение: `enrich_film()` вызывает primary → при пустом результате fallback; `film.actors`; в `build_description` строка «В ролях: …» (до 3 имён, компактно).
- [ ] Кэш: колонка `actors TEXT` (JSON-список) в migration + CacheDB, иначе повторные API-вызовы на каждом прогоне.
  - Риски: лимиты KP API (уже есть `API_COOLDOWN=10s` — не ухудшать); нестабильный селектор «Участники»; у фильмов из cinema5/kinoteatr/ticketland страниц afisha нет → только KP-fallback или пропуск; если secret `KINOPOISK_API_KEY` не задан — fallback молча мёртв (это уже поведение `get_original_title_from_kp`).
  - Проверка: unit-тесты: фикстура HTML + моки KP-ответа (успех/пусто/ошибка); CLI-прогон → `grep "В ролях" docs/calendar.ics` даёт непустой результат.

## Этап 4. README.md → лайт-версия (~0.5 ч)
- [ ] Переписать README.md (~1-2 КБ вместо 10 КБ): что за календарь, ссылка на подписку (raw `docs/calendar.ics`) и `docs/index.html`, частота обновления (daily, cron), краткая таблица env-переменных (`MOVIE_SCRAPER_MAX_FILMS`, `RATE_LIMIT`, `CACHE_TTL_DAYS`, ключи API), ссылка на DEVELOPMENT.md для деталей.
- [ ] Детали (архитектура, отладка) — оставить в DEVELOPMENT.md/CONTRIBUTING.md, не дублировать.
  - Риски: низкие — workflow триггерится только по `movie_scraper/**` и `.github/**` (daily-update.yml:18-20), README-правка скрейпер не запускает.
  - Проверка: ручная вычитка; рендер на GitHub.

**Порядок:** 0 → 1 → 2 → 3 → 4 (этапы 2 и 4 независимы, 3 зависит от инфраструктуры кэша из 1-2).

## Решения пользователя (приняты)
1. Бюджет: общий `MAX_FILMS=50`/`MAX_KEPT=60`, дедуп по названию+году.
2. KINOPOISK_API_KEY задан → KP API как fallback для актёров.
3. Города: только Perm, параметр `city` в реестре с заделом.
4. Ticketland: достаточно `next_date` (без гранулярности по сеансам).
5. README: детали удалить совсем, только лайт-версия (~1-2 КБ).
6. CI новых источников: по образцу ka-diag.yml (diagnostic workflow), основной прогон в daily.
## План 2026-12-27: фильтр спектаклей + описание + время CI

- [x] base.py: is_festival_title (префиксы театров + подстроки фестивал/сериал)
- [x] ticketland.py: BLOCKED_SUBGENRES + _card_is_drama (subgenres/genres карточки + fallback по названию), is_drama в карточках, skip до fetch детальной страницы
- [x] simple_scraper.py: parse_is_drama по тексту ссылок /movie/ (не href), reval legacy is_drama IS NULL (targeted UPDATE, imdb/kp целы), keep-логика x3 + FESTIVAL_TITLE, adapter-loop сохраняет card-computed is_drama при NULL
- [x] enrichment.py build_description: <img> первым, «Год:» после «Страна», «Постер:» удалена
- [x] daily-update.yml: cron 0 22 * * * (03:00 Перми, финиш до 05:00)
- [x] Тесты: 87 OK (exit 0), +16 новых
- [ ] Commit (только код+тесты+память; docs/cache НЕ коммитить) + push
- [ ] Мониторинг CI + review docs/calendar.ics
- [ ] Отчёт: точки улучшения + ресёрч похожих проектов

Известное ограничение: «Безумный день в Комеди Франсез» [комедия] не ловится фильтром.

## План 2026-12-27 (вечер): 6 пунктов улучшения + искусственный прогон

Контекст: CI зелёный (run 52057078119, 13 VEVENT), ticketland блокируется с datacenter IP (сайт жив, 68 событий), постеры 3/13, cache.sqlite 1.3 МБ растёт, README устарел (обещает 06:00 UTC, фактически cron 22:00 UTC), юнит-тесты (87) в CI не запускаются.

- [x] **П1. README**: «06:00 UTC» → «22:00 UTC»; добавить строку про `MOVIE_SCRAPER_CITY` и авто-чистку кеша (TTL). (690f1cf)
- [x] **П2. Тесты в CI**: в `daily-update.yml` добавить шаг `python -m unittest discover -s tests` до скрейпера; починить `test-on-pr.yml` (сейчас запускает несуществующий `python main.py` и ставит legacy-зависимости httpx/pydantic) → гонять юнит-тесты. (690f1cf)
- [ ] **П3. Искусственный прогон**: push в `main` (триггер `paths: movie_scraper/**, .github/workflows/**`) → наблюдение run + `docs/calendar.ics`/`diag.txt`. (после подтверждения push)
- [x] **П4. Решение по ticketland**: оставить адаптер (падает gracefully: `status=fail`, календарь не пустеет, `sources_ok=2/3`). Зафиксировано в STATE/CHANGELOG; код не тронут.
- [x] **П5. Чистка кеша**: `CacheDB.purge_expired(ttl_days)` (DELETE устаревших films + sessions) + `VACUUM`; вызов в пайплайне; diag-строка `[CACHE] purged=…`. Цель — остановить рост cache.sqlite. (690f1cf)
- [x] **П6. Постеры + селектор города**:
  - **П6a постеры**: `parse_poster` + fallback `meta[property="og:image"]` + нормализация protocol-relative `//host/…` → `https://host/…`; вернуть постер из KP-поиска (`poster` уже в `selectFields`, но не используется) как fallback; коалесценция в cache-hit ветках (`f.poster_url = pst or f.poster_url`, `f.year = year_val or f.year`) — иначе NULL из кеша затирает свежие значения адаптера/обогащения. (579d8d6)
  - **П6b город**: карта `CITY_SLUG` (perm→prm), параметризовать afisha `LIST_URL`/`date_url`/`film_url`/`build_description` городом (сейчас `/prm/` захардкожен, `MOVIE_SCRAPER_CITY` влияет только на адаптеры); миграция `sessions.city` (Design B: `films` шарятся по slug, `sessions` ключуется `(slug, city)`). Perm остаётся дефолтом — прод не меняется; workflow не трогаем (без city-loop во избежание quota/timeout). (не начата — отдельная сессия)

**Порядок:** П6a → П5 → П2 → П1 → П6b → П4 (док) → тесты → пуш. Коммит 1 = П1+П2+П6a+П5+тесты; коммит 2 = П6b (+тесты). Пуш после каждого → искусственный прогон.

**Риски:** П6b — миграция rebuild sessions (идемпотентна, тестируется локально); city-URL (moskva/spb) не проверены на afisha.ru, поэтому мапа только с perm и прод-дефолт не меняется. Локально `python` доступен (87 тестов OK) — верификация до пуша.

