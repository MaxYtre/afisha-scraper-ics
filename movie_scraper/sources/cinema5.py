"""
cinema5.ru source adapter (SSR Nuxt site, city path, e.g. cinema5.ru/perm).

List page: <a href="/{city}/movie/{id}-{slug}" title="{title}"> cards
(9 unique movies for Perm; posters are not plain <img>, so poster_url
comes from the movie page og:image).

Movie page: country/genre/length line after <h1>, "В главных ролях"
label div (class w-40) with comma-separated names in the next sibling,
age in a border-2 div, showtimes via data-cb-date attributes.
"""

import asyncio
import logging
import os
import random
import re
from datetime import date, datetime
from typing import Dict, List, Optional

import aiohttp
from bs4 import BeautifulSoup

from movie_scraper.sources.base import BACKOFFS, is_foreign_country, normalize_title

logger = logging.getLogger("movie_scraper.sources.cinema5")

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
        logger.debug("[C5] %s attempt=%d %s", url, attempt + 1, last)
        if diag is not None:
            diag.append(f"[C5] GET {url} attempt={attempt + 1} {last}")
        if attempt < len(BACKOFFS) - 1:
            await asyncio.sleep(BACKOFFS[attempt])
    return None


def parse_list(html: str, city: str) -> List[Dict]:
    soup = BeautifulSoup(html, "lxml")
    prefix = f"/{city}/movie/"
    seen: Dict[str, Dict] = {}
    for a in soup.select(f'a[href^="{prefix}"]'):
        href_attr = a.get("href")
        title_attr = a.get("title")
        if not isinstance(href_attr, str) or not isinstance(title_attr, str):
            continue
        m = re.match(rf"/{re.escape(city)}/movie/(\d+)-", href_attr)
        if not m:
            continue
        movie_id = m.group(1)
        title = title_attr.strip()
        if not title or movie_id in seen:
            continue
        seen[movie_id] = {
            "movie_id": movie_id,
            "slug": f"c5_{movie_id}",
            "title": title,
            "url": f"https://cinema5.ru{href_attr}",
        }
    return list(seen.values())


def parse_movie_page(html: str) -> Dict:
    out: Dict = {
        "description": None,
        "country": None,
        "actors": None,
        "age_limit": None,
        "next_date": None,
        "poster_url": None,
    }
    soup = BeautifulSoup(html, "lxml")
    og_img = soup.find("meta", attrs={"property": "og:image"})
    img_content = og_img.get("content") if og_img else None
    if isinstance(img_content, str) and img_content.strip():
        out["poster_url"] = img_content.strip()
    h1 = soup.find("h1")
    if h1:
        meta_div = h1.find_next_sibling("div")
        if meta_div:
            txt = meta_div.get_text(" ", strip=True)
            m = re.match(r"([^,]+),", txt)
            if m:
                out["country"] = m.group(1).strip() or None
    for div in soup.find_all("div", class_="w-40"):
        if div.get_text(strip=True) == "В главных ролях":
            sib = div.find_next_sibling("div")
            if sib:
                names = [n.strip() for n in sib.get_text(" ", strip=True).split(",") if n.strip()]
                out["actors"] = names[:3] or None
            break
    desc = soup.select_one("div.line-clamp-3")
    if desc:
        d = desc.get_text(" ", strip=True)
        if d:
            out["description"] = (d[:300] + "...") if len(d) > 300 else d
    m = re.search(r'border-2">(\d{1,2}\+)\s*<', html)
    if m:
        out["age_limit"] = m.group(1)
    dates = set(re.findall(r'data-cb-date="(\d{4}-\d{2}-\d{2})"', html))
    today = date.today()
    upcoming = sorted(d for d in dates if datetime.strptime(d, "%Y-%m-%d").date() >= today)
    if upcoming:
        out["next_date"] = datetime.strptime(upcoming[0], "%Y-%m-%d").date()
    return out


class Cinema5Adapter:
    name = "cinema5"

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
        list_url = f"https://cinema5.ru/{city}"
        html = await _get(session, list_url, diag=diag)
        if not html:
            if diag is not None:
                diag.append("[C5] list fetch failed")
            return []
        cards = parse_list(html, city)
        if diag is not None:
            diag.append(f"[C5] cards={len(cards)} from {list_url}")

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
                    diag.append(f"[C5] SKIP {card['slug']} DUP {card['title']}")
                continue
            page = await _get(session, card["url"], diag=diag)
            await asyncio.sleep(rate_min + random.uniform(0.3, 0.9))
            if not page:
                if diag is not None:
                    diag.append(f"[C5] detail fetch failed {card['slug']}")
                continue
            entry = dict(card)
            entry.update(parse_movie_page(page))
            entry.setdefault("actors", None)
            entry["source_url"] = entry["url"]
            if not is_foreign_country(entry.get("country")):
                if diag is not None:
                    diag.append(f"[C5] SKIP {card['slug']} NOT_FOREIGN country={entry.get('country')}")
                continue
            if not entry.get("next_date"):
                if diag is not None:
                    diag.append(f"[C5] SKIP {card['slug']} NO_DATE")
                continue
            results.append(entry)
        return results