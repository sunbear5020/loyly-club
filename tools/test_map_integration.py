#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""사우나 지도 전환 단위 테스트 — 국내 카카오맵 JS SDK · 해외 구글맵 임베드.

- data/site.json 의 kakao_map_js_key 가 map/index.html 에 주입된다(window.LOYLY_MAP_CONFIG).
- map/index.html 에 카카오맵 컨테이너·컨트롤·구글맵 iframe(lazy·referrerpolicy)·SVG 폴백이 함께 있다.
- assets/js/map.js 가 카카오 SDK(autoload=false)와 구글맵 임베드(output=embed·hl=ko)를 쓰고,
  panTo·setBounds·안전한 폴백 경로를 갖는다.

실행:
    cd projects/loyly-club-web
    python3 -m unittest discover -s tools -p "test_*.py" -v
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


class MapConfigTest(unittest.TestCase):
    def test_site_json_has_kakao_js_key(self):
        site = json.loads((ROOT / "data" / "site.json").read_text(encoding="utf-8"))
        key = site.get("kakao_map_js_key", "")
        self.assertRegex(key, r"^[0-9a-f]{32}$")
        self.assertEqual(build.KAKAO_MAP_JS_KEY, key)

    def test_map_config_script_payload(self):
        js = build.map_config_script()
        self.assertTrue(js.startswith("<script>window.LOYLY_MAP_CONFIG="))
        self.assertIn('"kakaoKey":"' + build.KAKAO_MAP_JS_KEY + '"', js)

    def test_map_config_script_without_key(self):
        old = build.KAKAO_MAP_JS_KEY
        try:
            build.KAKAO_MAP_JS_KEY = ""
            self.assertEqual(
                build.map_config_script(),
                '<script>window.LOYLY_MAP_CONFIG={"kakaoKey":""};</script>',
            )
        finally:
            build.KAKAO_MAP_JS_KEY = old

    def test_kr_geo_count_is_valid_subset(self):
        self.assertGreaterEqual(build.KR_GEO_COUNT, 85)
        self.assertLessEqual(build.KR_GEO_COUNT, build.KR_TOTAL)
        self.assertTrue(build._has_geo({"lat": 37.5, "lng": 127.0}))
        self.assertFalse(build._has_geo({"lat": 0, "lng": 0}))
        self.assertFalse(build._has_geo({}))


class MapPageMarkupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "map" / "index.html").read_text(encoding="utf-8")
        cls.js = (ROOT / "assets" / "js" / "map.js").read_text(encoding="utf-8")
        cls.css = (ROOT / "assets" / "css" / "site.css").read_text(encoding="utf-8")

    def test_kakao_config_and_container_injected(self):
        self.assertIn('window.LOYLY_MAP_CONFIG={"kakaoKey":"' + build.KAKAO_MAP_JS_KEY + '"}', self.html)
        for needle in (
            'id="kakaoWrap"', 'id="kakaoMap"', 'id="kmapFallback"', 'id="kmapFallbackNote"',
            'id="kmapZoomIn"', 'id="kmapZoomOut"', 'id="kmapFit"', 'id="kakaoCount"',
        ):
            self.assertIn(needle, self.html)

    def test_google_embed_iframe_attributes(self):
        m = re.search(r'<iframe[^>]*id="gmapFrame"[^>]*>', self.html)
        self.assertIsNotNone(m, "gmapFrame iframe 이 없다")
        tag = m.group(0)
        self.assertIn('loading="lazy"', tag)
        self.assertIn('referrerpolicy="no-referrer-when-downgrade"', tag)
        # src 는 JS 가 현재 시설에 맞춰 채운다 (빈 src 로 페이지 자체가 로드되지 않게)
        self.assertNotIn('src="', tag)
        for needle in ('id="gmapWrap"', 'id="gmapArea"', 'id="gmapPlace"', 'id="gmapLabel"', 'id="gmapLoading"'):
            self.assertIn(needle, self.html)

    def test_svg_fallback_elements_still_present(self):
        for needle in ('id="kmap"', 'id="kpins"', 'id="kseoul"', 'id="kseoulpins"', 'id="omap"', 'id="opins"', 'id="ovSvgWrap"'):
            self.assertIn(needle, self.html)

    def test_existing_map_controls_and_directory_kept(self):
        for needle in (
            'id="regionTabs"', 'id="mapSearch"', 'id="mapSearchClear"', 'id="kFilters"',
            'id="jpFilters"', 'id="bookOnly"', 'id="spotCard"', 'id="spotList"', 'id="directory"',
            'data-region="kr"', 'data-region="jp"',
        ):
            self.assertIn(needle, self.html)
        # 국내·해외 디렉터리의 "지도에서 보기" 버튼 유지
        self.assertGreaterEqual(self.html.count('data-goto="'), 150)
        # 법적 페이지 링크·네이버 확인 토큰 유지
        self.assertIn('href="../privacy/"', self.html)
        self.assertIn('href="../terms/"', self.html)
        self.assertIn('name="naver-site-verification" content="' + build.NAVER_VERIFY + '"', self.html)

    def test_map_js_uses_kakao_sdk_and_google_embed(self):
        self.assertIn("https://dapi.kakao.com/v2/maps/sdk.js", self.js)
        self.assertIn("autoload=false", self.js)
        self.assertIn("appkey=", self.js)
        self.assertIn("CustomOverlay", self.js)
        self.assertIn("kakao.maps.load", self.js)
        self.assertIn("panTo", self.js)
        self.assertIn("setBounds", self.js)
        self.assertIn("setLevel", self.js)
        self.assertIn("https://maps.google.com/maps", self.js)
        self.assertIn("output=embed", self.js)
        self.assertIn("hl=ko", self.js)

    def test_map_js_has_safe_fallbacks(self):
        self.assertIn("kakaoFail", self.js)
        self.assertIn("카카오맵을 불러오지 못해 기본 벡터 지도로 표시합니다.", self.js)
        self.assertIn("구글맵을 불러오지 못해 기본 벡터 지도로 표시합니다.", self.js)
        self.assertIn("showGmapFallback", self.js)
        self.assertIn("navigator.onLine", self.js)

    def test_map_css_has_live_map_styles(self):
        for needle in (".kakao-map", ".gm-frame", ".map-ctrl", ".kpin", ".map-live-tag", ".map-fallback-note"):
            self.assertIn(needle, self.css)
        # 모바일(390px) 높이 조정 규칙
        self.assertIn(".kakao-map, .gm-frame { height: 340px; }", self.css)


if __name__ == "__main__":
    unittest.main()
