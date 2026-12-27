# Movie Scraper — календарь зарубежных фильмов (Пермь)

Ежедневный сбор расписания иностранных фильмов в кинотеатрах Перми и генерация ICS-календаря для импорта в Google Calendar / Outlook / Apple Calendar.

**Календарь (подписка):** https://maxytre.github.io/afisha-scraper-ics/calendar.ics · **Файл:** [docs/calendar.ics](docs/calendar.ics) · **Отладка:** [docs/index.html](docs/index.html), [docs/diag.txt](docs/diag.txt)

## Источники

| Источник | Что берётся |
|---|---|
| afisha.ru | основная программа, рейтинги, трейлеры, цены |
| kinoafisha.info | программа + постеры/описания |
| ticketland.ru | сеансы (ticketland / kinopass) |
| cinema5.ru | сеансы (Синема 5) |

Адаптеры подключаются через реестр (`movie_scraper/sources/base.py`): источник может упасть — остальные продолжат работу (`sources_ok=X/Y` в diag).

## Отбор

В календарь попадают только **иностранные** фильмы (РФ/СССР исключаются), с хотя бы одним будущим сеансом; фильмы-спектакли отсеиваются. Дубли между источниками схлопываются по нормализованному названию.

## Обогащение

Kinopoisk.dev (рейтинг КП, оригинальное название, топ-3 актёров), OMDb (IMDb), YouTube (трейлер). Ключи — через secrets/environment: `OMDB_API_KEY`, `YOUTUBE_API_KEY`, `KINOPOISK_API_KEY`.

## Запуск

```bash
pip install aiohttp beautifulsoup4 lxml icalendar python-dateutil pytz
python -m movie_scraper.simple_scraper
```

Результаты — в `docs/` (calendar.ics, index.html, diag.txt). Кэш — `data/cache.sqlite` (TTL 15 дней; устаревшие записи вычищаются автоматически при каждом прогоне).

## Настройки (env)

`MOVIE_SCRAPER_CITY` (по умолчанию `perm`), `MOVIE_SCRAPER_MAX_FILMS` (50), `MOVIE_SCRAPER_RATE_LIMIT` (5.0), `MOVIE_SCRAPER_CACHE_TTL_DAYS` (15), `MOVIE_SCRAPER_PROXY_URL`, `MOVIE_SCRAPER_LOG_LEVEL`.

## Автоматизация

GitHub Actions: `daily-update.yml` (ежедневно в 22:00 UTC = 03:00 Перми + при push в `movie_scraper/**`), коммитит `docs/` и кэш в `main`; перед прогоном запускает юнит-тесты.

## Лицензия

MIT.