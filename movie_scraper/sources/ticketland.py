"""
ticketland.ru source adapter (city subdomain, e.g. perm.ticketland.ru).

List page embeds window.__INITIAL_STATE__ JSON; movies live in
search.cards with productType == "movie". Country/actors/showtimes are
only on the movie page (div[data-field="Страна"], "В главных ролях",
time[datetime] elements).
"""

import asyncio
import json as _json
import logging
import os
import random
import re
from datetime import date, datetime
from typing import Dict, List, Optional

import aiohttp
from bs4 import BeautifulSoup

from movie_scraper.sources.base import BACKOFFS, is_festival_title, is_foreign_country, normalize_title

logger = logging.getLogger("movie_scraper.sources.ticketland")

USER_AGENT = os.getenv(
    "MOVIE_SCRAPER_USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0 Safari/537.36",
)
PROXY_URL = os.getenv("MOVIE_SCRAPER_PROXY_URL")
_ACCEPT_LANG = "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7"


def _headers() -> dict:
    return {"User-Agent": USER_AGENT, "Accept-Language": _ACCEPT_LANG}


async def _get(session: aiohttp.ClientSession, url: str, diag: Optional[list] = None) -> Optional[str]:
    last = "unknown"
    for attempt in range(len(BACKOFFS)):
        try:
            async with session.get(url, headers=_headers(), proxy=PROXY_URL) as resp:
                if resp.status == 200:
                    return await resp.text()
                last = f"status={resp.status}"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
        logger.debug("[TL] %s attempt=%d %s", url, attempt + 1, last)
        if diag is not None:
            diag.append(f"[TL] GET {url} attempt={attempt + 1} {last}")
        if attempt < len(BACKOFFS) - 1:
            await asyncio.sleep(BACKOFFS[attempt])
    return None


def parse_initial_state(html: str) -> Optional[dict]:
    marker = "window.__INITIAL_STATE__="
    i = html.find(marker)
    if i == -1:
        return None
    end = html.find("</script>", i)
    if end == -1:
        return None
    blob = html[i + len(marker):end]
    cut = blob.rfind("}")
    if cut == -1:
        return None
    try:
        return _json.loads(blob[:cut + 1])
    except Exception:
        return None


# Subgenres that mark a theatre/opera/ballet/concert recording rather than a
# feature film. Matched exactly (case-insensitive) against card genres/subgenres.
BLOCKED_SUBGENRES = {"спектакль", "опера", "балет", "концерт", "цирк", "гала", "театр в кино"}


def _text(v) -> str:
    """Coerce a card field to str: ticketland may send dicts/numbers instead of strings."""
    if isinstance(v, str):
        return v
    if isinstance(v, bool):
        return ""
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, dict):
        for key in ("name", "title", "value", "ru", "text"):
            x = v.get(key)
            if isinstance(x, str):
                return x
    return ""


def _card_is_drama(card: Dict) -> bool:
    terms = set()
    for key in ("subgenres", "genres"):
        vals = card.get(key) or []
        if isinstance(vals, str):
            vals = [vals]
        elif not isinstance(vals, (list, tuple, set)):
            vals = []
        for v in vals:
            term = _text(v).strip().lower()
            if term:
                terms.add(term)
    for t in terms:
        if t in BLOCKED_SUBGENRES or "фестивал" in t:
            return True
    return is_festival_title(_text(card.get("name")))


def parse_movie_cards(state: Optional[dict]) -> List[Dict]:
    cards = ((state or {}).get("search") or {}).get("cards") or []
    out: List[Dict] = []
    for c in cards:
        if not isinstance(c, dict) or c.get("productType") != "movie":
            continue
        url = c.get("url") or ""
        if not url:
            continue
        year = None
        y = c.get("year")
        if y:
            try:
                year = int(y)
            except (TypeError, ValueError):
                year = None
        image = c.get("image")
        if not isinstance(image, dict):
            image = {}
        title = _text(c.get("name")).strip()
        if not title:
            continue
        out.append({
            "movie_id": str(c.get("id")),
            "slug": f"tl_{c.get('id')}",
            "title": title,
            "url": url,
            "year": year,
            "country": None,
            "poster_url": image.get("path"),
            "age_limit": _text(c.get("minAge")).strip() or None,
            "is_drama": _card_is_drama(c),
        })
    return out


def parse_movie_page(html: str) -> Dict:
    out: Dict = {"description": None, "country": None, "actors": None, "next_date": None}
    soup = BeautifulSoup(html, "lxml")
    for div in soup.select("div[data-field]"):
        raw_field = div.get("data-field")
        field = raw_field.strip() if isinstance(raw_field, str) else ""
        dd = div.find("dd")
        if not dd:
            continue
        text = dd.get_text(" ", strip=True)
        if field == "Страна":
            out["country"] = text or None
        elif field == "В главных ролях":
            names = [n.strip() for n in re.split(r"\.\s+", text) if n.strip()]
            out["actors"] = names[:3] or None
    og = soup.find("meta", attrs={"property": "og:description"})
    content = og.get("content") if og else None
    if not (isinstance(content, str) and content.strip()):
        og = soup.find("meta", attrs={"name": "description"})
        content = og.get("content") if og else None
    if isinstance(content, str) and content.strip():
        desc = content.strip()
        out["description"] = (desc[:300] + "...") if len(desc) > 300 else desc
    dates = set()
    for t in soup.find_all("time"):
        dt_attr = t.get("datetime")
        dt = dt_attr if isinstance(dt_attr, str) else ""
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}T[\d:.]+", dt):
            dates.add(dt[:10])
    today = date.today()
    upcoming = sorted(d for d in dates if datetime.strptime(d, "%Y-%m-%d").date() >= today)
    if upcoming:
        out["next_date"] = datetime.strptime(upcoming[0], "%Y-%m-%d").date()
    return out


class TicketlandAdapter:
    name = "ticketland"

    def __init__(self, city: str = "perm") -> None:
        self.city = city

    async def collect(
        self,
        session: aiohttp.ClientSession,
        max_films: int,
        rate_min: float,
        city: str = "perm",
        diag: Optional[list] = None,
        skip_titles: Optional[set] = None,
    ) -> List[Dict]:
        city = city or self.city
        base = f"https://{city}.ticketland.ru"
        list_url = f"{base}/kino/"
        html = await _get(session, list_url, diag=diag)
        if not html:
            if diag is not None:
                diag.append("[TL] list fetch failed")
            return []
        cards = parse_movie_cards(parse_initial_state(html))
        if diag is not None:
            diag.append(f"[TL] cards={len(cards)} from {list_url}")

        results: List[Dict] = []
        seen_ids = set()
        for card in cards:
            if len(results) >= max_films:
                break
            if card["movie_id"] in seen_ids:
                continue
            seen_ids.add(card["movie_id"])
            if skip_titles and normalize_title(card["title"]) in skip_titles:
                if diag is not None:
                    diag.append(f"[TL] SKIP {card['slug']} DUP {card['title']}")
                continue
            if card.get("is_drama"):
                if diag is not None:
                    diag.append(f"[TL] SKIP {card['slug']} FESTIVAL {card['title']}")
                continue
            card["url"] = base + card["url"]
            page = await _get(session, card["url"], diag=diag)
            await asyncio.sleep(rate_min + random.uniform(0.3, 0.9))
            if not page:
                if diag is not None:
                    diag.append(f"[TL] detail fetch failed {card['slug']}")
                continue
            entry = dict(card)
            entry.update(parse_movie_page(page))
            entry["source_url"] = entry["url"]
            if not is_foreign_country(entry.get("country")):
                if diag is not None:
                    diag.append(f"[TL] SKIP {card['slug']} NOT_FOREIGN country={entry.get('country')}")
                continue
            if not entry.get("next_date"):
                if diag is not None:
                    diag.append(f"[TL] SKIP {card['slug']} NO_DATE")
                continue
            results.append(entry)
        return results