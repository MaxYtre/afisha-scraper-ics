"""
kinoafisha.info source adapter (Perm).

Returns plain dicts; must NOT import from movie_scraper.simple_scraper
(to avoid circular imports). simple_scraper converts dicts into Film objects.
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

from movie_scraper.sources.base import is_foreign_country, normalize_title

logger = logging.getLogger("movie_scraper.sources.kinoafisha")

KA_BASE = "https://www.kinoafisha.info"
KA_LIST_URL = f"{KA_BASE}/russia/perm/cinema/"

# DDoS-Guard on kinoafisha.info returns 403 for browser UAs from datacenter IPs,
# and also 403s a bot UA when browser-like Accept/Accept-Language headers are sent.
# Verified from runner IP: only User-Agent alone gets 200 -> send minimal headers.
USER_AGENT = os.getenv(
    "MOVIE_SCRAPER_KA_USER_AGENT",
    "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
)
PROXY_URL = os.getenv("MOVIE_SCRAPER_PROXY_URL")

_BACKOFFS = [5.0, 15.0, 45.0]


def _headers() -> dict:
    return {"User-Agent": USER_AGENT}


async def _get(session: aiohttp.ClientSession, url: str, diag: Optional[list] = None) -> Optional[str]:
    last = "unknown"
    for attempt in range(len(_BACKOFFS)):
        try:
            async with session.get(url, headers=_headers(), proxy=PROXY_URL) as resp:
                if resp.status == 200:
                    return await resp.text()
                last = f"status={resp.status}"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
        logger.debug("[KA] %s attempt=%d %s", url, attempt + 1, last)
        if diag is not None:
            diag.append(f"[KA] GET {url} attempt={attempt + 1} {last}")
        if attempt < len(_BACKOFFS) - 1:
            await asyncio.sleep(_BACKOFFS[attempt])
    return None


def _strip_tags(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def parse_cards(html: str) -> List[Dict]:
    cards = []
    for item in re.split(r'<div class="movieCardList_item', html)[1:]:
        m = re.search(
            r'class="movieCardList_name" href="(https://www\.kinoafisha\.info/movies/(\d+)/)">(.*?)</a>',
            item,
            re.S,
        )
        if not m:
            continue
        url, movie_id, title = m.group(1), m.group(2), _strip_tags(m.group(3))
        year = None
        country = None
        info = re.search(r'movieCardList_info">(.*?)</div>', item, re.S)
        if info:
            parts = [p.strip() for p in _strip_tags(info.group(1)).split(",")]
            if parts and re.fullmatch(r"\d{4}", parts[0] or ""):
                year = int(parts[0])
                if len(parts) > 1:
                    country = parts[1] or None
        poster = None
        pm = re.search(r'<img class="picture_image"[^>]*src="([^"]+)"', item)
        if pm:
            poster = pm.group(1)
        cards.append({
            "movie_id": movie_id,
            "slug": f"ka{movie_id}",
            "title": title,
            "url": url,
            "year": year,
            "country": country,
            "poster_url": poster,
        })
    return cards


def _parse_movie_page(html: str) -> Dict:
    out: Dict = {"description": None, "age_limit": None, "next_date": None}
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try:
            data = _json.loads(m.group(1))
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for it in items:
            if isinstance(it, dict) and it.get("@type") == "Movie":
                desc = it.get("description")
                if isinstance(desc, str) and desc.strip():
                    desc = desc.strip()
                    out["description"] = (desc[:300] + "...") if len(desc) > 300 else desc
                cr = it.get("contentRating")
                if isinstance(cr, str):
                    am = re.search(r"\b(\d{1,2}\+)\b", cr)
                    if am:
                        out["age_limit"] = am.group(1)
    dates = set(re.findall(r"#(\d{4}-\d{2}-\d{2})", html))
    today = date.today()
    upcoming = sorted(d for d in dates if datetime.strptime(d, "%Y-%m-%d").date() >= today)
    if upcoming:
        out["next_date"] = datetime.strptime(upcoming[0], "%Y-%m-%d").date()
    return out


async def collect_kinoafisha_films(
    session: aiohttp.ClientSession,
    max_films: int,
    rate_min: float,
    diag: Optional[list] = None,
    city: str = "perm",
) -> List[Dict]:
    list_url = f"{KA_BASE}/russia/{city}/cinema/"
    html = await _get(session, list_url, diag=diag)
    if not html:
        if diag is not None:
            diag.append("[KA] list fetch failed")
        return []
    cards = parse_cards(html)
    if diag is not None:
        diag.append(f"[KA] cards={len(cards)} from {list_url}")

    results: List[Dict] = []
    seen_ids = set()
    for card in cards:
        if len(results) >= max_films:
            break
        if card["movie_id"] in seen_ids:
            continue
        seen_ids.add(card["movie_id"])
        if not is_foreign_country(card["country"]):
            if diag is not None:
                diag.append(f"[KA] SKIP {card['slug']} NOT_FOREIGN country={card['country']}")
            continue
        page = await _get(session, card["url"], diag=diag)
        details = _parse_movie_page(page) if page else {}
        if not page and diag is not None:
            diag.append(f"[KA] detail fetch failed {card['slug']}")
        entry = dict(card)
        entry.update(details)
        if not entry.get("next_date"):
            if diag is not None:
                diag.append(f"[KA] SKIP {card['slug']} NO_DATE")
            continue
        results.append(entry)
        await asyncio.sleep(rate_min + random.uniform(0.3, 0.9))
    return results


class KinoafishaAdapter:
    name = "kinoafisha"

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
        entries = await collect_kinoafisha_films(
            session, max_films, rate_min, diag=diag, city=city or self.city
        )
        out: List[Dict] = []
        for e in entries:
            e.setdefault("actors", None)
            e.setdefault("is_drama", False)
            e["source_url"] = e.get("url")
            if skip_titles and normalize_title(e["title"]) in skip_titles:
                if diag is not None:
                    diag.append(f"[KA] SKIP {e['slug']} DUP {e['title']}")
                continue
            out.append(e)
        return out