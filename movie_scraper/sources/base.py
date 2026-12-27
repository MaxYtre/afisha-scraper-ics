"""
Source adapter protocol, shared helpers and registry.

Adapters return plain dicts (entry contract below) and must NOT import
movie_scraper.simple_scraper (circular imports). simple_scraper converts
dicts into Film objects.

Entry dict contract:
    movie_id, slug, title, url, year, country, poster_url,
    description, age_limit, next_date (date|None), actors (List[str]|None),
    is_drama (bool), source_url (str)
"""

import re
from dataclasses import dataclass
from typing import List, Optional, Protocol, runtime_checkable

BACKOFFS = [5.0, 15.0, 45.0]


def normalize_title(title: Optional[str]) -> str:
    if not title:
        return ""
    t = re.sub(r"[«»\"'()]", "", title.lower())
    t = re.sub(r"\s+", " ", t).strip()
    return t


def is_foreign_country(country: Optional[str]) -> bool:
    if not country:
        return False
    for part in re.split(r"[,/;|]", country):
        if re.search(r"\b(россия|russia|рф|ссср|ussr)\b", part.strip(), re.IGNORECASE):
            return False
    return True


# Titles of theatre/opera/ballet/lecture recordings and festival/series
# listings that must not appear in the foreign-films calendar.
FESTIVAL_TITLE_PREFIXES = (
    "theatrehd:", "globe:", "большой театр", "мариинский",
    "венская опера", "ла скала", "арт-лекторий:", "театр в кино:",
)
FESTIVAL_TITLE_SUBSTRINGS = ("фестиваль", "сериал")


def is_festival_title(title: Optional[str]) -> bool:
    if not title:
        return False
    t = title.strip().lower()
    for p in FESTIVAL_TITLE_PREFIXES:
        if t.startswith(p):
            return True
    for s in FESTIVAL_TITLE_SUBSTRINGS:
        if s in t:
            return True
    return False


@runtime_checkable
class SourceAdapter(Protocol):
    name: str

    async def collect(
        self,
        session,
        max_films: int,
        rate_min: float,
        city: str = "perm",
        diag: Optional[list] = None,
        skip_titles: Optional[set] = None,
    ) -> List[dict]:
        ...


@dataclass
class SourceStatus:
    name: str
    cards: int = 0
    kept: int = 0
    status: str = "pending"
    last_error: Optional[str] = None

    def line(self) -> str:
        err = f" err={self.last_error}" if self.last_error else ""
        return f"SOURCE name={self.name} cards={self.cards} kept={self.kept} status={self.status}{err}"


def build_registry(city: str = "perm") -> List[SourceAdapter]:
    from movie_scraper.sources.kinoafisha import KinoafishaAdapter
    from movie_scraper.sources.ticketland import TicketlandAdapter
    from movie_scraper.sources.cinema5 import Cinema5Adapter

    return [
        KinoafishaAdapter(city),
        TicketlandAdapter(city),
        Cinema5Adapter(city),
    ]