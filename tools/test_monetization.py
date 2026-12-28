#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""광고·제휴 슬롯 안전장치와 법적 페이지 단위 테스트.

- adsense_client 가 비어 있으면 광고 스크립트·슬롯·ads.txt 관련 출력이 전혀 없어야 한다.
- data/affiliate.json 이 enabled=false 이거나 items 가 비면 제휴 고지 바·카드가 없어야 한다.
- enabled=true + 실제 items 일 때만 렌더하고, 링크 속성은 rel="sponsored nofollow noopener" target="_blank".
- /privacy/ · /terms/ 페이지에 title·canonical·naver-site-verification·시행일·문의가 들어간다.

실행:
    cd projects/loyly-club-web
    python3 -m unittest discover -s tools -p "test_*.py" -v
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build  # noqa: E402


class AdsenseSafetyTest(unittest.TestCase):
    def setUp(self):
        self._client = build.ADSENSE_CLIENT
        self._slots = dict(build.ADSENSE_SLOTS)

    def tearDown(self):
        build.ADSENSE_CLIENT = self._client
        build.ADSENSE_SLOTS.clear()
        build.ADSENSE_SLOTS.update(self._slots)

    def test_current_site_json_has_no_adsense_client(self):
        self.assertEqual(self._client, "")
        self.assertEqual(build.ad_slot("home"), "")
        self.assertEqual(build.ad_slot("journal-in"), "")
        self.assertEqual(build.ad_slot("home", wrap=True), "")
        self.assertEqual(build.adsense_head(), "")

    def test_client_without_unit_renders_nothing(self):
        build.ADSENSE_CLIENT = "ca-pub-1234567890123456"
        build.ADSENSE_SLOTS = {}
        self.assertEqual(build.ad_slot("journal-in"), "")
        head = build.adsense_head()
        self.assertIn("google-adsense-account", head)
        self.assertIn("ca-pub-1234567890123456", head)

    def test_client_with_unit_renders_slot(self):
        build.ADSENSE_CLIENT = "ca-pub-1234567890123456"
        build.ADSENSE_SLOTS = {"journal-in": "9876543210"}
        html = build.ad_slot("journal-in")
        self.assertIn('class="ad-slot"', html)
        self.assertIn("ADVERTISEMENT", html)
        self.assertIn('data-ad-client="ca-pub-1234567890123456"', html)
        self.assertIn('data-ad-slot="9876543210"', html)
        self.assertIn("adsbygoogle", html)
        # 단위 ID 가 없는 다른 슬롯은 default 도 없으면 비어 있다
        self.assertEqual(build.ad_slot("home"), "")
        wrapped = build.ad_slot("journal-in", wrap=True)
        self.assertIn('class="ad-band"', wrapped)

    def test_default_unit_fallback(self):
        build.ADSENSE_CLIENT = "pub-1234567890123456"
        build.ADSENSE_SLOTS = {"default": "1112223334"}
        html = build.ad_slot("map")
        self.assertIn('data-ad-client="ca-pub-1234567890123456"', html)
        self.assertIn('data-ad-slot="1112223334"', html)

    def test_404_has_no_adsense(self):
        self.assertNotIn("adsbygoogle", build.WEB.joinpath("404.html").read_text(encoding="utf-8"))


class AffiliateSafetyTest(unittest.TestCase):
    def setUp(self):
        self._aff = build.AFFILIATE
        self._set({
            "enabled": False,
            "items": [{"id": "x", "label": "X", "url": "https://shop.example/item", "partner": "coupang"}],
            "placements": {"guide:scent-blending": ["x"]},
        })

    def tearDown(self):
        build.AFFILIATE = self._aff

    def _set(self, cfg):
        build.AFFILIATE = cfg

    def test_disabled_renders_nothing(self):
        self.assertEqual(build.affiliate_items("guide:scent-blending"), [])
        self.assertEqual(build.disclosure_bar("guide:scent-blending"), "")
        self.assertEqual(build.affiliate_box("guide:scent-blending"), "")

    def test_enabled_but_empty_items_renders_nothing(self):
        self._set({"enabled": True, "items": [], "placements": {"guide:scent-blending": ["x"]}})
        self.assertEqual(build.disclosure_bar("guide:scent-blending"), "")
        self.assertEqual(build.affiliate_box("guide:scent-blending"), "")

    def test_missing_or_invalid_url_is_ignored(self):
        self._set({
            "enabled": True,
            "items": [
                {"id": "no-url", "label": "없음", "partner": "coupang"},
                {"id": "js", "label": "스크립트", "url": "javascript:alert(1)", "partner": "coupang"},
                {"id": "blank", "label": "빈", "url": "", "partner": "coupang"},
            ],
            "placements": {"guide:scent-blending": ["no-url", "js", "blank"]},
        })
        self.assertEqual(build.affiliate_items("guide:scent-blending"), [])
        self.assertEqual(build.disclosure_bar("guide:scent-blending"), "")
        self.assertEqual(build.affiliate_box("guide:scent-blending"), "")

    def test_enabled_with_items_renders_disclosure_and_sponsored_links(self):
        self._set({
            "enabled": True,
            "disclosure": "이 글에는 제휴 링크가 있습니다.",
            "programs": {"coupang": {"disclosure": "쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.", "cta": "쿠팡에서 보기 ↗"}},
            "items": [{"id": "hinoki-oil", "label": "편백 아로마 오일", "note": "사우나 로일리 물 1L에 한두 방울", "url": "https://link.example/abc", "partner": "coupang"}],
            "placements": {"guide:scent-blending": ["hinoki-oil"]},
        })
        bar = build.disclosure_bar("guide:scent-blending")
        self.assertIn('class="disclosure-bar"', bar)
        self.assertIn("이 글에는 제휴 링크가 있습니다.", bar)
        box = build.affiliate_box("guide:scent-blending")
        self.assertIn('class="affiliate-box"', box)
        self.assertIn("편백 아로마 오일", box)
        self.assertIn("쿠팡 파트너스 활동의 일환으로", box)
        self.assertIn('rel="sponsored nofollow noopener"', box)
        self.assertIn('target="_blank"', box)
        self.assertIn('href="https://link.example/abc"', box)
        # 다른 페이지(배치 없음)에는 나오지 않는다
        self.assertEqual(build.affiliate_box("guide:private-sauna"), "")
        self.assertEqual(build.disclosure_bar("journal:loyly"), "")


class LegalPagesTest(unittest.TestCase):
    def test_footer_has_legal_links(self):
        f = build.footer("../")
        self.assertIn('href="../privacy/"', f)
        self.assertIn('href="../terms/"', f)
        self.assertIn("개인정보처리방침", f)
        self.assertIn("이용약관", f)

    def test_privacy_page(self):
        html = build.privacy_page_html()
        self.assertIn("<title>개인정보처리방침 | 더 로일리 사우나 가이드</title>", html)
        self.assertIn('<link rel="canonical" href="https://theloyly.kr/privacy/">', html)
        self.assertIn('name="naver-site-verification" content="0cd1173dd0b9ddd111993f5ae5a67b380337f2bb"', html)
        self.assertIn("2026-12-28", html)
        self.assertIn("bkim5020@gmail.com", html)
        self.assertIn("김건우 (FEI · 썬베어)", html)
        self.assertIn("localStorage", html)
        self.assertIn("myadcenter.google.com", html)
        self.assertIn("GitHub, Inc.", html)
        self.assertIn("Google LLC", html)
        self.assertIn("AdSense", html)

    def test_terms_page(self):
        html = build.terms_page_html()
        self.assertIn("<title>이용약관 | 더 로일리 사우나 가이드</title>", html)
        self.assertIn('<link rel="canonical" href="https://theloyly.kr/terms/">', html)
        self.assertIn('name="naver-site-verification" content="0cd1173dd0b9ddd111993f5ae5a67b380337f2bb"', html)
        self.assertIn("2026-12-28", html)
        self.assertIn("bkim5020@gmail.com", html)
        self.assertIn("CC BY 4.0", html)
        self.assertIn("대한민국", html)
        self.assertIn("예약", html)
        self.assertIn("의학적 효능", html)

    def test_built_html_has_no_ad_or_affiliate_markup(self):
        for rel in ("index.html", "about/index.html", "map/index.html", "privacy/index.html", "terms/index.html", "journal/rajaportti/index.html"):
            html = (ROOT / rel).read_text(encoding="utf-8")
            for marker in ("adsbygoogle", "ad-slot", "disclosure-bar", "affiliate-box", "google-adsense-account"):
                self.assertNotIn(marker, html, f"{rel} 에 {marker} 가 있으면 안 된다")

    def test_root_has_no_ads_txt(self):
        self.assertFalse((ROOT / "ads.txt").exists())


if __name__ == "__main__":
    unittest.main()
