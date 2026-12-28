import json
import tempfile
import unittest
from pathlib import Path

from sources.cache import CacheStore, cache_key


class FakeResponse:
    def __init__(self, payload, status=200):
        self.status_code = status
        self.url = "https://api.openalex.org/works"
        self.content = json.dumps(payload).encode("utf-8")
        self.text = self.content.decode("utf-8")
        self._payload = payload

    def json(self):
        return self._payload


class CacheTtlTests(unittest.TestCase):
    def _store(self, tmp, **kw):
        return CacheStore(
            v3_dir=Path(tmp),
            demo_dir=None,
            allow_network=True,
            s2_min_interval_sec=0,
            openalex_min_interval_sec=0,
            **kw,
        )

    def _write_cached(self, tmp, fetched_at, payload):
        key = cache_key("openalex", "/works", {"a": 1, "mailto": "citation-demo@example.com"})
        path = Path(tmp) / f"openalex_{key}.json"
        path.write_text(
            json.dumps({"meta": {"url": "u", "status": 200, "fetched_at": fetched_at}, "data": payload}),
            encoding="utf-8",
        )

    def test_fresh_cache_hit(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write_cached(tmp, "2099-01-01T00:00:00+00:00", {"old": 1})
            store = self._store(tmp, cache_ttl_days=1)
            data, _, _, hit = store.get_json("openalex", "/works", {"a": 1})
            self.assertTrue(hit)
            self.assertEqual(data, {"old": 1})

    def test_stale_cache_refetches(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write_cached(tmp, "2020-01-01T00:00:00+00:00", {"old": 1})
            store = self._store(tmp, cache_ttl_days=1)
            store.session.get = lambda *a, **k: FakeResponse({"new": 2})
            data, meta, _, hit = store.get_json("openalex", "/works", {"a": 1})
            self.assertFalse(hit)
            self.assertEqual(data, {"new": 2})
            self.assertEqual(store.stats["network_requests"], 1)
            # rewritten cache is now fresh
            data2, _, _, hit2 = store.get_json("openalex", "/works", {"a": 1})
            self.assertTrue(hit2)
            self.assertEqual(data2, {"new": 2})

    def test_refresh_cache_skips_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write_cached(tmp, "2099-01-01T00:00:00+00:00", {"old": 1})
            store = self._store(tmp, cache_ttl_days=0, refresh_cache=True)
            store.session.get = lambda *a, **k: FakeResponse({"new": 3})
            data, _, _, hit = store.get_json("openalex", "/works", {"a": 1})
            self.assertFalse(hit)
            self.assertEqual(data, {"new": 3})

    def test_offline_stale_is_miss(self):
        from sources.cache import OfflineCacheMiss

        with tempfile.TemporaryDirectory() as tmp:
            self._write_cached(tmp, "2020-01-01T00:00:00+00:00", {"old": 1})
            store = CacheStore(
                v3_dir=Path(tmp),
                demo_dir=None,
                allow_network=False,
                cache_ttl_days=1,
                openalex_min_interval_sec=0,
            )
            with self.assertRaises(OfflineCacheMiss):
                store.get_json("openalex", "/works", {"a": 1})


if __name__ == "__main__":
    unittest.main()
