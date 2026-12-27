# CHANGELOG

## 2026-12-27 09:24
- Фильтрация спектаклей/фестивалей + доработки описания и расписания CI:
  - `sources/base.py`: `FESTIVAL_TITLE_PREFIXES`/`FESTIVAL_TITLE_SUBSTRINGS` + `is_festival_title()` (префиксы TheatreHD/Globe/Большой театр/Мариинский/Венская опера/Ла Скала/Арт-лекторий/Театр в кино; подстроки «фестиваль», «сериал»); docstring entry-dict + `is_drama`.
  - `sources/ticketland.py`: `BLOCKED_SUBGENRES` (спектакль/опера/балет/концерт/цирк/гала/театр в кино) + `_card_is_drama()` (точные subgenres/genres + «фестивал*» + fallback по названию); `parse_movie_cards` добавляет `is_drama` в карточку; `collect()` пропускает is_drama-карточки ДО fetch детальной страницы (diag `[TL] SKIP ... FESTIVAL`).
  - `simple_scraper.py`: `parse_is_drama` расширена — матчит ТЕКСТ ссылок `/movie/` по ключам (опера/балет/концерт/спектакл/фестивал/цирк/лектор), href-матчинг не используется (городские ссылки переиспользуют product-slug); reval legacy-строк с `is_drama IS NULL` (только если страна/иностранный/есть дата — минимизация fetch, targeted UPDATE без перезаписи imdb/kp, diag `[REVAL]`); keep-логика x3 (cache-hit, fresh, adapter-loop) учитывает `is_festival_title` (reason `FESTIVAL_TITLE`); adapter-loop при `is_drama_val is None` сохраняет card-computed значение и бэкфилит колонку.
  - `patches/enrichment.py` `build_description`: постер — `<img src="..." width="300">` ПЕРВЫМ параметром (строка «Постер:» удалена); добавлена строка «Год: YYYY» сразу после «Страна …» (пропускается при None).
  - `.github/workflows/daily-update.yml`: cron `0 6 * * *` → `0 22 * * *` (22:00 UTC = 03:00 Перми; прогон завершается ~04:15–04:45, дедлайн 05:00 Перми).
- Проверено: `python -m unittest discover -s tests` — **87 OK** (exit 0; было 71, +16: TestIsFestivalTitle x6, TestCardIsDrama x5, is_drama-ключ карточек x1, parse_is_drama по тексту ссылки x3, Год x2, обновлён test_full_fields). Ревью @reviewer: APPROVE, критичных замечаний нет; по замечанию №1 добавлен guard — reval не выполняется для слагов `tl_`/`c5_`/`kaNNN` (нет страницы afisha → 404; их бэкфилит adapter-loop).
- Commit 3bd8d09 запушен; CI run 52057078119 — success, Pages deploy 52058416831 — success.
- Верификация живого прогона (2026-12-27): ICS 13 VEVENT (было 21). Снижение объясняется двумя факторами: (1) фильтр сработал — `[REVAL]` бэкфилит 13 legacy-строк, 2 помечены is_drama=True и исключены (globe-dvenadcataya-noch, nureev-shchelkunchik); (2) TL-источник недоступен с раннера. В ICS нет TheaterHD/Арт-лекторий/Золотая Маска/«Спектакль» (ранее это были TL-карточки — их отсутствие в этом прогоне связано с недоступностью TL, а не фильтром; карточный фильтр `_card_is_drama` проверен юнит-тестами). «Год:» в 12/13 описаний, `<img>` в 3 (poster_url есть не у всех строк кеша), «Постер:» = 0. `ticketland cards=0` — ClientConnectorError к perm.ticketland.ru:443 (3 попытки), адаптер задеградировал штатно (sources_ok=2/3, календарь не пуст); не регрессия кода — наблюдать следующий плановый прогон.

## 2026-12-26 13:30
- Исправлены битые ссылки на репозиторий/ICS (пользователь получил 404 по `MaxYtre/movie/development`):
  - `simple_scraper.py:42`: `RAW_ICS_URL` → env `MOVIE_SCRAPER_ICS_URL` (default `https://maxytre.github.io/afisha-scraper-ics/calendar.ics`); генератор `index.html` больше не вставляет старую ссылку.
  - `docs/index.html:5`: ссылка заменена на Pages-URL (проверено: 200, text/calendar).
  - `pyproject.toml:74-77`: Homepage/Repository/Issues/Calendar → `afisha-scraper-ics` (был ещё опечаточный юзер `maxytree` в Calendar).
  - `settings.py:90`: UA-строка → `afisha-scraper-ics`.
  - `README.md:5`: добавлен URL подписки (Pages).
- Проверено: `python -m unittest discover -s tests` — 71 OK (exit 0); Pages URL и raw-URL на main — 200.
- Push в main триггернет экшн (изменён `movie_scraper/**`) — перегенерирует index.html с корректной ссылкой.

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