#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""폐업 시설 제외 단위 테스트 — 위크엔더스 바쓰(weekenders, 2025-12-25 폐업).

실행:
    cd projects/loyly-club-web
    python3 -m unittest discover -s tools -p "test_*.py" -v
"""
import json
import unittest

from sync_from_miniapp import DATA, EXCLUDED_PLACE_IDS, is_excluded_place


class ExcludedPlaceTest(unittest.TestCase):
    def test_weekenders_in_exclusion_list(self):
        self.assertIn("weekenders", EXCLUDED_PLACE_IDS)
        self.assertTrue(is_excluded_place({"id": "weekenders"}))

    def test_open_place_not_excluded(self):
        self.assertFalse(is_excluded_place({"id": "sisu"}))
        self.assertFalse(is_excluded_place({"id": "ganghwa"}))
        self.assertFalse(is_excluded_place({}))

    def test_weekenders_removed_from_data(self):
        for name in ("places.json", "places_extra.json"):
            raw = (DATA / name).read_text(encoding="utf-8")
            ids = {p.get("id") for p in json.loads(raw)}
            self.assertNotIn("weekenders", ids, name)
            self.assertNotIn("위크엔더스", raw, name)


if __name__ == "__main__":
    unittest.main()
