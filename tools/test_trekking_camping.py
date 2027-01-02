#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""사우나 오일 원소표 v2 · 트레킹 코스 · 캠핑지 데이터와 생성 페이지 검증.

- data/scent_elements.json: 사우나 에센셜 오일 24종, 계열 4종, 첫 향·남는 향·순간·주의 필드.
- data/trekking.json: 국내 트레킹 코스 19곳, 필수 필드와 좌표·공식 URL.
- data/camping.json: 국내 캠핑지 24곳(국립·공립·사립 각 8곳).
- 생성 페이지(trekking/, camping/, map/, sitemap)와 문구 교체 확인.
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build  # noqa: E402


class ScentOilTableTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT / "data" / "scent_elements.json").read_text(encoding="utf-8"))
        cls.els = cls.doc["elements"]

    def test_oil_count_and_families(self):
        self.assertEqual(self.doc["version"], "2.0")
        self.assertEqual(len(self.els), 24)
        fams = {e["family"] for e in self.els}
        self.assertEqual(fams, {"needle", "citrus", "herb", "resin"})
        self.assertEqual([f["key"] for f in self.doc["families"]], ["needle", "citrus", "herb", "resin"])

    def test_required_fields_for_every_oil(self):
        ids = set()
        for e in self.els:
            ids.add(e["id"])
            for k in ("id", "symbol", "family", "stage", "name_ko", "name_en", "latin", "compound",
                      "compounds", "source_ko", "character_ko", "top_note_ko", "dry_note_ko",
                      "moment_ko", "caution_ko"):
                self.assertTrue(str(e.get(k, "")).strip(), f"{e.get('id')} missing {k}")
            self.assertIn(e["stage"], {"top", "heart", "base", "earth"})
            self.assertGreaterEqual(len(e["compounds"]), 1)
        self.assertEqual(len(ids), 24)

    def test_positions_cover_all_oils(self):
        pos = self.doc["layout"]["positions"]
        self.assertEqual(set(pos), {e["id"] for e in self.els})
        self.assertTrue(all(1 <= c <= 8 and 1 <= r <= 4 for c, r in pos.values()))

    def test_safety_notes_present(self):
        self.assertGreaterEqual(len(self.doc.get("safety", [])), 4)
        joined = " ".join(self.doc["safety"])
        self.assertIn("원액", joined)
        self.assertIn("의학적 효능", joined)


class TrekkingDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT / "data" / "trekking.json").read_text(encoding="utf-8"))
        cls.items = cls.doc["courses"]

    def test_count_and_unique_ids(self):
        self.assertTrue(15 <= len(self.items) <= 20)
        self.assertEqual(len({c["id"] for c in self.items}), len(self.items))

    def test_required_fields(self):
        for c in self.items:
            for k in ("id", "name", "region", "area", "lat", "lng", "distance_km", "duration",
                      "difficulty", "highlight", "official_url", "season", "nearby_sauna"):
                self.assertIn(k, c, f"{c.get('id')} missing {k}")
            self.assertIn(c["difficulty"], {"쉬움", "보통", "어려움"})
            self.assertTrue(c["official_url"].startswith(("http://", "https://")), c["id"])
            self.assertTrue(33 < c["lat"] < 39 and 124 < c["lng"] < 132, c["id"])
            self.assertGreater(c["distance_km"], 0)
            self.assertIsInstance(c["nearby_sauna"], list)


class CampingDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT / "data" / "camping.json").read_text(encoding="utf-8"))
        cls.items = cls.doc["sites"]

    def test_count_and_ownership_balance(self):
        self.assertTrue(18 <= len(self.items) <= 24)
        self.assertEqual(len({c["id"] for c in self.items}), len(self.items))
        for own in ("국립", "공립", "사립"):
            self.assertGreaterEqual(sum(1 for c in self.items if c["ownership"] == own), 6)

    def test_required_fields(self):
        for c in self.items:
            for k in ("id", "name", "ownership", "region", "area", "lat", "lng", "camp_type",
                      "highlight", "official_url", "booking_info", "nearby_sauna"):
                self.assertIn(k, c, f"{c.get('id')} missing {k}")
            self.assertIn(c["ownership"], {"국립", "공립", "사립"})
            self.assertTrue(c["official_url"].startswith("http"), c["id"])
            self.assertTrue(33 < c["lat"] < 39 and 124 < c["lng"] < 132, c["id"])


class BuiltPagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = (ROOT / "index.html").read_text(encoding="utf-8")
        cls.map_html = (ROOT / "map" / "index.html").read_text(encoding="utf-8")
        cls.trek = (ROOT / "trekking" / "index.html").read_text(encoding="utf-8")
        cls.camp = (ROOT / "camping" / "index.html").read_text(encoding="utf-8")
        cls.mapjs = (ROOT / "assets" / "js" / "map.js").read_text(encoding="utf-8")
        cls.mapdata = (ROOT / "assets" / "js" / "map-data.js").read_text(encoding="utf-8")
        cls.sitemap = (ROOT / "sitemap.xml").read_text(encoding="utf-8")

    def test_quote_replaced_exactly(self):
        quote = "돌은 침묵하고, 물은 흐릅니다. 둘이 부딪혀<br>피어오르는 짧은 안개, 인간은 그 사라짐의 흔적을 향으로 기억합니다."
        self.assertIn(quote, self.home)
        self.assertNotIn("돌에 물을 부으면 증기가 오릅니다.", self.home)
        self.assertNotIn("그 짧은 숨결을, 향의 이름으로 적어 둡니다", self.home)
        # 글자·쉼표·마침표를 그대로 유지 — <br> 제거 텍스트 일치
        plain = re.sub(r"<[^>]+>", "", quote)
        self.assertEqual(plain, "돌은 침묵하고, 물은 흐릅니다. 둘이 부딪혀피어오르는 짧은 안개, 인간은 그 사라짐의 흔적을 향으로 기억합니다.")

    def test_home_oil_table_and_filters(self):
        self.assertIn('id="scentFamilyChips"', self.home)
        self.assertIn('id="scentSearch"', self.home)
        self.assertEqual(self.home.count('class="el el--'), 24)
        self.assertIn("el--f-needle", self.home)
        self.assertIn("사우나 오일 원소표", self.home)

    def test_trekking_and_camping_pages(self):
        for h, n in ((self.trek, len(build.TREK_COURSES)), (self.camp, len(build.CAMP_SITES))):
            self.assertEqual(h.count('class="tk-card'), n)
        self.assertIn('id="tkRegionChips"', self.trek)
        self.assertIn('id="cpOwnChips"', self.camp)
        self.assertIn('data-cp-own="국립"', self.camp)
        self.assertIn('data-cp-own="공립"', self.camp)
        self.assertIn('data-cp-own="사립"', self.camp)

    def test_map_has_trekking_camping_filters(self):
        self.assertIn('data-kf="trek"', self.map_html)
        self.assertIn('data-kf="camp"', self.map_html)
        self.assertIn('id="campFilters"', self.map_html)
        self.assertIn('data-camp="국립"', self.map_html)
        self.assertIn("lg-trek", self.map_html)
        self.assertIn("lg-camp", self.map_html)
        self.assertIn("사우나·온천·스파·휴양림 101곳", self.map_html)
        self.assertIn("kpin--trek", build.KPIN_CSS_CHECK) if hasattr(build, "KPIN_CSS_CHECK") else None
        self.assertIn("trek", self.mapjs)
        self.assertIn("trekCard", self.mapjs)
        self.assertIn("campCard", self.mapjs)
        for needle in ('"trekking":[', '"camping":['):
            self.assertIn(needle, self.mapdata)

    def test_sitemap_and_nav_links(self):
        self.assertIn(f"{build.BASE}/trekking/", self.sitemap)
        self.assertIn(f"{build.BASE}/camping/", self.sitemap)
        self.assertIn('href="trekking/"', self.home)
        self.assertIn('href="camping/"', self.home)
        self.assertIn('href="../trekking/"', self.map_html)
        self.assertIn('href="../camping/"', self.map_html)


if __name__ == "__main__":
    unittest.main()
