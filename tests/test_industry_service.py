import json
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ["PSTOCKS_DISABLE_BACKGROUND_REFRESH"] = "1"

import app as app_module


class IndustryChainServiceTests(unittest.TestCase):
    def test_jiuyan_list_uses_cache_and_keyword_search_uses_api(self):
        svc = app_module.IndustryChainService()
        svc._jiuyan_data = [
            {
                "title": "玻璃基板(240517)",
                "keyword": "玻璃基板 沃格光电",
                "content": "",
                "imgs": [],
            }
        ]
        calls = []

        def fake_search(keyword):
            calls.append(keyword)
            return []

        svc._search_jiuyan_api = fake_search

        self.assertEqual(len(svc.get_all_chains(source="jiuyan")), 1)
        self.assertEqual(calls, [])

        self.assertEqual(len(svc.get_all_chains(source="jiuyan", keyword="玻璃基板")), 1)
        self.assertEqual(calls, ["玻璃基板"])

    def test_board_request_reads_file_cache_without_refreshing(self):
        cached = [
            {
                "id": "308614",
                "name": "阿尔茨海默概念",
                "source": "ths",
                "type": "concept",
                "stockCount": 0,
            }
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_file = os.path.join(tmpdir, "industry_chains_cache.json")
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(cached, f, ensure_ascii=False)

            with patch.object(app_module, "INDUSTRY_CACHE_FILE", cache_file):
                svc = app_module.IndustryChainService()
                svc._fetch_akshare_boards = lambda: self.fail("request path should not refresh boards")
                self.assertEqual(svc.get_all_chains(source="akshare"), cached)


if __name__ == "__main__":
    unittest.main()
