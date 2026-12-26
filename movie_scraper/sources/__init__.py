"""Source adapters for movie_scraper (kinoafisha.info, ticketland.ru, cinema5.ru)."""

from movie_scraper.sources.base import (
    SourceStatus,
    build_registry,
    is_foreign_country,
    normalize_title,
)

__all__ = ["SourceStatus", "build_registry", "is_foreign_country", "normalize_title"]