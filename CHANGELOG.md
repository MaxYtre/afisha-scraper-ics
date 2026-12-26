# CHANGELOG

## 2026-12-26 12:00
- Реализован мультиисточниковый пайплайн (этапы 1–3 по PLAN.md):
  - `sources/base.py`: протокол SourceAdapter, normalize_title, is_foreign_country, SourceStatus, build_registry(city).
  - `sources/ticketland.py`, `sources/cinema5.py`: новые адаптеры (Ticketland cards=19 на фикстуре Перми, Cinema5 cards=9); ticketland parse_movie_page — fallback `<meta name=description>` для описания.
  - `sources/kinoafisha.py`: KinoafishaAdapter + параметр city.
  - `simple_scraper.py`: цикл по реестру вместо KA-блока, Film.is_drama/actors, CacheDB-колонки is_drama/actors (CREATE/SELECT/upsert), parse_is_drama, KP-fallback актёров, film_url (tl_/c5_/kaNNN), CITY env, SUMMARY sources_ok=X/Y.
  - `patches/enrichment.py`: parse_actors_afisha (JSON-LD), get_top_actors (KP search→card→profession), build_description («В ролях», more_url по источнику).
  - `patches/migration.py`: колонки is_drama, actors.
  - `.github/workflows/daily-update.yml`: SUMMARY с sources_ok.
  - README.md — лайт-версия (~1.9 КБ).
- Проверено: `python -m unittest discover -s tests` — 71 тест, OK (exit 0); smoke-скрипты (py_compile, миграция старой схемы, parse_actors, build_description, film_url, parse_is_drama) — OK; парсеры на HTML-фикстурах — OK.
- Осталось: ревью @reviewer по git diff; коммит по запросу пользователя.