"""
Unit-тесты CacheDB: purge_expired и vacuum_if_large. Без сети.
"""

import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from movie_scraper.simple_scraper import CacheDB


def _old_ts(days: int) -> str:
    return (datetime.utcnow() - timedelta(days=days)).isoformat()


class TestCachePurge(unittest.TestCase):
    def _db(self, td):
        return CacheDB(Path(td) / "cache.sqlite")

    def test_purge_removes_old_rows_keeps_fresh(self):
        with tempfile.TemporaryDirectory() as td:
            db = self._db(td)
            db.conn.execute("INSERT INTO films(slug,title,updated_at) VALUES('old','X',?)", (_old_ts(20),))
            db.conn.execute("INSERT INTO films(slug,title,updated_at) VALUES('new','Y',?)", (_old_ts(1),))
            db.conn.execute("INSERT INTO sessions(slug,next_date,updated_at) VALUES('old','2026-12-01',?)", (_old_ts(20),))
            db.conn.execute("INSERT INTO sessions(slug,next_date,updated_at) VALUES('new','2026-12-28',?)", (_old_ts(1),))
            db.conn.commit()

            purged = db.purge_expired(15)

            self.assertEqual(purged, 2)
            self.assertIsNone(db.get_film_row('old'))
            self.assertIsNotNone(db.get_film_row('new'))
            self.assertIsNone(db.get_session('old'))
            self.assertIsNotNone(db.get_session('new'))
            db.conn.close()

    def test_purge_nothing_to_do(self):
        with tempfile.TemporaryDirectory() as td:
            db = self._db(td)
            db.upsert_film('fresh', 'F', 'США', None, None, None, 'https://example.com')
            db.upsert_session('fresh', datetime.utcnow().date())
            self.assertEqual(db.purge_expired(15), 0)
            db.conn.close()

    def test_purge_boundary_row_older_than_ttl(self):
        with tempfile.TemporaryDirectory() as td:
            db = self._db(td)
            db.conn.execute("INSERT INTO films(slug,title,updated_at) VALUES('edge','E',?)", (_old_ts(16),))
            db.conn.commit()
            self.assertEqual(db.purge_expired(15), 1)
            db.conn.close()

    def test_vacuum_skipped_for_small_db(self):
        with tempfile.TemporaryDirectory() as td:
            db = self._db(td)
            db.upsert_film('f', 'F', None, None, None, None, 'https://example.com')
            self.assertFalse(db.vacuum_if_large())
            db.conn.close()

    def test_vacuum_runs_when_threshold_met(self):
        with tempfile.TemporaryDirectory() as td:
            db = self._db(td)
            db.upsert_film('f', 'F', None, None, None, None, 'https://example.com')
            self.assertTrue(db.vacuum_if_large(min_bytes=1))
            db.conn.close()

    def test_vacuum_missing_file(self):
        with tempfile.TemporaryDirectory() as td:
            db = CacheDB(Path(td) / "nonexistent.sqlite")
            db.conn.close()
            self.assertFalse(db.vacuum_if_large(min_bytes=1))


if __name__ == "__main__":
    unittest.main()