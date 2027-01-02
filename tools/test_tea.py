#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TEA · 차 저널(data/tea.json)과 /tea/ · /tea/{slug}/ 생성 페이지 검증.

- data/tea.json: 1호 메타·본문·사진·출처, 금지 표현 비노출, 분량 2,500~3,200자.
- 생성 페이지(tea/, tea/{slug}/, sitemap, rss, nav)와 광고·제휴 OFF 확인.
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

BANNED = ("티마스터", "2급", "커리큘럼", "수업", "과정")
TEA_AUTHOR = "Formula for Environmental Intelligence (FEI) · 썬베어"


class TeaDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = ROOT / "data" / "tea.json"
        cls.doc = json.loads(cls.path.read_text(encoding="utf-8"))
        cls.issues = cls.doc["issues"]
        cls.first = cls.issues[0]

    def test_document_shape(self):
        self.assertTrue(self.doc.get("name", "").startswith("TEA"))
        self.assertGreaterEqual(len(self.issues), 1)
        self.assertEqual(len({t["slug"] for t in self.issues}), len(self.issues))
        self.assertEqual(len({t["num"] for t in self.issues}), len(self.issues))

    def test_issue_required_fields(self):
        for t in self.issues:
            for k in ("num", "slug", "title", "subtitle", "category", "date", "read_min", "author", "hero", "blocks", "sources"):
                self.assertIn(k, t, f"{t.get('slug')} missing {k}")
            self.assertRegex(t["slug"], r"^[a-z0-9-]+$")
            self.assertRegex(t["date"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertIsInstance(t["read_min"], int)
            self.assertTrue(3 <= t["read_min"] <= 20)
            self.assertEqual(t["author"], TEA_AUTHOR)
            self.assertTrue(t["blocks"], "blocks empty")

    def test_issue_one_topic(self):
        t = self.first
        self.assertEqual(t["num"], 1)
        self.assertIn("6대 차류 지도", t["title"])
        self.assertIn("Camellia sinensis", t["title"])
        self.assertIn("녹차", t["title"])
        self.assertIn("흑차", t["title"])
        self.assertIn("서막", t["category"])

    def test_banned_words_absent_everywhere(self):
        raw = json.dumps(self.doc, ensure_ascii=False)
        for w in BANNED:
            self.assertNotIn(w, raw, f"banned expression present: {w}")

    def test_body_length_2500_3200(self):
        text = "\n".join(b.get("v", "") for b in self.first["blocks"] if b["t"] in ("p", "h", "quote", "memo"))
        n = len(text)
        self.assertGreaterEqual(n, 2500, f"too short: {n}")
        self.assertLessEqual(n, 3200, f"too long: {n}")

    def test_images_and_credits(self):
        imgs = [b for b in self.first["blocks"] if b["t"] == "img"]
        self.assertGreaterEqual(len(imgs), 5, "본문 사진 최소 5장")
        hero = self.first["hero"]
        self.assertTrue((ROOT / "assets" / hero).exists(), hero)
        self.assertIn("사진 · ", self.first.get("heroCap", ""))
        for b in imgs:
            self.assertTrue((ROOT / "assets" / b["src"]).exists(), b["src"])
            self.assertTrue(b.get("src", "").startswith("images/tea/"), b["src"])
            cap = b.get("cap", "")
            self.assertIn("사진 · ", cap, b["src"])
            self.assertTrue(any(tok in cap for tok in ("CC BY", "CC0", "퍼블릭 도메인", "Pexels License")), cap)

    def test_no_tourapi(self):
        raw = json.dumps(self.doc, ensure_ascii=False).lower()
        for bad in ("data.go.kr", "visitkorea", "tourapi", "한국관광공사"):
            self.assertNotIn(bad, raw)

    def test_sources_groups(self):
        groups = {g["group"]: g["items"] for g in self.first["sources"]}
        self.assertIn("사진", groups)
        self.assertIn("참고 자료", groups)
        photo_urls = [it.get("url", "") for it in groups["사진"]]
        self.assertGreaterEqual(len(photo_urls), 6)
        self.assertTrue(any("commons.wikimedia.org" in u for u in photo_urls))
        self.assertTrue(any("pexels.com" in u for u in photo_urls))
        self.assertTrue(all(u.startswith("https://") for u in photo_urls))
        self.assertTrue(any("CC" in it["label"] or "퍼블릭 도메인" in it["label"] or "Pexels License" in it["label"] for it in groups["사진"]))


class TeaBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first = build.TEA_ISSUES[0]
        cls.slug = cls.first["slug"]
        cls.index = (ROOT / "tea" / "index.html").read_text(encoding="utf-8")
        cls.page = (ROOT / "tea" / cls.slug / "index.html").read_text(encoding="utf-8")
        cls.home = (ROOT / "index.html").read_text(encoding="utf-8")
        cls.sitemap = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
        cls.rss = (ROOT / "rss.xml").read_text(encoding="utf-8")

    def test_index_lists_all_issues(self):
        self.assertEqual(self.index.count('class="tea-card"'), len(build.TEA_ISSUES))
        for t in build.TEA_ISSUES:
            self.assertIn(f'href="{t["slug"]}/"', self.index)
            self.assertIn(t["title"], self.index)

    def test_nav_has_tea_menu(self):
        for html, href in ((self.home, 'href="tea/"'), (self.index, 'href="../tea/"'), (self.page, 'href="../../tea/"')):
            self.assertIn(href, html)
            self.assertIn('>TEA</span>', html)
            self.assertIn("차 저널</span>", html)
        # 상단 메뉴는 MAP > JOURNAL > TEA > GUIDE > ABOUT > SCENT TABLE 순서
        nav = self.home.split('class="site-nav"', 1)[1].split("</nav>", 1)[0]
        order = [nav.index(k) for k in (">MAP<", ">JOURNAL<", ">TEA<", ">GUIDE<", ">ABOUT<", ">SCENT TABLE<")]
        self.assertEqual(order, sorted(order))

    def test_issue_page_content(self):
        self.assertIn(self.first["title"], self.page)
        self.assertIn(TEA_AUTHOR, self.page)
        self.assertIn('class="tea-sources"', self.page)
        self.assertIn('id="sources"', self.page)
        self.assertIn("참고 자료", self.page)
        imgs = re.findall(r'<figure class="art-fig wide"><img ', self.page)
        self.assertEqual(len(imgs), sum(1 for b in self.first["blocks"] if b["t"] == "img"))
        self.assertIn('class="tea-memo"', self.page)

    def test_issue_jsonld_and_meta(self):
        self.assertIn('"@type":"Article"', self.page.replace(" ", ""))
        self.assertIn("TEA · 차 저널", self.page)
        self.assertIn('property="og:type" content="article"', self.page)

    def test_sitemap_and_rss(self):
        self.assertIn(f"{build.BASE}/tea/", self.sitemap)
        self.assertIn(f"{build.BASE}/tea/{self.slug}/", self.sitemap)
        self.assertIn(f"<link>{build.BASE}/tea/{self.slug}/</link>", self.rss)
        self.assertIn("<category>차 저널</category>", self.rss)
        self.assertIn(self.first["title"], self.rss)

    def test_ads_affiliate_off(self):
        for html in (self.index, self.page):
            self.assertNotIn("googlesyndication", html)
            self.assertNotIn("adsbygoogle", html)
            self.assertNotIn("제휴(어필리에이트)", html)
        self.assertEqual(build.ADSENSE_CLIENT, "")
        self.assertFalse(build.AFFILIATE.get("enabled") is True and build.AFFILIATE.get("items"))

    def test_banned_words_absent_in_built_pages(self):
        for html in (self.index, self.page):
            for w in BANNED:
                self.assertNotIn(w, html, f"banned expression in built page: {w}")

    def test_og_images(self):
        self.assertTrue((ROOT / "assets" / "images" / "og" / "tea.jpg").exists())
        self.assertTrue((ROOT / "assets" / "images" / "og" / f"tea-{self.slug}.jpg").exists())


if __name__ == "__main__":
    unittest.main()
