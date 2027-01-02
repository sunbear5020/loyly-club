#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
더 로일리 사우나 가이드 (LÖYLY CLUB) 정적 웹 저널 빌더

    python3 projects/loyly-club-web/build.py

data/*.json 을 읽어 정적 HTML(홈·저널·사우나 지도·소개), sitemap.xml, rss.xml,
robots.txt, 404.html 과 assets/js/map-data.js, OG 이미지를 생성한다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import xml.sax.saxutils as saxutils
from pathlib import Path

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None

WEB = Path(__file__).resolve().parent
DATA = WEB / "data"
ASSETS = WEB / "assets"
IMG = ASSETS / "images"

SITE = json.loads((DATA / "site.json").read_text(encoding="utf-8"))
BASE = SITE["base_url"].rstrip("/")
SITE_NAME = SITE["site_name"]
NAME_KO = SITE["name_ko"]
NAME_EN = SITE["name_en"]
ALIAS_KO = SITE.get("alias_ko", "뢰일리 클럽")
AUTHOR = SITE["author"]
PARTNER_EMAIL = SITE["partnership_email"]
CONTACT_EMAIL = SITE["contact_email"]
NAVER_VERIFY = (SITE.get("naver_verification") or "").strip()
# 카카오맵 JS SDK 키 — 카카오디벨로퍼스 앱 '숲결'(1656093)의 JavaScript 키. 도메인 제한이 걸린 공개용 키다.
KAKAO_MAP_JS_KEY = (SITE.get("kakao_map_js_key") or "").strip()
GISCUS = SITE.get("giscus") or {}
LEGAL = SITE.get("legal") or {}
LEGAL_EFFECTIVE = str(LEGAL.get("effective_date") or "2026-12-28").strip()
LEGAL_OPERATOR = str(LEGAL.get("operator") or "김건우 (FEI · 썬베어)").strip()
PRIVACY_OFFICER = str(LEGAL.get("privacy_officer") or LEGAL_OPERATOR).strip()
RETENTION_INQUIRY = int(LEGAL.get("retention_inquiry_months") or 3)
RETENTION_AUTO = int(LEGAL.get("retention_auto_months") or 12)

# 광고(애드센스) — adsense_client 가 비어 있으면 광고 스크립트·슬롯·ads.txt 를 일체 출력하지 않는다.
ADSENSE_CLIENT = (SITE.get("adsense_client") or "").strip()
ADSENSE_SLOTS = {str(k): str(v).strip() for k, v in (SITE.get("adsense_slots") or {}).items() if str(v or "").strip()}

# 제휴(어필리에이트) — data/affiliate.json. enabled 가 true 이고 실제 items 가 있을 때만 렌더한다.
AFFILIATE_PATH = DATA / "affiliate.json"
AFFILIATE = (
    json.loads(AFFILIATE_PATH.read_text(encoding="utf-8"))
    if AFFILIATE_PATH.exists()
    else {"enabled": False, "items": [], "placements": {}}
)
DEFAULT_DISCLOSURE = (
    "이 글에는 제휴(어필리에이트) 링크가 포함되어 있습니다. 링크를 통해 상품을 구매하시면 "
    "판매처로부터 일정 금액의 수수료를 받습니다. 상품 선택과 글의 내용은 수수료와 관계없이 작성했습니다."
)
BRAND_ALT = ["더 로일리 사우나 가이드", "더 뢰일리 사우나 가이드", "로일리 클럽", "뢰일리 클럽", "로일리클럽", "뢰일리클럽", "뢰일리", "로일리", "LÖYLY", "LÖYLY CLUB", "사우나 추천", "프라이빗 사우나"]

JOURNALS = json.loads((DATA / "journals.json").read_text(encoding="utf-8"))
PLACES_BASE = json.loads((DATA / "places.json").read_text(encoding="utf-8"))
# 2026-12-28 추가 발굴 40곳은 미니앱 동기화 대상인 places.json과 분리된 places_extra.json에 둔다.
# tools/sync_from_miniapp.py 가 places.json 을 다시 써도 이 파일은 남아 있고, 아래에서 합쳐 읽는다.
PLACES_EXTRA_PATH = DATA / "places_extra.json"
PLACES_EXTRA = json.loads(PLACES_EXTRA_PATH.read_text(encoding="utf-8")) if PLACES_EXTRA_PATH.exists() else []
PLACES = PLACES_BASE + PLACES_EXTRA
SPRINGS = json.loads((DATA / "springs.json").read_text(encoding="utf-8"))
OVERSEAS = json.loads((DATA / "overseas.json").read_text(encoding="utf-8"))
MAPDATA = json.loads((DATA / "map.json").read_text(encoding="utf-8"))
SCENT = json.loads((DATA / "scent_elements.json").read_text(encoding="utf-8"))
SCENT_STAGES = {s["key"]: s for s in SCENT["stages"]}
SCENT_FAMILIES = {f["key"]: f for f in SCENT["families"]}
SCENT_ELEMENTS = SCENT["elements"]
# 국내 트레킹 코스 · 캠핑지 (2026-12-29 사용자 지시)
TREK = json.loads((DATA / "trekking.json").read_text(encoding="utf-8"))
TREK_COURSES = TREK["courses"]
CAMP = json.loads((DATA / "camping.json").read_text(encoding="utf-8"))
CAMP_SITES = CAMP["sites"]
OWNERSHIPS = ["국립", "공립", "사립"]
CAMP_COUNT = {o: sum(1 for c in CAMP_SITES if c["ownership"] == o) for o in OWNERSHIPS}
TREK_TOTAL = len(TREK_COURSES)
CAMP_TOTAL = len(CAMP_SITES)
assert TREK_TOTAL == 19 and CAMP_TOTAL == 24 and all(CAMP_COUNT[o] == 8 for o in OWNERSHIPS)

# 차(TEA) 저널 (2027-01-02 신설) — /tea/ 목록·/tea/{slug}/ 상세
TEA = json.loads((DATA / "tea.json").read_text(encoding="utf-8"))
TEA_ISSUES = sorted(TEA["issues"], key=lambda t: t["num"])
TEA_TOTAL = len(TEA_ISSUES)
TEA_AUTHOR = str(TEA.get("author") or "Formula for Environmental Intelligence (FEI) · 썬베어")

JOURNALS.sort(key=lambda j: j["no"])
LATEST = JOURNALS[-1]

CCNAME = {"kr": "한국", "jp": "일본", "cn": "중국", "tw": "대만", "isl": "아이슬란드", "nz": "뉴질랜드"}
CCEN = {"kr": "Korea", "jp": "Japan", "cn": "China", "tw": "Taiwan", "isl": "Iceland", "nz": "New Zealand"}
OV_KIND = {"onsen": "온천", "sauna": "사우나", "spa": "스파호텔"}
CAT_LABEL = {"sauna": "프라이빗 사우나 · 핀란드식 사우나", "forest": "자연휴양림 · 치유의 숲", "onsen": "온천 · 스파", "hotel": "스파 호텔"}
WHO = {"solo": "혼자", "couple": "커플", "family": "가족·단체"}
DRESS = {"swim": "수영복 필수", "gown": "사우나복·가운", "nude": "전통탕(나체)", "check": "복장 안내 확인 전"}
CONF = {"ok": "확인", "guide": "안내", "none": "확인 전", "demo": "예시"}


# ------------------------------------------------------------------ helpers
def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def attr(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def absurl(path: str = "") -> str:
    path = path.lstrip("/")
    return f"{BASE}/{path}" if path else f"{BASE}/"


def img_src(path: str, prefix: str = "") -> str:
    """저널 이미지 경로. http(s) URL이면 원격 이미지를 그대로 쓰고,
    아니면 로컬 assets/ 아래 파일로 본다. (바이너리 push가 안 되는
    환경에서 라이선스 사진을 원격 URL로 싣기 위한 지원 — 뮤즈)"""
    return path if path.startswith(("http://", "https://")) else f"{prefix}assets/{path}"


def img_abs(path: str) -> str:
    return path if path.startswith(("http://", "https://")) else absurl("assets/" + path)


def won(n) -> str:
    try:
        return f"{int(n):,}"
    except Exception:
        return str(n)


def dur_line(p) -> str:
    if p.get("durLabel"):
        return p["durLabel"]
    if p.get("stay"):
        return "1박"
    if not p.get("mins"):
        return "이용 시간 확인"
    return f"{p['mins']}분"


def price_line(p) -> str:
    if not p.get("price"):
        return "요금 확인 전"
    if p.get("unit") == "1인":
        return f"{won(p['price'])}원 / 1인 · {dur_line(p)}"
    if p.get("unit") == "1박":
        return f"{won(p['price'])}원~ / 1박"
    return f"{won(p['price'])}원 / 1팀 · {dur_line(p)}"


def iso_date(s: str) -> str:
    return s if re.match(r"\d{4}-\d{2}-\d{2}$", s or "") else "2026-12-24"


def rfc822(d: str, hour=9, minute=30) -> str:
    y, m, dd = [int(x) for x in d.split("-")]
    t = dt.datetime(y, m, dd, hour, minute, tzinfo=dt.timezone(dt.timedelta(hours=9)))
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return f"{days[t.weekday()]}, {dd:02d} {months[m - 1]} {y} {hour:02d}:{minute:02d}:00 +0900"


def journal_text(j) -> str:
    parts = []
    for b in j["blocks"]:
        if b["t"] in ("p", "quote", "h"):
            parts.append(b.get("v", ""))
    return "\n".join(parts)


def reading_time(j) -> int:
    chars = sum(len(b.get("v", "")) for b in j["blocks"] if b["t"] in ("p", "quote", "h"))
    return max(2, round(chars / 480))


def alt_from_cap(cap: str, fallback: str) -> str:
    if not cap:
        return fallback
    a = cap.split(" 사진 · ")[0].split(" 자료 사진 · ")[0].strip()
    return a or fallback


def asset_url(prefix: str, rel: str) -> str:
    return f"{prefix}assets/{rel}"


def img_url(jid: str, file: str) -> str:
    return f"assets/{file}"


def short_desc(s: str, n: int = 130) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


# ------------------------------------------------------------------ ads / affiliate slots
def _adsense_cid() -> str:
    cid = ADSENSE_CLIENT
    if not cid:
        return ""
    if cid.startswith("pub-"):
        return "ca-" + cid
    return cid


def adsense_head() -> str:
    """AdSense 승인 후 adsense_client 를 채우면 모든 페이지 <head> 에 한 번에 들어가는 스크립트·소유 확인 메타."""
    cid = _adsense_cid()
    if not cid:
        return ""
    return (
        f'<meta name="google-adsense-account" content="{attr(cid)}">\n'
        f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={attr(cid)}" crossorigin="anonymous"></script>'
    )


def ad_slot(slot_name: str, *, wrap: bool = False) -> str:
    """AdSense 수동 광고 슬롯. adsense_client 와 해당 슬롯 단위 ID가 모두 있어야만 렌더한다.

    지금처럼 adsense_client 가 비어 있으면 빈 문자열을 돌려줘서 라이브 화면에는
    어떤 빈 박스·가짜 광고도 나오지 않는다. 승인 후 data/site.json 의 adsense_client 와
    adsense_slots[slot_name](또는 default)에 AdSense 대시보드에서 발급한 값을 넣고 빌드하면 된다.
    """
    cid = _adsense_cid()
    if not cid:
        return ""
    unit = ADSENSE_SLOTS.get(slot_name) or ADSENSE_SLOTS.get("default") or ""
    if not unit:
        return ""
    inner = (
        f'<aside class="ad-slot" data-slot="{attr(slot_name)}" aria-label="광고">\n'
        '  <span class="ad-label">ADVERTISEMENT</span>\n'
        f'  <ins class="adsbygoogle" style="display:block" data-ad-client="{attr(cid)}" data-ad-slot="{attr(unit)}" '
        'data-ad-format="auto" data-full-width-responsive="true"></ins>\n'
        '  <script>(adsbygoogle = window.adsbygoogle || []).push({});</script>\n'
        '</aside>'
    )
    if wrap:
        return f'<div class="ad-band"><div class="wrap">\n{inner}\n</div></div>'
    return inner


def _affiliate_valid_url(u) -> bool:
    return isinstance(u, str) and bool(re.match(r"^https?://[^\s<>\"']+$", u.strip()))


def affiliate_items(placement: str) -> list:
    """placement 에 연결된 실제 제휴 상품만 반환. enabled=false 이거나 items 가 비면 빈 목록."""
    if not isinstance(AFFILIATE, dict) or AFFILIATE.get("enabled") is not True:
        return []
    by_id = {}
    for it in AFFILIATE.get("items") or []:
        if not isinstance(it, dict):
            continue
        iid = str(it.get("id") or "").strip()
        if iid and _affiliate_valid_url(it.get("url")):
            by_id[iid] = it
    ids = (AFFILIATE.get("placements") or {}).get(placement) or []
    if isinstance(ids, str):
        ids = [ids]
    out = []
    for iid in ids:
        it = by_id.get(str(iid).strip())
        if it:
            out.append(it)
    return out


def disclosure_bar(placement: str) -> str:
    """제휴 링크가 실제로 있는 글에만 첫 부분 고지 바를 출력한다(공정위 표시·광고 지침)."""
    if not affiliate_items(placement):
        return ""
    text = str(AFFILIATE.get("disclosure") or "").strip() or DEFAULT_DISCLOSURE
    return (
        '<aside class="disclosure-bar" role="note" aria-label="제휴 안내">'
        '<span class="db-tag">AD · 제휴</span>'
        f'<p><strong>제휴 안내</strong> — {esc(text)}</p>'
        '</aside>'
    )


def _affiliate_cta(it: dict) -> str:
    if str(it.get("cta") or "").strip():
        return str(it["cta"]).strip()
    prog = (AFFILIATE.get("programs") or {}).get(str(it.get("partner") or "")) or {}
    return str(prog.get("cta") or "자세히 보기 ↗").strip()


def affiliate_box(placement: str, *, title: str | None = None) -> str:
    """추천 용품·숙박 제휴 카드. enabled=true 이고 실제 items 가 있을 때만 렌더한다."""
    items = affiliate_items(placement)
    if not items:
        return ""
    titles = AFFILIATE.get("titles") or {}
    kicker = (title or str(titles.get(placement) or "")).strip() or "SAUNA KIT · 이 공간을 집에서"
    note = "아래 링크로 구매하시면 더 로일리 사우나 가이드가 판매처로부터 일정액의 수수료를 받습니다."
    prog_notes = []
    for it in items:
        prog = (AFFILIATE.get("programs") or {}).get(str(it.get("partner") or "")) or {}
        d = str(prog.get("disclosure") or "").strip()
        if d and d not in prog_notes:
            prog_notes.append(d)
    if prog_notes:
        note += " — " + " ".join(prog_notes)
    rows = []
    for it in items:
        label = esc(it.get("label") or it.get("id") or "상품")
        why = esc(it.get("note") or "")
        why_html = f'<span class="af-why">{why}</span>' if why else ""
        rows.append(
            '<li><a href="' + attr(str(it.get("url")).strip()) + '" target="_blank" rel="sponsored nofollow noopener">'
            f'<span class="af-name">{label}</span>{why_html}'
            f'<span class="af-go">{esc(_affiliate_cta(it))}</span></a></li>'
        )
    return (
        f'<aside class="affiliate-box" data-placement="{attr(placement)}" aria-label="제휴 상품 안내">'
        f'<div class="af-head"><span class="af-k">{esc(kicker)}</span></div>'
        f'<p class="af-note">{esc(note)}</p>'
        f'<ul class="af-list">{"".join(rows)}</ul>'
        '</aside>'
    )


# ------------------------------------------------------------------ content stats
KR_SAUNAS = [p for p in PLACES if p["cat"] == "sauna"]
KR_FORESTS = [p for p in PLACES if p["cat"] == "forest"]
KR_ONSEN_PLACES = [p for p in PLACES if p["cat"] == "onsen"]
KR_HOTELS = [p for p in PLACES if p["cat"] == "hotel"]
KR_ONSEN_ALL = KR_ONSEN_PLACES + SPRINGS  # 11 + 12 = 23 (2027-01-02 씨메르 추가)
KR_TOTAL = len(PLACES) + len(SPRINGS)      # 101 (위크엔더스 바쓰 폐업 제외, 2027-01-02 빛으로 명상·씨메르 추가)


def _has_geo(e) -> bool:
    """실제 lat/lng 좌표가 있는 항목인지 (0·빈 값 제외)."""
    try:
        return float(e.get("lat") or 0) != 0 and float(e.get("lng") or 0) != 0
    except (TypeError, ValueError):
        return False


# 카카오맵에 찍히는 국내 좌표 보유 항목 수 (101곳 중 좌표 미공개 6곳 제외 — 2027-01-02 씨메르 추가)
KR_GEO_COUNT = sum(1 for e in list(PLACES) + list(SPRINGS) if _has_geo(e))
OV_BY_CC = {cc: [o for o in OVERSEAS if o["country"] == cc] for cc in CCNAME if cc != "kr"}
OV_TOTAL = len(OVERSEAS)
ALL_TOTAL = KR_TOTAL + OV_TOTAL
CC_ORDER = ["kr", "jp", "cn", "tw", "isl", "nz"]
CC_COUNT = {"kr": KR_TOTAL}
CC_COUNT.update({cc: len(v) for cc, v in OV_BY_CC.items()})

assert KR_TOTAL == 101 and len(KR_SAUNAS) == 55 and len(KR_FORESTS) == 15 and len(KR_ONSEN_ALL) == 23 and len(KR_HOTELS) == 8
assert OV_TOTAL == 61 and ALL_TOTAL == 162


# ------------------------------------------------------------------ asset version & og
def file_version(*paths: Path, n: int = 10) -> str:
    h = hashlib.sha1()
    for p in paths:
        h.update(p.read_bytes())
    return h.hexdigest()[:n]


CSS_V = file_version(ASSETS / "css" / "site.css")
JS_V = file_version(ASSETS / "js" / "map.js")
COMMENTS_V = file_version(ASSETS / "js" / "comments.js")


def make_og(src: Path, dst: Path, w=1200, h=630):
    if Image is None or not src.exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        im = Image.open(src).convert("RGB")
        ratio = max(w / im.width, h / im.height)
        nw, nh = max(w, round(im.width * ratio)), max(h, round(im.height * ratio))
        im = im.resize((nw, nh), Image.LANCZOS)
        left, top = (nw - w) // 2, (nh - h) // 2
        im = im.crop((left, top, left + w, top + h))
        im.save(dst, "JPEG", quality=82, optimize=True, progressive=True)
    except Exception as e:  # noqa
        print("  og image skipped:", dst.name, e)


def build_og_images():
    og_dir = IMG / "og"
    og_dir.mkdir(parents=True, exist_ok=True)
    for j in JOURNALS:
        if j["hero"].startswith(("http://", "https://")):
            continue
        src = WEB / "assets" / j["hero"]
        make_og(src, og_dir / f"{j['id']}.jpg")
    latest_og = og_dir / f"{LATEST['id']}.jpg"
    default_og = og_dir / "og-default.jpg"
    if latest_og.exists():
        shutil.copyfile(latest_og, default_og)
    # TEA 차 저널 — 목록·호별 OG (og-default 는 사우나 저널 최신호를 유지한다)
    if TEA_ISSUES:
        make_og(WEB / "assets" / TEA_ISSUES[-1]["hero"], og_dir / "tea.jpg")
        for t in TEA_ISSUES:
            if not t["hero"].startswith(("http://", "https://")):
                make_og(WEB / "assets" / t["hero"], og_dir / f"tea-{t['slug']}.jpg")


# ------------------------------------------------------------------ head / chrome
MARK = (
    '<svg class="mark" viewBox="0 0 40 40" fill="none" aria-hidden="true">'
    '<circle cx="20" cy="20" r="18.2" stroke="currentColor" stroke-width="1" opacity=".28"/>'
    '<path d="M20 25.6c0-3.2 2.1-4.4 2.1-7.4 0-3-2.1-4.2-2.1-7.2 0-1.4.4-2.1.8-2.8" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" opacity=".95"/>'
    '<path d="M15.9 25.4c-1.2-2.2.4-3.6-.4-6-.6-1.8.4-3 .2-4.2" stroke="currentColor" stroke-width="1.15" stroke-linecap="round" opacity=".55"/>'
    '<path d="M24.1 25.4c1.2-2.2-.4-3.6.4-6 .6-1.8-.4-3-.2-4.2" stroke="currentColor" stroke-width="1.15" stroke-linecap="round" opacity=".55"/>'
    '<path d="M12.9 28.4h14.2" stroke="#C86428" stroke-width="1.7" stroke-linecap="round" opacity=".95"/>'
    "</svg>"
)


def ld_script(obj) -> str:
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f'<script type="application/ld+json">{s}</script>'


def map_config_script() -> str:
    """사우나 지도 페이지에 주입하는 지도 설정 — 카카오맵 JS 키(도메인 제한 공개 키)."""
    cfg = {"kakaoKey": KAKAO_MAP_JS_KEY}
    payload = json.dumps(cfg, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f"<script>window.LOYLY_MAP_CONFIG={payload};</script>"


def head(
    *,
    title: str,
    desc: str,
    canonical: str,
    prefix: str,
    og_image: str,
    og_type: str = "website",
    jsonld=(),
    extra_head: str = "",
    keywords: str | None = None,
    article_meta: dict | None = None,
) -> str:
    og_img_abs = og_image if og_image.startswith("http") else absurl(og_image)
    lines = [
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{esc(title)}</title>",
        f'<meta name="description" content="{attr(desc)}">',
    ]
    if keywords:
        lines.append(f'<meta name="keywords" content="{attr(keywords)}">')
    lines += [
        f'<link rel="canonical" href="{attr(canonical)}">',
        '<meta name="robots" content="index,follow,max-image-preview:large">',
        f'<meta name="author" content="{attr(AUTHOR)}">',
        '<meta name="theme-color" content="#0F0F0E">',
        '<meta property="og:type" content="' + og_type + '">',
        '<meta property="og:locale" content="ko_KR">',
        f'<meta property="og:site_name" content="{attr(SITE_NAME)}">',
        f'<meta property="og:title" content="{attr(title)}">',
        f'<meta property="og:description" content="{attr(desc)}">',
        f'<meta property="og:url" content="{attr(canonical)}">',
        f'<meta property="og:image" content="{attr(og_img_abs)}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{attr(title)}">',
        f'<meta name="twitter:description" content="{attr(desc)}">',
        f'<meta name="twitter:image" content="{attr(og_img_abs)}">',
        f'<link rel="alternate" type="application/rss+xml" title="{attr(NAME_KO)} 사우나 저널 RSS" href="{absurl("rss.xml")}">',
        f'<link rel="icon" type="image/png" href="{prefix}assets/brand/favicon.png">',
        f'<link rel="preload" href="{prefix}assets/fonts/anton.woff2" as="font" type="font/woff2" crossorigin>',
        f'<link rel="preload" href="{prefix}assets/fonts/barlow-condensed-it300.woff2" as="font" type="font/woff2" crossorigin>',
        f'<link rel="stylesheet" href="{prefix}assets/css/site.css?v={CSS_V}">',
    ]
    if NAVER_VERIFY and "여기에" not in NAVER_VERIFY:
        lines.append(f'<meta name="naver-site-verification" content="{attr(NAVER_VERIFY)}">')
    ads = adsense_head()
    if ads:
        lines.append(ads)
    if article_meta:
        for k, v in article_meta.items():
            lines.append(f'<meta property="{k}" content="{attr(v)}">')
    if extra_head:
        lines.append(extra_head)
    for obj in jsonld:
        lines.append(ld_script(obj))
    return "\n".join(lines)


def brand_box(prefix: str, dark: bool = False) -> str:
    home = prefix if prefix else "./"
    return (
        f'<a class="brand" href="{home}" aria-label="{attr(NAME_KO)} 홈">'
        f'<span class="brand-box{" brand-box--dark" if dark else ""}">'
        f'<span class="brand-main">LÖYLY</span><span class="brand-lab">GUIDE</span>'
        f'</span><span class="brand-ko">{esc(NAME_KO)}</span></a>'
    )


SOUND_SCRIPT = """<audio id="bgm" src="{prefix}assets/audio/bgm.mp3" loop preload="none"></audio>
<script>
(function(){
  var audio = document.getElementById('bgm');
  var btn = document.getElementById('soundToggle');
  if (!audio || !btn) return;
  var txt = btn.querySelector('.st-txt');
  var KEY = 'loyly_sound';
  var pref = null;
  try { pref = localStorage.getItem(KEY); } catch (e) {}
  function setUI(on) {
    btn.classList.toggle('is-on', on);
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    btn.setAttribute('aria-label', on ? '배경 음악 끄기' : '배경 음악 켜기');
    if (txt) txt.textContent = on ? 'SOUND ON' : 'SOUND OFF';
  }
  function save(v) { try { localStorage.setItem(KEY, v); } catch (e) {} }
  function start() {
    audio.volume = 0.38;
    try {
      var p = audio.play();
      if (p && typeof p.then === 'function') {
        return p.then(function(){ setUI(true); return true; }).catch(function(){ setUI(false); return false; });
      }
    } catch (e) { setUI(false); return null; }
    setUI(!audio.paused);
    return null;
  }
  var gestureArmed = false;
  var gestures = ['pointerdown', 'touchstart', 'keydown', 'click'];
  function disarmGesture() {
    if (!gestureArmed) return;
    gestureArmed = false;
    gestures.forEach(function(ev){ document.removeEventListener(ev, onFirstGesture, true); });
  }
  function onFirstGesture(e) {
    if (pref === 'off') { disarmGesture(); return; }
    if (btn.contains(e.target)) return;  /* 버튼 클릭은 버튼 핸들러가 처리 */
    disarmGesture();
    start();
  }
  function armGesture() {
    if (gestureArmed || pref === 'off') return;
    gestureArmed = true;
    gestures.forEach(function(ev){ document.addEventListener(ev, onFirstGesture, true); });
  }
  setUI(false);
  if (pref !== 'off') {
    var first = start();  /* 첫 방문·미설정: 바로 자동 재생 시도, 브라우저가 막으면 첫 제스처 때 재시도 */
    if (first && typeof first.then === 'function') {
      first.then(function(ok){ if (!ok && pref !== 'off') armGesture(); });
    } else if (audio.paused) {
      armGesture();
    }
  }
  btn.addEventListener('click', function(){
    disarmGesture();
    if (audio.paused) { pref = 'on'; save('on'); start(); }
    else { pref = 'off'; audio.pause(); save('off'); setUI(false); }
  });
  audio.addEventListener('play', function(){ setUI(true); });
  audio.addEventListener('pause', function(){ setUI(false); });
})();
</script>"""


def header(prefix: str, active: str = "") -> str:
    home = prefix if prefix else "./"

    def cls(k):
        return " is-on" if active == k else ""

    return f"""<a class="skip" href="#main">본문 바로가기</a>
<header class="site-head">
  <div class="wrap head-in">
    {brand_box(prefix)}
    <div class="head-r">
      <nav class="site-nav" aria-label="주요 메뉴">
        <a class="{cls('map').strip()}" href="{prefix}map/"><span class="en">MAP</span><span class="ko">사우나 지도</span></a>
        <a class="{cls('journal').strip()}" href="{home}#journal"><span class="en">JOURNAL</span><span class="ko">사우나 저널</span></a>
        <a class="{cls('tea').strip()}" href="{prefix}tea/"><span class="en">TEA</span><span class="ko">차 저널</span></a>
        <a class="{cls('guide').strip()}" href="{home}#guides"><span class="en">GUIDE</span><span class="ko">가이드</span></a>
        <a class="{cls('about').strip()}" href="{prefix}about/"><span class="en">ABOUT</span><span class="ko">소개</span></a>
        <a class="{cls('scent').strip()}" href="{home}#scent-table"><span class="en">SCENT TABLE</span><span class="ko">향기 원소표</span></a>
      </nav>
      <button type="button" class="sound-toggle" id="soundToggle" aria-pressed="false" aria-label="배경 음악 켜기"><span class="st-ico" aria-hidden="true">♪</span><span class="st-txt">SOUND OFF</span></button>
    </div>
  </div>
</header>"""


def footer(prefix: str) -> str:
    home = prefix if prefix else "./"
    return f"""<footer class="site-foot">
  <div class="wrap foot-main">
    <div class="foot-brand">
      {brand_box(prefix, dark=True)}
      <p class="foot-desc"><strong>사우나 × 향기 연구 웹 저널.</strong><br>
      뢰일리(löyly)는 사우나 돌에 물을 부을 때 피어오르는 증기입니다. 그 증기를 따라 국내외의 사우나와 온천, 그 공간을 채운 향을 기록합니다.<br>
      글·편집 · {esc(AUTHOR)}</p>
    </div>
    <div class="foot-cols">
      <nav class="foot-nav" aria-label="둘러보기">
        <span class="foot-label">Explore</span>
        <a href="{prefix}map/">사우나 지도</a>
        <a href="{home}#journal">사우나 저널</a>
        <a href="{prefix}tea/">TEA · 차 저널</a>
        <a href="{prefix}guide/private-sauna/">사우나 추천 · 프라이빗 사우나 가이드</a>
        <a href="{prefix}guide/scent-blending/">향 조합 · 향수 만들기 가이드</a>
        <a href="{prefix}trekking/">국내 트레킹 코스 {TREK_TOTAL}선</a>
        <a href="{prefix}camping/">국내 캠핑지 {CAMP_TOTAL}곳</a>
        <a href="{prefix}about/">소개</a>
        <a href="{home}#scent-table">향기 원소표</a>
        <a href="{prefix}about/#partnership" class="foot-partner">입점·홍보 문의</a>
      </nav>
      <nav class="foot-nav" aria-label="데이터와 피드">
        <span class="foot-label">Data &amp; Feed</span>
        <a href="{prefix}data/scent_elements.json">사우나 오일 원소표 JSON</a>
        <a href="{prefix}data/trekking.json">트레킹 코스 JSON</a>
        <a href="{prefix}data/camping.json">캠핑지 JSON</a>
        <a href="{prefix}data/tea.json">차 저널 JSON</a>
        <a href="{prefix}rss.xml">RSS 피드</a>
        <a href="{prefix}sitemap.xml">사이트맵</a>
        <a href="{prefix}robots.txt">robots.txt</a>
      </nav>
    </div>
  </div>
  <div class="wrap foot-base">
    <span>© 2026 {NAME_KO} · {NAME_EN} — 이 저널의 글과 편집 디자인은 {esc(AUTHOR)}에 있습니다.</span>
    <nav class="foot-legal" aria-label="법적 안내">
      <a href="{prefix}privacy/">개인정보처리방침</a>
      <span class="sep" aria-hidden="true">·</span>
      <a href="{prefix}terms/">이용약관</a>
    </nav>
    <span>사진 출처는 각 사진 아래에 표기 · <a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a></span>
  </div>
</footer>"""


def page_shell(*, prefix: str, active: str, head_html: str, body: str, extra_scripts: str = "", body_attrs: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
{head_html}
</head>
<body{(' ' + body_attrs) if body_attrs else ''}>
{header(prefix, active)}
<main id="main">
{body}
</main>
{footer(prefix)}
{SOUND_SCRIPT.replace('{prefix}', prefix)}
{extra_scripts}
</body>
</html>
"""


def jsonld_org():
    return {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": SITE_NAME,
        "alternateName": list(BRAND_ALT),
        "url": f"{BASE}/",
        "logo": {"@type": "ImageObject", "url": absurl("assets/brand/favicon.png")},
        "email": CONTACT_EMAIL,
        "founder": {"@type": "Person", "name": "썬베어"},
        "description": "프라이빗 사우나와 핀란드식 사우나, 온천을 기록하는 사우나 저널이자 전국·해외 사우나 지도.",
    }


# ------------------------------------------------------------------ HOME

def jsonld_scent():
    """LÖYLY SAUNA OIL TABLE — 검색·AI 에이전트가 읽는 DefinedTermSet (사우나 오일 24종)."""
    return {
        "@context": "https://schema.org",
        "@type": "DefinedTermSet",
        "@id": f"{BASE}/#scent-table",
        "name": "LÖYLY SAUNA OIL TABLE — 사우나 오일 원소표",
        "alternateName": ["더 로일리 사우나 가이드 사우나 오일 원소표", "더 로일리 향기 원소표", "로일리 클럽 향기 원소표", "사우나 에센셜 오일 24종", "LÖYLY SAUNA OIL TABLE v2.0"],
        "description": SCENT["description"],
        "url": f"{BASE}/#scent-table",
        "inLanguage": "ko-KR",
        "version": SCENT["version"],
        "datePublished": SCENT["datePublished"],
        "dateModified": SCENT.get("dateModified", SCENT["datePublished"]),
        "creator": {"@type": "Organization", "name": SITE_NAME, "url": f"{BASE}/"},
        "publisher": {"@type": "Organization", "name": SITE_NAME, "url": f"{BASE}/", "logo": {"@type": "ImageObject", "url": absurl("assets/brand/favicon.png")}},
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "isBasedOn": "https://oola-lab.com/pages/chemistry-of-oo",
        "hasDefinedTerm": [
            {
                "@type": "DefinedTerm",
                "@id": f"{BASE}/#element-{e['id']}",
                "termCode": e["symbol"],
                "name": f'{e["name_ko"]} ({e["name_en"]})',
                "alternateName": f'{e["latin"]} · {e["compound"]}',
                "description": (
                    f'계열: {SCENT_FAMILIES[e["family"]]["name_ko"]}. 학명: {e["latin"]}. '
                    f'향의 묘사: {e["character_ko"]} 첫 향: {e["top_note_ko"]} 남는 향: {e["dry_note_ko"]} '
                    f'어울리는 사우나 순간: {e["moment_ko"]} 주의: {e["caution_ko"]}'
                ),
                "inDefinedTermSet": f"{BASE}/#scent-table",
                "url": f"{BASE}/#element-{e['id']}",
            }
            for e in SCENT_ELEMENTS
        ],
    }


def _scent_search_text(e) -> str:
    fam = SCENT_FAMILIES[e["family"]]
    return " ".join([e["name_ko"], e["name_en"], e["latin"], fam["name_ko"], e["character_ko"]]).lower()


def scent_tiles() -> str:
    pos = SCENT.get("layout", {}).get("positions", {})
    out = []
    for i, e in enumerate(SCENT_ELEMENTS):
        col, row = pos.get(e["id"], [None, None])
        style = f' style="grid-column:{col};grid-row:{row}"' if col else ""
        on = i == 0
        out.append(
            f'<button type="button" class="el el--{e["stage"]} el--f-{e["family"]}{" is-on" if on else ""}" '
            f'role="option" aria-selected="{"true" if on else "false"}" aria-controls="sd-{e["id"]}" '
            f'data-el="{e["id"]}" data-family="{e["family"]}" data-search="{attr(_scent_search_text(e))}"{style}>'
            f'<span class="el-mark" aria-hidden="true">{e["mark"]}</span>'
            f'<span class="el-sym">{esc(e["symbol"])}</span>'
            f'<span class="el-name">{esc(e["name_ko"])}</span>'
            f'<span class="el-en">{esc(e["name_en"])}</span>'
            f"</button>"
        )
    return "".join(out)


def scent_panels() -> str:
    out = []
    total = len(SCENT_ELEMENTS)
    for i, e in enumerate(SCENT_ELEMENTS):
        fam = SCENT_FAMILIES[e["family"]]
        chips = "".join(f'<span class="chem">{esc(c)}</span>' for c in e["compounds"])
        hidden = "" if i == 0 else " hidden"
        out.append(
            f'<article class="sd-panel sd-panel--{e["family"]}" id="sd-{e["id"]}" data-panel="{e["id"]}" data-stage="{e["stage"]}" data-family="{e["family"]}" role="tabpanel"{hidden}>'
            f'<div class="sd-top"><span class="sd-mark" aria-hidden="true">{e["mark"]}</span>'
            f'<span class="sd-stage">{esc(fam["name_ko"])} · {esc(fam["name"])}</span>'
            f'<span class="sd-idx">{i + 1:02d} / {total:02d}</span></div>'
            f'<div class="sd-hero"><span class="sd-sym">{esc(e["symbol"])}</span>'
            f'<div><h3 class="sd-name">{esc(e["name_ko"])}</h3>'
            f'<p class="sd-en">{esc(e["name_en"])} <span>·</span> <i>{esc(e["latin"])}</i></p></div></div>'
            f'<dl class="sd-dl">'
            f'<div><dt>향의 묘사 · SCENT</dt><dd>{esc(e["character_ko"])}</dd></div>'
            f'<div><dt>첫 향 → 남는 향 · NOTES</dt><dd><b>{esc(e["top_note_ko"])}</b> → {esc(e["dry_note_ko"])}</dd></div>'
            f'<div><dt>어울리는 사우나 순간 · MOMENT</dt><dd>{esc(e["moment_ko"])}</dd></div>'
            f'<div><dt>원천 · SOURCE</dt><dd>{esc(e["source_ko"])}</dd></div>'
            f'<div><dt>대표 향 성분 · KEY VOLATILES</dt><dd class="chems">{chips}</dd></div>'
            f'<div><dt>주의 · CAUTION</dt><dd>{esc(e["caution_ko"])}</dd></div>'
            f'</dl>'
            f'<p class="sd-note">{esc(SCENT["note"])}</p>'
            f"</article>"
        )
    return "".join(out)


def scent_dictionary() -> str:
    out = []
    for i, e in enumerate(SCENT_ELEMENTS):
        fam = SCENT_FAMILIES[e["family"]]
        chems = ", ".join(e["compounds"])
        out.append(
            f'<article class="dict-item dict-item--f-{e["family"]}" id="element-{e["id"]}" data-family="{e["family"]}" data-search="{attr(_scent_search_text(e))}">'
            f'<div class="dict-top"><span class="dict-sym">{esc(e["symbol"])}</span>'
            f'<span class="dict-mark" aria-hidden="true">{e["mark"]}</span>'
            f'<span class="dict-stage">{esc(fam["name_ko"])} · {esc(fam["name"])}</span></div>'
            f'<h4 class="dict-name">{esc(e["name_ko"])} <small>{esc(e["name_en"])} · {esc(e["latin"])}</small></h4>'
            f'<dl class="dict-dl">'
            f'<div><dt>향의 묘사</dt><dd>{esc(e["character_ko"])}</dd></div>'
            f'<div><dt>첫 향 · 남는 향</dt><dd>{esc(e["top_note_ko"])} → {esc(e["dry_note_ko"])}</dd></div>'
            f'<div><dt>어울리는 순간</dt><dd>{esc(e["moment_ko"])}</dd></div>'
            f'<div><dt>주의</dt><dd>{esc(e["caution_ko"])}</dd></div>'
            f'<div><dt>대표 성분</dt><dd>{esc(chems)}</dd></div>'
            f'<div><dt>원천</dt><dd>{esc(e["source_ko"])}</dd></div>'
            f"</dl></article>"
        )
    return "".join(out)


# ------------------------------------------------------------------ home sauna grid
# 홈 히어로 아래 '바둑판' 사우나 바로가기 타일. 사진이 있는 시설만 고르고,
# 필터별 개수가 4의 배수가 되도록 맞춰 데스크톱 4열·모바일 2열 어디서도 빈칸 없이 꽉 찬다.
HOME_GRID_TILES = [
    # (출처, id, 필터 그룹, 지역·분류 라벨, 가격 메타)
    ("kr", "sisu", "sauna", "서울 강남 · 프라이빗", None),
    ("kr", "toba", "sauna", "서울 서초 · 프라이빗", None),
    ("kr", "finn", "sauna", "경기 광주 · 핀란드식", None),
    ("kr", "mul", "sauna", "경기 양평 · 프라이빗", None),
    ("kr", "ganghwa", "sauna", "인천 강화 · 핀란드식", None),
    ("kr", "onsum", "sauna", "제주 조천 · 프라이빗", None),
    ("kr", "chiyu", "sauna", "강원 춘천 · 프라이빗", None),
    ("kr", "baden", "sauna", "부산 서면 · 1인 사우나", None),
    ("kr", "yumyeong", "forest", "경기 가평 · 자연휴양림", None),
    ("kr", "daegwallyeong", "forest", "강원 강릉 · 자연휴양림", None),
    ("kr", "sameum", "forest", "경기 양평 · 자연휴양림", None),
    ("kr", "jeolmul", "forest", "제주 · 자연휴양림", None),
    ("kr", "resom", "onsen", "충북 제천 · 온천·스파", None),
    ("kr", "dogo", "onsen", "충남 아산 · 온천", None),
    ("kr", "kensington", "onsen", "경남 하동 · 스파 호텔", None),
    ("kr", "banyan", "onsen", "서울 중구 · 스파 호텔", None),
    ("ov", "jp_thesauna", "overseas", "일본 나가노 · 사우나", "3,500엔~ · 2시간"),
    ("ov", "jp_shikiji", "overseas", "일본 시즈오카 · 사우나", "평일 1,700엔~"),
    ("ov", "is_bluelagoon", "overseas", "아이슬란드 · 온천", "ISK 11,990~"),
    ("ov", "nz_polynesian", "overseas", "뉴질랜드 · 온천", "NZ$54.95~"),
]
HOME_GRID_TABS = [
    ("all", "전체"),
    ("sauna", "프라이빗 사우나"),
    ("forest", "자연휴양림"),
    ("onsen", "온천·스파"),
    ("overseas", "해외"),
]


def _tile_dur(p) -> str:
    if p.get("durLabel"):
        return p["durLabel"]
    if p.get("stay"):
        return "1박"
    m = p.get("mins") or 0
    if not m:
        return ""
    if m % 60 == 0:
        return f"{m // 60}시간"
    return f"{m}분"


def _tile_meta(p) -> str:
    price = p.get("price") or 0
    unit = p.get("unit") or ""
    d = _tile_dur(p)
    if price and unit == "1인":
        return f"1인 {won(price)}원" + (f" · {d}" if d else "")
    if price and unit == "1박":
        return f"1박 {won(price)}원~"
    if price and unit == "1팀":
        return f"1팀 {won(price)}원" + (f" · {d}" if d else "")
    return p.get("cap") or "요금 확인 전"


def _tile_data(src: str, pid: str, group: str, label: str, meta) -> dict:
    kr = {p["id"]: p for p in PLACES}
    ov = {o["id"]: o for o in OVERSEAS}
    if src == "kr":
        p = kr[pid]
        name, img = p["name"], p["img"]
        alt = p.get("imgAlt") or name
        meta = meta or _tile_meta(p)
    else:
        p = ov[pid]
        name, img = p["name"], p["img"]
        alt = f"{name} — {p.get('region', '')}"
        meta = meta or (p.get("fee") or "요금 확인 전")
    bf = booking_fields(p)
    return {
        "id": pid, "group": group, "name": name, "img": img, "alt": alt,
        "label": label, "meta": meta,
        "bookUrl": bf["booking_url"], "bookType": bf["booking_type"],
        "bookable": bool(p.get("bookable")),
    }


# 시간마다 교체되는 타일 후보 풀 — 사진이 있는 시설 전체에서 고른다.
# 표시 개수는 필터별 4의 배수(사우나 8 · 자연휴양림 4 · 온천·스파 4 · 해외 4 = 20)를 유지한다.
HOME_GRID_SHOW = {"sauna": 8, "forest": 4, "onsen": 4, "overseas": 4}
HOME_GRID_GROUP_LABEL = {"sauna": "프라이빗", "forest": "자연휴양림", "onsen": "온천·스파"}


def home_tile_pool() -> list:
    curated = {(src, pid): (group, label, meta) for src, pid, group, label, meta in HOME_GRID_TILES}
    pool = []
    for p in PLACES:
        if not p.get("img"):
            continue
        group = {"sauna": "sauna", "forest": "forest", "onsen": "onsen", "hotel": "onsen"}.get(p["cat"])
        if not group:
            continue
        _g, label, meta = curated.get(("kr", p["id"]), (group, f'{p["area"]} · {HOME_GRID_GROUP_LABEL[group]}', None))
        pool.append(_tile_data("kr", p["id"], group, label, meta))
    for o in OVERSEAS:
        if not o.get("img"):
            continue
        _g, label, meta = curated.get(
            ("ov", o["id"]),
            ("overseas", f'{o.get("region", "")} · {OV_KIND.get(o.get("kind"), "사우나")}', None),
        )
        pool.append(_tile_data("ov", o["id"], "overseas", label, meta))
    return pool


def _tile_html(t: dict, i: int) -> str:
    burl, btype, name = t["bookUrl"], t["bookType"], t["name"]
    is_naver = bool(burl and (btype == "naver" or re.search(NAVER_BOOKING_RE, burl, re.I)))
    if is_naver:
        corner = (f'<a class="sg-book sg-book--naver" href="{attr(burl)}" target="_blank" rel="noopener" '
                  f'aria-label="{attr(name)} 네이버 예약">네이버 예약 ↗</a>')
    elif burl and btype == "official":
        corner = (f'<a class="sg-book sg-book--ext" href="{attr(burl)}" target="_blank" rel="noopener" '
                  f'aria-label="{attr(name)} 공식 홈페이지">홈페이지 ↗</a>')
    elif burl:
        corner = (f'<a class="sg-book sg-book--ext" href="{attr(burl)}" target="_blank" rel="noopener" '
                  f'aria-label="{attr(name)} 예약·문의">예약 ↗</a>')
    elif t["bookable"]:
        corner = '<span class="sg-book">예약</span>'
    else:
        corner = f'<span class="sg-no">{i:02d}</span>'
    return (
        f'<div class="sg-tile" data-cat="{t["group"]}">'
        f'<a class="sg-link" href="map/?place={attr(t["id"])}" aria-label="{attr(name)} — 사우나 지도에서 보기">'
        f'<div class="sg-media"><img src="assets/{attr(t["img"])}" alt="{attr(t["alt"])}" loading="lazy" decoding="async" width="800" height="600"></div>'
        f'<div class="sg-body"><span class="sg-cat">{esc(t["label"])}</span><h3 class="sg-name">{esc(name)}</h3>'
        f'<div class="sg-row"><span class="sg-meta">{esc(t["meta"])}</span><span class="sg-go" aria-hidden="true">→</span></div></div></a>'
        f'{corner}</div>'
    )


def home_grid_tiles() -> str:
    """JS가 꺼진 환경의 기본 타일 — 기존 대표 20곳을 서버에서 렌더링한다."""
    return "".join(
        _tile_html(_tile_data(src, pid, group, label, meta), i)
        for i, (src, pid, group, label, meta) in enumerate(HOME_GRID_TILES, 1)
    )


def home_grid_section() -> str:
    tabs = "".join(
        f'<button type="button" class="sg-tab{" is-on" if k == "all" else ""}" data-sg="{k}" aria-pressed="{"true" if k == "all" else "false"}">{esc(lbl)}</button>'
        for k, lbl in HOME_GRID_TABS
    )
    return f"""<section class="sauna-grid-sec" id="saunas" aria-labelledby="saunas-title">
  <div class="wrap">
    <div class="sg-head">
      <div>
        <p class="kicker kicker--ink"><span class="rule"></span>SAUNA INDEX</p>
        <h2 class="mega mega--ink mega--grid" id="saunas-title">
          <span class="heavy">FIND YOUR SAUNA</span>
          <span class="thin">TAP A TILE · OPEN ON THE MAP</span>
        </h2>
      </div>
      <div class="sg-side">
        <p class="sg-sub">{len(HOME_GRID_TILES)}곳이 한 시간마다 바뀝니다. 어느 한 곳만 오래 앞에 서지 않도록.</p>
        <div class="sg-tabs" role="group" aria-label="사우나 분류">{tabs}</div>
      </div>
    </div>
    <div class="sg-grid" id="sgGrid">{home_grid_tiles()}</div>
    <script type="application/json" id="sgPool">{json.dumps(home_tile_pool(), ensure_ascii=False).replace("</", "<\\/")}</script>
    <div class="sg-foot">
      <p class="sg-note">요금과 운영시간은 바뀔 수 있습니다. 방문 전에 시설 공식 안내를 확인해 주세요.</p>
      <a class="sg-all" href="map/">전국·해외 {ALL_TOTAL}곳 지도 전체 보기 <span aria-hidden="true">→</span></a>
    </div>
  </div>
</section>"""



def pillars_section() -> str:
    """네 기둥 — 펜타그램식 목록 행(index rows)."""
    items = [
        ("01", "SAUNA MAP", "사우나 지도", f"6개국 {ALL_TOTAL}곳. 자리와 예약 길, 한 지도에.", "map/"),
        ("02", "JOURNAL", "저널", "09:00 국내. 14:00 일본. 17:00 국내. 하루 세 편.", "#journal"),
        ("03", "SCENT TABLE", "향기 연구", f"솔잎, 편백, 유칼립투스, 프랑킨센스. 사우나 오일 {len(SCENT_ELEMENTS)}종, 이름과 향.", "#scent-table"),
        ("04", "GUIDES", "가이드", "사우나를 고르는 법. 향을 섞는 법. 안내서 두 편.", "#guides"),
    ]
    rows = "".join(
        f'<a class="p-row" href="{href}">'
        f'<span class="p-row-no">{no}</span>'
        f'<span class="p-row-main"><span class="p-row-title">{title}</span>'
        f'<span class="p-row-desc">{desc}</span></span>'
        f'<span class="p-row-cat">{k}</span><span class="p-row-go" aria-hidden="true">→</span></a>'
        for no, k, title, desc, href in items
    )
    return f"""<section class="p-index" aria-labelledby="pillars-title">
  <div class="wrap">
    <div class="p-sec-head">
      <h2 class="p-sec-title" id="pillars-title">Four ways in</h2>
      <p class="p-sec-note">지도 {ALL_TOTAL}곳. 향 {len(SCENT_ELEMENTS)}종. 저널, 하루 세 편.</p>
    </div>
    <div class="p-rows">{rows}</div>
  </div>
</section>"""


def build_home():
    latest = LATEST
    _single, _team, _room, _others, _rental_ov = private_sauna_groups()
    cand_total = len(_single) + len(_team) + len(_room) + len(_rental_ov)
    title = "더 로일리 사우나 가이드 — 사우나 추천 · 프라이빗 사우나 지도 · 저널 · 향기 연구"
    desc = (
        "사우나 추천과 프라이빗 사우나, 개인 사우나를 찾는 사람을 위한 사우나·향기 연구 웹 저널 더 로일리 사우나 가이드(로일리 클럽). "
        f"전국·해외 {ALL_TOTAL}곳 사우나 지도와 {len(SCENT_ELEMENTS)}종 향기 원소표, 인터랙티브 향 조합 블렌더와 향수 만들기 가이드를 싣습니다."
    )
    canonical = f"{BASE}/"
    keywords = (
        "더 로일리 사우나 가이드, 더 뢰일리 사우나 가이드, 로일리 클럽, 뢰일리 클럽, 로일리클럽, 뢰일리클럽, 뢰일리, 로일리, LÖYLY, LÖYLY CLUB, 사우나 추천, 사우나 추천소, 사우나, 개인 사우나, 프라이빗 사우나, 핀란드식 사우나, 온천, 사우나 저널, 사우나 지도, "
        "향, 향 조합, 향수 만들기, 사우나 오일 원소표, LÖYLY SAUNA OIL TABLE, 사우나 향, 에센셜 오일, 핀란드 사우나, 로일리, 아우프구스, α-Pinene, Linalool, 1,8-Cineole, 향기 화학, 헬싱키, 솜파사우나"
    )
    website = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": SITE_NAME,
        "alternateName": list(BRAND_ALT) + ["더 로일리 사우나 가이드 사우나 저널", "더 뢰일리 사우나 가이드 사우나 저널", "LÖYLY SCENT TABLE"],
        "url": f"{BASE}/",
        "description": desc,
        "inLanguage": "ko-KR",
        "publisher": {"@type": "Organization", "name": SITE_NAME, "url": f"{BASE}/", "logo": {"@type": "ImageObject", "url": absurl("assets/brand/favicon.png")}},
        "hasPart": [
            {"@type": "WebPage", "@id": f"{BASE}/#scent-table", "url": f"{BASE}/#scent-table", "name": "LÖYLY SCENT TABLE — 사우나 · 숲 향기 원소표"},
            {"@type": "WebPage", "@id": absurl("guide/private-sauna/"), "url": absurl("guide/private-sauna/"), "name": "사우나 추천 · 개인 사우나 · 프라이빗 사우나 가이드"},
            {"@type": "WebPage", "@id": absurl("guide/scent-blending/"), "url": absurl("guide/scent-blending/"), "name": "향 · 향 조합 · 향수 만들기 가이드 & 인터랙티브 블렌더"},
        ],
    }
    h = head(
        title=title,
        desc=desc,
        canonical=canonical,
        prefix="",
        og_image="assets/images/og/og-default.jpg",
        jsonld=[website, jsonld_org(), jsonld_scent()],
        keywords=keywords,
        extra_head=(
            f'<link rel="alternate" type="application/json" title="LÖYLY SCENT TABLE data" href="{absurl("data/scent_elements.json")}">'
        ),
    )

    # archive cards (newest first) — 홈에는 최신 6편만, 전체는 각 저널 페이지·RSS로
    cards = []
    for j in sorted(JOURNALS, key=lambda x: -x["no"])[:6]:
        cards.append(
            f'<a class="jcard" href="journal/{j["id"]}/">'
            f'<div class="jcard-img"><img src="{img_src(j["hero"])}" alt="{attr(alt_from_cap(j["heroCap"], j["title"]))}" loading="lazy" decoding="async" width="1200" height="900">'
            f'<span class="jcard-no">{j["no"]:02d}</span></div>'
            f'<div class="jcard-body">'
            f'<span class="jcard-country">{esc(j["country"])} · {esc(j["place"])}</span>'
            f'<h3 class="jcard-title">{esc(j["title"])}</h3>'
            f'<p class="jcard-dek">{esc(j["dek"])}</p>'
            f'<div class="jcard-foot"><span>Journal {j["no"]:02d}</span><span>{esc(j["date"])} · {reading_time(j)}분</span></div>'
            f"</div></a>"
        )

    # 첫 피처 캐러셀 — 최신 저널 5편이 옆으로 하나씩 지나간다 (펜타그램 피처 방식)
    car_journals = sorted(JOURNALS, key=lambda x: -x["no"])[:5]
    car_slides = []
    for i, j in enumerate(car_journals):
        title_tag = "h1" if i == 0 else "h2"
        title_id = ' id="feature-title"' if i == 0 else ""
        img_attrs = 'fetchpriority="high"' if i == 0 else 'loading="lazy"'
        car_slides.append(
            f'<article class="p-car-slide" role="group" aria-roledescription="slide" aria-label="{i + 1} / {len(car_journals)}">'
            f'<a class="p-feature-media" href="journal/{j["id"]}/" aria-label="{attr(j["title"])} 저널 읽기">'
            f'<img src="{img_src(j["hero"])}" alt="{attr(alt_from_cap(j["heroCap"], j["title"]))}" {img_attrs} decoding="async" width="2000" height="1125"></a>'
            f'<div class="wrap p-feature-text"><div class="p-feature-main">'
            f'<p class="p-label">JOURNAL {j["no"]:02d} — {esc(j["country"])} · {esc(j["place"])}</p>'
            f'<{title_tag} class="p-feature-title"{title_id}><a href="journal/{j["id"]}/">{esc(j["title"])}</a></{title_tag}>'
            f'</div><div class="p-feature-side"><p class="p-feature-dek">{esc(j["dek"])}</p></div></div>'
            f"</article>"
        )
    car_bars = "".join(
        f'<button type="button" class="p-car-bar{" is-on" if i == 0 else ""}" data-car-go="{i}" aria-label="{i + 1}번째 저널 보기"></button>'
        for i in range(len(car_journals))
    )

    countries = []
    for cc in ["kr", "jp", "isl", "nz", "cn", "tw"]:
        countries.append(
            f'<div class="t-country"><span class="cn">{CCNAME[cc]}<small>{CCEN[cc]}</small></span>'
            f'<span class="cv">{CC_COUNT[cc]}<small>곳</small></span></div>'
        )

    scent_section = f"""
<section class="scent-sec" id="scent-table" aria-labelledby="scent-title">
  <div class="grid-bg grid-bg--faint" aria-hidden="true"></div>
  <div class="wrap">
    <div class="scent-head">
      <div>
        <p class="kicker kicker--light"><span class="rule"></span>THE LÖYLY SAUNA OIL TABLE · OLFACTIVE TAXONOMY · V2.0</p>
        <h2 class="mega mega--scent" id="scent-title">
          <span class="heavy">SELECT ANY OIL</span>
          <span class="thin">TO EXPLORE IT</span>
        </h2>
      </div>
      <div class="scent-intro">
        <p>사우나에 어울리는 에센셜 오일 {len(SCENT_ELEMENTS)}종. 계열로 나눴습니다. 타일을 누르면 향의 묘사와 첫 향·남는 향, 어울리는 사우나 순간이 열립니다.</p>
        <ul class="legend" aria-label="오일 계열 범례">
          {''.join(f'<li class="lg lg--f-{f["key"]}"><i aria-hidden="true">{f["mark"]}</i>{esc(f["name_ko"])} <span>{esc(f["name"])}</span></li>' for f in SCENT["families"])}
        </ul>
      </div>
    </div>

    <div class="scent-filter" role="group" aria-label="오일 계열 필터와 검색">
      <div class="sf-chips" id="scentFamilyChips">
        <button type="button" class="chip chip--scent is-on" data-sf="all">전체 <span class="n">{len(SCENT_ELEMENTS)}</span></button>
        {''.join(f'<button type="button" class="chip chip--scent" data-sf="{f["key"]}">{esc(f["name_ko"])} <span class="n">{sum(1 for e in SCENT_ELEMENTS if e["family"] == f["key"])}</span></button>' for f in SCENT["families"])}
      </div>
      <div class="sf-search">
        <label class="sr-only" for="scentSearch">오일 검색</label>
        <input id="scentSearch" type="search" autocomplete="off" spellcheck="false" placeholder="오일 이름·향·학명 검색 (예: 편백, 시트러스, Eucalyptus)">
        <button type="button" class="chip chip--scent sf-clear" id="scentSearchClear" hidden>× 지우기</button>
      </div>
      <p class="sf-status" id="scentFilterStatus" role="status" aria-live="polite"></p>
    </div>

    <div class="scent-layout">
      <div class="scent-grid" role="listbox" aria-label="사우나 오일 원소표 — 타일을 눌러 오일을 살펴보세요">
        {scent_tiles()}
      </div>
      <aside class="scent-detail" id="scentDetail" data-stage="{SCENT_ELEMENTS[0]['stage']}" data-family="{SCENT_ELEMENTS[0]['family']}" aria-label="사우나 오일 상세">
        {scent_panels()}
      </aside>
    </div>

    <div class="scent-foot">
      <p><strong>읽는 법</strong> — 계열(침엽·수목 / 시트러스 / 허브·쿨링 / 수지·우디)과 첫 향·남는 향 구분은 향의 인상을 정리한 편의상 분류이며, 엄밀한 물리·화학 상수가 아닙니다.
        이 표는 향의 설명을 위한 것이고, 치료·예방 등 의학적 효능을 뜻하지 않습니다. 에센셜 오일 원액을 피부에 직접 바르거나 돌 위에 그대로 붓지 말고, 사우나 로일리에는 물에 희석한 소량만 쓰세요.
        {''.join(f'<span class="scent-safety-line">{esc(x)}</span>' for x in SCENT.get('safety', []))}
        기계 판독용 데이터: <a href="data/scent_elements.json" download>data/scent_elements.json</a> · 라이선스 CC BY 4.0.</p>
    </div>

    <div class="scent-dictionary" aria-labelledby="dict-title">
      <div class="dict-head">
        <h3 id="dict-title">SAUNA OILS <span>전체 오일 사전</span></h3>
        <p>스크립트 없이도 읽히도록 {len(SCENT_ELEMENTS)}종 오일의 학명 · 향의 묘사 · 첫 향과 남는 향 · 어울리는 순간 · 주의사항을 모두 적었습니다.</p>
      </div>
      <div class="dict-grid">{scent_dictionary()}</div>
    </div>
  </div>
</section>

"""

    body = f"""
<!-- Pentagram식 편집 스트림: 저널 캐러셀 피처 → 작업물 그리드 → 인용 → 목록 행 반복 -->
<section class="p-feature p-carousel" id="top" aria-labelledby="feature-title" aria-roledescription="carousel" aria-label="최신 저널">
  <div class="p-car-viewport" id="carViewport">
    <div class="p-car-track">
      {''.join(car_slides)}
    </div>
  </div>
  <div class="wrap p-car-controls">
    <p class="p-feature-decl">뢰일리(löyly) — 돌에 물을 부을 때 오르는 증기. 지도 {ALL_TOTAL}곳. 향 {len(SCENT_ELEMENTS)}종. 저널, 하루 세 편.</p>
    <div class="p-car-nav">
      <span class="p-car-count" id="carCount">01 / {len(car_journals):02d}</span>
      <div class="p-car-bars">{car_bars}</div>
      <button type="button" class="p-car-btn" id="carPrev" aria-label="이전 저널">←</button>
      <button type="button" class="p-car-btn" id="carNext" aria-label="다음 저널">→</button>
      <a class="p-more" href="#journal">See latest journals <span aria-hidden="true">→</span></a>
    </div>
  </div>
</section>
<script>
(function () {{
  var vp = document.getElementById('carViewport');
  if (!vp) return;
  var slides = vp.querySelectorAll('.p-car-slide');
  var bars = document.querySelectorAll('[data-car-go]');
  var count = document.getElementById('carCount');
  var idx = 0, timer = null;
  var reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function paint() {{
    bars.forEach(function (b, i) {{ b.classList.toggle('is-on', i === idx); }});
    if (count) count.textContent = String(idx + 1).padStart(2, '0') + ' / ' + String(slides.length).padStart(2, '0');
  }}
  function go(i) {{
    idx = (i + slides.length) % slides.length;
    vp.scrollTo({{ left: idx * vp.clientWidth, behavior: reduced ? 'auto' : 'smooth' }});
    paint();
  }}
  function play() {{
    if (reduced || timer) return;
    timer = setInterval(function () {{ go(idx + 1); }}, 2000);
  }}
  function pause() {{ if (timer) {{ clearInterval(timer); timer = null; }} }}
  document.getElementById('carPrev').addEventListener('click', function () {{ pause(); go(idx - 1); play(); }});
  document.getElementById('carNext').addEventListener('click', function () {{ pause(); go(idx + 1); play(); }});
  bars.forEach(function (b) {{
    b.addEventListener('click', function () {{ pause(); go(Number(b.dataset.carGo)); play(); }});
  }});
  var ticking = false;
  vp.addEventListener('scroll', function () {{
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(function () {{
      var i = Math.round(vp.scrollLeft / vp.clientWidth);
      if (i !== idx && i >= 0 && i < slides.length) {{ idx = i; paint(); }}
      ticking = false;
    }});
  }}, {{ passive: true }});
  var section = vp.closest('.p-carousel');
  section.addEventListener('mouseenter', pause);
  section.addEventListener('mouseleave', play);
  section.addEventListener('focusin', pause);
  section.addEventListener('focusout', play);
  vp.addEventListener('touchstart', pause, {{ passive: true }});
  vp.addEventListener('touchend', function () {{ setTimeout(play, 4000); }}, {{ passive: true }});
  document.addEventListener('visibilitychange', function () {{ document.hidden ? pause() : play(); }});
  paint();
  play();
}})();
</script>

<section class="p-work" id="journal" aria-labelledby="journal-title">
  <div class="wrap">
    <div class="p-sec-head">
      <h2 class="p-sec-title" id="journal-title">Latest journals</h2>
      <p class="p-sec-note">09:00 국내. 14:00 일본 온천. 17:00 국내. 주말엔 해외 사우나 한 편 더. <a href="rss.xml">RSS ↗</a></p>
    </div>
    <div class="jgrid p-jgrid">
      {''.join(cards)}
    </div>
    <p class="p-work-foot">최신 여섯 편. 지난 글은 <a href="rss.xml">RSS</a>로.</p>
  </div>
</section>

<section class="p-quote" aria-label="선언">
  <div class="wrap">
    <blockquote class="p-quote-text">돌은 침묵하고, 물은 흐릅니다. 둘이 부딪혀<br>피어오르는 짧은 안개, 인간은 그 사라짐의 흔적을 향으로 기억합니다.</blockquote>
    <p class="p-quote-by">THE LÖYLY SAUNA GUIDE — 사우나와 향의 기록</p>
  </div>
</section>

{pillars_section()}

{home_grid_section()}

{scent_section}

{ad_slot("home", wrap=True)}

<section class="p-index" id="guides" aria-labelledby="guides-title">
  <div class="wrap">
    <div class="p-sec-head">
      <h2 class="p-sec-title" id="guides-title">Guides &amp; regions</h2>
      <p class="p-sec-note">가기 전에 읽는 안내서와 걷기·캠핑 가이드. 지역별 추천 페이지.</p>
    </div>
    <div class="p-rows">
      <a class="p-row" href="guide/private-sauna/">
        <span class="p-row-no">01</span>
        <span class="p-row-main"><span class="p-row-title">사우나 추천 · 개인 사우나 · 프라이빗 사우나 가이드</span><span class="p-row-desc">다섯 가지로 사우나를 읽는 법. 예약 후보 {cand_total}곳.</span></span>
        <span class="p-row-cat">GUIDE</span><span class="p-row-go" aria-hidden="true">→</span>
      </a>
      <a class="p-row" href="guide/scent-blending/">
        <span class="p-row-no">02</span>
        <span class="p-row-main"><span class="p-row-title">향 조합 · 향수 만들기 가이드 &amp; 인터랙티브 블렌더</span><span class="p-row-desc">향 두세 가지를 섞어 보는 블렌더. 레시피 여섯 편.</span></span>
        <span class="p-row-cat">GUIDE</span><span class="p-row-go" aria-hidden="true">→</span>
      </a>
      <a class="p-row" href="trekking/">
        <span class="p-row-no">03</span>
        <span class="p-row-main"><span class="p-row-title">국내 트레킹 코스 {TREK_TOTAL}선 — 걷고 나면 사우나가 가까이</span><span class="p-row-desc">국립공원·둘레길·올레길·숲길. 코스별 거리·난이도·가까운 사우나.</span></span>
        <span class="p-row-cat">TREK</span><span class="p-row-go" aria-hidden="true">→</span>
      </a>
      <a class="p-row" href="camping/">
        <span class="p-row-no">04</span>
        <span class="p-row-main"><span class="p-row-title">국내 캠핑지 {CAMP_TOTAL}곳 — 국립 {CAMP_COUNT['국립']} · 공립 {CAMP_COUNT['공립']} · 사립 {CAMP_COUNT['사립']}</span><span class="p-row-desc">국립공원 야영장부터 공립·사립 유명 캠핑장까지. 예약처와 가까운 사우나.</span></span>
        <span class="p-row-cat">CAMP</span><span class="p-row-go" aria-hidden="true">→</span>
      </a>
    </div>
    {region_links_html("")}
  </div>
</section>

<section class="p-map" aria-labelledby="map-title">
  <div class="wrap">
    <div class="p-feature-text p-map-text">
      <div class="p-feature-main">
        <p class="p-label">SAUNA MAP — SIX COUNTRIES</p>
        <h2 class="p-feature-title" id="map-title">{ALL_TOTAL} places.<br>One map.</h2>
      </div>
      <div class="p-feature-side">
        <p class="p-feature-dek">국내 사우나 {len(KR_SAUNAS)}곳. 휴양림 {len(KR_FORESTS)}곳. 온천 {len(KR_ONSEN_ALL)}곳. 스파 호텔 {len(KR_HOTELS)}곳. 핀을 누르면 길찾기가 열립니다.</p>
        <a class="p-more" href="map/">Open the map <span aria-hidden="true">→</span></a>
        <p class="p-map-foot">핀 위치는 시설 소재지의 대략값입니다. 방문 전에 운영시간·요금을 확인해 주세요.</p>
      </div>
    </div>
    <div class="p-countries">{''.join(countries)}</div>
  </div>
</section>

<section class="p-quote p-quote--manifesto" aria-labelledby="manifesto-title">
  <div class="wrap">
    <blockquote class="p-quote-text" id="manifesto-title">Heat has a scent.<br>We write it down.</blockquote>
    <p class="p-quote-by">뜨거운 돌 위로 물이 닿으면, 방 안에 향이 번집니다. 우리는 그 순간을 적습니다.</p>
    <div class="p-cols">
      <article><span class="p-col-no">01 —</span><h3>공간과 열의 물리학</h3><p>같은 온도라도 방마다 열은 다르게 앉습니다. 그 차이를 먼저 봅니다.</p></article>
      <article><span class="p-col-no">02 —</span><h3>사우나 오일의 향</h3><p>α-pinene. 1,8-cineole. linalool. 코가 아는 것을 향의 이름으로. <strong>LÖYLY SAUNA OIL TABLE</strong>.</p></article>
      <article><span class="p-col-no">03 —</span><h3>하루 세 편, 열어 둔 데이터</h3><p>하루 세 편. 향기 데이터는 CC BY 4.0, 열어 두었습니다.</p></article>
    </div>
  </div>
</section>

<section class="p-index p-close" aria-labelledby="close-title">
  <div class="wrap">
    <div class="p-rows">
      <a class="p-row" href="about/">
        <span class="p-row-no">—</span>
        <span class="p-row-main"><span class="p-row-title" id="close-title">직접 가 보고, 직접 확인해서 씁니다</span><span class="p-row-desc">가 보지 않은 곳은, 가 본 것처럼 쓰지 않습니다. 제휴 글에는 ‘스폰서’. 사진 출처는 캡션에.</span></span>
        <span class="p-row-cat">EDITORIAL</span><span class="p-row-go" aria-hidden="true">→</span>
      </a>
    </div>
  </div>
</section>

"""

    script = """<script>
(function(){
  var btns = Array.prototype.slice.call(document.querySelectorAll('.scent-grid .el'));
  var panels = Array.prototype.slice.call(document.querySelectorAll('#scentDetail .sd-panel'));
  var dicts = Array.prototype.slice.call(document.querySelectorAll('.dict-grid .dict-item'));
  var chips = Array.prototype.slice.call(document.querySelectorAll('#scentFamilyChips [data-sf]'));
  var searchEl = document.getElementById('scentSearch');
  var clearEl = document.getElementById('scentSearchClear');
  var statusEl = document.getElementById('scentFilterStatus');
  if (!btns.length) return;
  var sf = { fam: 'all', q: '' };
  function select(id, scroll) {
    btns.forEach(function(b){
      var on = b.getAttribute('data-el') === id;
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    var stage = '', fam = '';
    panels.forEach(function(p){ var on = p.getAttribute('data-panel') === id; p.hidden = !on; if (on) { stage = p.getAttribute('data-stage') || ''; fam = p.getAttribute('data-family') || ''; } });
    var d0 = document.getElementById('scentDetail');
    if (d0 && stage) d0.setAttribute('data-stage', stage);
    if (d0 && fam) d0.setAttribute('data-family', fam);
    if (scroll && window.matchMedia('(max-width: 1200px)').matches) {
      var d = document.getElementById('scentDetail');
      if (d) d.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }
  function applyFilter() {
    var toks = sf.q ? sf.q.split(' ').filter(Boolean) : [];
    var shown = [];
    btns.forEach(function(b){
      var ok = (sf.fam === 'all' || b.getAttribute('data-family') === sf.fam);
      if (ok && toks.length) {
        var h = b.getAttribute('data-search') || '';
        for (var i = 0; i < toks.length; i++) { if (h.indexOf(toks[i]) === -1) { ok = false; break; } }
      }
      b.hidden = !ok;
      if (ok) shown.push(b);
    });
    dicts.forEach(function(d){
      var ok = (sf.fam === 'all' || d.getAttribute('data-family') === sf.fam);
      if (ok && toks.length) {
        var h = d.getAttribute('data-search') || '';
        for (var i = 0; i < toks.length; i++) { if (h.indexOf(toks[i]) === -1) { ok = false; break; } }
      }
      d.hidden = !ok;
    });
    chips.forEach(function(c){ var on = c.getAttribute('data-sf') === sf.fam; c.classList.toggle('is-on', on); c.setAttribute('aria-pressed', on ? 'true' : 'false'); });
    if (clearEl) clearEl.hidden = !sf.q;
    if (statusEl) statusEl.textContent = (sf.fam === 'all' ? '전체' : ({needle:'침엽·수목',citrus:'시트러스',herb:'허브·쿨링',resin:'수지·우디'}[sf.fam] || sf.fam)) + ' · ' + shown.length + '종 오일' + (sf.q ? ' · “' + sf.q.trim() + '”' : '');
    if (shown.length) {
      var cur = shown.filter(function(b){ return b.classList.contains('is-on'); })[0];
      if (!cur) select(shown[0].getAttribute('data-el'), false);
    }
  }
  btns.forEach(function(b, i){
    b.addEventListener('click', function(){ select(b.getAttribute('data-el'), true); });
    b.addEventListener('keydown', function(ev){
      var k = ev.key, n = null;
      var vis = btns.filter(function(x){ return !x.hidden; });
      var idx = vis.indexOf(b);
      if (k === 'ArrowRight' || k === 'ArrowDown') n = vis[(idx + 1) % vis.length];
      else if (k === 'ArrowLeft' || k === 'ArrowUp') n = vis[(idx - 1 + vis.length) % vis.length];
      if (n) { ev.preventDefault(); n.focus(); select(n.getAttribute('data-el'), false); }
    });
  });
  chips.forEach(function(c){
    c.addEventListener('click', function(){ sf.fam = c.getAttribute('data-sf'); applyFilter(); });
  });
  if (searchEl) searchEl.addEventListener('input', function(){
    sf.q = String(searchEl.value || '').toLowerCase().replace(/\\s+/g, ' ').trim();
    applyFilter();
  });
  if (clearEl) clearEl.addEventListener('click', function(){
    if (searchEl) searchEl.value = '';
    sf.q = ''; applyFilter(); if (searchEl) searchEl.focus();
  });
  applyFilter();
})();
(function(){
  /* 메인 타일 시간별 교체 — 현재 시각의 시간(hour)을 시드로 결정적으로 고른다.
     같은 시간 안에서는 새로고침해도 같은 배열, 시간이 바뀌면 배열이 바뀐다.
     특정 업체만 계속 홍보되지 않도록 사진 있는 시설 전체 풀에서 순환한다. */
  var grid = document.getElementById('sgGrid');
  var poolEl = document.getElementById('sgPool');
  if (!grid || !poolEl) return;
  var pool;
  try { pool = JSON.parse(poolEl.textContent); } catch (e) { return; }
  if (!pool || !pool.length) return;
  var SHOW = { sauna: 8, forest: 4, onsen: 4, overseas: 4 };
  var ORDER = ['sauna', 'forest', 'onsen', 'overseas'];
  function rng(seed) {
    var a = seed >>> 0;
    return function() {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function pick(items, n, rand) {
    var arr = items.slice();
    for (var i = arr.length - 1; i > 0; i--) {
      var j = Math.floor(rand() * (i + 1));
      var tmp = arr[i]; arr[i] = arr[j]; arr[j] = tmp;
    }
    return arr.slice(0, Math.min(n, arr.length));
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function(c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function tileHtml(t, i) {
    var corner;
    var isNaver = t.bookUrl && (t.bookType === 'naver' || /booking\.naver\.com|naver\.me|place\.naver\.com\/[^\s]*ticket/i.test(t.bookUrl));
    if (isNaver) {
      corner = '<a class="sg-book sg-book--naver" href="' + esc(t.bookUrl) + '" target="_blank" rel="noopener" aria-label="' + esc(t.name) + ' 네이버 예약">네이버 예약 ↗</a>';
    } else if (t.bookUrl && t.bookType === 'official') {
      corner = '<a class="sg-book sg-book--ext" href="' + esc(t.bookUrl) + '" target="_blank" rel="noopener" aria-label="' + esc(t.name) + ' 공식 홈페이지">홈페이지 ↗</a>';
    } else if (t.bookUrl) {
      corner = '<a class="sg-book sg-book--ext" href="' + esc(t.bookUrl) + '" target="_blank" rel="noopener" aria-label="' + esc(t.name) + ' 예약·문의">예약 ↗</a>';
    } else if (t.bookable) {
      corner = '<span class="sg-book">예약</span>';
    } else {
      corner = '<span class="sg-no">' + (i < 10 ? '0' : '') + i + '</span>';
    }
    return '<div class="sg-tile" data-cat="' + esc(t.group) + '">'
      + '<a class="sg-link" href="map/?place=' + encodeURIComponent(t.id) + '" aria-label="' + esc(t.name) + ' — 사우나 지도에서 보기">'
      + '<div class="sg-media"><img src="assets/' + esc(t.img) + '" alt="' + esc(t.alt) + '" loading="lazy" decoding="async" width="800" height="600"></div>'
      + '<div class="sg-body"><span class="sg-cat">' + esc(t.label) + '</span><h3 class="sg-name">' + esc(t.name) + '</h3>'
      + '<div class="sg-row"><span class="sg-meta">' + esc(t.meta) + '</span><span class="sg-go" aria-hidden="true">→</span></div></div></a>'
      + corner + '</div>';
  }
  var hourSeed = Math.floor(Date.now() / 3600000);
  var html = '', idx = 0;
  ORDER.forEach(function(group, gi) {
    var items = pool.filter(function(t) { return t.group === group; });
    pick(items, SHOW[group], rng(hourSeed * 31 + gi * 1013904223)).forEach(function(t) {
      idx += 1;
      html += tileHtml(t, idx);
    });
  });
  if (html) grid.innerHTML = html;
})();
(function(){
  var tabs = Array.prototype.slice.call(document.querySelectorAll('.sg-tab'));
  var tiles = Array.prototype.slice.call(document.querySelectorAll('#sgGrid .sg-tile'));
  if (!tabs.length || !tiles.length) return;
  tabs.forEach(function(t){
    t.addEventListener('click', function(){
      var k = t.getAttribute('data-sg');
      tabs.forEach(function(x){
        var on = x === t;
        x.classList.toggle('is-on', on);
        x.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      tiles.forEach(function(a){
        a.hidden = !(k === 'all' || a.getAttribute('data-cat') === k);
      });
    });
  });
})();
</script>"""
    out = page_shell(prefix="", active="", head_html=h, body=body, extra_scripts=script, body_attrs='data-page="home"')
    (WEB / "index.html").write_text(out, encoding="utf-8")


# ------------------------------------------------------------------ COMMENTS
def comments_section(prefix: str, page_id: str, page_title: str) -> str:
    """저널·가이드 하단 댓글 섹션. GitHub Discussions(giscus) 또는 브라우저 미리보기 + 1차 자동 검열."""
    g = GISCUS or {}
    enabled = bool(g.get("enabled") and g.get("repo") and g.get("repo_id") and g.get("category_id"))
    giscus_attrs = (
        f' data-giscus-enabled="{"1" if enabled else "0"}"'
        f' data-giscus-repo="{attr(g.get("repo", ""))}"'
        f' data-giscus-repo-id="{attr(g.get("repo_id", ""))}"'
        f' data-giscus-category="{attr(g.get("category", "Comments"))}"'
        f' data-giscus-category-id="{attr(g.get("category_id", ""))}"'
        f' data-giscus-mapping="{attr(g.get("mapping", "pathname"))}"'
    )
    static_notice = (
        "댓글은 GitHub 계정으로 작성되며, 성적 표현·광고/스팸 댓글은 자동 검열로 삭제됩니다."
        if enabled else
        "댓글 저장소(GitHub Discussions)를 준비 중입니다. 지금은 이 브라우저에만 저장되는 미리보기 댓글로 작성 규칙과 자동 검열을 먼저 시험할 수 있습니다."
    )
    return f"""<section class="comments-sec" id="comments" aria-labelledby="comments-title">
  <div class="wrap">
    <div class="cmt" data-comments data-page-id="{attr(page_id)}" data-page-title="{attr(page_title)}"{giscus_attrs}>
      <div class="cmt-head">
        <p class="kicker kicker--ink"><span class="rule"></span>COMMENTS · 댓글</p>
        <h2 class="cmt-title" id="comments-title">이 글에 대한 이야기</h2>
        <p class="cmt-lede">사우나·온천을 다녀온 이야기나 궁금한 점을 남겨 주세요. 댓글은 <strong>성적 표현·음란/퇴폐·불법 홍보·광고/스팸(링크 도배, 카톡·텔레그램 유도, 전화번호)</strong>을 자동 검열로 차단·삭제합니다.</p>
      </div>
      <p class="cmt-status" id="cmtModeNotice" role="status">{esc(static_notice)}</p>
      <div class="cmt-giscus" id="cmtGiscus" hidden></div>
      <div class="cmt-fallback" id="cmtFallback">
        <form class="cmt-form" id="cmtForm" novalidate>
          <label class="cmt-label" for="cmtBody">댓글 작성 <span class="cmt-mode-tag">PREVIEW · 브라우저 임시 저장</span></label>
          <textarea class="cmt-body" id="cmtBody" name="body" rows="4" maxlength="1500" required placeholder="사우나·온천 이야기나 질문을 남겨 주세요. (광고·홍보 링크, 연락처, 성적 표현은 게시할 수 없습니다)" aria-describedby="cmtHint cmtWarn"></textarea>
          <div class="cmt-row">
            <input class="cmt-name" id="cmtName" name="name" type="text" maxlength="24" autocomplete="nickname" placeholder="이름 (선택)">
            <span class="cmt-count" id="cmtCount" aria-hidden="true">0 / 1500</span>
            <button type="submit" class="btn btn--ink btn--sm cmt-submit" id="cmtSubmit">댓글 올리기</button>
          </div>
          <p class="cmt-warn" id="cmtWarn" role="alert" hidden></p>
          <p class="cmt-hint" id="cmtHint">작성한 댓글은 이 브라우저에만 임시로 저장되는 미리보기입니다. 실제 댓글은 GitHub Discussions 연결 후 GitHub 계정으로 작성되며, 같은 검열 규칙이 서버에서 한 번 더 적용됩니다.</p>
        </form>
        <div class="cmt-list-wrap">
          <div class="cmt-list-head"><span>PREVIEW COMMENTS · 미리보기 댓글</span><span id="cmtListCount">0</span></div>
          <ul class="cmt-list" id="cmtList" aria-live="polite"></ul>
          <p class="cmt-empty" id="cmtEmpty">아직 댓글이 없습니다. 첫 이야기를 남겨 보세요.</p>
        </div>
      </div>
    </div>
  </div>
</section>"""


def comments_script(prefix: str) -> str:
    return f'<script src="{prefix}assets/js/comments.js?v={COMMENTS_V}"></script>'


# ------------------------------------------------------------------ JOURNAL page
def build_journal(j):
    jid = j["id"]
    prefix = "../../"
    url = absurl(f"journal/{jid}/")
    title = f'{j["title"]} | {NAME_KO} 사우나 저널'
    desc = j["dek"]
    og_img = j["hero"] if j["hero"].startswith(("http://", "https://")) else f"assets/images/og/{jid}.jpg"
    hero_abs = img_abs(j["hero"])
    date_pub = iso_date(j.get("datePublished"))
    date_iso = f"{date_pub}T09:30:00+09:00"
    date_mod = iso_date(j.get("dateModified") or j.get("datePublished"))
    date_mod_iso = f"{date_mod}T09:30:00+09:00"
    section = f'{j["country"]} · {j["place"]}'

    article = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": j["title"],
        "description": desc,
        "image": [hero_abs],
        "url": url,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "datePublished": date_iso,
        "dateModified": date_mod_iso,
        "inLanguage": "ko-KR",
        "articleSection": "사우나 저널",
        "genre": "사우나·온천 에세이",
        "keywords": ["사우나 저널", "사우나", "온천", "핀란드식 사우나", "프라이빗 사우나", j["country"], j["place"], j["title"]],
        "author": {"@type": "Person", "name": AUTHOR, "url": absurl("about/")},
        "publisher": {"@type": "Organization", "name": SITE_NAME, "url": f"{BASE}/", "logo": {"@type": "ImageObject", "url": absurl("assets/brand/favicon.png")}},
        "about": {"@type": "Place", "name": j["place"], "address": {"@type": "PostalAddress", "addressCountry": j["country"]}},
        "isPartOf": {"@type": "Blog", "name": f"{NAME_KO} 사우나 저널", "url": f"{BASE}/#journal"},
    }
    breadcrumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{BASE}/"},
            {"@type": "ListItem", "position": 2, "name": "사우나 저널", "item": f"{BASE}/#journal"},
            {"@type": "ListItem", "position": 3, "name": j["title"], "item": url},
        ],
    }
    h = head(
        title=title,
        desc=desc,
        canonical=url,
        prefix=prefix,
        og_image=og_img,
        og_type="article",
        jsonld=[article, breadcrumb],
        keywords=f'{j["title"]}, 사우나 저널, {j["country"]}, {j["place"]}, 사우나, 온천, 핀란드식 사우나',
        article_meta={
            "article:published_time": date_iso,
            "article:modified_time": date_mod_iso,
            "article:section": "사우나 저널",
            "article:author": AUTHOR,
        },
    )

    # body blocks
    parts = []
    fig_count = 0
    for b in j["blocks"]:
        t = b.get("t")
        if t == "p":
            cls = ' class="lead"' if b.get("lead") else ""
            parts.append(f"<p{cls}>{esc(b.get('v', ''))}</p>")
        elif t == "h":
            parts.append(f'<h2 class="art-h">{esc(b.get("v", ""))}</h2>')
        elif t == "quote":
            by = f'<footer>— {esc(b.get("by"))}</footer>' if b.get("by") else ""
            parts.append(f'<blockquote class="art-quote"><p>{esc(b.get("v", ""))}</p>{by}</blockquote>')
        elif t == "img":
            cap = b.get("cap", "")
            parts.append(
                f'<figure class="art-fig wide"><img src="{img_src(b["src"], prefix)}" alt="{attr(alt_from_cap(cap, j["title"]))}" loading="lazy" decoding="async">'
                f"<figcaption>{esc(cap)}</figcaption></figure>"
            )
            fig_count += 1
            if fig_count == 2:  # A1 — 본문 중간(두 번째 사진 뒤). 애드센스 미설정 시 빈 문자열.
                parts.append(ad_slot("journal-in"))

    correction_html = ""
    if j.get("correction"):
        correction_html = (
            '<aside class="art-correction" role="note" aria-label="정정 안내">'
            f'<b>정정 안내</b><p>{esc(j["correction"])}</p></aside>'
        )

    # prev / next (circular)
    idx = [x["no"] for x in JOURNALS].index(j["no"])
    prev_j = JOURNALS[idx - 1] if idx > 0 else JOURNALS[-1]
    next_j = JOURNALS[idx + 1] if idx < len(JOURNALS) - 1 else JOURNALS[0]

    def pg(x, direction):
        return (
            f'<a class="{direction}" href="{prefix}journal/{x["id"]}/">'
            f'<span class="pg-img"><img src="{img_src(x["hero"], prefix)}" alt="" loading="lazy" decoding="async"></span>'
            f'<span><span class="pg-k">{"← 이전 저널" if direction == "prev" else "다음 저널 →"} · {x["no"]:02d}</span>'
            f'<span class="pg-t" style="display:block">{esc(x["title"])}</span></span></a>'
        )

    body = f"""
<div class="read-bar" id="readBar" aria-hidden="true"></div>
<article class="art" itemscope itemtype="https://schema.org/Article">
  <header class="art-head">
    <div class="grid-bg" aria-hidden="true"></div>
    <span class="reg reg--tl" aria-hidden="true"></span>
    <span class="reg reg--tr" aria-hidden="true"></span>
    <div class="wrap">
      <div class="art-head-in">
        <nav class="crumbs" aria-label="현재 위치">
          <a href="{prefix}">홈</a><span class="sep">/</span>
          <a href="{prefix}#journal">사우나 저널</a><span class="sep">/</span>
          <span class="now">Journal {j["no"]:02d}</span>
        </nav>
        <p class="kicker kicker--light art-eyebrow"><span class="rule"></span>JOURNAL {j["no"]:02d} · {esc(j["country"])} · {esc(j["place"])}</p>
        <h1 class="art-title" itemprop="headline">{esc(j["title"])}</h1>
        <p class="art-dek" itemprop="description">{esc(j["dek"])}</p>
        <div class="art-meta">
          <b itemprop="author">{esc(AUTHOR)}</b><span class="sep"></span>
          <time datetime="{date_pub}" itemprop="datePublished">{esc(j["date"])} <span lang="en">({date_pub})</span></time><span class="sep"></span>
          <span>읽는 데 {reading_time(j)}분</span><span class="sep"></span>
          <span>사우나 저널 {j["no"]:02d}</span>
        </div>
      </div>
    </div>
  </header>

  <div class="art-hero">
    <figure>
      <img src="{img_src(j["hero"], prefix)}" alt="{attr(alt_from_cap(j["heroCap"], j["title"]))}" fetchpriority="high" decoding="async" itemprop="image">
      <figcaption>{esc(j["heroCap"])}</figcaption>
    </figure>
  </div>

  <div class="art-body">
    <div class="wrap">
      <div class="art-body-in" itemprop="articleBody">
        {disclosure_bar(f"journal:{jid}")}
        {''.join(parts)}
        {ad_slot("journal-end")}
        {affiliate_box(f"journal:{jid}")}
        {correction_html}
      </div>
    </div>
  </div>

  <footer class="art-foot">
    <div class="wrap">
      <div class="art-foot-in">
        <div class="author-box">
          {MARK}
          <div>
            <div class="ab-k">Written by</div>
            <div class="ab-n">{esc(AUTHOR)}</div>
            <div class="ab-d">자연환경과 사람의 회복을 기록하는 썬베어가 세계의 사우나와 온천을 찾아 씁니다.</div>
          </div>
          <a class="textlink" href="{prefix}about/">소개 보기 <span aria-hidden="true">→</span></a>
        </div>
        <nav class="pager" aria-label="다른 저널">
          {pg(prev_j, "prev")}
          {pg(next_j, "next")}
        </nav>
        <div class="pager-cta">
          <a class="btn btn--ghost btn--sm" href="{prefix}map/">사우나 지도에서 보기 <span class="arr">→</span></a>
          <a class="btn btn--ghost btn--sm" href="{prefix}#journal">저널 전체 보기</a>
        </div>
      </div>
    </div>
  </footer>
</article>
{comments_section(prefix, f"journal/{jid}", j["title"])}
"""
    script = """<script>
(function(){var bar=document.getElementById('readBar');if(!bar)return;var body=document.querySelector('.art-body-in');
function upd(){var r=body.getBoundingClientRect(),h=r.height-window.innerHeight+320,top=-r.top+120;var p=h>0?Math.max(0,Math.min(1,top/h)):0;bar.style.width=(p*100).toFixed(1)+'%';}
window.addEventListener('scroll',upd,{passive:true});window.addEventListener('resize',upd);upd();})();
</script>""" + comments_script(prefix)
    out = page_shell(prefix=prefix, active="journal", head_html=h, body=body, extra_scripts=script)
    d = WEB / "journal" / jid
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(out, encoding="utf-8")


# ------------------------------------------------------------------ MAP page
def booking_fields(e: dict) -> dict:
    """booking_url · booking_type 필드를 정규화해 돌려준다.

    우선순위: booking_url > bookUrl > url > link > website > official
    booking_type 미지정 시: 명시적 booking_url·bookUrl·url·link·website 는 direct,
    official(official 사이트만 있는 경우)은 official(정보 보기),
    링크 없이 bookable 이면 direct(예약제), 그 밖에는 none.
    """
    out = dict(e)
    explicit = str(e.get("booking_url") or "").strip()
    book = str(e.get("bookUrl") or e.get("url") or e.get("link") or e.get("website") or "").strip()
    official = str(e.get("official") or "").strip()
    url = explicit or book or official
    bt = str(e.get("booking_type") or "").strip().lower()
    if not bt:
        if explicit or book:
            bt = "direct"
        elif official:
            bt = "official"
        elif e.get("bookable"):
            bt = "direct"
        else:
            bt = "none"
    out["booking_url"] = url
    out["booking_type"] = bt
    return out


BOOKING_LABELS = {"naver": "네이버 예약 →", "direct": "예약 바로가기 →", "partner": "제휴 예약 →", "official": "공식 사이트 →", "instagram": "예약·문의 →", "unknown": "예약·문의 →", "info": "정보 보기 →", "none": "정보 보기 →"}

# 네이버 예약 채널로 보는 URL — booking.naver.com · naver.me 단축링크 · 네이버 플레이스 예약(티켓) 탭
NAVER_BOOKING_RE = r"booking\.naver\.com|naver\.me|place\.naver\.com/[^\s]*ticket"


def booking_label(e: dict) -> str:
    bf = booking_fields(e)
    u = bf["booking_url"]
    if not u:
        return "정보 보기 →"
    if bf["booking_type"] == "naver" or re.search(NAVER_BOOKING_RE, u, re.I):
        return "네이버 예약 →"
    return BOOKING_LABELS.get(bf["booking_type"], "예약·문의 →")


def booking_link_html(e: dict, *, cls: str = "goto goto--book") -> str:
    bf = booking_fields(e)
    if not bf["booking_url"]:
        return ""
    rel = "noopener" + (" sponsored" if e.get("sponsored") else "")
    return f'<a class="{cls}" href="{attr(bf["booking_url"])}" target="_blank" rel="{rel}">{booking_label(e)}</a>'


def badge_html(e: dict) -> str:
    out = []
    if e.get("featured"):
        out.append('<span class="badge badge--featured">추천</span>')
    if e.get("sponsored"):
        out.append('<span class="badge badge--sponsored">스폰서</span>')
    return "".join(out)


def map_item_html(e):
    """정적 목록(Yeti 등 크롤러가 JS 없이 읽는 섹션)."""
    iid = e["id"]
    badges = badge_html(e)
    book = booking_link_html(e)
    acts = (
        '<div class="dir-acts">'
        + (book + " " if book else "")
        + f'<button type="button" class="goto" data-goto="{iid}">사우나 지도에서 위치 보기 ↑</button></div>'
    )
    if e["type"] == "spring":
        facts = [f'<span>온천수 · {esc(e.get("water", ""))}</span>', f'<span>{esc(e.get("fac", ""))}</span>']
        return (
            f'<li class="dir-item" id="place-{iid}">'
            f'<div class="dir-item-top"><h5>{esc(e["name"])}</h5>{badges}<span class="tag">온천지구</span>'
            f'<span class="loc">{esc(e["region"])} · {esc(e["area"])}</span></div>'
            f'<p>{esc(e.get("note", ""))}</p>'
            f'<div class="facts">{"".join(facts)}</div>'
            f'{acts}</li>'
        )
    if e["type"] == "overseas":
        facts = []
        if e.get("hours"):
            facts.append(f'<span>시간 · {esc(e["hours"])}</span>')
        if e.get("fee"):
            facts.append(f'<span>요금 · {esc(e["fee"])}</span>')
        return (
            f'<li class="dir-item" id="place-{iid}">'
            f'<div class="dir-item-top"><h5>{esc(e["name"])}</h5>{badges}<span class="tag">{esc(OV_KIND.get(e["kind"], "온천"))}</span>'
            f'<span class="loc">{esc(e["region"])} · {esc(e.get("area", ""))}</span></div>'
            f'<p>{esc(e.get("feature", ""))}</p>'
            f'<div class="facts">{"".join(facts)}</div>'
            f'{acts}</li>'
        )
    # domestic place
    facts = []
    if not (float(e.get("lat") or 0) != 0 or float(e.get("lng") or 0) != 0):
        facts.append('<span>지도 좌표 확인 전(목록에만 표시)</span>')
    if e.get("address"):
        facts.append(f'<span>주소 · {esc(e["address"])}</span>')
    if e["cat"] == "sauna":
        facts.append(f'<span>요금 · {esc(price_line(e))}</span>')
    elif e.get("price"):
        facts.append(f'<span>요금 · {esc(price_line(e))}</span>')
    for s in (e.get("specs") or []):
        if s.get("k") in ("냉수욕", "외기욕") and s.get("v"):
            facts.append(f'<span>{esc(s["k"])} · {esc(s["v"])}</span>')
    if (e.get("hl") or []) and e["cat"] != "sauna":
        facts.append(f'<span>{esc(e["hl"][0]["k"])}</span>')
    return (
        f'<li class="dir-item" id="place-{iid}">'
        f'<div class="dir-item-top"><h5>{esc(e["name"])}</h5>{badges}<span class="tag">{esc(e.get("catLabel") or CAT_LABEL[e["cat"]])}</span>'
        f'<span class="loc">{esc(e["region"])} · {esc(e["area"])}</span></div>'
        f'<p>{esc(e.get("why", ""))}</p>'
        f'<div class="facts">{"".join(facts)}</div>'
        f'{acts}</li>'
    )


def map_extra_item_html(e):
    """정적 목록 — 트레킹 코스·캠핑지 (JS 없이 읽히는 섹션)."""
    iid = e["id"]
    if e["_kind"] == "trek":
        tag = f'<span class="tag tag--trek">트레킹 · {esc(e["difficulty"])}</span>'
        facts = [f'<span>{e["distance_km"]:g}km</span>', f'<span>{esc(e["duration"])}</span>', f'<span>계절 · {esc(e["season"])}</span>']
        desc = e["highlight"]
        link = f'<a class="goto goto--book" href="{attr(e["official_url"])}" target="_blank" rel="noopener">공식 안내 →</a>'
    else:
        tag = f'<span class="tag tag--camp">캠핑 · {esc(e["ownership"])}</span>'
        facts = [f'<span>{esc(e["camp_type"])}</span>', f'<span>예약 · {esc(e["booking_info"])}</span>']
        desc = e["highlight"]
        link = f'<a class="goto goto--book" href="{attr(e["official_url"])}" target="_blank" rel="noopener">공식·예약 페이지 →</a>'
    return (
        f'<li class="dir-item" id="place-{iid}">'
        f'<div class="dir-item-top"><h5>{esc(e["name"])}</h5>{tag}'
        f'<span class="loc">{esc(e["area"])}</span></div>'
        f'<p>{esc(desc)}</p>'
        f'<div class="facts">{"".join(facts)}</div>'
        f'<div class="dir-acts">{link} <button type="button" class="goto" data-goto="{iid}">지도에서 위치 보기 ↑</button></div></li>'
    )


def build_map():
    title = f"사우나 추천 — 개인 사우나·프라이빗 사우나 전국 {len(KR_SAUNAS)}곳·온천·자연휴양림 {KR_TOTAL}곳, 해외 5개국 {OV_TOTAL}곳 | {NAME_KO}"
    title = title.replace("&amp;", "&")
    desc = (
        f"사우나 추천 지도. 전국 개인 사우나·프라이빗 사우나 {len(KR_SAUNAS)}곳, 자연휴양림·치유의 숲 {len(KR_FORESTS)}곳, 온천 {len(KR_ONSEN_ALL)}곳, 스파 호텔 {len(KR_HOTELS)}곳과 "
        f"해외 5개국 {OV_TOTAL}곳까지 6개국 {ALL_TOTAL}곳을 담은 더 로일리 사우나 가이드(로일리 클럽) 사우나 지도. 지역별 목록과 카카오맵·구글맵 길찾기를 제공합니다."
    )
    url = absurl("map/")
    keywords = "사우나 추천, 사우나 지도, 개인 사우나, 프라이빗 사우나, 핀란드식 사우나, 사우나, 온천, 전국 사우나, 자연휴양림, 치유의 숲, 일본 온천, 아이슬란드 온천, 뉴질랜드 온천, 더 로일리 사우나 가이드, 더 뢰일리 사우나 가이드, 로일리 클럽, 뢰일리 클럽, 로일리클럽, 뢰일리클럽, 뢰일리, 로일리, LÖYLY"

    # ItemList (전체)
    items = []
    pos = 0
    all_entries = []
    for p in PLACES:
        e = dict(p); e["type"] = "place"; all_entries.append(e)
    for s in SPRINGS:
        e = dict(s); e["type"] = "spring"; all_entries.append(e)
    for o in OVERSEAS:
        e = dict(o); e["type"] = "overseas"; all_entries.append(e)
    for e in all_entries:
        pos += 1
        if e["type"] == "overseas":
            d = e.get("feature", "")
            addr = e.get("address") or e.get("area", "")
        elif e["type"] == "spring":
            d = e.get("note", "")
            addr = e.get("area", "")
        else:
            d = e.get("why", "")
            addr = e.get("area", "")
        item_obj = {
            "@type": "Place",
            "name": e["name"],
            "address": addr,
            "description": short_desc(d, 140),
        }
        if float(e.get("lat") or 0) != 0 or float(e.get("lng") or 0) != 0:
            item_obj["geo"] = {"@type": "GeoCoordinates", "latitude": e["lat"], "longitude": e["lng"]}
        items.append({
            "@type": "ListItem",
            "position": pos,
            "name": e["name"],
            "url": f"{url}#place-{e['id']}",
            "item": item_obj,
        })
    itemlist = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": f"더 로일리 사우나 가이드 사우나 지도 — 전국 {KR_TOTAL}곳, 해외 5개국 {OV_TOTAL}곳",
        "description": desc,
        "url": url,
        "numberOfItems": len(items),
        "itemListOrder": "https://schema.org/ItemListUnordered",
        "itemListElement": items,
    }
    webpage = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": title,
        "description": desc,
        "url": url,
        "inLanguage": "ko-KR",
        "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": f"{BASE}/"},
    }
    h = head(title=title, desc=desc, canonical=url, prefix="../", og_image="assets/images/og/og-default.jpg",
             jsonld=[webpage, itemlist], keywords=keywords,
             extra_head='<link rel="preconnect" href="https://dapi.kakao.com" crossorigin>' if KAKAO_MAP_JS_KEY else "")

    # tabs
    tabs = []
    for cc in CC_ORDER:
        tabs.append(f'<button type="button" class="rtab{" is-on" if cc == "kr" else ""}" data-region="{cc}" role="tab" aria-selected="{"true" if cc == "kr" else "false"}">{CCNAME[cc]} <span class="n">{CC_COUNT[cc]}</span></button>')
    # korea chips
    kf = [
        ("all", "전체", KR_TOTAL + TREK_TOTAL + CAMP_TOTAL),
        ("sauna", "프라이빗 사우나", len(KR_SAUNAS)),
        ("forest", "자연휴양림", len(KR_FORESTS)),
        ("onsen", "온천", len(KR_ONSEN_ALL)),
        ("hotel", "스파 호텔", len(KR_HOTELS)),
        ("trek", "트레킹", TREK_TOTAL),
        ("camp", "캠핑", CAMP_TOTAL),
    ]
    kchips = "".join(
        f'<button type="button" class="chip{" is-on" if k == "all" else ""}" data-kf="{k}">{lab} <span class="n">{n}</span></button>'
        for k, lab, n in kf
    )
    jp_counts = {k: len([o for o in OV_BY_CC["jp"] if o["kind"] == k]) for k in ("onsen", "sauna", "spa")}
    jpchips = f'<button type="button" class="chip is-on" data-jp="all">전체 <span class="n">{CC_COUNT["jp"]}</span></button>' + "".join(
        f'<button type="button" class="chip" data-jp="{k}">{OV_KIND[k]} <span class="n">{jp_counts[k]}</span></button>'
        for k in ("onsen", "sauna", "spa")
    )
    campchips = '<button type="button" class="chip is-on" data-camp="전체">전체 <span class="n">' + str(CAMP_TOTAL) + '</span></button>' + "".join(
        f'<button type="button" class="chip" data-camp="{o}">{o} <span class="n">{CAMP_COUNT[o]}</span></button>' for o in OWNERSHIPS
    )

    land = "".join(f'<path class="land" d="{attr(d)}"/>' for d in MAPDATA["korea"]["land"])
    korea_map = MAPDATA["korea"]["map"]
    seo = MAPDATA["korea"]["seo"]

    # static directory
    dir_html = []
    dir_html.append('<div class="dir-country" id="dir-kr">')
    dir_html.append(f'<h3>한국 <span class="cnt">{KR_TOTAL}곳 · 사우나·온천 지도</span></h3>')
    dir_html.append(f'<p class="dir-intro" style="margin-top:10px;font-size:13.5px;color:var(--muted);line-height:1.8;max-width:70ch">서울·수도권, 강원, 충청·전라, 경상·제주의 프라이빗 사우나와 핀란드식 사우나 {len(KR_SAUNAS)}곳, 자연휴양림·치유의 숲 {len(KR_FORESTS)}곳, 온천지구·온천 스파 {len(KR_ONSEN_ALL)}곳, 스파 호텔 {len(KR_HOTELS)}곳입니다. 각 시설의 지역명과 특징을 그대로 적었습니다.</p>')
    groups = [
        ("프라이빗 사우나 · 핀란드식 사우나", len(KR_SAUNAS), [dict(p, type="place") for p in KR_SAUNAS]),
        ("자연휴양림 · 치유의 숲", len(KR_FORESTS), [dict(p, type="place") for p in KR_FORESTS]),
        ("온천 · 온천지구 · 온천 스파", len(KR_ONSEN_ALL), [dict(p, type="place") for p in KR_ONSEN_PLACES] + [dict(s, type="spring") for s in SPRINGS]),
        ("스파 호텔", len(KR_HOTELS), [dict(p, type="place") for p in KR_HOTELS]),
    ]
    for lab, n, entries in groups:
        dir_html.append(f'<div class="dir-group"><h4>{lab} — {n}곳</h4><ul class="dir-list">')
        dir_html.append("".join(map_item_html(e) for e in entries))
        dir_html.append("</ul></div>")
    dir_html.append('<div class="dir-group"><h4>국내 트레킹 코스 — ' + str(TREK_TOTAL) + '개(사우나 통계와 별도)</h4><ul class="dir-list">')
    dir_html.append("".join(map_extra_item_html(dict(c, _kind="trek")) for c in TREK_COURSES))
    dir_html.append("</ul></div>")
    dir_html.append('<div class="dir-group"><h4>국내 캠핑지 — ' + str(CAMP_TOTAL) + '곳(국립 ' + str(CAMP_COUNT["국립"]) + ' · 공립 ' + str(CAMP_COUNT["공립"]) + ' · 사립 ' + str(CAMP_COUNT["사립"]) + ', 사우나 통계와 별도)</h4><ul class="dir-list">')
    dir_html.append("".join(map_extra_item_html(dict(c, _kind="camp")) for c in CAMP_SITES))
    dir_html.append("</ul></div>")
    dir_html.append("</div>")

    cc_blurb = {
        "jp": "홋카이도·도호쿠에서 규슈까지, 호숫가 사우나와 산속 온천·도심 사우나·스파 호텔 28곳.",
        "cn": "화청지·황산·레이산·주하이·창바이산 온천 5곳.",
        "tw": "베이터우·우라이·자오시·양명산·관쯔링 온천 5곳.",
        "isl": "블루라군·스카이 라군 등 지열 온천과 라군 12곳.",
        "nz": "로토루아 지열 온천과 남섬 핫풀 11곳.",
    }
    for cc in ["jp", "cn", "tw", "isl", "nz"]:
        entries = [dict(o, type="overseas") for o in OV_BY_CC[cc]]
        dir_html.append(f'<div class="dir-country" id="dir-{cc}">')
        dir_html.append(f'<h3>{CCNAME[cc]} <span class="cnt">{len(entries)}곳 · 해외 온천·사우나</span></h3>')
        dir_html.append(f'<p style="margin-top:10px;font-size:13.5px;color:var(--muted);line-height:1.8;max-width:70ch">{cc_blurb[cc]}</p>')
        dir_html.append('<div class="dir-group"><h4>시설 목록</h4><ul class="dir-list">')
        dir_html.append("".join(map_item_html(e) for e in entries))
        dir_html.append("</ul></div></div>")

    book_total = (
        sum(1 for p in PLACES if booking_fields(p)["booking_url"] or p.get("bookable"))
        + sum(1 for s in SPRINGS if booking_fields(s)["booking_url"] or s.get("bookable"))
        + sum(1 for o in OVERSEAS if booking_fields(o)["booking_url"] or o.get("bookable"))
    )

    body = f"""
<section class="page-head page-head--map">
  <div class="grid-bg" aria-hidden="true"></div>
  <span class="reg reg--tl" aria-hidden="true"></span>
  <span class="reg reg--tr" aria-hidden="true"></span>
  <div class="wrap">
    <p class="kicker kicker--light"><span class="rule"></span>SAUNA MAP · 사우나 지도 · 6 COUNTRIES</p>
    <h1 class="page-mega"><span class="heavy">SAUNA MAP</span><span class="thin">{ALL_TOTAL} PLACES · ONE MAP</span></h1>
    <p class="page-ko">전국 사우나 추천 — 개인 사우나 · 프라이빗 사우나 지도, 그리고 해외 다섯 나라의 온천</p>
    <p class="lede">사우나 추천을 찾는다면, 프라이빗 사우나와 핀란드식 사우나, 개인 사우나, 자연휴양림·치유의 숲, 전통 온천까지 —
      더 로일리 사우나 가이드의 <strong>사우나 지도</strong>는 한국 {KR_TOTAL}곳과 해외 5개국 {OV_TOTAL}곳, 모두 {ALL_TOTAL}곳을 담았습니다.
      지도 위 핀을 누르면 시설의 특징과 운영 정보가 열리고, 국내는 카카오맵 지도에서, 해외는 구글맵 지도에서 위치를 확인한 뒤 길찾기로 이어집니다.
      예약 페이지가 있는 시설은 카드에서 <strong>예약 바로가기 →</strong> 버튼으로, 예약 링크가 없는 시설은 <strong>정보 보기 →</strong>로 이어지며, <strong>예약 가능만 보기</strong> 필터로 예약제·예약 링크가 확인된 곳만 골라 볼 수 있습니다.
      지도를 움직이지 않고 읽고 싶다면 아래 <a href="#directory">전체 목록</a>에서 지역명과 특징을 그대로 확인할 수 있습니다.
      처음 고른다면 <a href="../guide/private-sauna/">사우나 추천 · 프라이빗 사우나 가이드</a>의 다섯 기준과 체크리스트부터 읽어 보세요.</p>
  </div>
</section>

<section class="map-sec" aria-label="사우나 지도 도구">
  <div class="wrap">
    <div class="map-shell">
      <div class="map-top">
        <div class="rtabs" id="regionTabs" role="tablist" aria-label="지역 선택">
          {''.join(tabs)}
        </div>
        <div class="map-search">
          <label class="ms-label" for="mapSearch">SEARCH · 검색</label>
          <div class="ms-box">
            <input id="mapSearch" type="search" inputmode="search" autocomplete="off" spellcheck="false" placeholder="이름·지역·특징 검색 (예: 편백, 서울, 온천)" aria-describedby="mapSearchHint">
            <button type="button" class="ms-clear" id="mapSearchClear" hidden aria-label="검색어 지우기">× 지우기</button>
          </div>
          <p class="ms-hint" id="mapSearchHint">선택한 지역 안에서 시설 이름·지역·특징을 검색합니다. 결과는 지도 핀과 아래 목록에 함께 표시됩니다.</p>
          <p class="sr-only" id="mapResultStatus" role="status" aria-live="polite"></p>
        </div>
        <div class="maptools">
          <div class="chips" id="kFilters" role="group" aria-label="국내 분류">
            {kchips}
          </div>
          <div class="chips" id="jpFilters" role="group" aria-label="일본 분류" hidden>
            {jpchips}
          </div>
          <div class="chips" id="campFilters" role="group" aria-label="캠핑 구분" hidden>
            {campchips}
          </div>
          <div class="book-filter">
            <button type="button" class="chip chip--book" id="bookOnly" aria-pressed="false"><span class="bf-mark" aria-hidden="true">○</span>예약 가능만 보기 <span class="n">{book_total}</span></button>
            <span class="book-filter-hint">예약 링크 또는 예약제로 확인된 곳만 표시</span>
          </div>
          <div class="legend" id="legendKr">
            <span><i class="lg-sauna"></i>프라이빗·핀란드식 사우나</span>
            <span><i class="lg-forest"></i>자연휴양림·치유의 숲</span>
            <span><i class="lg-onsen"></i>온천·온천지구</span>
            <span><i class="lg-hotel"></i>스파 호텔</span>
            <span><i class="lg-trek"></i>트레킹 코스</span>
            <span><i class="lg-camp"></i>캠핑지(국립·공립·사립)</span>
          </div>
          <p class="map-breakdown" id="mapBreakdown">사우나·온천·스파·휴양림 {KR_TOTAL}곳 · 트레킹 {TREK_TOTAL}개 코스 · 캠핑 {CAMP_TOTAL}곳(국립 {CAMP_COUNT['국립']}·공립 {CAMP_COUNT['공립']}·사립 {CAMP_COUNT['사립']}) — 트레킹·캠핑은 사우나 통계와 따로 셉니다.</p>
          <div class="legend" id="legendOv" hidden>
            <span><i class="lg-onsen"></i>온천</span>
            <span><i class="lg-sauna"></i>사우나</span>
            <span><i class="lg-hotel"></i>스파호텔</span>
          </div>
        </div>
      </div>

      {kr_region_picker_html()}

      <div class="map-layout">
        <div class="map-col map-col--main">
          <div class="map-stage map-stage--live" id="kmapWrap">
            <div class="live-map" id="kakaoWrap" hidden>
              <div class="kakao-map" id="kakaoMap" role="region" aria-label="대한민국 사우나·온천 카카오맵 — 지도를 드래그해 이동하고, 오른쪽 위 버튼으로 확대·축소할 수 있습니다"></div>
              <div class="map-live-tag" aria-hidden="true"><span class="mlt-k">KAKAO MAP</span><span class="mlt-v" id="kakaoCount"></span></div>
              <div class="map-ctrls" role="group" aria-label="카카오맵 조작">
                <button type="button" class="map-ctrl" id="kmapZoomIn" aria-label="지도 확대" title="확대">+</button>
                <button type="button" class="map-ctrl" id="kmapZoomOut" aria-label="지도 축소" title="축소">−</button>
                <button type="button" class="map-ctrl map-ctrl--wide" id="kmapFit" aria-label="전체 보기 — 표시된 시설이 모두 보이게 지도 맞춤" title="전체 보기">전체 보기</button>
              </div>
            </div>
            <div class="map-fallback" id="kmapFallback">
              <svg class="kmap" id="kmap" viewBox="0 0 340 360" role="img" aria-label="대한민국 사우나·온천 지도 — 전국 {KR_TOTAL}곳">
                <g class="landgrp">{land}</g>
                <g id="kcluster"></g>
                <g id="kpins"></g>
              </svg>
              <div class="inset-box" id="insetKr">
                <svg id="kseoul" viewBox="0 0 180 146" role="img" aria-label="서울·수도권 사우나 확대도">
                  <rect class="inset-bg" x="0" y="0" width="180" height="146" rx="2"/>
                  <path class="inset-river" d="{attr(MAPDATA['korea']['river'])}"/>
                  <text class="inset-city" x="118" y="104" text-anchor="middle">서울</text>
                  <text class="inset-city" x="68" y="88" text-anchor="middle">인천</text>
                  <text class="inset-city" x="17" y="51" text-anchor="middle">강화</text>
                  <text class="inset-sea" x="6" y="140">SEOUL / METRO</text>
                  <g id="kseoulpins"></g>
                </svg>
                <span class="inset-cap">수도권 확대</span>
              </div>
            </div>
            <p class="map-fallback-note" id="kmapFallbackNote" role="status" hidden></p>
          </div>

          <div class="map-stage map-stage--live" id="ovMapWrap" hidden>
            <div class="live-map" id="gmapWrap">
              <iframe id="gmapFrame" class="gm-frame" title="해외 온천·사우나 구글맵" loading="lazy" referrerpolicy="no-referrer-when-downgrade" allowfullscreen></iframe>
              <div class="gm-loading" id="gmapLoading" role="status">구글맵을 불러오는 중…</div>
              <div class="map-live-tag" aria-hidden="true"><span class="mlt-k">GOOGLE MAPS</span><span class="mlt-v" id="gmapLabel"></span></div>
              <div class="map-ctrls map-ctrls--split" role="group" aria-label="구글맵 보기 범위">
                <button type="button" class="map-ctrl map-ctrl--wide is-on" id="gmapPlace" aria-pressed="true" title="선택한 시설 위치 보기">선택 시설 보기</button>
                <button type="button" class="map-ctrl map-ctrl--wide" id="gmapArea" aria-pressed="false" title="국가 전체 보기">지역 전체 보기</button>
              </div>
            </div>
            <div class="map-fallback" id="ovSvgWrap" hidden>
              <svg class="kmap" id="omap" viewBox="0 0 340 320" role="img" aria-label="해외 사우나·온천 지도">
                <g id="oland"></g>
                <g id="ocluster"></g>
                <g id="opins"></g>
              </svg>
              <div class="inset-box" id="insetOv" hidden>
                <svg id="osvg-in" viewBox="0 0 148 130" role="img" aria-label="확대도"></svg>
                <span class="inset-cap"></span>
              </div>
            </div>
            <p class="map-fallback-note" id="gmapFallbackNote" role="status" hidden></p>
          </div>
          <p class="spot-note" id="mapNote">핀은 시설 소재지의 대략적 위치이며, 가까운 곳은 조금씩 어긋나게 찍었습니다.</p>
        </div>

        <div class="map-col map-col--side">
          <div class="spot-card" id="spotCard" aria-live="polite"></div>
          <div class="spot-list-wrap">
            <div class="spot-list-head"><strong id="listTitle">한국 · 전체 <span>{KR_TOTAL}곳</span></strong><span>목록에서 골라도 지도에 표시됩니다</span></div>
            <div class="spot-list" id="spotList"></div>
          </div>
        </div>
      </div>
    </div>
  </div>
</section>

{ad_slot("map", wrap=True)}

<section class="dir-sec" id="directory" aria-labelledby="dir-title">
  <div class="wrap">
    <div class="dir-head">
      <p class="eyebrow">Directory · 전체 목록</p>
      <h2 id="dir-title">사우나 지도에 담은 사우나·온천 {ALL_TOTAL}곳</h2>
      <p>네이버 등 검색과 화면 읽기 도구에서도 그대로 읽히도록, 사우나 지도의 모든 시설을 지역·분류별로 정리했습니다.
        국내 프라이빗 사우나·핀란드식 사우나 {len(KR_SAUNAS)}곳의 지역명과 특징, 자연휴양림·치유의 숲, 온천지구, 해외 5개국 온천·사우나 목록을 확인하세요.</p>
    </div>
    {''.join(dir_html)}
    <p class="dir-foot">시설 정보는 공개 자료와 공식 안내를 바탕으로 정리한 것이며, 요금·운영시간·복장은 바뀔 수 있습니다. 방문 전에 시설 공식 안내를 확인하시길 권합니다.
      카드의 <strong>예약 바로가기 →</strong>는 시설의 공식 예약 페이지로, <strong>정보 보기 →</strong>는 공식 안내·예약 정보로 연결됩니다. 국내 시설은 카카오맵, 해외 시설은 구글맵으로 연결됩니다. 해외 사진은 위키미디어 공용 등의 자유 이용 라이선스 자료이며 출처를 사진 아래에 적었습니다.</p>
  </div>
</section>

{map_config_script()}
<script src="../assets/js/map-data.js?v={JS_V}"></script>
<script src="../assets/js/map.js?v={JS_V}"></script>
"""
    h_final = h  # head includes CSS
    out = page_shell(prefix="../", active="map", head_html=h_final, body=body, body_attrs='data-assets="../assets/"')
    (WEB / "map").mkdir(parents=True, exist_ok=True)
    (WEB / "map" / "index.html").write_text(out, encoding="utf-8")

    # write map-data.js
    map_js_obj = {
        "korea": MAPDATA["korea"],
        "overseasMaps": MAPDATA["overseas"],
        "places": [booking_fields(p) for p in PLACES],
        "springs": [booking_fields(s) for s in SPRINGS],
        "overseas": [booking_fields(o) for o in OVERSEAS],
        "trekking": [
            {"id": c["id"], "name": c["name"], "kind": "trek", "region": c["region"], "area": c["area"],
             "lat": c["lat"], "lng": c["lng"], "distance_km": c["distance_km"], "duration": c["duration"],
             "difficulty": c["difficulty"], "highlight": c["highlight"], "season": c["season"],
             "official_url": c["official_url"], "official_label": c.get("official_label", ""),
             "nearby_sauna": c.get("nearby_sauna", [])}
            for c in TREK_COURSES
        ],
        "camping": [
            {"id": c["id"], "name": c["name"], "kind": "camp", "ownership": c["ownership"], "region": c["region"],
             "area": c["area"], "lat": c["lat"], "lng": c["lng"], "camp_type": c["camp_type"],
             "highlight": c["highlight"], "official_url": c["official_url"], "booking_url": c["official_url"],
             "booking_type": "official", "booking_info": c["booking_info"], "official_label": c.get("official_label", ""),
             "nearby_sauna": c.get("nearby_sauna", [])}
            for c in CAMP_SITES
        ],
    }
    js = "window.LOYLY = " + json.dumps(map_js_obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + ";\n"
    (ASSETS / "js" / "map-data.js").write_text(js, encoding="utf-8")


# ------------------------------------------------------------------ ABOUT page
def build_about():
    title = f"소개 — 사우나 추천 · 프라이빗 사우나 지도 · 향기 연구 | {NAME_KO}"
    desc = (
        "더 로일리 사우나 가이드는 핀란드식 사우나와 프라이빗 사우나, 온천을 찾아 기록하는 사우나 저널입니다. "
        "글쓴이와 편집 원칙, 지도 등록·정보 수정·홍보·제휴 문의 방법을 안내합니다."
    )
    url = absurl("about/")
    about_ld = {
        "@context": "https://schema.org",
        "@type": "AboutPage",
        "name": title,
        "description": desc,
        "url": url,
        "inLanguage": "ko-KR",
        "mainEntity": jsonld_org(),
    }
    h = head(title=title, desc=desc, canonical=url, prefix="../", og_image="assets/images/og/og-default.jpg",
             jsonld=[about_ld, jsonld_org()],
             keywords="더 로일리 사우나 가이드 소개, 더 뢰일리 사우나 가이드 소개, 로일리 클럽, 뢰일리 클럽, 뢰일리클럽, 로일리, 뢰일리, LÖYLY, 사우나 저널, 프라이빗 사우나, 핀란드식 사우나, 온천, 입점, 홍보 문의, 지도 등록, 제휴, FEI, 썬베어")

    body = f"""
<section class="page-head page-head--about">
  <div class="grid-bg" aria-hidden="true"></div>
  <span class="reg reg--tl" aria-hidden="true"></span>
  <span class="reg reg--tr" aria-hidden="true"></span>
  <div class="wrap">
    <p class="kicker kicker--light"><span class="rule"></span>ABOUT · 더 로일리 사우나 가이드 · SAUNA &amp; SCENT RESEARCH</p>
    <h1 class="page-mega"><span class="heavy">ABOUT LÖYLY</span><span class="thin">SAUNA × SCENT GUIDE</span></h1>
    <p class="page-ko">사우나와 온천을 찾아 기록하는 저널</p>
    <p class="lede">더 로일리 사우나 가이드는 프라이빗 사우나와 핀란드식 사우나, 온천을 직접 찾아 기록하는 <strong>사우나 저널</strong>이자 <strong>사우나 지도</strong>입니다.
      지도에 실린 시설은 각 시설의 공식·네이버 예약 페이지로 연결하고, 사우나·숲의 향은 <strong>향기 원소표</strong>로 정리했습니다.
      시설 정보를 고치거나 지도에 올리고 싶다면 <a href="#partnership">입점·홍보 안내</a>를 봐 주세요.</p>
  </div>
</section>

<div class="about-body">
  <div class="wrap">

    <section class="about-grid" aria-labelledby="about-what">
      <div class="side"><p class="eyebrow">01 · Journal</p><h2 id="about-what">더 로일리 사우나 가이드는</h2></div>
      <div class="about-prose">
        <p>‘뢰일리(löyly)’는 핀란드어로 사우나 돌에 물을 부을 때 피어오르는 증기, 곧 사우나가 내는 목소리입니다. ‘로일리’로 읽기도 합니다.
          더 로일리 사우나 가이드는 그 증기를 따라 세계의 사우나와 온천을 찾아가, 공간의 빛과 어둠, 물의 온도, 나무와 돌의 냄새를 에세이로 기록합니다.</p>
        <p>저널은 매일 오전 9시와 오후 5시에 새 편이 두 편씩 올라옵니다. 헬싱키의 뢰일리와 솜파사우나, 나가노의 호숫가 사우나, 규슈의 온천, 스웨덴 설원의 사우나, 알프스의 돌 목욕탕, 부다페스트의 온천, 아이슬란드의 우유빛 물까지 —
          앞으로도 한 편씩 이어 갑니다.</p>
        <p><strong>사우나 지도</strong>에는 국내 프라이빗 사우나·핀란드식 사우나 {len(KR_SAUNAS)}곳, 자연휴양림·치유의 숲 {len(KR_FORESTS)}곳, 온천 {len(KR_ONSEN_ALL)}곳, 스파 호텔 {len(KR_HOTELS)}곳과 해외 5개국 {OV_TOTAL}곳, 모두 {ALL_TOTAL}곳을 담았습니다.
          핀란드식 사우나 문화를 우리나라에 함께 전하고, 좋은 사우나와 온천을 찾는 사람에게 정확한 길잡이가 되고자 합니다.</p>
        <p><strong>향기 연구</strong>는 <a href="../#scent-table" style="border-bottom:1px solid var(--line2)">LÖYLY SCENT TABLE</a>로 이어집니다.
          사우나·온천·숲에서 맡는 향기 요소를 원천과 휘발성 성분, 휘발 단계로 정리한 열린 분류표이며, 데이터는 CC BY 4.0으로 공개합니다.</p>
      </div>
    </section>

    <section class="about-grid" aria-labelledby="about-who">
      <div class="side"><p class="eyebrow">02 · Author</p><h2 id="about-who">썬베어 · FEI</h2></div>
      <div class="about-prose">
        <p>모든 저널의 글쓴이는 <strong>Formula for Environmental Intelligence (FEI) · 썬베어</strong>입니다.
          FEI는 자연환경과 사람의 회복을 연구하는 사람들의 모임이고, 썬베어(태양곰)는 그 안에서 이 저널을 쓰고 운영하는 필명입니다.</p>
        <p>산림과 자연환경, 숲이 사람에게 주는 회복의 경험을 오래 살펴온 시선으로 사우나와 온천을 봅니다.
          사우나를 단순한 시설이 아니라, 물과 불과 돌과 숲이 사람 사이에 놓이는 장소로 읽습니다.</p>
        <ul>
          <li><b>저널</b> — 세계의 사우나·온천을 직접 찾아 쓰는 에세이. 매일 오전 9시·오후 5시, 하루 2편.</li>
          <li><b>사우나 지도</b> — 국내 {KR_TOTAL}곳과 해외 {OV_TOTAL}곳의 위치·특징·길찾기 안내.</li>
          <li><b>운영</b> — Formula for Environmental Intelligence (FEI) · 썬베어.</li>
        </ul>
      </div>
    </section>

    <section class="about-grid" aria-labelledby="about-rules">
      <div class="side"><p class="eyebrow">03 · Editorial</p><h2 id="about-rules">편집 원칙</h2></div>
      <div class="about-prose">
        <ul>
          <li><b>직접 확인한 것을 씁니다.</b> 시설의 정보는 공식 안내와 공개 자료를 바탕으로 정리하고, 확인되지 않은 내용은 ‘확인 전’으로 둡니다.</li>
          <li><b>사진의 출처를 밝힙니다.</b> 모든 사진은 캡션에 촬영자와 라이선스를 적습니다. 위키미디어 공용의 자유 이용 라이선스 자료와 각 시설의 공식 안내·보도자료를 이용합니다.</li>
          <li><b>예약은 시설 공식 페이지로 잇습니다.</b> 더 로일리 사우나 가이드는 사우나·온천·호텔·자연휴양림을 소개하는 웹 저널입니다. 지도에서 카카오맵·구글맵 길찾기와 시설의 공식·네이버 예약 페이지로 연결하며, 예약을 대신 받지는 않습니다.</li>
          <li><b>광고와 콘텐츠를 구분합니다.</b> 제휴로 발행하는 글에는 ‘스폰서 저널’임을 본문에 표시하며, 편집 내용은 광고주가 아닌 더 로일리 사우나 가이드가 정합니다.</li>
        </ul>
      </div>
    </section>

    <section class="about-grid" id="partnership" aria-labelledby="about-partner">
      <div class="side"><p class="eyebrow">04 · Partnership</p><h2 id="about-partner">입점 · 홍보 문의</h2></div>
      <div class="about-prose">
        <p>사우나·온천·휴양림·스파 호텔을 운영하거나 브랜드를 알리고 싶다면 아래 메일로 연락 주세요.
          지도 등록과 정보 수정은 무료이고, 취재·홍보는 내용을 보고 가능한지 회신드립니다.</p>
        <div class="collab-list">
          <div class="collab">
            <span class="no">01</span>
            <h3>지도 등록 · 정보 수정</h3>
            <p>지도에 없는 사우나·온천·휴양림이나, 바뀐 영업시간·휴무·요금·예약 링크가 있으면 메일로 알려 주세요. 확인한 뒤 지도와 시설 정보에 반영합니다. 비용은 없습니다.</p>
          </div>
          <div class="collab">
            <span class="no">02</span>
            <h3>콘텐츠 · 홍보</h3>
            <p>새로 문을 연 공간 소개, 취재·저널 게재, 지도 상단 노출 같은 홍보 협업은 메일로 내용과 일정을 보내 주시면 검토 후 회신드립니다. 제휴로 올린 글에는 ‘스폰서’ 표시를 붙입니다.</p>
          </div>
          <div class="collab">
            <span class="no">03</span>
            <h3>네이버 예약 · 공식 예약 페이지</h3>
            <p>지도에서는 각 시설의 네이버 예약 또는 공식 예약 페이지로 바로 연결합니다. 예약 링크가 바뀌었거나 제휴 문의가 있으면 같은 메일로 보내 주세요.</p>
          </div>
        </div>
        <div class="partner-box">
          <div class="pk">Partnership Contact · 입점 · 홍보 문의</div>
          <div class="pm"><a href="mailto:{PARTNER_EMAIL}?subject=%EC%9E%85%EC%A0%90%20%ED%99%8D%EB%B3%B4%20%EB%AC%B8%EC%9D%98">{PARTNER_EMAIL}</a></div>
          <p>제목에 ‘지도 등록’, ‘지도 수정’, ‘홍보 문의’처럼 적어 보내 주시면 구분이 쉽습니다. 영업일 기준 2~3일 안에 회신드립니다.</p>
          <p class="note">사실과 다른 내용이나 방문객에게 오해를 줄 표현은 싣지 않습니다.</p>
        </div>
      </div>
    </section>

    <section class="about-grid" aria-labelledby="about-contact">
      <div class="side"><p class="eyebrow">05 · Contact</p><h2 id="about-contact">연락 · 저작권</h2></div>
      <div class="about-prose">
        <dl class="contact-dl">
          <dt>문의 이메일</dt><dd><a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a></dd>
          <dt>입점·홍보</dt><dd><a href="mailto:{PARTNER_EMAIL}">{PARTNER_EMAIL}</a> — <a href="#partnership">입점·홍보 안내 보기 ↑</a></dd>
          <dt>운영</dt><dd>{esc(AUTHOR)}</dd>
          <dt>개인정보 보호책임자</dt><dd>{esc(PRIVACY_OFFICER)} · <a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a></dd>
          <dt>법적 안내</dt><dd><a href="../privacy/">개인정보처리방침</a> · <a href="../terms/">이용약관</a></dd>
          <dt>구독</dt><dd><a href="../rss.xml">RSS 피드</a> · <a href="../sitemap.xml">사이트맵</a></dd>
        </dl>
        <p style="margin-top:18px;font-size:12.5px;color:var(--faint);line-height:1.8">© 2026 {NAME_KO} · {NAME_EN}. 이 사이트의 저널 글과 편집 디자인의 저작권은 {esc(AUTHOR)}에 있습니다.
          사진은 위키미디어 공용의 자유 이용 라이선스 자료와 각 시설의 공식 안내·보도자료이며, 출처와 라이선스는 각 사진 캡션에 표기했습니다. 인용할 때에는 출처와 링크를 함께 밝혀 주세요.</p>
      </div>
    </section>

  </div>
</div>
"""
    out = page_shell(prefix="../", active="about", head_html=h, body=body)
    (WEB / "about").mkdir(parents=True, exist_ok=True)
    (WEB / "about" / "index.html").write_text(out, encoding="utf-8")


# ------------------------------------------------------------------ GUIDE pages
BLEND_W = {"top": 1.5, "heart": 1.2, "base": 0.8, "earth": 0.5}
STAGE_KEYS = [s["key"] for s in SCENT["stages"]]
SCENT_BY_ID = {e["id"]: e for e in SCENT_ELEMENTS}
STAGE_SHORT = {"top": "첫 향", "heart": "몸통 향", "base": "잔향", "earth": "대지·연기"}
STAGE_COLOR = {"top": "var(--teal)", "heart": "var(--moss)", "base": "var(--amber)", "earth": "var(--ember)"}
STAGE_INK = {"top": "#1E7D75", "heart": "#3F7A2B", "base": "#94621B", "earth": "#A94E12"}
STAGE_HEADING = {
    "top": "가장 먼저, 가장 밝게",
    "heart": "방의 성격을 정하는 가운데",
    "base": "오래 남는 바닥",
    "earth": "미량으로 기억을 정하는 결",
}


def blend_pct(ids):
    counts = {k: 0 for k in STAGE_KEYS}
    for i in ids:
        e = SCENT_BY_ID.get(i)
        if e:
            counts[e["stage"]] += 1
    scores = {k: counts[k] * BLEND_W[k] for k in STAGE_KEYS}
    tot = sum(scores.values())
    if tot <= 0:
        return {k: 0 for k in STAGE_KEYS}
    raw = {k: scores[k] / tot * 100 for k in STAGE_KEYS}
    floors = {k: int(raw[k]) for k in STAGE_KEYS}
    order = sorted(STAGE_KEYS, key=lambda k: raw[k] - floors[k], reverse=True)
    for i in range(100 - sum(floors.values())):
        floors[order[i % len(order)]] += 1
    return floors


def blend_alloc(pct, units):
    raw = {k: pct[k] / 100 * units for k in STAGE_KEYS}
    floors = {k: int(raw[k]) for k in STAGE_KEYS}
    order = sorted(STAGE_KEYS, key=lambda k: raw[k] - floors[k], reverse=True)
    for i in range(units - sum(floors.values())):
        floors[order[i % len(order)]] += 1
    return floors


def _fmt_alloc(alloc, suffix, div=1):
    parts = []
    for k in STAGE_KEYS:
        v = alloc[k] / div if div != 1 else alloc[k]
        if v:
            s = f"{v:g}" if div != 1 else f"{int(v)}"
            parts.append(f"{STAGE_SHORT[k]} {s}{suffix}")
    return " · ".join(parts) if parts else "—"


def blend_direction(pct):
    if pct["earth"] >= 18:
        return "대지·연기 중심 — 저녁 휴식의 사우나 로일리와 겨울 디퓨저"
    if pct["top"] >= 45:
        return "청량·시트러스 중심 — 모닝 로일리, 냉수욕 전 아로마"
    if pct["base"] >= 40:
        return "잔향·목향 중심 — 개인 향수와 침실 디퓨저"
    if pct["heart"] >= 45:
        return "허브·꽃 중심 — 저온 사우나와 휴게 라운지"
    return "균형형 — 사우나 로일리와 디퓨저 모두 무난"


def blend_texts(ids):
    """JS 블렌더와 같은 규칙으로 계산한 결과 (초기 상태·정적 레시피 공용)."""
    pct = blend_pct(ids)
    return {
        "pct": pct,
        "direction": blend_direction(pct),
        "sauna": _fmt_alloc(blend_alloc(pct, 4), "방울"),
        "diffuser": _fmt_alloc(blend_alloc(pct, 20), "mL", div=2),
        "perfume": _fmt_alloc(blend_alloc(pct, 40), "mL", div=2),
    }


def private_sauna_groups():
    """지도 데이터(places.json)의 예약 방식·수용 인원 필드로 프라이빗 후보를 추린다."""
    saunas = [p for p in PLACES if p["cat"] == "sauna"]
    used = set()
    single, team, room = [], [], []
    for p in saunas:
        if "1인" in (p.get("catLabel") or ""):
            single.append(p); used.add(p["id"])
    for p in saunas:
        if p["id"] in used:
            continue
        cap = p.get("cap") or ""
        lab = p.get("catLabel") or ""
        if "욕실" in lab or "욕실" in cap:
            room.append(p); used.add(p["id"])
        elif p.get("unit") == "1팀" or "1팀" in cap:
            team.append(p); used.add(p["id"])
    for p in saunas:
        if p["id"] in used:
            continue
        cap = p.get("cap") or ""
        lab = p.get("catLabel") or ""
        if any(k in cap for k in ("룸", "타임")) or any(k in lab for k in ("룸", "타임", "대여")):
            room.append(p); used.add(p["id"])
    others = [p for p in saunas if p["id"] not in used]
    rental_ov = [o for o in OVERSEAS if o.get("kind") == "sauna" and "대여" in (o.get("feature", "") + o.get("note", ""))]
    return single, team, room, others, rental_ov


def _cand_card(p, accent: str, prefix: str) -> str:
    fm = {f.get("k"): f.get("v") for f in (p.get("facts") or [])}
    meta = [f'<span>요금 · {esc(price_line(p))}</span>']
    for k in ("뢰일리", "방식", "예약", "운영", "휴무", "입장"):
        if fm.get(k):
            meta.append(f'<span>{esc(k)} · {esc(fm[k])}</span>')
        if len(meta) >= 4:
            break
    cap = f'<p class="cap">수용 · {esc(p.get("cap", ""))}</p>' if p.get("cap") else ""
    why = f'<p>{esc(p.get("why", ""))}</p>' if p.get("why") else ""
    return (
        f'<article class="cand" style="--c:{accent}">'
        f'<div class="cand-top"><h4>{esc(p["name"])}</h4><span class="tag">{esc(p.get("catLabel") or CAT_LABEL[p["cat"]])}</span>'
        f'<span class="loc">{esc(p["region"])} · {esc(p["area"])}</span></div>'
        f'{cap}{why}'
        f'<div class="meta">{"".join(meta)}</div>'
        f'<div class="go"><a href="{prefix}map/#place-{p["id"]}">사우나 지도에서 위치 보기 <span aria-hidden="true">→</span></a></div>'
        f'</article>'
    )


def _ov_rental_card(o, accent: str, prefix: str) -> str:
    meta = []
    if o.get("fee"):
        meta.append(f'<span>요금 · {esc(o["fee"])}</span>')
    if o.get("hours"):
        meta.append(f'<span>시간 · {esc(o["hours"])}</span>')
    if o.get("src"):
        meta.append(f'<span>출처 · {esc(o["src"])}</span>')
    return (
        f'<article class="cand" style="--c:{accent}">'
        f'<div class="cand-top"><h4>{esc(o["name"])}</h4><span class="tag">{esc(OV_KIND.get(o.get("kind"), "사우나"))} · 대여</span>'
        f'<span class="loc">{esc(o.get("region", ""))} · {esc(o.get("area", ""))}</span></div>'
        f'<p>{esc(o.get("feature", ""))}</p>'
        f'<div class="meta">{"".join(meta)}</div>'
        f'<div class="go"><a href="{prefix}map/#place-{o["id"]}">사우나 지도에서 위치 보기 <span aria-hidden="true">→</span></a></div>'
        f'</article>'
    )


def build_guide_private_sauna():
    prefix = "../../"
    url = absurl("guide/private-sauna/")
    title = "사우나 추천 · 개인 사우나 · 프라이빗 사우나 고르는 법 — 5가지 기준과 체크리스트 | 더 로일리 사우나 가이드"
    single, team, room, others, rental_ov = private_sauna_groups()
    cand_total = len(single) + len(team) + len(room) + len(rental_ov)
    desc = (
        "사우나 추천을 찾을 때 먼저 보는 다섯 기준(열·습도·물·향·건축 비례)과 개인 사우나·프라이빗 사우나 선택 체크리스트, "
        f"지도 데이터에서 고른 1인·1팀 대관·룸 예약 후보 {cand_total}곳과 자주 묻는 질문을 정리한 더 로일리 사우나 가이드."
    )

    criteria = [
        ("열", "사우나실의 온도와 돌의 방식", "사우나실의 온도와 스토브의 방식. 전기인지 장작인지, 벤치가 몇 단인지에 따라 몸에 닿는 열의 결이 달라집니다. 같은 온도라도 높은 벤치일수록 뜨겁고 건조하게 느껴집니다.", "확인 포인트 — 온도 숫자보다 스토브 방식(전기·장작)과 벤치 높이"),
        ("습도", "건식 · 습식, 그리고 뢰일리의 빈도", "건식과 습식, 그리고 뢰일리(물 붓기)의 빈도. 돌에 물을 부을 때 피어오르는 증기가 방의 성격을 정합니다. 환기가 잦은 곳은 증기가 오래 머물지 않고, 습식 사우나는 처음부터 공기가 무겁습니다.", "확인 포인트 — 물을 붓는 방식과 환기 주기"),
        ("물", "냉수욕의 온도와 외기 공간", "냉수욕의 온도와 외기(야외) 공간의 유무. 사우나의 만족도는 다음에 들어가는 찬물에서 크게 갈립니다. 14℃ 콜드샤워처럼 온도를 밝혀 둔 곳이면 기대를 맞출 수 있습니다.", "확인 포인트 — 냉수욕 온도, 외기욕·수질 안내"),
        ("향", "연기, 편백, 비흐타, 스팀", "장작 연기, 편백과 삼나무 벤치, 자작나무·노간주 비흐타, 유칼립투스 스팀. 공간을 채운 향은 사우나의 기억을 오래 남깁니다. 더 로일리 사우나 가이드의 향기 원소표(사우나 오일 24종)와 견주어 보면 취향을 좁히기 쉽습니다.", "확인 포인트 — 비흐타 제공 여부와 자체 향 사용 가능 여부"),
        ("건축 비례", "방의 크기, 천장, 빛, 동선", "방의 크기와 수용 인원, 천장 높이, 빛이 드는 창, 사우나 밖 휴게실과 외기 공간의 동선. 사람이 적어도 비례가 좋은 방은 답답하지 않습니다. 독채·대관이면 이 비례를 온전히 혼자 쓰게 됩니다.", "확인 포인트 — 수용 인원, 휴게·야외 공간, 예약 단위"),
    ]
    crit_html = []
    for i, (lab, ttl, cbody, tip) in enumerate(criteria):
        crit_html.append(
            f'<article class="crit">'
            f'<div class="no">기준 {i + 1:02d} · {esc(lab)}</div>'
            f'<h3>{esc(ttl)}</h3>'
            f'<p>{esc(cbody)}</p>'
            f'<p class="tip"><b>{esc(tip.split(" — ")[0])}</b> — {esc(tip.split(" — ")[1])}</p>'
            f'</article>'
        )
    crit_html.append(
        '<article class="crit crit--cta">'
        '<div class="no">NEXT · 지도</div>'
        '<h3>기준을 알았다면, 이제 지도에서 고르세요</h3>'
        f'<p>6개국 {ALL_TOTAL}곳 사우나 지도에서 프라이빗 사우나 {len(KR_SAUNAS)}곳과 온천·자연휴양림을 분류별로 골라 볼 수 있습니다.</p>'
        f'<a class="btn btn--white btn--sm" href="{prefix}map/">사우나 지도 열기 <span class="arr" aria-hidden="true">→</span></a>'
        '</article>'
    )

    checklist = [
        ("대관 방식", "1인 전용인지, 1팀(2~6인) 단독인지, 방 하나를 시간 단위로 빌리는 것인지 먼저 확인합니다. 1인 전용 룸은 둘이 함께 가면 방을 두 개 예약해야 하는 곳이 많습니다."),
        ("독채·독립 공간", "사우나실뿐 아니라 샤워·탈의·화장실·휴게 공간이 모두 그 방 안에 있는지 봅니다. 건물 전체나 별동을 쓰는 독채형은 다른 손님과 동선이 겹치지 않습니다."),
        ("예약제·타임제", "100% 예약제인지, 회차가 몇 분인지(60·90·120·180분 등), 취소·환불 규정이 어떻게 되는지 확인합니다. 타임제는 다음 손님을 위해 종료 시간이 엄격한 경우가 있습니다."),
        ("향기·뢰일리(로일리)", "사우나 돌에 물을 부어 증기를 내는 뢰일리가 가능한지, 자체 향을 쓸 수 있는지, 솔가지 비흐타나 에센셜 오일을 제공하는지 확인합니다. 사우나 지도 카드에는 '뢰일리 가능/확인 전'으로 표시해 두었습니다."),
        ("수질·냉수욕·외기욕", "냉수욕 온도와 외기 공간 유무, 물의 성격이나 수질 안내가 되어 있는지 봅니다. 야외 탕이나 콜드샤워가 있으면 겨울철에도 만족도가 크게 달라집니다."),
        ("복장·비품·휴게", "가운·수건·사우나 모자·배스솔트가 갖춰져 있는지, 수영복이 필요한지, 휴게 공간과 주차가 있는지 확인합니다."),
    ]
    check_html = []
    colors = ["var(--ember)", "var(--teal)", "var(--moss)", "var(--amber)"]
    for i, (chk_head, chk_body) in enumerate(checklist):
        check_html.append(
            f'<li style="--c:{colors[i % 4]}"><span class="box" aria-hidden="true">✓</span>'
            f'<h3>{esc(chk_head)}</h3><p>{esc(chk_body)}</p></li>'
        )
    asks = [
        "예약한 시간 동안 다른 손님과 공간을 나누나요?",
        "사우나·냉수욕·샤워·휴게가 모두 그 시간에 포함되나요?",
        "뢰일리(물 붓기)와 향을 직접 쓸 수 있나요?",
        "복장은 어떻게 되고, 무엇을 챙겨야 하나요?",
        "취소·환불 규정과 주차, 운영 시간을 알려 주세요.",
    ]
    asks_html = "".join(f"<li>{esc(a)}</li>" for a in asks)

    groups_html = []
    group_defs = [
        ("1인 전용 · 솔로 프라이빗 사우나", "'1인 프라이빗'으로 분류된 곳 — 한 사람이 룸 하나를 단독으로 쓰는 사우나입니다.", single, "var(--ember)"),
        ("한 팀 단독 대관 · 독채·독립형", "1팀 예약 — 한 팀이 사우나실이나 독채를 통째로 쓰는 곳입니다.", team, "var(--teal)"),
        ("룸·타임 단위 예약제 프라이빗", "방·욕실·타임 대여 — 시간 단위로 방을 빌려 쓰는 곳입니다.", room, "var(--moss)"),
    ]
    for gname, gnote, gitems, gcol in group_defs:
        cards = "".join(_cand_card(p, gcol, prefix) for p in gitems)
        groups_html.append(
            f'<div class="cand-group">'
            f'<div class="cand-head"><h3 style="--c:{gcol}">{esc(gname)} <em>{len(gitems)}곳</em></h3><p>{esc(gnote)}</p></div>'
            f'<div class="cand-grid">{cards}</div></div>'
        )
    if rental_ov:
        cards = "".join(_ov_rental_card(o, "var(--amber)", prefix) for o in rental_ov)
        groups_html.append(
            '<div class="cand-group">'
            f'<div class="cand-head"><h3 style="--c:var(--amber)">해외 사례 · 대여형 사우나 <em>{len(rental_ov)}곳</em></h3>'
            '<p>해외 사우나 중 사우나실을 시간 단위로 대여하는 곳입니다.</p></div>'
            f'<div class="cand-grid">{cards}</div></div>'
        )

    faq = [
        ("개인 사우나와 공용 사우나의 차이는 무엇인가요?",
         "공용 사우나는 여러 사람이 같은 사우나실과 탕을 함께 쓰는 방식이고, 개인 사우나는 예약한 한 사람 또는 한 팀이 그 시간 동안 공간을 단독으로 쓰는 방식입니다. 개인 사우나는 다시 1인 전용 룸, 1팀 단독 대관, 방·타임 단위 대여로 나뉩니다."),
        ("프라이빗 사우나는 어떻게 고르나요?",
         "대관 단위(1인 전용인지 1팀 단독인지), 공간이 독립되어 있는지, 예약제와 이용 시간, 냉수욕과 외기욕, 향과 뢰일리(물 붓기) 사용 가능 여부, 수질 안내를 차례로 확인합니다. 이 가이드의 다섯 기준과 체크리스트를 그대로 따라가도 좋습니다."),
        ("1인 프라이빗 사우나와 1팀 대관은 무엇이 다른가요?",
         "1인 전용 룸은 한 사람이 방 하나를 쓰는 방식이라, 둘이 함께 가면 방을 두 개 예약해야 하는 곳이 많습니다. 1팀 대관은 한 팀(보통 2~6인)이 사우나실이나 독채를 통째로 예약하는 방식입니다."),
        ("로일리(뢰일리)가 가능한지 미리 알 수 있나요?",
         "사우나 지도 카드의 '뢰일리' 항목에 '가능' 또는 '확인 전'으로 표시해 두었습니다. '가능'이어도 자체 향을 쓰는지, 솔가지 비흐타나 에센셜 오일을 제공하는지는 시설마다 다르므로 예약 전에 한 번 더 확인하는 것이 좋습니다."),
        ("프라이빗 사우나를 예약하기 전에 무엇을 물어야 하나요?",
         "예약한 시간에 다른 손님과 공간을 나누는지, 사우나·냉수욕·샤워·휴게가 모두 포함되는지, 뢰일리와 향을 직접 쓸 수 있는지, 복장과 준비물, 취소·환불 규정과 주차·운영 시간을 확인합니다."),
    ]
    faq_html = "".join(
        f'<div><span class="faq-i" aria-hidden="true">Q{i + 1:02d}</span><dt class="faq-q">{esc(q)}</dt><dd class="faq-a">{esc(a)}</dd></div>'
        for i, (q, a) in enumerate(faq)
    )

    rel = [
        ("MAP · 사우나 지도", f"6개국 {ALL_TOTAL}곳 사우나·온천 지도", f"프라이빗 사우나 {len(KR_SAUNAS)}곳을 포함한 국내 {KR_TOTAL}곳과 해외 5개국 {OV_TOTAL}곳. 핀을 누르면 시설 설명과 길찾기가 열립니다.", f"{prefix}map/"),
        ("GUIDE · 향 조합", "향 조합 · 향수 만들기 가이드", "사우나 오일 24종을 섞어 보는 인터랙티브 블렌더와 실전 레시피 6선, 집에서 향수 만들기 기초.", f"{prefix}guide/scent-blending/"),
        ("JOURNAL 08 · 핀란드", "헬싱키, 스스로 불을 지피는 사우나 — 솜파사우나", "불을 지피는 공동 사우나와 연기 사우나의 공기를 기록했습니다.", f"{prefix}journal/sompasauna/"),
        ("JOURNAL 02 · 일본", "나가노 노지리호, 물이 식는 계절의 사우나", "호숫가의 통나무 사우나 — The Sauna의 3~5호동 3시간 대여 사례가 담긴 저널입니다.", f"{prefix}journal/nojiri/"),
        ("JOURNAL 01 · 핀란드", "헬싱키, 발트해를 품은 사우나 — 뢰일리", "항구 끝 사우나에서 바다로 이어지는 동선, 핀란드 사우나의 기준이 된 공간.", f"{prefix}journal/loyly/"),
        ("JOURNAL 03 · 일본", "사가 다케오, 약초탕과 100도의 방 — 라칸노유", "100도에 가까운 사우나와 약초탕, 찬물이 이어지는 다케오의 기록.", f"{prefix}journal/ureshino/"),
    ]
    rel_html = "".join(
        f'<a class="rel-link" href="{href}"><span class="k">{esc(k)}</span><span class="t">{esc(t)}</span><span class="d">{esc(d)}</span></a>'
        for k, t, d, href in rel
    )

    webpage = {
        "@context": "https://schema.org", "@type": "WebPage", "@id": url, "url": url,
        "name": title, "description": desc, "inLanguage": "ko-KR",
        "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": f"{BASE}/"},
        "breadcrumb": {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{BASE}/"},
            {"@type": "ListItem", "position": 2, "name": "가이드", "item": f"{BASE}/#guides"},
            {"@type": "ListItem", "position": 3, "name": "사우나 추천 · 개인 사우나 · 프라이빗 사우나 가이드", "item": url},
        ]},
        "about": [{"@type": "Thing", "name": "사우나 추천"}, {"@type": "Thing", "name": "개인 사우나"}, {"@type": "Thing", "name": "프라이빗 사우나"}],
    }
    faqpage = {
        "@context": "https://schema.org", "@type": "FAQPage", "@id": url + "#faq",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq
        ],
    }
    item_entries = []
    pos = 0
    for p in single + team + room:
        pos += 1
        item_entries.append({
            "@type": "ListItem", "position": pos, "name": p["name"],
            "url": f"{BASE}/map/#place-{p['id']}",
            "description": f'{p.get("catLabel", "")} · {p["region"]} {p["area"]} · {p.get("cap", "")}',
        })
    for o in rental_ov:
        pos += 1
        item_entries.append({
            "@type": "ListItem", "position": pos, "name": o["name"],
            "url": f"{BASE}/map/#place-{o['id']}",
            "description": short_desc(o.get("feature", ""), 120),
        })
    itemlist = {
        "@context": "https://schema.org", "@type": "ItemList",
        "name": "프라이빗 사우나 · 개인 사우나 추천 후보",
        "description": f"더 로일리 사우나 가이드 사우나 지도 데이터에서 1인·1팀·룸·대여 예약이 확인되는 프라이빗 사우나 {cand_total}곳.",
        "numberOfItems": len(item_entries), "itemListOrder": "https://schema.org/ItemListUnordered",
        "itemListElement": item_entries,
    }
    h = head(
        title=title, desc=desc, canonical=url, prefix=prefix, og_image="assets/images/og/og-default.jpg",
        jsonld=[webpage, faqpage, itemlist],
        keywords="사우나 추천, 개인 사우나, 프라이빗 사우나, 1인 사우나, 독채 사우나, 대관 사우나, 프라이빗 사우나 추천, 더 로일리 사우나 가이드, 더 뢰일리 사우나 가이드, 로일리 클럽, 뢰일리 클럽, 뢰일리클럽, 로일리클럽, 뢰일리, 로일리, LÖYLY, 사우나 고르는 법, 사우나 체크리스트, 핀란드식 사우나",
    )

    body = f"""
<section class="page-head page-head--guide">
  <div class="grid-bg" aria-hidden="true"></div>
  <span class="reg reg--tl" aria-hidden="true"></span>
  <span class="reg reg--tr" aria-hidden="true"></span>
  <div class="wrap">
    <nav class="crumbs" aria-label="현재 위치">
      <a href="{prefix}">홈</a><span class="sep">/</span>
      <a href="{prefix}#guides">가이드</a><span class="sep">/</span>
      <span class="now">사우나 추천 · 프라이빗 사우나</span>
    </nav>
    <p class="kicker kicker--light"><span class="rule"></span>GUIDE 01 · SAUNA RECOMMENDATION · 사우나 추천</p>
    <h1 class="page-mega"><span class="heavy">PRIVATE SAUNA</span><span class="thin">HOW TO CHOOSE ONE</span></h1>
    <p class="page-ko">사우나 추천 · 개인 사우나 · 프라이빗 사우나 가이드</p>
    <p class="lede">사우나 추천을 검색할 때 늘 같은 질문이 남습니다 — 어디가 나에게 맞는 사우나일까.
      더 로일리 사우나 가이드(로일리 클럽)가 전국·해외 {ALL_TOTAL}곳을 지도에 담으며 쌓은 기준을 한 장에 정리했습니다.
      <strong>열·습도·물·향·건축 비례</strong> 다섯 가지 기준, <strong>개인 사우나·프라이빗 사우나</strong>를 고르는 체크리스트,
      그리고 지도 데이터에서 실제로 단독 대관·예약제가 확인되는 후보를 모았습니다.</p>
    <div class="hero-cta">
      <a class="btn btn--ember" href="{prefix}map/">사우나 지도 보기 <span class="arr" aria-hidden="true">→</span></a>
      <a class="btn btn--outline-light" href="{prefix}guide/scent-blending/">향 조합 가이드 <span class="arr" aria-hidden="true">→</span></a>
    </div>
  </div>
</section>

<div class="gd-body">
  <div class="wrap">

    {disclosure_bar("guide:private-sauna")}

    <section class="gd-sec" aria-labelledby="gd-crit">
      <div class="gd-head">
        <p class="eyebrow">01 · FIVE CRITERIA <span class="ko">다섯 가지 기준</span></p>
        <h2 id="gd-crit">사우나 추천, 다섯 가지 기준</h2>
        <p>사우나는 온도 숫자 하나로 고를 수 없습니다. 같은 90℃라도 벤치 높이와 습도, 물의 온도, 공기에 남는 향에 따라 전혀 다른 방이 됩니다.
          더 로일리 사우나 가이드가 시설을 기록할 때 먼저 보는 다섯 가지 기준입니다.</p>
      </div>
      <div class="crit-grid">{''.join(crit_html)}</div>
    </section>

    {ad_slot("guide")}

  </div>

  <section class="gd-dark" aria-labelledby="gd-check">
    <div class="grid-bg grid-bg--faint" aria-hidden="true"></div>
    <div class="wrap">
      <div class="gd-head">
        <p class="eyebrow eyebrow--light">02 · CHECKLIST <span class="ko">선택 체크리스트</span></p>
        <h2 id="gd-check">개인 사우나 · 프라이빗 사우나 체크리스트</h2>
        <p>개인 사우나와 프라이빗 사우나는 말이 비슷해도 예약 방식이 다릅니다. 한 사람이 룸 하나를 쓰는 곳, 한 팀이 사우나실이나 독채를 통째로 쓰는 곳,
          방·타임 단위로 대여하는 곳으로 나뉩니다. 예약 전에 아래 여섯 가지를 확인하세요.</p>
      </div>
      <ul class="gck">{''.join(check_html)}</ul>
      <div class="gask">
        <div class="gask-k">ASK BEFORE YOU BOOK · 예약 전에 묻는 다섯 문장</div>
        <ol>{asks_html}</ol>
      </div>
    </div>
  </section>

  <div class="wrap">
    <section class="gd-sec" aria-labelledby="gd-cand">
      <div class="gd-head">
        <p class="eyebrow">03 · CURATED FROM THE MAP <span class="ko">지도 데이터 후보</span></p>
        <h2 id="gd-cand">지도에서 고른 프라이빗 사우나 후보</h2>
        <p>더 로일리 사우나 가이드 사우나 지도에 담긴 국내 사우나 {len(KR_SAUNAS)}곳과 해외 사우나 {len([o for o in OVERSEAS if o.get("kind") == "sauna"])}곳의 공개 데이터에서,
          예약 방식과 수용 인원 필드에 '1인', '1팀', '룸·타임·욕실 대여'가 확인되는 곳을 골랐습니다. 없는 사실은 채우지 않았습니다.
          요금·운영 시간은 바뀔 수 있으니 방문 전에 시설 공식 안내를 확인하세요.</p>
      </div>
      {''.join(groups_html)}
      <p class="gd-foot">※ 위 목록은 지도 데이터 필드에 따라 기계적으로 추린 후보({cand_total}곳)이며, 요금·복장·운영 정보는 지도 카드와 같은 공개 자료 기준입니다.
        유료 추천이나 협찬은 포함하지 않았습니다. 방문 전 시설 공식 안내로 다시 확인해 주세요.
        지도에서 전체 {ALL_TOTAL}곳을 보려면 <a href="{prefix}map/">사우나 지도</a>로 이동합니다.</p>
    </section>

    {ad_slot("guide")}
    {affiliate_box("guide:private-sauna")}

    <section class="gd-sec" aria-labelledby="gd-faq">
      <div class="gd-head">
        <p class="eyebrow">04 · FAQ <span class="ko">자주 묻는 질문</span></p>
        <h2 id="gd-faq">개인 사우나 · 프라이빗 사우나 자주 묻는 질문</h2>
      </div>
      <dl class="faq-dl">{faq_html}</dl>
    </section>

    <section class="gd-sec" aria-labelledby="gd-rel">
      <div class="gd-head">
        <p class="eyebrow">05 · KEEP READING <span class="ko">이어서 읽기</span></p>
        <h2 id="gd-rel">이어서 읽을 글</h2>
      </div>
      <div class="rel-links">{rel_html}</div>
    </section>
  </div>
</div>
{comments_section(prefix, "guide/private-sauna", "사우나 추천 · 개인 사우나 · 프라이빗 사우나 가이드")}
"""
    out = page_shell(prefix=prefix, active="guide", head_html=h, body=body, extra_scripts=comments_script(prefix), body_attrs='data-page="guide-sauna"')
    d = WEB / "guide" / "private-sauna"
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(out, encoding="utf-8")


# ------------------------------------------------------------------ 지역별 사우나 추천 페이지
# 지도 데이터(PLACES)에서 지역(area 첫 토큰)별로 사우나·온천·스파 호텔을 모아
# guide/<slug>-sauna/ 페이지를 자동 생성한다. 시설 2곳 미만 지역은 만들지 않는다.
REGION_PAGE_DEFS = [
    ("seoul", "서울", "SEOUL"),
    ("gyeonggi", "경기", "GYEONGGI"),
    ("gangwon", "강원", "GANGWON"),
    ("jeju", "제주", "JEJU"),
    ("busan", "부산", "BUSAN"),
    ("incheon", "인천", "INCHEON"),
    ("chungnam", "충남", "CHUNGNAM"),
    ("chungbuk", "충북", "CHUNGBUK"),
    ("gyeongnam", "경남", "GYEONGNAM"),
    ("gyeongbuk", "경북", "GYEONGBUK"),
    ("jeonnam", "전남", "JEONNAM"),
    ("jeonbuk", "전북", "JEONBUK"),
    ("daejeon", "대전", "DAEJEON"),
    ("daegu", "대구", "DAEGU"),
    ("gwangju", "광주", "GWANGJU"),
    ("ulsan", "울산", "ULSAN"),
    ("sejong", "세종", "SEJONG"),
]
REGION_CATS = ("sauna", "onsen", "hotel")

# 한국 지도 지역 클릭 선택: 시·도 타일 지도(위치·크기를 단순화한 도식)에서
# 지역을 누르면 지도 페이지 목록·핀이 해당 지역 시설만으로 필터링된다.
# (slug, 지역명, x, y, w, h) — viewBox 0 0 320 360
KR_REGION_TILES = [
    ("gyeonggi", "경기", 72, 16, 102, 62),
    ("gangwon", "강원", 182, 16, 112, 92),
    ("incheon", "인천", 34, 86, 56, 44),
    ("seoul", "서울", 98, 86, 52, 44),
    ("chungnam", "충남", 34, 138, 76, 58),
    ("chungbuk", "충북", 118, 138, 62, 58),
    ("gyeongbuk", "경북", 188, 116, 106, 80),
    ("jeonbuk", "전북", 34, 204, 66, 52),
    ("daejeon", "대전", 108, 204, 42, 38),
    ("gyeongnam", "경남", 158, 204, 78, 62),
    ("busan", "부산", 244, 204, 50, 44),
    ("jeonnam", "전남", 34, 264, 88, 50),
    ("jeju", "제주", 34, 322, 78, 30),
]


def kr_region_counts() -> dict:
    """국내 전 시설(사우나·휴양림·온천·호텔+온천지구)의 시·도별 수."""
    counts = {}
    for e in list(PLACES) + list(SPRINGS):
        name = ((e.get("area") or "").split() or [""])[0]
        if name:
            counts[name] = counts.get(name, 0) + 1
    return counts


def kr_region_picker_html() -> str:
    counts = kr_region_counts()
    page_slugs = {slug for slug, _n, _e, _i in region_pages()}
    tiles = []
    for slug, name, x, y, w, h in KR_REGION_TILES:
        n = counts.get(name, 0)
        tiles.append(
            f'<g class="kr-tile" data-kr-region="{slug}" tabindex="0" role="button" '
            f'aria-pressed="false" aria-label="{name} {n}곳만 보기">'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}"></rect>'
            f'<text class="kr-tile-name" x="{x + w / 2:g}" y="{y + h / 2 - 2:g}">{name}</text>'
            f'<text class="kr-tile-n" x="{x + w / 2:g}" y="{y + h / 2 + 15:g}">{n}곳</text></g>'
        )
    return f"""
      <div class="kr-picker" id="krRegionPicker" data-page-slugs="{','.join(sorted(page_slugs))}">
        <div class="kr-picker-map">
          <p class="kr-picker-k">REGION · 지역으로 고르기</p>
          <svg class="kr-tilemap" viewBox="0 0 320 360" role="group" aria-label="한국 지역 지도 — 지역을 눌러 해당 지역 시설만 보기">
            {''.join(tiles)}
          </svg>
          <div class="kr-picker-bar">
            <p class="kr-picker-note" id="krRegionStatus" role="status" aria-live="polite">전국 {KR_TOTAL}곳을 표시하고 있습니다.</p>
            <a class="kr-region-page" id="krRegionPageLink" href="#" hidden></a>
            <button type="button" class="kr-reset is-on" data-kr-region="all" aria-pressed="true">전국으로 돌아가기</button>
          </div>
          <p class="kr-picker-note">지역을 누르면 아래 지도와 목록이 그 지역 시설만으로 바뀝니다. 같은 지역을 다시 누르면 전국으로 돌아갑니다.</p>
        </div>
      </div>
"""


def region_pages() -> list:
    """시설 2곳 이상인 지역만 (slug, 지역명, 영문명, 시설 목록) 으로 돌려준다."""
    out = []
    for slug, name, en in REGION_PAGE_DEFS:
        items = [p for p in PLACES
                 if p.get("cat") in REGION_CATS
                 and (p.get("area") or "").split()[:1] == [name]]
        if len(items) < 2:
            continue
        items.sort(key=lambda p: (REGION_CATS.index(p["cat"]), p["name"]))
        out.append((slug, name, en, items))
    return out


def region_links_html(prefix: str) -> str:
    """홈·가이드에서 지역 페이지로 가는 링크 모음."""
    links = "".join(
        f'<a class="rg-link" href="{prefix}guide/{slug}-sauna/">'
        f'{esc(name)} 프라이빗 사우나 <em>{len(items)}곳</em></a>'
        for slug, name, _en, items in region_pages()
    )
    return (
        '<nav class="rg-links" aria-label="지역별 사우나 추천">'
        '<span class="rg-links-k">지역별 사우나 추천</span>'
        f'{links}</nav>'
    )


def _region_card(p, prefix: str) -> str:
    bf = booking_fields(p)
    burl = bf["booking_url"]
    img = ""
    if p.get("img"):
        cap = f'<figcaption>{esc(p["imgSrc"])}</figcaption>' if p.get("imgSrc") else ""
        img = (f'<figure class="rg-media"><img src="{prefix}assets/{attr(p["img"])}" '
               f'alt="{attr(p.get("imgAlt") or p["name"])}" loading="lazy" decoding="async" '
               f'width="800" height="600">{cap}</figure>')
    fm = {f.get("k"): f.get("v") for f in (p.get("facts") or [])}
    meta = [f'<span>요금 · {esc(price_line(p))}</span>']
    for k in ("뢰일리", "방식", "예약", "운영", "휴무", "입장"):
        if fm.get(k):
            meta.append(f'<span>{esc(k)} · {esc(fm[k])}</span>')
        if len(meta) >= 4:
            break
    cap = f'<p class="cap">수용 · {esc(p.get("cap", ""))}</p>' if p.get("cap") else ""
    why = f'<p>{esc(p.get("why", ""))}</p>' if p.get("why") else ""
    book = ""
    if burl:
        book = (f'<a href="{attr(burl)}" target="_blank" rel="noopener">'
                f'{esc(booking_label(p))}</a>')
    return (
        f'<article class="cand rg-card">'
        f'{img}'
        f'<div class="cand-top"><h3>{esc(p["name"])}</h3>'
        f'<span class="tag">{esc(p.get("catLabel") or CAT_LABEL[p["cat"]])}</span>'
        f'<span class="loc">{esc(p["area"])}</span></div>'
        f'{cap}{why}'
        f'<div class="meta">{"".join(meta)}</div>'
        f'<div class="go rg-go">{book}'
        f'<a href="{prefix}map/?place={attr(p["id"])}">사우나 지도에서 위치 보기 <span aria-hidden="true">→</span></a></div>'
        f'</article>'
    )


def build_region_pages():
    prefix = "../../"
    pages = region_pages()
    for slug, name, en, items in pages:
        url = absurl(f"guide/{slug}-sauna/")
        n_sauna = sum(1 for p in items if p["cat"] == "sauna")
        areas = " · ".join(dict.fromkeys(
            " ".join((p.get("area") or "").split()[1:2]) for p in items if len((p.get("area") or "").split()) > 1
        ))
        title = f"{name} 프라이빗 사우나 추천 · 개인 사우나 {len(items)}곳 | 더 로일리 사우나 가이드"
        desc = (f"{name} 프라이빗 사우나와 개인 사우나를 찾는 사람을 위해 더 로일리 사우나 가이드 지도 데이터에서 "
                f"{name} 지역 사우나·온천·스파 호텔 {len(items)}곳을 모았습니다. "
                f"시설별 분류·요금·예약 링크와 지도 위치를 함께 확인할 수 있습니다.")
        webpage = {
            "@context": "https://schema.org", "@type": "WebPage", "@id": url, "url": url,
            "name": title, "description": desc, "inLanguage": "ko-KR",
            "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": f"{BASE}/"},
            "breadcrumb": {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{BASE}/"},
                {"@type": "ListItem", "position": 2, "name": "가이드", "item": f"{BASE}/#guides"},
                {"@type": "ListItem", "position": 3, "name": f"{name} 프라이빗 사우나 추천", "item": url},
            ]},
            "about": [{"@type": "Thing", "name": f"{name} 프라이빗 사우나"},
                      {"@type": "Thing", "name": f"{name} 개인 사우나"},
                      {"@type": "Thing", "name": "사우나 추천"}],
        }
        itemlist = {
            "@context": "https://schema.org", "@type": "ItemList",
            "name": f"{name} 프라이빗 사우나 · 개인 사우나 추천",
            "description": desc,
            "numberOfItems": len(items),
            "itemListOrder": "https://schema.org/ItemListUnordered",
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": p["name"],
                 "url": f"{BASE}/map/?place={p['id']}",
                 "description": f'{p.get("catLabel", "")} · {p["area"]}'}
                for i, p in enumerate(items)
            ],
        }
        h = head(
            title=title, desc=desc, canonical=url, prefix=prefix,
            og_image="assets/images/og/og-default.jpg",
            jsonld=[webpage, itemlist],
            keywords=(f"{name} 프라이빗 사우나, {name} 개인 사우나, {name} 사우나 추천, {name} 핀란드 사우나, "
                      f"{name} 독채 사우나, {name} 대관 사우나, 사우나 추천, 프라이빗 사우나, 더 로일리 사우나 가이드, 로일리 클럽, LÖYLY"),
        )
        cards = "".join(_region_card(p, prefix) for p in items)
        others = "".join(
            f'<a class="rel-link" href="{prefix}guide/{s}-sauna/">'
            f'<span class="k">REGION · {esc(e)}</span>'
            f'<span class="t">{esc(nm)} 프라이빗 사우나 추천</span>'
            f'<span class="d">{esc(nm)} 지역 사우나·온천·스파 호텔 {len(it)}곳</span></a>'
            for s, nm, e, it in pages if s != slug
        )
        body = f"""
<section class="page-head page-head--guide">
  <div class="grid-bg" aria-hidden="true"></div>
  <span class="reg reg--tl" aria-hidden="true"></span>
  <span class="reg reg--tr" aria-hidden="true"></span>
  <div class="wrap">
    <nav class="crumbs" aria-label="현재 위치">
      <a href="{prefix}">홈</a><span class="sep">/</span>
      <a href="{prefix}#guides">가이드</a><span class="sep">/</span>
      <span class="now">{esc(name)} 프라이빗 사우나 추천</span>
    </nav>
    <p class="kicker kicker--light"><span class="rule"></span>REGION GUIDE · {esc(en)} · 지역별 사우나 추천</p>
    <h1 class="page-mega"><span class="heavy">{esc(en)} SAUNA</span><span class="thin">PRIVATE &amp; PERSONAL</span></h1>
    <p class="page-ko">{esc(name)} 프라이빗 사우나 추천 · 개인 사우나 {len(items)}곳</p>
    <p class="lede">{esc(name)}에서 프라이빗 사우나와 개인 사우나를 찾는 사람을 위해, 더 로일리 사우나 가이드
      지도 데이터에서 {esc(name)} 지역 시설 {len(items)}곳(프라이빗·핀란드식 사우나 {n_sauna}곳 포함)을 모았습니다.
      {esc(areas)} 일대의 시설 분류와 요금, 네이버 예약·공식 홈페이지 링크, 지도 위치를 한곳에서 확인할 수 있습니다.
      요금과 운영 시간은 바뀔 수 있으니 방문 전에 시설 공식 안내를 확인하세요.</p>
    <div class="hero-cta">
      <a class="btn btn--ember" href="{prefix}map/">사우나 지도 보기 <span class="arr" aria-hidden="true">→</span></a>
      <a class="btn btn--outline-light" href="{prefix}guide/private-sauna/">프라이빗 사우나 고르는 법 <span class="arr" aria-hidden="true">→</span></a>
    </div>
  </div>
</section>

<div class="gd-body">
  <div class="wrap">
    <section class="gd-sec" aria-labelledby="rg-list">
      <div class="gd-head">
        <p class="eyebrow">01 · {esc(en)} PLACES <span class="ko">{esc(name)} 시설 목록</span></p>
        <h2 id="rg-list">{esc(name)} 프라이빗 사우나 · 개인 사우나 {len(items)}곳</h2>
        <p>지도에 실린 시설 정보는 공개 자료를 바탕으로 정리했습니다. 없는 사실은 채우지 않았고,
          유료 추천이나 협찬은 포함하지 않았습니다.</p>
      </div>
      <div class="cand-grid">{cards}</div>
    </section>

    <section class="gd-sec" aria-labelledby="rg-rel">
      <div class="gd-head">
        <p class="eyebrow">02 · OTHER REGIONS <span class="ko">다른 지역 보기</span></p>
        <h2 id="rg-rel">다른 지역 사우나 추천</h2>
      </div>
      <div class="rel-links">{others}</div>
      <p class="gd-foot">사우나를 고르는 기준이 궁금하면
        <a href="{prefix}guide/private-sauna/">사우나 추천 · 개인 사우나 · 프라이빗 사우나 가이드</a>를,
        전체 {ALL_TOTAL}곳 위치는 <a href="{prefix}map/">사우나 지도</a>를 확인하세요.</p>
    </section>
  </div>
</div>
"""
        out = page_shell(prefix=prefix, active="guide", head_html=h, body=body,
                         body_attrs=f'data-page="guide-{slug}-sauna"')
        d = WEB / "guide" / f"{slug}-sauna"
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(out, encoding="utf-8")


SCENT_RECIPES = [
    {"name": "북유럽 자작나무 숲", "sub": "NORDIC BIRCH FOREST", "ids": ["pi", "ju", "bi"],
     "why": "솔잎의 첫 향에 노간주 가지의 푸른 수지, 자작나무의 가죽 같은 잔향을 얹은 북유럽 사우나의 기본 구조 향입니다. 비흐타(솔가지) 향을 떠올리고 싶은 날에.",
     "use": "사우나 로일리 — 물 1L에 4방울. 첫 향이 살짝 앞서고 잔향이 바닥을 받칩니다."},
    {"name": "비 오는 편백 사우나", "sub": "RAINY HINOKI", "ids": ["hi", "ce", "te"],
     "why": "편백의 깨끗한 목향과 삼나무의 마른 잔향 사이에 티트리의 젖은 약초 향을 미량으로 둡니다. 비 오는 날의 일본 목욕탕과 숲길을 닮았습니다.",
     "use": "사우나 로일리·디퓨저 — 티트리는 1방울을 넘기지 않을 때 가장 자연스럽습니다."},
    {"name": "시트러스 모닝 유칼립투스", "sub": "CITRUS MORNING EUCALYPTUS", "ids": ["li", "eu", "me"],
     "why": "라임 껍질의 밝은 산미, 유칼립투스의 시원한 약초 향, 페퍼민트의 차가운 끝맺음. 모두 빠르게 날아가는 첫 향이라 아침 사우나와 냉수욕 전에 잘 어울립니다.",
     "use": "사우나 로일리 — 물 1L에 4~5방울. 사우나에 들어가기 직전에 부으면 가장 선명합니다."},
    {"name": "수지와 편백, 저녁 사우나", "sub": "FRANKINCENSE & HINOKI", "ids": ["fr", "hi", "ce"],
     "why": "프랑킨센스 수지의 달콤하고 스모키한 향에 편백의 맑은 목향과 삼나무의 마른 잔향을 겹쳤습니다. 저녁 마지막 세션의 공기에 어울립니다.",
     "use": "디퓨저·사우나 로일리 — 수지는 소량으로, 물 1L에 3방울 정도."},
    {"name": "스모키 저녁 휴식", "sub": "SMOKY EVENING", "ids": ["bi", "la", "sa"],
     "why": "자작나무의 연기 낀 가죽 향을 라벤더의 부드러운 몸통 향과 샌달우드의 크리미한 잔향으로 감쌉니다. 연기 사우나(savusauna) 뒤의 저녁에.",
     "use": "디퓨저 — 자작나무 타르 성분은 0.5mL 이하로 두면 방을 태우지 않고 저녁의 공기만 남습니다."},
    {"name": "허브 민트 쿨다운", "sub": "HERB MINT COOLDOWN", "ids": ["me", "ro", "la"],
     "why": "페퍼민트의 차가운 첫 향, 로즈마리의 날카로운 초록빛, 라벤더의 낮은 온도. 사우나와 냉수욕 사이를 이어 주는 휴게실에 어울리는 허브 조합입니다.",
     "use": "사우나 로일리 — 물 1L에 3방울. 냉수욕 직전 스팀에 올려도 좋습니다."},
]
DEFAULT_BLEND = ["pi", "ju", "bi"]


def _stage_cards_html():
    out = []
    for st in SCENT["stages"]:
        k = st["key"]
        n = sum(1 for e in SCENT_ELEMENTS if e["stage"] == k)
        out.append(
            f'<article class="st-card" style="--c:{STAGE_COLOR[k]};--ci:{STAGE_INK[k]}">'
            f'<div class="top"><span>{esc(st["name"])}</span><span class="mark" aria-hidden="true">{st["mark"]}</span></div>'
            f'<h3><small>{esc(st["name_ko"])}</small>{esc(STAGE_HEADING[k])}</h3>'
            f'<p>{esc(st["description"])}</p>'
            f'<div class="cnt">{n} ELEMENTS · {n}종</div></article>'
        )
    return "".join(out)


def _stage_elements_html():
    out = []
    for st in SCENT["stages"]:
        k = st["key"]
        els = [e for e in SCENT_ELEMENTS if e["stage"] == k]
        rows = []
        for e in els:
            rows.append(
                f'<li><span class="sym" aria-hidden="true">{esc(e["symbol"])}</span><div>'
                f'<b>{esc(e["name_ko"])}</b><small>{esc(e["name_en"])} · {esc(e["compound"])}</small>'
                f'<p>{esc(e["character_ko"])}</p>'
                f'<p class="src">원천: {esc(e["source_ko"])} · 맥락: {esc(e["context_ko"])}</p></div></li>'
            )
        out.append(
            f'<div class="elgroup elgroup--{k}" style="--c:{STAGE_INK[k]}">'
            f'<h3><span class="mk" aria-hidden="true">{st["mark"]}</span>{esc(st["name"])} · {esc(st["name_ko"])}<em>{len(els)}종</em></h3>'
            f'<ul class="elrows">{"".join(rows)}</ul></div>'
        )
    return "".join(out)


def _recipe_bar(pct):
    segs = "".join(f'<span style="width:{pct[k]}%;background:{STAGE_COLOR[k]}"></span>' for k in STAGE_KEYS if pct[k])
    leg = "".join(f'<span>{SCENT_STAGES[k]["mark"]} {esc(STAGE_SHORT[k])} {pct[k]}%</span>' for k in STAGE_KEYS if pct[k])
    return f'<div class="rbar" role="img" aria-label="단계별 비율 막대">{segs}</div><div class="rlegend">{leg}</div>'


def _sb_bar_row(k, pct):
    st = SCENT_STAGES[k]
    return (
        f'<div class="sb-bar sb-bar--{k}" data-bar="{k}">'
        f'<span class="lab"><i aria-hidden="true">{st["mark"]}</i>{esc(st["name"])} · {esc(STAGE_SHORT[k])}</span>'
        f'<span class="track"><span class="fill" style="width:{pct}%"></span></span>'
        f'<span class="pct">{pct}%</span></div>'
    )


def _sb_chips(ids):
    out = []
    for i in ids:
        e = SCENT_BY_ID[i]
        out.append(
            f'<span class="sb-chip"><i aria-hidden="true">{esc(e["symbol"])}</i>{esc(e["name_ko"])}'
            f'<button type="button" data-remove="{e["id"]}" aria-label="{attr(e["name_ko"])} 선택 해제">×</button></span>'
        )
    return "".join(out)


def _sb_notes(ids):
    out = []
    for i in ids:
        e = SCENT_BY_ID[i]
        out.append(f'<li><b>{esc(e["symbol"])} · {esc(e["name_ko"])}</b><span>{esc(e["character_ko"])}</span></li>')
    return "".join(out)


def build_guide_scent_blending():
    prefix = "../../"
    url = absurl("guide/scent-blending/")
    _s1, _s2, _s3, _s4, _s5 = private_sauna_groups()
    _scent_cand_total = len(_s1) + len(_s2) + len(_s3) + len(_s5)
    title = "향 · 향 조합 · 향수 만들기 가이드 — 인터랙티브 향 블렌더 | 더 로일리 사우나 가이드"
    desc = (
        "사우나 에센셜 오일 24종을 2~4개 골라 첫 향·몸통 향·잔향 비율과 추천 용도를 보는 인터랙티브 향 조합 블렌더, "
        "실전 향 조합 레시피 6선, 부향률·숙성·안전까지 담은 집에서 향수 만들기 기초를 정리한 더 로일리 사우나 가이드."
    )
    init_text = blend_texts(DEFAULT_BLEND)
    init_pct = init_text["pct"]

    tiles = []
    for e in SCENT_ELEMENTS:
        on = e["id"] in DEFAULT_BLEND
        st = SCENT_STAGES[e["stage"]]
        tiles.append(
            f'<button type="button" class="el el--{e["stage"]}{" is-on" if on else ""}" data-el="{e["id"]}" '
            f'aria-pressed="{"true" if on else "false"}" aria-label="{attr(e["name_ko"])} · {attr(st["name"])}">'
            f'<span class="el-mark" aria-hidden="true">{e["mark"]}</span>'
            f'<span class="el-sym">{esc(e["symbol"])}</span>'
            f'<span class="el-name">{esc(e["name_ko"])}</span>'
            f'<span class="el-en">{esc(e["name_en"])}</span></button>'
        )
    tiles_html = "".join(tiles)

    bars_html = "".join(_sb_bar_row(k, init_pct[k]) for k in STAGE_KEYS)
    chips_html = _sb_chips(DEFAULT_BLEND)
    notes_html = _sb_notes(DEFAULT_BLEND)

    rec_cards = []
    for i, r in enumerate(SCENT_RECIPES):
        bt = blend_texts(r["ids"])
        ings = "".join(
            f'<span class="ing" style="--ic:{STAGE_INK[SCENT_BY_ID[x]["stage"]]}"><i aria-hidden="true">{esc(SCENT_BY_ID[x]["symbol"])}</i>'
            f'{esc(SCENT_BY_ID[x]["name_ko"])}<small>{esc(SCENT_BY_ID[x]["stage"].upper())}</small></span>'
            for x in r["ids"]
        )
        rec_cards.append(
            f'<article class="rec">'
            f'<div class="no">RECIPE {i + 1:02d} · {esc(r["sub"])}</div>'
            f'<h3>{esc(r["name"])}</h3>'
            f'<div class="ings">{ings}</div>'
            f'<p>{esc(r["why"])}</p>'
            f'{_recipe_bar(bt["pct"])}'
            f'<div class="dir">방향 — {esc(bt["direction"])}</div>'
            f'<div class="use"><b>쓰는 법</b> {esc(r["use"])}</div>'
            f'</article>'
        )

    ratio_rows = [
        ("오 드 코롱 <small>Eau de Cologne</small>", "2~5%", "약 1~2시간", "사우나·목욕 직후 가볍게"),
        ("오 드 뚜왈렛 <small>Eau de Toilette</small>", "5~15%", "약 3~5시간", "일상 외출, 잦은 덧뿌림"),
        ("오 드 퍼퓸 <small>Eau de Parfum</small>", "15~20% 이상", "약 6시간 이상", "저녁, 여행, 오래 남기고 싶은 향"),
        ("롤온 오일 <small>Carrier oil</small>", "오일 5~15% · 캐리어 85~95%", "피부·오일에 따라 다름", "알코올 없이 몸 가까이"),
    ]
    ratio_html = "".join(
        f'<tr><td><b>{t}</b></td><td>{esc(r)}</td><td>{esc(d)}</td><td>{esc(u)}</td></tr>'
        for t, r, d, u in ratio_rows
    )

    steps = [
        ("향 조합 정하기", "위 블렌더나 레시피 6선에서 2~4개를 고릅니다. 첫 향·몸통 향·잔향을 하나씩 두는 3원 구성이 가장 안정적입니다."),
        ("부향률 정하기", "가볍게 쓰려면 오 드 코롱(2~5%), 일상용은 오 드 뚜왈렛(5~15%), 오래 남기려면 오 드 퍼퓸(15~20% 이상)을 고릅니다."),
        ("향료 배합하기", "블렌더의 비율 예시대로 향료를 작은 병에 먼저 배합하고 흔들어 1~2일 두면 향이 고르게 섞입니다."),
        ("베이스에 녹이기", "향료 10mL라면 향수용 에탄올 90mL(또는 캐리어 오일)에 천천히 붓고 흔듭니다. 알코올 향이 날카로우면 1~2주 더 둡니다."),
        ("숙성하기", "서늘하고 어두운 곳에서 2~4주 이상 둡니다. 며칠에 한 번 가볍게 흔들고, 직사광선과 높은 온도를 피하세요."),
        ("시험 사용하기", "손목 안쪽이나 팔 안쪽에 한 번 뿌려 24시간 이상 지켜본 뒤 사용합니다. 자극이 느껴지면 사용을 멈추고 씻어 냅니다."),
    ]
    steps_html = "".join(f'<li><b>{esc(t)}</b>{esc(x)}</li>' for t, x in steps)

    safety = [
        "<b>의학적 효능이 아닙니다.</b> 이 가이드와 향기 원소표의 향 설명은 후각과 화학에 대한 것이며, 치료·예방 같은 의학적 효능을 뜻하지 않습니다. 에센셜 오일은 의약품이 아닙니다.",
        "에센셜 오일 원액을 피부에 직접 바르지 말고, 향수는 반드시 <b>패치 테스트</b> 후 사용합니다.",
        "임신 중이거나 영유아·반려동물이 있는 공간에서는 사용 전 전문가 안내를 확인하고, 밀폐된 공간에서 흡입을 오래 하지 않습니다.",
        "향수와 에탄올은 <b>인화성</b>이 있어 불 가까이에 두지 말고, 어린이 손에 닿지 않는 곳에 보관합니다. 삼키지 않습니다.",
        "냉압착 시트러스 오일 등 일부 오일은 햇빛 아래 피부에 자극을 줄 수 있어, 향수의 자외선 사용에는 저농도로 씁니다.",
        "사우나 로일리에 오일을 넣을 때는 물에 희석한 소량만 쓰고, 바닥 미끄럼에 주의합니다.",
    ]
    safety_html = "".join(f"<li>{s}</li>" for s in safety)

    faq = [
        ("향 조합은 몇 개까지 섞는 게 좋나요?",
         "기본은 2~4개입니다. 첫 향·몸통 향·잔향에서 하나씩 고른 3원 구성이 가장 안정적이고, 대지·연기는 미량으로 더하거나 빼는 정도가 좋습니다. 4개를 넘기면 서로 비슷한 성분(예: α-Pinene을 함께 가진 소나무·노간주·편백)이 겹쳐 향의 결이 뭉개지기 쉽습니다."),
        ("향수 만들 때 부향률은 어떻게 정하나요?",
         "오 드 코롱 2~5%, 오 드 뚜왈렛 5~15%, 오 드 퍼퓸 15~20% 이상이 일반적으로 안내되는 범위입니다. 처음이라면 10% 오 드 뚜왈렛으로 시작해 취향에 따라 향료를 늘리거나 줄이세요."),
        ("사우나 로일리 물에는 향을 얼마나 넣나요?",
         "에센셜 오일 기준 물 1L에 총 3~5방울을 예시로 듭니다. 오일을 로일리 물에 미리 풀어 돌에 붓고, 물에 넣은 오일을 마시거나 원액을 피부에 바르지 않습니다."),
        ("향은 얼마나 숙성해야 하나요?",
         "서늘하고 어두운 곳에 2~4주 두면 알코올의 날카로운 각이 가라앉고 향이 둥글어집니다. 나무·잔향 중심은 더 길게, 시트러스 중심은 짧게 두는 편이 좋습니다."),
        ("향기 원소표의 효능을 기대해도 되나요?",
         "아닙니다. LÖYLY SCENT TABLE의 휘발 단계와 향의 설명은 후각과 화학 설명을 위한 분류이며, 치료·예방 같은 의학적 효능을 뜻하지 않습니다."),
    ]
    faq_html = "".join(
        f'<div><span class="faq-i" aria-hidden="true">Q{i + 1:02d}</span><dt class="faq-q">{esc(q)}</dt><dd class="faq-a">{esc(a)}</dd></div>'
        for i, (q, a) in enumerate(faq)
    )

    rel = [
        ("SCENT TABLE · 홈", "LÖYLY SCENT TABLE — 사우나 · 숲 향기 원소표", "사우나에 어울리는 에센셜 오일 24종을 계열·향의 묘사·첫 향과 남는 향으로 정리한 오일 원소표와 오일별 상세.", f"{prefix}#scent-table"),
        ("GUIDE · 사우나 추천", "사우나 추천 · 개인 사우나 · 프라이빗 사우나 가이드", f"열·습도·물·향·건축 비례 다섯 기준과 체크리스트, 지도에서 고른 프라이빗 사우나 후보 {_scent_cand_total}곳.", f"{prefix}guide/private-sauna/"),
        ("MAP · 사우나 지도", f"6개국 {ALL_TOTAL}곳 사우나·온천 지도", f"향을 찾아갈 수 있는 실제 공간 — 전국 {KR_TOTAL}곳과 해외 5개국 {OV_TOTAL}곳.", f"{prefix}map/"),
        ("JOURNAL 08 · 핀란드", "헬싱키, 스스로 불을 지피는 사우나 — 솜파사우나", "장작 연기와 그을린 나무 냄새가 가득한 공동 사우나의 기록.", f"{prefix}journal/sompasauna/"),
    ]
    rel_html = "".join(
        f'<a class="rel-link" href="{href}"><span class="k">{esc(k)}</span><span class="t">{esc(t)}</span><span class="d">{esc(d)}</span></a>'
        for k, t, d, href in rel
    )

    webpage = {
        "@context": "https://schema.org", "@type": "WebPage", "@id": url, "url": url,
        "name": title, "description": desc, "inLanguage": "ko-KR",
        "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": f"{BASE}/"},
        "breadcrumb": {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{BASE}/"},
            {"@type": "ListItem", "position": 2, "name": "가이드", "item": f"{BASE}/#guides"},
            {"@type": "ListItem", "position": 3, "name": "향 · 향 조합 · 향수 만들기 가이드", "item": url},
        ]},
        "about": [{"@type": "Thing", "name": "향"}, {"@type": "Thing", "name": "향 조합"}, {"@type": "Thing", "name": "향수 만들기"}],
    }
    howto = {
        "@context": "https://schema.org", "@type": "HowTo",
        "name": "집에서 향수 만들기 — 향 조합과 부향률 기초",
        "description": "사우나 오일 24종 중 2~4개를 골라 향을 조합하고, 부향률에 따라 오 드 코롱·오 드 뚜왈렛·오 드 퍼퓸을 만들어 숙성하는 순서입니다.",
        "totalTime": "P28D",
        "supply": ["향료(에센셜 오일 블렌드)", "향수용 에탄올(95% 이상) 또는 캐리어 오일", "스프레이 또는 롤온 용기", "라벨"],
        "tool": ["전자저울 또는 방울 계량 도구", "스포이트", "작은 유리병"],
        "step": [
            {"@type": "HowToStep", "position": i + 1, "name": t, "text": x} for i, (t, x) in enumerate(steps)
        ],
    }
    faqpage = {
        "@context": "https://schema.org", "@type": "FAQPage", "@id": url + "#faq",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq
        ],
    }
    h = head(
        title=title, desc=desc, canonical=url, prefix=prefix, og_image="assets/images/og/og-default.jpg",
        jsonld=[webpage, howto, faqpage],
        keywords="향, 향 조합, 향수 만들기, 향 블렌더, 향기 원소표, LÖYLY SCENT TABLE, 에센셜 오일, 사우나 로일리, 사우나 향, 디퓨저, 오 드 코롱, 오 드 뚜왈렛, 오 드 퍼퓸, 부향률, 향수 숙성, 더 로일리 사우나 가이드, 더 뢰일리 사우나 가이드, 로일리 클럽, 뢰일리 클럽, 뢰일리클럽, 로일리클럽, 뢰일리, 로일리, LÖYLY",
    )

    body = f"""
<section class="page-head page-head--guide">
  <div class="grid-bg" aria-hidden="true"></div>
  <span class="reg reg--tl" aria-hidden="true"></span>
  <span class="reg reg--tr" aria-hidden="true"></span>
  <div class="wrap">
    <nav class="crumbs" aria-label="현재 위치">
      <a href="{prefix}">홈</a><span class="sep">/</span>
      <a href="{prefix}#guides">가이드</a><span class="sep">/</span>
      <span class="now">향 조합 · 향수 만들기</span>
    </nav>
    <p class="kicker kicker--light"><span class="rule"></span>GUIDE 02 · SCENT BLENDING · 향 · 향 조합</p>
    <h1 class="page-mega"><span class="heavy">SCENT BLENDING</span><span class="thin">&amp; PERFUME AT HOME</span></h1>
    <p class="page-ko">향 · 향 조합 · 향수 만들기 가이드 &amp; 인터랙티브 블렌더</p>
    <p class="lede">향은 하나로 완성되지 않습니다. 빠르게 날아가는 첫 향(Top), 방의 성격을 정하는 몸통 향(Heart), 오래 남는 잔향(Base),
      그리고 미량으로 공간을 기억하게 하는 대지·연기(Earth/Smoke). 더 로일리 사우나 가이드(로일리 클럽)의 <strong>사우나 오일 원소표 24종</strong>을 그대로 도구로 옮겨,
      <strong>향 조합</strong>을 직접 섞어 보고 <strong>향수 만들기</strong>의 부향률까지 이어지는 가이드입니다.</p>
    <div class="hero-cta">
      <a class="btn btn--ember" href="#blender">향 블렌더 열기 <span class="arr" aria-hidden="true">↓</span></a>
      <a class="btn btn--outline-light" href="{prefix}guide/private-sauna/">사우나 추천 가이드 <span class="arr" aria-hidden="true">→</span></a>
    </div>
  </div>
</section>

<div class="gd-body">
  <div class="wrap">

    {disclosure_bar("guide:scent-blending")}

    <section class="gd-sec" aria-labelledby="gd-struct">
      <div class="gd-head">
        <p class="eyebrow">01 · THE STRUCTURE <span class="ko">향의 3단 구조</span></p>
        <h2 id="gd-struct">향의 3단 구조 — Top · Heart · Base · Earth/Smoke</h2>
        <p>향은 휘발하는 빠르기에 따라 세 겹, 여기에 대지·연기의 결을 더해 네 단계로 나눕니다. 위에 있는 향이 먼저 날아가고, 아래에 있는 향이 오래 남습니다.
          사우나와 온천, 숲의 향기 요소 {len(SCENT_ELEMENTS)}종을 이 네 단계로 나눈 것이 더 로일리 사우나 가이드의 LÖYLY SCENT TABLE입니다.</p>
      </div>
      <div class="st-grid">{_stage_cards_html()}</div>
      <div class="el-list-head">
        <h3>{len(SCENT_ELEMENTS)} SCENT ELEMENTS <span>향기 원소 사전 — 타일과 같은 데이터</span></h3>
        <p>스크립트 없이도 읽히도록 {len(SCENT_ELEMENTS)}종 원소의 원천·향의 결·사우나 맥락을 모두 적었습니다. 데이터는 CC BY 4.0으로 열려 있습니다.</p>
      </div>
      {_stage_elements_html()}
    </section>

  </div>

  <section class="gd-dark sb-sec" id="blender" aria-labelledby="sb-title">
    <div class="grid-bg grid-bg--faint" aria-hidden="true"></div>
    <div class="wrap">
      <div class="gd-head">
        <p class="eyebrow eyebrow--light">02 · SCENT BLENDER <span class="ko">인터랙티브 향 조합 도구</span></p>
        <h2 id="sb-title">향 조합 블렌더 — 2~4개를 골라 섞어 보세요</h2>
        <p>아래 {len(SCENT_ELEMENTS)}종 원소 타일에서 2~4개를 고르면, 선택한 원소의 휘발 단계를 바탕으로 <strong>Top · Heart · Base · Earth</strong> 비율과
          사우나 로일리·디퓨저·개인 향수의 비율 예시, 감각 노트를 바로 계산합니다. 선택은 서버에 저장되지 않고 지금 주소 링크의 해시(#blend=…)에만 담기며, ‘조합 노트 복사’나 ‘공유 링크 복사’로 그대로 보낼 수 있습니다.</p>
      </div>
      <div class="sb-wrap">
        <div>
          <div class="sb-grid" id="sbGrid" role="group" aria-label="사우나 오일 24종 — 2~4개를 골라 향 조합 만들기">{tiles_html}</div>
          <p class="sb-hint">타일을 다시 누르면 선택이 해제됩니다 · 2~4개 · 최대 4개까지</p>
          <noscript><p class="sb-noscript">향 조합 블렌더는 자바스크립트로 동작합니다. 스크립트가 꺼져 있어도 아래의 ‘실전 향 조합 레시피 6선’은 그대로 읽고 따라 할 수 있습니다.</p></noscript>
        </div>
        <aside class="sb-panel" id="sbPanel" aria-label="향 조합 결과">
          <div class="sb-panel-in">
            <div class="sb-top"><span>BLEND · 향 조합</span><span class="sb-count"><b id="sbCount">{len(DEFAULT_BLEND)}</b> / 4 선택</span></div>
            <div class="sb-picked" id="sbPicked">{chips_html}</div>
            <p class="sb-msg" id="sbMsg" aria-live="polite"></p>
            <div class="sb-bars" id="sbBars">{bars_html}</div>
            <div class="sb-block">
              <div class="sb-k">이 조합의 방향</div>
              <p class="sb-dir" id="sbDir">{esc(init_text["direction"])}</p>
            </div>
            <div class="sb-block">
              <div class="sb-k">추천 용도와 비율 예시</div>
              <div class="sb-use">
                <div class="sb-use-row"><span class="u">사우나<br>로일리 아로마</span><span class="v" id="sbUseSauna"><b>물 1L에 총 4방울</b> — {esc(init_text["sauna"])}<br><span class="sub">에센셜 오일 기준. 로일리 물에 미리 희석해 돌에 붓습니다.</span></span></div>
                <div class="sb-use-row"><span class="u">디퓨저</span><span class="v" id="sbUseDiffuser"><b>발향액 100mL에 오일 약 10mL</b> — {esc(init_text["diffuser"])}<br><span class="sub">무수 에탄올 또는 발향제 90mL에 섞어 스틱 디퓨저로.</span></span></div>
                <div class="sb-use-row"><span class="u">개인 향수</span><span class="v" id="sbUsePerfume"><b>오 드 퍼퓸 100mL에 향료 20mL</b> — {esc(init_text["perfume"])}<br><span class="sub">향수용 에탄올(또는 캐리어 오일) 80mL, 서늘한 곳에서 2~4주 숙성.</span></span></div>
              </div>
            </div>
            <div class="sb-block">
              <div class="sb-k">감각 노트</div>
              <ul class="sb-notes" id="sbNotes">{notes_html}</ul>
            </div>
            <div class="sb-actions">
              <button type="button" class="sb-act sb-act--main" id="sbCopy">조합 노트 복사</button>
              <button type="button" class="sb-act" id="sbShare">공유 링크 복사</button>
              <button type="button" class="sb-reset" id="sbReset">선택 초기화</button>
            </div>
            <p class="sb-copied" id="sbCopyMsg" role="status" aria-live="polite"></p>
            <p class="sb-share-hint">선택한 조합은 주소 링크의 <code>#blend=…</code>에 담깁니다. 링크를 그대로 보내면 같은 조합이 열립니다.</p>
            <p class="sb-note">비율은 에센셜 오일 기준의 예시이며 원료·농도에 따라 달라집니다. 향의 설명은 후각과 화학에 대한 것이고, 치료·예방 등 의학적 효능을 뜻하지 않습니다.</p>
          </div>
        </aside>
      </div>
    </div>
  </section>

  <div class="wrap">
    <section class="gd-sec" aria-labelledby="gd-rec">
      <div class="gd-head">
        <p class="eyebrow">03 · SIX RECIPES <span class="ko">실전 향 조합 레시피</span></p>
        <h2 id="gd-rec">실전 향 조합 레시피 6선</h2>
        <p>사우나 오일 원소표 24종의 코드로 만든 여섯 가지 조합입니다. 각 카드의 비율 막대는 블렌더와 같은 규칙(첫 향 1.5 · 몸통 향 1.2 · 잔향 0.8 · 대지 0.5 가중)으로 계산한 예시이며,
          스크립트 없이도 그대로 읽고 따라 할 수 있습니다.</p>
      </div>
      <div class="rec-grid">{''.join(rec_cards)}</div>
    </section>

    {ad_slot("guide")}

    <section class="gd-sec" aria-labelledby="gd-perfume">
      <div class="gd-head">
        <p class="eyebrow">04 · PERFUME AT HOME <span class="ko">집에서 향수 만들기</span></p>
        <h2 id="gd-perfume">집에서 향수 만들기 기초 — 부향률과 숙성</h2>
        <p>향수 만들기의 첫 결정은 향 조합이 아니라 부향률입니다. 같은 조합도 향료가 몇 퍼센트 들어가느냐에 따라 코롱이 되고 오 드 퍼퓸이 됩니다.
          아래 수치는 일반적으로 안내되는 범위이며, 원료와 브랜드에 따라 달라집니다.</p>
      </div>
      <div class="table-wrap">
        <table class="ratio-table">
          <thead><tr><th scope="col">유형</th><th scope="col">향료(부향률)</th><th scope="col">일반적 지속 시간</th><th scope="col">어울리는 사용</th></tr></thead>
          <tbody>{ratio_html}</tbody>
        </table>
      </div>
      <div class="gd-prose">
        <h3>알코올과 캐리어 — 무엇에 녹일까</h3>
        <p>스프레이 향수의 베이스는 향수용 에탄올(95% 이상)입니다. 향료 X%, 에탄올 100−X%로 섞는 것이 기본이고,
          예를 들어 오 드 뚜왈렛 10%라면 향료 10mL에 에탄올 90mL입니다. 롤온이나 오일 향수를 원하면 향료를 호호바·스위트아몬드 같은 캐리어 오일에 5~15%로 녹입니다.
          증류수는 향수를 흐리게 할 수 있어 소량만 쓰거나 넣지 않습니다.</p>
        <h3>만드는 순서</h3>
        <ol class="howto">{steps_html}</ol>
      </div>
      <div class="safety">
        <div class="k">SAFETY NOTE · 안전 안내</div>
        <ul>{safety_html}</ul>
      </div>
    </section>

    {ad_slot("guide")}
    {affiliate_box("guide:scent-blending")}

    <section class="gd-sec" aria-labelledby="gd-faq">
      <div class="gd-head">
        <p class="eyebrow">05 · FAQ <span class="ko">자주 묻는 질문</span></p>
        <h2 id="gd-faq">향 조합 · 향수 만들기 자주 묻는 질문</h2>
      </div>
      <dl class="faq-dl">{faq_html}</dl>
    </section>

    <section class="gd-sec" aria-labelledby="gd-rel">
      <div class="gd-head">
        <p class="eyebrow">06 · KEEP READING <span class="ko">이어서 읽기</span></p>
        <h2 id="gd-rel">이어서 읽을 글</h2>
      </div>
      <div class="rel-links">{rel_html}</div>
    </section>
  </div>
</div>
{comments_section(prefix, "guide/scent-blending", "향 · 향 조합 · 향수 만들기 가이드")}
"""

    sb_elements = [
        {"id": e["id"], "symbol": e["symbol"], "name_ko": e["name_ko"], "name_en": e["name_en"],
         "stage": e["stage"], "mark": e["mark"], "compound": e["compound"], "character_ko": e["character_ko"]}
        for e in SCENT_ELEMENTS
    ]
    sb_stages = [{"key": s["key"], "mark": s["mark"], "name": s["name"], "name_ko": s["name_ko"]} for s in SCENT["stages"]]
    sb_data = json.dumps({"elements": sb_elements, "stages": sb_stages, "init": DEFAULT_BLEND}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    extra = f'<script>window.LOYLY_SB = {sb_data};</script>\n' + SB_SCRIPT + comments_script(prefix)
    out = page_shell(prefix=prefix, active="guide", head_html=h, body=body, extra_scripts=extra, body_attrs='data-page="guide-scent"')
    d = WEB / "guide" / "scent-blending"
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(out, encoding="utf-8")


SB_SCRIPT = r"""<script>
(function(){
  var D = window.LOYLY_SB;
  if (!D) return;
  var W = {top:1.5, heart:1.2, base:0.8, earth:0.5};
  var KEYS = D.stages.map(function(s){ return s.key; });
  var SHORT = {top:'첫 향', heart:'몸통 향', base:'잔향', earth:'대지·연기'};
  var MAX = 4;
  var byId = {};
  D.elements.forEach(function(e){ byId[e.id] = e; });
  function readHash(){
    var h = (location.hash || '').replace(/^#/, '');
    if (h.indexOf('blend=') !== 0) return null;
    var out = [];
    try { h = decodeURIComponent(h.slice(6)); } catch (err) {}
    h.split(',').forEach(function(id){
      id = id.trim();
      if (byId[id] && out.indexOf(id) === -1 && out.length < MAX) out.push(id);
    });
    return out.length ? out : null;
  }
  var picked = readHash() || (D.init || []).slice();
  var tiles = Array.prototype.slice.call(document.querySelectorAll('#sbGrid .el'));
  var countEl = document.getElementById('sbCount');
  var pickedEl = document.getElementById('sbPicked');
  var msgEl = document.getElementById('sbMsg');
  var dirEl = document.getElementById('sbDir');
  var notesEl = document.getElementById('sbNotes');
  var saunaEl = document.getElementById('sbUseSauna');
  var diffEl = document.getElementById('sbUseDiffuser');
  var perfEl = document.getElementById('sbUsePerfume');
  function esc(s){ return String(s == null ? '' : s).replace(/[&<>"]/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]; }); }
  function calc(ids){
    var counts = {top:0, heart:0, base:0, earth:0};
    ids.forEach(function(id){ var e = byId[id]; if (e) counts[e.stage] += 1; });
    var tot = 0, score = {};
    KEYS.forEach(function(k){ score[k] = counts[k] * W[k]; tot += score[k]; });
    var pct = {}; KEYS.forEach(function(k){ pct[k] = 0; });
    if (tot <= 0) return pct;
    var raw = {}, floors = {}, used = 0;
    KEYS.forEach(function(k){ raw[k] = score[k] / tot * 100; floors[k] = Math.floor(raw[k]); used += floors[k]; });
    var order = KEYS.slice().sort(function(a,b){ return (raw[b] - floors[b]) - (raw[a] - floors[a]); });
    for (var i = 0; i < 100 - used; i++) floors[order[i % order.length]] += 1;
    return floors;
  }
  function alloc(pct, units){
    var raw = {}, floors = {}, used = 0;
    KEYS.forEach(function(k){ raw[k] = pct[k] / 100 * units; floors[k] = Math.floor(raw[k]); used += floors[k]; });
    var order = KEYS.slice().sort(function(a,b){ return (raw[b] - floors[b]) - (raw[a] - floors[a]); });
    for (var i = 0; i < units - used; i++) floors[order[i % order.length]] += 1;
    return floors;
  }
  function fmt(units, suffix, div){
    var parts = [];
    KEYS.forEach(function(k){
      var v = div ? units[k] / div : units[k];
      if (v) parts.push(SHORT[k] + ' ' + (div ? (Math.round(v * 10) / 10) : v) + suffix);
    });
    return parts.length ? parts.join(' · ') : '—';
  }
  function direction(p){
    if (p.earth >= 18) return '대지·연기 중심 — 저녁 휴식의 사우나 로일리와 겨울 디퓨저';
    if (p.top >= 45) return '청량·시트러스 중심 — 모닝 로일리, 냉수욕 전 아로마';
    if (p.base >= 40) return '잔향·목향 중심 — 개인 향수와 침실 디퓨저';
    if (p.heart >= 45) return '허브·꽃 중심 — 저온 사우나와 휴게 라운지';
    return '균형형 — 사우나 로일리와 디퓨저 모두 무난';
  }
  function shareUrl(){
    var base = location.href.split('#')[0];
    return picked.length ? base + '#blend=' + picked.join(',') : base;
  }
  function syncHash(){
    try {
      history.replaceState(null, '', picked.length ? shareUrl() : location.href.split('#')[0]);
    } catch (err) {}
  }
  function noteText(){
    var pct = calc(picked);
    var L = [];
    L.push('더 로일리 사우나 가이드 · 향 조합 노트');
    L.push('');
    L.push('[선택한 원소 ' + picked.length + '/4]');
    picked.forEach(function(id){
      var e = byId[id]; if (!e) return;
      L.push('- ' + e.symbol + ' · ' + e.name_ko + ' (' + e.name_en + ', ' + (SHORT[e.stage] || e.stage) + ')');
    });
    L.push('');
    L.push('비율: ' + KEYS.filter(function(k){ return pct[k]; }).map(function(k){ return SHORT[k] + ' ' + pct[k] + '%'; }).join(' · '));
    L.push('방향: ' + direction(pct));
    L.push('');
    L.push('사우나 로일리: 물 1L에 총 4방울 — ' + fmt(alloc(pct, 4), '방울', 0));
    L.push('디퓨저: 발향액 100mL에 오일 약 10mL — ' + fmt(alloc(pct, 20), 'mL', 2));
    L.push('개인 향수: 오 드 퍼퓸 100mL에 향료 20mL — ' + fmt(alloc(pct, 40), 'mL', 2));
    L.push('');
    L.push('감각 노트');
    picked.forEach(function(id){
      var e = byId[id]; if (!e) return;
      L.push('- ' + e.symbol + ' ' + e.name_ko + ': ' + e.character_ko);
    });
    L.push('');
    L.push('링크: ' + shareUrl());
    L.push('— 더 로일리 사우나 가이드 · 향 조합 블렌더 (비율은 에센셜 오일 기준 예시, 의학적 효능 아님)');
    return L.join('\n');
  }
  function render(message){
    tiles.forEach(function(t){
      var on = picked.indexOf(t.getAttribute('data-el')) !== -1;
      t.classList.toggle('is-on', on);
      t.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    countEl.textContent = picked.length;
    var chips = [];
    picked.forEach(function(id){
      var e = byId[id]; if (!e) return;
      chips.push('<span class="sb-chip"><i aria-hidden="true">' + esc(e.symbol) + '</i>' + esc(e.name_ko) +
        '<button type="button" data-remove="' + esc(id) + '" aria-label="' + esc(e.name_ko) + ' 선택 해제">×</button></span>');
    });
    pickedEl.innerHTML = chips.length ? chips.join('') : '<span class="sb-empty">아직 고른 원소가 없습니다. 타일에서 2~4개를 골라 보세요.</span>';
    var pct = calc(picked);
    KEYS.forEach(function(k){
      var bar = document.querySelector('.sb-bar[data-bar="' + k + '"]');
      if (!bar) return;
      bar.querySelector('.fill').style.width = pct[k] + '%';
      bar.querySelector('.pct').textContent = pct[k] + '%';
    });
    if (!picked.length) {
      dirEl.textContent = '타일에서 2~4개를 골라 주세요.';
      saunaEl.innerHTML = diffEl.innerHTML = perfEl.innerHTML = '—';
      notesEl.innerHTML = '<li class="sb-empty-li">아직 고른 원소가 없습니다.</li>';
      msgEl.textContent = message || '';
      return;
    }
    dirEl.textContent = direction(pct);
    var d4 = alloc(pct, 4), d20 = alloc(pct, 20), d40 = alloc(pct, 40);
    saunaEl.innerHTML = '<b>물 1L에 총 4방울</b> — ' + esc(fmt(d4, '방울', 0)) + '<br><span class="sub">에센셜 오일 기준. 로일리 물에 미리 희석해 돌에 붓습니다.</span>';
    diffEl.innerHTML = '<b>발향액 100mL에 오일 약 10mL</b> — ' + esc(fmt(d20, 'mL', 2)) + '<br><span class="sub">무수 에탄올 또는 발향제 90mL에 섞어 스틱 디퓨저로.</span>';
    perfEl.innerHTML = '<b>오 드 퍼퓸 100mL에 향료 20mL</b> — ' + esc(fmt(d40, 'mL', 2)) + '<br><span class="sub">향수용 에탄올(또는 캐리어 오일) 80mL, 서늘한 곳에서 2~4주 숙성.</span>';
    var notes = [];
    picked.forEach(function(id){
      var e = byId[id]; if (!e) return;
      notes.push('<li><b>' + esc(e.symbol) + ' · ' + esc(e.name_ko) + '</b><span>' + esc(e.character_ko) + '</span></li>');
    });
    notesEl.innerHTML = notes.join('');
    if (message) msgEl.textContent = message;
    else if (picked.length < 2) msgEl.textContent = '두 개 이상 골라야 조합이 만들어집니다.';
    else msgEl.textContent = '';
  }
  tiles.forEach(function(t){
    t.addEventListener('click', function(){
      var id = t.getAttribute('data-el');
      var at = picked.indexOf(id);
      if (at !== -1) { picked.splice(at, 1); render(''); syncHash(); return; }
      if (picked.length >= MAX) { render('최대 4개까지 섞을 수 있습니다 — 하나를 빼고 다시 골라 주세요.'); return; }
      picked.push(id); render(''); syncHash();
    });
  });
  pickedEl.addEventListener('click', function(ev){
    var b = ev.target && ev.target.closest ? ev.target.closest('[data-remove]') : null;
    if (!b) return;
    var id = b.getAttribute('data-remove');
    var at = picked.indexOf(id);
    if (at !== -1) picked.splice(at, 1);
    render(''); syncHash();
  });
  var resetBtn = document.getElementById('sbReset');
  if (resetBtn) resetBtn.addEventListener('click', function(){ picked = []; render(''); syncHash(); });
  var copyMsgEl = document.getElementById('sbCopyMsg');
  var copyTimer = null;
  function flashMsg(text){
    if (!copyMsgEl) return;
    copyMsgEl.textContent = text;
    if (copyTimer) clearTimeout(copyTimer);
    copyTimer = setTimeout(function(){ copyMsgEl.textContent = ''; }, 3600);
  }
  function copyText(text, okMsg){
    function fail(){ flashMsg('복사하지 못했습니다 — 주소창의 링크를 길게 눌러 직접 복사해 주세요.'); }
    function ok(){ flashMsg(okMsg); }
    function fallback(){
      try {
        var ta = document.createElement('textarea');
        ta.value = text; ta.setAttribute('readonly', '');
        ta.style.position = 'fixed'; ta.style.left = '-9999px'; ta.style.top = '0';
        document.body.appendChild(ta); ta.select(); ta.setSelectionRange(0, text.length);
        var done = document.execCommand('copy');
        document.body.removeChild(ta);
        if (done) ok(); else fail();
      } catch (err) { fail(); }
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(ok, fallback);
    } else fallback();
  }
  var copyBtn = document.getElementById('sbCopy');
  if (copyBtn) copyBtn.addEventListener('click', function(){
    if (!picked.length) { flashMsg('먼저 원소를 2~4개 골라 주세요.'); return; }
    copyText(noteText(), '조합 노트를 복사했습니다.');
  });
  var shareBtn = document.getElementById('sbShare');
  if (shareBtn) shareBtn.addEventListener('click', function(){
    if (!picked.length) { flashMsg('먼저 원소를 2~4개 골라 주세요.'); return; }
    syncHash();
    copyText(shareUrl(), '공유 링크를 복사했습니다.');
  });
  window.addEventListener('hashchange', function(){
    if ((location.hash || '').indexOf('#blend=') === 0) {
      var h = readHash();
      if (h) { picked = h; render(''); }
    }
  });
  render('');
})();
</script>"""


# ------------------------------------------------------------------ LEGAL pages (privacy · terms)
def _legal_sec(num: int, sid: str, heading: str, inner: str) -> str:
    return (
        f'<section class="legal-sec" id="{sid}">'
        f'<p class="legal-no">{num:02d}</p>'
        f'<h2>{heading}</h2>'
        f'{inner}'
        '</section>'
    )


def _legal_toc(items) -> str:
    return "".join(
        f'<a href="#{sid}"><span>{i + 1:02d}</span>{esc(label)}</a>'
        for i, (sid, label) in enumerate(items)
    )


def _legal_meta() -> str:
    return (
        '<div class="legal-meta">'
        f'<span>시행일 <b>{esc(LEGAL_EFFECTIVE)}</b></span>'
        f'<span>운영 <b>{esc(LEGAL_OPERATOR)}</b></span>'
        f'<span>문의 <b><a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a></b></span>'
        '</div>'
    )


def _legal_side(toc_html: str, other_slug: str, other_label: str) -> str:
    return (
        '<aside class="legal-side">'
        '<p class="eyebrow">CONTENTS · 목차</p>'
        f'<nav class="legal-toc" aria-label="이 문서의 목차">{toc_html}</nav>'
        '<div class="legal-side-links">'
        f'<a href="../{other_slug}/">{esc(other_label)} 보기 <span aria-hidden="true">→</span></a>'
        '<a href="../about/#about-contact">운영자 · 문의 <span aria-hidden="true">→</span></a>'
        '</div>'
        '</aside>'
    )


def privacy_page_html() -> str:
    prefix = "../"
    url = absurl("privacy/")
    title = f"개인정보처리방침 | {NAME_KO}"
    desc = (
        "더 로일리 사우나 가이드(theloyly.kr)의 개인정보처리방침입니다. 수집하는 개인정보 항목, 처리 목적, 보유 기간, "
        "쿠키와 맞춤형 광고 거부 방법, 국외 이전(GitHub·Google), 정보주체의 권리와 개인정보 보호책임자를 안내합니다."
    )
    webpage = {
        "@context": "https://schema.org", "@type": "WebPage", "@id": url, "url": url,
        "name": title, "description": desc, "inLanguage": "ko-KR",
        "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": f"{BASE}/"},
        "breadcrumb": {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{BASE}/"},
            {"@type": "ListItem", "position": 2, "name": "소개", "item": absurl("about/")},
            {"@type": "ListItem", "position": 3, "name": "개인정보처리방침", "item": url},
        ]},
    }
    h = head(
        title=title, desc=desc, canonical=url, prefix=prefix, og_image="assets/images/og/og-default.jpg",
        jsonld=[webpage],
        keywords="개인정보처리방침, 더 로일리 사우나 가이드, theloyly.kr, 개인정보 보호책임자, 쿠키, 맞춤형 광고, 애드센스",
    )
    toc_items = [
        ("p01", "개요"),
        ("p02", "처리하는 항목과 수집 방법"),
        ("p03", "처리 목적"),
        ("p04", "보유 및 이용 기간"),
        ("p05", "제3자 제공"),
        ("p06", "처리 위탁 및 국외 이전"),
        ("p07", "쿠키와 거부 방법"),
        ("p08", "정보주체의 권리"),
        ("p09", "파기 절차와 방법"),
        ("p10", "안전성 확보 조치"),
        ("p11", "개인정보 보호책임자"),
        ("p12", "권익침해 구제"),
        ("p13", "변경 고지"),
    ]
    secs = []
    secs.append(_legal_sec(1, "p01", "개요",
        '<p>더 로일리 사우나 가이드(이하 “사이트”, <a href="' + BASE + '/">theloyly.kr</a>)는 사우나·온천 저널과 사우나 지도, '
        '향기 원소표를 제공하는 웹사이트입니다. 사이트는 「개인정보 보호법」 제30조에 따라 이용자의 개인정보가 어떻게 처리되는지 '
        '다음과 같이 공개합니다. 운영자는 ' + esc(LEGAL_OPERATOR) + '입니다.</p>'))
    secs.append(_legal_sec(2, "p02", "처리하는 개인정보 항목과 수집 방법",
        '<ul class="legal-list">'
        '<li><b>이메일 문의</b> — 보내는 사람의 이메일 주소, 이름·소속(선택), 문의 내용. 이용자가 '
        f'<a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a> 으로 직접 보낸 경우에만 수집합니다.</li>'
        '<li><b>자동 수집 정보</b> — 접속 기록(IP 주소, 접속 시간, 방문 페이지), 브라우저·기기 정보, 쿠키. 사이트를 이용할 때 자동으로 생성·전송됩니다.</li>'
        '<li><b>댓글</b> — 현재 댓글은 이용자의 브라우저 저장소(<code>localStorage</code>)에만 임시 저장되며, 사이트 서버로 전송·보관되지 않습니다. '
        '향후 댓글 기능을 GitHub Discussions(giscus)와 연동하면 GitHub 계정 정보(사용자명·프로필)와 댓글 내용이 GitHub, Inc.로 전송·보관되고, '
        '사이트는 그 내용을 화면에 표시합니다. 연동할 때에는 이 방침을 먼저 바꿔 게시합니다.</li>'
        '</ul>'))
    secs.append(_legal_sec(3, "p03", "개인정보의 처리 목적",
        '<ul class="legal-list">'
        '<li>이메일 문의와 취재·스폰서·지도 등록·정보 수정 요청에 대한 응대</li>'
        '<li>사이트 운영, 방문 통계 분석, 이용 환경 개선</li>'
        '<li>광고 게재 및 맞춤형 광고(Google AdSense)</li>'
        '<li>법령 위반과 부정 이용 방지</li>'
        '</ul>'))
    secs.append(_legal_sec(4, "p04", "보유 및 이용 기간",
        '<ul class="legal-list">'
        f'<li><b>이메일 문의</b> — 처리 완료 후 {RETENTION_INQUIRY}개월. 법령에 따라 보존해야 하는 경우에는 그 기간 동안 보관합니다.</li>'
        f'<li><b>자동 수집 정보</b> — 수집일부터 {RETENTION_AUTO}개월.</li>'
        '<li>이용자의 브라우저에만 저장되는 댓글과 설정은 이용자가 브라우저 저장소를 지우면 함께 삭제됩니다.</li>'
        '</ul>'
        '<p>보유 기간이 끝나면 지체 없이 파기합니다.</p>'))
    secs.append(_legal_sec(5, "p05", "제3자 제공",
        '<p>사이트는 원칙적으로 이용자의 개인정보를 제3자에게 제공하지 않습니다. 법령에 따라 요구되거나 이용자가 따로 동의한 경우에만 제공합니다.</p>'
        '<p>지도와 본문의 제휴 링크·예약 링크를 눌러 외부 사이트(판매처, 시설의 네이버 예약·공식 홈페이지 등)로 이동하면, '
        '그 사이트의 개인정보처리방침이 적용됩니다.</p>'))
    secs.append(_legal_sec(6, "p06", "개인정보 처리의 위탁 및 국외 이전",
        '<p>사이트는 정적 웹사이트 호스팅과 광고·통계 서비스에 아래 사업자를 이용하며, 이 과정에서 개인정보가 국외로 이전됩니다.</p>'
        '<div class="legal-table-wrap"><table class="legal-table">'
        '<thead><tr><th scope="col">받는 자 · 국가</th><th scope="col">이전 항목</th><th scope="col">목적</th><th scope="col">시기 · 방법</th><th scope="col">보유 기간</th></tr></thead>'
        '<tbody>'
        '<tr><th scope="row">GitHub, Inc.<small>미국</small></th><td>접속 기록, IP 주소, 브라우저·기기 정보</td><td>GitHub Pages 정적 웹사이트 호스팅</td><td>접속 시점, 네트워크 전송</td><td>GitHub 개인정보처리방침에 따름</td></tr>'
        '<tr><th scope="row">Google LLC<small>미국</small></th><td>쿠키, IP 주소, 기기·브라우저 정보, 광고 상호작용 정보</td><td>Google AdSense 광고 게재·맞춤형 광고(도입 예정), 애널리틱스 통계(도입 시)</td><td>접속 시점, 네트워크 전송</td><td>Google 개인정보처리방침에 따름</td></tr>'
        '<tr><th scope="row">GitHub, Inc.<small>미국 · giscus 연동 시</small></th><td>GitHub 계정 정보, 댓글 내용</td><td>댓글 저장·표시</td><td>댓글 작성 시점, 네트워크 전송</td><td>GitHub 정책 및 댓글 삭제 시까지</td></tr>'
        '</tbody></table></div>'
        '<p><b>국외 이전을 거부하는 방법</b> — 브라우저 설정에서 쿠키 저장을 차단하거나, Google 광고 설정'
        '(<a href="https://myadcenter.google.com" target="_blank" rel="noopener">myadcenter.google.com</a>)에서 맞춤형 광고를 끄면 됩니다. '
        '거부하면 맞춤형 광고가 표시되지 않고, 댓글 등 일부 기능 이용이 제한될 수 있습니다.</p>'))
    secs.append(_legal_sec(7, "p07", "자동 수집 장치(쿠키)의 설치·운영 및 거부",
        '<p>사이트는 이용 환경과 방문 통계, 광고 게재를 위해 쿠키를 사용합니다. '
        f'2026-12-28 현재 사이트에는 Google AdSense를 비롯한 광고·분석 스크립트가 설치되어 있지 않으며, 애널리틱스는 두지 않고 있습니다. Google AdSense는 도입 예정입니다. 도입하면 이 항목과 제목, 시행일을 함께 고칩니다.</p>'
        '<p>Google을 포함한 제3자 광고 사업자는 이용자의 이전 방문 기록을 바탕으로 광고를 게재하기 위해 쿠키를 사용할 수 있습니다. '
        'Google이 광고에 쿠키를 사용하는 방식은 <a href="https://policies.google.com/technologies/ads" target="_blank" rel="noopener">Google 광고 정책</a>에서 확인할 수 있습니다.</p>'
        '<p>쿠키 저장을 거부하려면 브라우저 설정에서 쿠키를 차단하거나 저장된 쿠키를 삭제하면 됩니다. 맞춤형 광고만 끄려면 '
        '<a href="https://myadcenter.google.com" target="_blank" rel="noopener">Google 광고 설정(myadcenter.google.com)</a>에서 ‘맞춤형 광고’를 끄면 됩니다. '
        '쿠키를 거부해도 사이트의 글과 지도는 그대로 볼 수 있습니다.</p>'))
    secs.append(_legal_sec(8, "p08", "정보주체의 권리 및 행사 방법",
        '<p>이용자는 언제든지 자신의 개인정보에 대해 열람·정정·삭제·처리정지를 요구할 수 있습니다. 아래 개인정보 보호책임자 이메일로 요청하면 '
        '지체 없이 처리하고 결과를 알려드립니다. 법령에 따라 본인 확인이 필요한 경우에는 확인에 필요한 최소한의 정보만 요청할 수 있습니다.</p>'
        f'<p>행사 방법 — <a href="mailto:{CONTACT_EMAIL}?subject=%EA%B0%9C%EC%9D%B8%EC%A0%95%EB%B3%B4%20%EA%B6%8C%EB%A6%AC%20%EC%9A%94%EC%B2%AD">{CONTACT_EMAIL}</a></p>'))
    secs.append(_legal_sec(9, "p09", "파기 절차 및 방법",
        '<p>보유 기간이 끝나거나 처리 목적이 달성되면 지체 없이 파기합니다. 전자적 파일 형태는 복구할 수 없는 방법으로 삭제하고, '
        '종이에 출력된 정보는 분쇄하거나 소각합니다. 이용자의 브라우저 저장소에만 있는 댓글과 설정은 이용자가 브라우저 저장소를 지우면 함께 삭제됩니다.</p>'))
    secs.append(_legal_sec(10, "p10", "안전성 확보 조치",
        '<p>사이트는 HTTPS로만 연결되며, 운영자 외에는 개인정보에 접근할 수 없도록 이메일 계정과 관리자 권한에 2단계 인증과 접근 제한을 둡니다. '
        '정적 호스팅에는 이용자의 정보를 보관하는 서버 데이터베이스를 두지 않습니다.</p>'))
    secs.append(_legal_sec(11, "p11", "개인정보 보호책임자",
        '<dl class="legal-dl">'
        f'<dt>성명</dt><dd>{esc(PRIVACY_OFFICER)}</dd>'
        f'<dt>이메일</dt><dd><a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a></dd>'
        '</dl>'
        '<p>개인정보 처리에 관한 문의, 불만, 권리 행사는 위 이메일로 받습니다.</p>'))
    secs.append(_legal_sec(12, "p12", "권익침해 구제 방법",
        '<p>개인정보 침해로 인한 상담이나 구제가 필요하면 아래 기관에 연락할 수 있습니다.</p>'
        '<ul class="legal-list">'
        '<li>개인정보 분쟁조정위원회 — 국번 없이 1833-6972</li>'
        '<li>개인정보침해신고센터 — 국번 없이 118</li>'
        '<li>대검찰청 — 국번 없이 1301</li>'
        '<li>경찰청 — 국번 없이 182</li>'
        '</ul>'))
    secs.append(_legal_sec(13, "p13", "변경 고지",
        f'<p>이 방침을 바꾸면 시행일 전에 이 페이지에 새 내용과 시행일을 게시합니다. 이 방침의 시행일은 <b>{esc(LEGAL_EFFECTIVE)}</b>입니다.</p>'))

    body = f"""
<section class="page-head page-head--legal">
  <div class="grid-bg" aria-hidden="true"></div>
  <span class="reg reg--tl" aria-hidden="true"></span>
  <span class="reg reg--tr" aria-hidden="true"></span>
  <div class="wrap">
    <nav class="crumbs" aria-label="현재 위치">
      <a href="{prefix}">홈</a><span class="sep">/</span>
      <a href="{prefix}about/">소개</a><span class="sep">/</span>
      <span class="now">개인정보처리방침</span>
    </nav>
    <p class="kicker kicker--light"><span class="rule"></span>PRIVACY POLICY · 개인정보처리방침</p>
    <h1 class="page-mega"><span class="heavy">PRIVACY POLICY</span><span class="thin">PERSONAL INFORMATION</span></h1>
    <p class="page-ko">개인정보처리방침</p>
    <p class="lede">더 로일리 사우나 가이드(theloyly.kr)가 어떤 정보를 받고, 어디에 두고, 언제 지우는지 정리했습니다. 시행일 <span style="white-space:nowrap">{esc(LEGAL_EFFECTIVE)}</span>.</p>
  </div>
</section>

<div class="legal-body">
  <div class="wrap legal-grid">
    {_legal_side(_legal_toc(toc_items), "terms", "이용약관")}
    <article class="legal-doc">
      {_legal_meta()}
      {''.join(secs)}
    </article>
  </div>
</div>
"""
    return page_shell(prefix=prefix, active="about", head_html=h, body=body)


def build_privacy():
    d = WEB / "privacy"
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(privacy_page_html(), encoding="utf-8")


def terms_page_html() -> str:
    prefix = "../"
    url = absurl("terms/")
    title = f"이용약관 | {NAME_KO}"
    desc = (
        "더 로일리 사우나 가이드(theloyly.kr)의 이용약관입니다. 콘텐츠의 성격과 예약·결제, 저작권과 인용, 제휴·광고 표시 원칙, "
        "정보의 정확성과 면책, 댓글 운영 원칙, 준거법을 안내합니다."
    )
    webpage = {
        "@context": "https://schema.org", "@type": "WebPage", "@id": url, "url": url,
        "name": title, "description": desc, "inLanguage": "ko-KR",
        "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": f"{BASE}/"},
        "breadcrumb": {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{BASE}/"},
            {"@type": "ListItem", "position": 2, "name": "소개", "item": absurl("about/")},
            {"@type": "ListItem", "position": 3, "name": "이용약관", "item": url},
        ]},
    }
    h = head(
        title=title, desc=desc, canonical=url, prefix=prefix, og_image="assets/images/og/og-default.jpg",
        jsonld=[webpage],
        keywords="이용약관, 더 로일리 사우나 가이드, theloyly.kr, 저작권, 제휴, 광고, 면책, 댓글",
    )
    toc_items = [
        ("t01", "목적"),
        ("t02", "운영자와 문의"),
        ("t03", "콘텐츠의 성격과 예약·결제"),
        ("t04", "저작권과 인용"),
        ("t05", "제휴·광고의 표시"),
        ("t06", "정보의 정확성과 면책"),
        ("t07", "이용자의 의무"),
        ("t08", "댓글 운영"),
        ("t09", "약관의 변경"),
        ("t10", "준거법과 분쟁"),
        ("t11", "문의 및 시행일"),
    ]
    secs = []
    secs.append(_legal_sec(1, "t01", "목적",
        '<p>이 약관은 더 로일리 사우나 가이드(이하 “사이트”, <a href="' + BASE + '/">theloyly.kr</a>)가 제공하는 웹 저널, 사우나 지도, '
        'LÖYLY SCENT TABLE(향기 원소표), 가이드와 관련 서비스의 이용 조건과 절차, 운영자와 이용자의 권리·의무를 정합니다.</p>'))
    secs.append(_legal_sec(2, "t02", "운영자와 문의",
        '<dl class="legal-dl">'
        f'<dt>운영</dt><dd>{esc(LEGAL_OPERATOR)}</dd>'
        f'<dt>문의</dt><dd><a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a></dd>'
        f'<dt>개인정보 보호책임자</dt><dd>{esc(PRIVACY_OFFICER)}</dd>'
        '</dl>'
        '<p>서비스 이용, 저작권, 제휴·광고, 오류 정정에 관한 연락은 위 이메일로 받습니다. 영업일 기준 2~3일 안에 회신합니다.</p>'))
    secs.append(_legal_sec(3, "t03", "콘텐츠의 성격과 예약·결제",
        '<p>사이트는 사우나·온천·자연휴양림을 소개하는 정보·매거진 사이트입니다. 사이트는 시설 예약이나 결제를 대신 받지 않으며, '
        '결제 수단을 운영하지 않습니다.</p>'
        '<p>지도와 본문에서 연결하는 예약은 각 시설의 네이버 예약·공식 홈페이지에서 이루어집니다. 예약·취소·환불·이용에 관한 계약은 '
        '이용자와 해당 시설 사이에 성립하고, 사이트는 그 계약의 당사자가 아닙니다. 요금·영업시간·복장 등 시설 정보는 확인한 시점 기준이며 바뀔 수 있습니다.</p>'))
    secs.append(_legal_sec(4, "t04", "저작권과 인용",
        '<p>저널의 글과 편집 디자인에 대한 저작권은 운영자(FEI · 썬베어)에게 있습니다. 출처와 원문 링크를 밝히는 인용은 허용합니다.</p>'
        '<p>LÖYLY SCENT TABLE의 데이터(<code>/data/scent_elements.json</code>)는 <b>CC BY 4.0</b> 라이선스로 공개합니다. '
        '출처(더 로일리 사우나 가이드)를 표시하면 상업적 이용을 포함해 자유롭게 이용할 수 있습니다.</p>'
        '<p>사진은 각 캡션에 적힌 촬영자와 라이선스를 따릅니다. 사진만 따로 복사·재배포하려면 캡션의 라이선스 조건을 확인해 주세요.</p>'))
    secs.append(_legal_sec(5, "t05", "제휴·광고의 표시",
        '<p>사이트에는 제휴(어필리에이트) 링크와 유료 협찬 글(스폰서 저널)이 포함될 수 있습니다. 제휴 링크가 있는 글에는 글 첫 부분에 '
        '제휴 사실과 수수료를 받는다는 내용을 표시하고, 유료 협찬 글에는 제목 또는 첫 부분에 [광고]·스폰서 표시를 붙입니다.</p>'
        '<p>유료 게재라도 소개할 곳과 문장, 사진의 선택은 운영자가 정하며, 광고주가 본문을 검수하거나 내용을 바꾸지 않습니다. '
        '제휴 링크를 통한 상품 구매·예약은 판매처 또는 시설과 이용자 사이의 거래이며, 그 거래의 조건과 책임은 해당 사업자에게 있습니다.</p>'))
    secs.append(_legal_sec(6, "t06", "정보의 정확성과 면책",
        '<p>시설 정보(영업시간·요금·휴무·복장·예약 방법 등)는 확인한 시점 기준이며, 시설 사정으로 바뀔 수 있습니다. 방문·예약 전에 시설의 공식 안내를 확인해 주세요.</p>'
        '<p>사이트는 시설 이용·예약·이동 과정에서 생긴 손해나 사고에 대해 책임지지 않습니다. 글의 향기와 공간 서술은 후각과 공간 경험에 관한 정보이며, '
        '치료·예방 같은 의학적 효능을 단정하지 않습니다. 사이트의 내용은 의료·법률·세무 등 전문가의 자문을 대신하지 않습니다.</p>'
        '<p>사이트는 정적 웹사이트이며, 천재지변·호스팅 장애 등 운영자가 통제할 수 없는 사유로 일시 접속이 끊길 수 있습니다.</p>'))
    secs.append(_legal_sec(7, "t07", "이용자의 의무",
        '<p>이용자는 사이트를 이용하면서 다음 행위를 하지 않습니다.</p>'
        '<ul class="legal-list">'
        '<li>사이트의 정상 운영을 방해하거나 다른 사람의 권리를 침해하는 행위</li>'
        '<li>사이트의 글·사진·데이터를 무단으로 대량 수집·복제하거나 자동화 도구로 부정하게 접근하는 행위(검색 로봇의 일반 색인은 제외)</li>'
        '<li>댓글에 타인을 비방하거나 성적 표현, 불법 홍보, 광고·스팸을 올리는 행위</li>'
        '</ul>'))
    secs.append(_legal_sec(8, "t08", "댓글 운영",
        '<p>댓글은 성적 표현·음란/퇴폐·불법 홍보·광고/스팸(링크 도배, 카톡·텔레그램 유도, 전화번호) 등을 자동 검열로 차단하고, '
        '운영자 판단으로 숨김·삭제할 수 있습니다. 자동 검열을 통과했더라도 문제가 있다고 판단한 댓글은 삭제될 수 있습니다.</p>'
        '<p>현재 댓글은 이용자의 브라우저에만 임시 저장되는 미리보기 방식이며 서버로 전송되지 않습니다. 향후 GitHub Discussions(giscus)로 바꾸면 '
        '댓글은 GitHub 계정으로 작성되고 GitHub의 이용약관과 개인정보처리방침이 함께 적용됩니다.</p>'
        '<p>댓글 내용의 책임은 작성자에게 있으며, 사이트는 댓글을 서비스 운영에 필요한 범위에서 표시·보관할 수 있습니다.</p>'))
    secs.append(_legal_sec(9, "t09", "약관의 변경",
        '<p>운영자는 필요하면 이 약관을 바꿀 수 있습니다. 바꿀 때에는 시행일 전에 이 페이지에 새 내용과 시행일을 게시합니다. '
        '시행일 이후에도 사이트를 계속 이용하면 바뀐 약관에 동의한 것으로 봅니다.</p>'))
    secs.append(_legal_sec(10, "t10", "준거법과 분쟁",
        '<p>이 약관은 대한민국 법률을 따릅니다. 사이트 이용으로 운영자와 이용자 사이에 분쟁이 생기면 둘은 성실하게 협의하며, '
        '협의로 해결되지 않으면 대한민국의 관할 법원에 소를 제기할 수 있습니다.</p>'))
    secs.append(_legal_sec(11, "t11", "문의 및 시행일",
        '<dl class="legal-dl">'
        f'<dt>문의</dt><dd><a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a></dd>'
        f'<dt>운영</dt><dd>{esc(LEGAL_OPERATOR)}</dd>'
        f'<dt>시행일</dt><dd>{esc(LEGAL_EFFECTIVE)}</dd>'
        '</dl>'))

    body = f"""
<section class="page-head page-head--legal">
  <div class="grid-bg" aria-hidden="true"></div>
  <span class="reg reg--tl" aria-hidden="true"></span>
  <span class="reg reg--tr" aria-hidden="true"></span>
  <div class="wrap">
    <nav class="crumbs" aria-label="현재 위치">
      <a href="{prefix}">홈</a><span class="sep">/</span>
      <a href="{prefix}about/">소개</a><span class="sep">/</span>
      <span class="now">이용약관</span>
    </nav>
    <p class="kicker kicker--light"><span class="rule"></span>TERMS OF USE · 이용약관</p>
    <h1 class="page-mega"><span class="heavy">TERMS OF USE</span><span class="thin">RULES OF THE GUIDE</span></h1>
    <p class="page-ko">이용약관</p>
    <p class="lede">더 로일리 사우나 가이드(theloyly.kr)를 읽고 쓰는 일에 관한 약속입니다. 시행일 <span style="white-space:nowrap">{esc(LEGAL_EFFECTIVE)}</span>.</p>
  </div>
</section>

<div class="legal-body">
  <div class="wrap legal-grid">
    {_legal_side(_legal_toc(toc_items), "privacy", "개인정보처리방침")}
    <article class="legal-doc">
      {_legal_meta()}
      {''.join(secs)}
    </article>
  </div>
</div>
"""
    return page_shell(prefix=prefix, active="about", head_html=h, body=body)


def build_terms():
    d = WEB / "terms"
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(terms_page_html(), encoding="utf-8")


# ------------------------------------------------------------------ sitemap / rss / robots / 404
# ------------------------------------------------------------------ TREKKING / CAMPING pages
TK_REGION_ORDER = ["서울", "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주"]


def _tk_regions(courses):
    found = {c["region"] for c in courses}
    return [r for r in TK_REGION_ORDER if r in found] + sorted(found - set(TK_REGION_ORDER))


def _nearby_html(items) -> str:
    if not items:
        return ""
    links = "".join(
        f'<a href="../map/?place={attr(n["id"])}">{esc(n["name"])} <small>{n["km"]:g}km</small></a>'
        for n in items
    )
    return f'<p class="tk-near"><span>가까운 사우나·온천</span>{links}</p>'


def trek_card_html(c, i) -> str:
    return (
        f'<article class="tk-card" id="course-{c["id"]}" data-region="{attr(c["region"])}" data-diff="{attr(c["difficulty"])}">'
        f'<div class="tk-top"><span class="tk-no">{i + 1:02d}</span>'
        f'<span class="tk-tag tk-tag--{ {"쉬움": "easy", "보통": "mid", "어려움": "hard"}[c["difficulty"]] }">{esc(c["difficulty"])}</span>'
        f'<span class="tk-region">{esc(c["area"])}</span></div>'
        f'<h3 class="tk-name">{esc(c["name"])}</h3>'
        f'<p class="tk-hl">{esc(c["highlight"])}</p>'
        f'<dl class="tk-facts">'
        f'<div><dt>거리</dt><dd>{c["distance_km"]:g}km</dd></div>'
        f'<div><dt>시간</dt><dd>{esc(c["duration"])}</dd></div>'
        f'<div><dt>계절</dt><dd>{esc(c["season"])}</dd></div></dl>'
        f'{_nearby_html(c.get("nearby_sauna", []))}'
        f'<div class="tk-acts">'
        f'<a class="goto goto--book" href="{attr(c["official_url"])}" target="_blank" rel="noopener">공식 안내 ↗</a>'
        f'<a class="goto" href="../map/?place={attr(c["id"])}">지도에서 보기 ↑</a></div>'
        f'<p class="tk-src">{esc(c.get("official_label", "공식 안내"))}</p>'
        f'</article>'
    )


def camp_card_html(c, i) -> str:
    own_cls = {"국립": "nat", "공립": "pub", "사립": "pri"}[c["ownership"]]
    return (
        f'<article class="tk-card cp-card" id="camp-{c["id"]}" data-region="{attr(c["region"])}" data-own="{attr(c["ownership"])}">'
        f'<div class="tk-top"><span class="tk-no">{i + 1:02d}</span>'
        f'<span class="cp-own cp-own--{own_cls}">{esc(c["ownership"])}</span>'
        f'<span class="tk-region">{esc(c["area"])}</span></div>'
        f'<h3 class="tk-name">{esc(c["name"])}</h3>'
        f'<p class="cp-type">{esc(c["camp_type"])}</p>'
        f'<p class="tk-hl">{esc(c["highlight"])}</p>'
        f'<dl class="tk-facts"><div><dt>예약처</dt><dd>{esc(c["booking_info"])}</dd></div></dl>'
        f'{_nearby_html(c.get("nearby_sauna", []))}'
        f'<div class="tk-acts">'
        f'<a class="goto goto--book" href="{attr(c["official_url"])}" target="_blank" rel="noopener">공식·예약 페이지 ↗</a>'
        f'<a class="goto" href="../map/?place={attr(c["id"])}">지도에서 보기 ↑</a></div>'
        f'<p class="tk-src">{esc(c.get("official_label", "공식 안내"))}</p>'
        f'</article>'
    )


def build_trekking():
    url = absurl("trekking/")
    title = f"국내 트레킹 코스 추천 — 국립공원·숲길·둘레길·올레길 {TREK_TOTAL}선 | {NAME_KO}"
    desc = (
        f"국립공원공단·산림청·제주·지자체 공식 안내로 고른 국내 유명 트레킹 코스 {TREK_TOTAL}곳. "
        "설악산 울산바위, 오대산 선재길, 한라산, 지리산 둘레길, 사려니숲길, 제주 올레길, 내장산, 주왕산, 변산반도 등 "
        "코스별 거리·시간·난이도·계절과 가까운 사우나·온천을 함께 안내합니다."
    )
    keywords = "트레킹 코스, 등산 코스 추천, 국내 트레킹, 설악산 울산바위, 오대산 선재길, 한라산 어리목, 지리산 둘레길, 제주 올레길, 사려니숲길, 내장산, 주왕산, 변산반도, 사우나 여행"
    regions = _tk_regions(TREK_COURSES)
    reg_chips = '<button type="button" class="chip is-on" data-tk-reg="all">전체 <span class="n">' + str(TREK_TOTAL) + '</span></button>' + "".join(
        f'<button type="button" class="chip" data-tk-reg="{attr(r)}">{esc(r)} <span class="n">{sum(1 for c in TREK_COURSES if c["region"] == r)}</span></button>'
        for r in regions
    )
    diff_chips = "".join(
        f'<button type="button" class="chip{" is-on" if d == "전체" else ""}" data-tk-diff="{attr(d)}">{esc(d)} <span class="n">{TREK_TOTAL if d == "전체" else sum(1 for c in TREK_COURSES if c["difficulty"] == d)}</span></button>'
        for d in ["전체", "쉬움", "보통", "어려움"]
    )
    cards = "".join(trek_card_html(c, i) for i, c in enumerate(TREK_COURSES))
    items = [
        {"@type": "ListItem", "position": i + 1, "name": c["name"], "url": f"{url}#course-{c['id']}",
         "item": {"@type": "TouristAttraction", "name": c["name"], "description": c["highlight"],
                  "address": c["area"], "geo": {"@type": "GeoCoordinates", "latitude": c["lat"], "longitude": c["lng"]},
                  "url": c["official_url"]}}
        for i, c in enumerate(TREK_COURSES)
    ]
    webpage = {"@context": "https://schema.org", "@type": "WebPage", "@id": url, "url": url, "name": title, "description": desc,
               "inLanguage": "ko-KR", "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": f"{BASE}/"},
               "breadcrumb": {"@type": "BreadcrumbList", "itemListElement": [
                   {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{BASE}/"},
                   {"@type": "ListItem", "position": 2, "name": "트레킹 코스", "item": url}]}}
    itemlist = {"@context": "https://schema.org", "@type": "ItemList", "name": f"국내 트레킹 코스 {TREK_TOTAL}선", "url": url,
                "numberOfItems": len(items), "itemListElement": items}
    h = head(title=title, desc=desc, canonical=url, prefix="../", og_image="assets/images/og/og-default.jpg",
             jsonld=[webpage, itemlist], keywords=keywords)
    body = f"""
<section class="page-head">
  <div class="grid-bg" aria-hidden="true"></div>
  <div class="wrap">
    <p class="kicker kicker--light"><span class="rule"></span>TREKKING · 사우나와 함께 걷는 길</p>
    <h1 class="page-mega"><span class="heavy">TREK &amp; SOAK</span><span class="thin">{TREK_TOTAL} COURSES</span></h1>
    <p class="page-ko">국내 유명 트레킹 코스 {TREK_TOTAL}선 — 걷고 나면 사우나·온천이 가까이</p>
    <p class="lede">국립공원공단·산림청·제주·지자체 공식 안내를 바탕으로 고른 트레킹 코스입니다. 설악산과 오대산, 지리산과 한라산, 내장산 단풍길과 제주 올레길까지 —
      코스마다 거리·소요 시간·난이도·추천 계절과 <strong>가까운 사우나·온천</strong>을 함께 적었습니다.
      카드의 <strong>공식 안내 ↗</strong>로 국립공원 탐방코스·지자체 안내를 확인하고, <strong>지도에서 보기 ↑</strong>를 누르면 <a href="../map/">사우나 지도</a>에 같은 위치가 표시됩니다.
      코스의 거리와 시간은 기관의 공식 안내 기준이며 탐방로 통제·기상·계절 운영에 따라 달라질 수 있으니 출발 전 공식 안내에서 입산 시간과 통제 여부를 꼭 확인하세요.</p>
  </div>
</section>

<section class="tk-sec" aria-label="트레킹 코스 목록">
  <div class="wrap">
    <div class="tk-filters">
      <div class="chips" id="tkRegionChips" role="group" aria-label="지역 필터">{reg_chips}</div>
      <div class="chips" id="tkDiffChips" role="group" aria-label="난이도 필터">{diff_chips}</div>
      <p class="tk-status" id="tkStatus" role="status" aria-live="polite">전체 {TREK_TOTAL}개 코스</p>
    </div>
    <div class="tk-grid" id="tkGrid">{cards}</div>
    <p class="tk-note">{esc(TREK["note"])} 함께 보기 · <a href="../camping/">국내 캠핑지 {CAMP_TOTAL}곳</a> · <a href="../map/">전국 사우나 지도</a> · <a href="../#scent-table">사우나 오일 원소표</a></p>
  </div>
</section>
<script>
(function(){{
  var cards = Array.prototype.slice.call(document.querySelectorAll('#tkGrid .tk-card'));
  var regB = Array.prototype.slice.call(document.querySelectorAll('#tkRegionChips [data-tk-reg]'));
  var difB = Array.prototype.slice.call(document.querySelectorAll('#tkDiffChips [data-tk-diff]'));
  var st = document.getElementById('tkStatus');
  var f = {{ reg: 'all', diff: '전체' }};
  function apply(){{
    var n = 0;
    cards.forEach(function(c){{
      var ok = (f.reg === 'all' || c.getAttribute('data-region') === f.reg) && (f.diff === '전체' || c.getAttribute('data-diff') === f.diff);
      c.hidden = !ok; if (ok) n++;
    }});
    regB.forEach(function(b){{ var on = b.getAttribute('data-tk-reg') === f.reg; b.classList.toggle('is-on', on); b.setAttribute('aria-pressed', on ? 'true' : 'false'); }});
    difB.forEach(function(b){{ var on = b.getAttribute('data-tk-diff') === f.diff; b.classList.toggle('is-on', on); b.setAttribute('aria-pressed', on ? 'true' : 'false'); }});
    if (st) st.textContent = (f.reg === 'all' ? '전체' : f.reg) + ' · ' + f.diff + ' · ' + n + '개 코스';
  }}
  regB.forEach(function(b){{ b.addEventListener('click', function(){{ f.reg = b.getAttribute('data-tk-reg'); apply(); }}); }});
  difB.forEach(function(b){{ b.addEventListener('click', function(){{ f.diff = b.getAttribute('data-tk-diff'); apply(); }}); }});
  apply();
}})();
</script>
"""
    out = page_shell(prefix="../", active="trek", head_html=h, body=body, body_attrs='data-page="trekking"')
    d = WEB / "trekking"
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(out, encoding="utf-8")


def build_camping():
    url = absurl("camping/")
    title = f"국내 캠핑장 추천 — 국립·공립·사립 캠핑지 {CAMP_TOTAL}곳 | {NAME_KO}"
    desc = (
        f"국립공원 야영장 {CAMP_COUNT['국립']}곳, 지자체 공립 캠핑장 {CAMP_COUNT['공립']}곳, 전국 유명 사립 캠핑장 {CAMP_COUNT['사립']}곳 — "
        f"국립·공립·사립으로 나눠 정리한 국내 캠핑지 {CAMP_TOTAL}곳. "
        "설악동·사기막·뱀사골·덕유대 국립공원 야영장, 자라섬·난지·노을·연곡 솔향기 공립 캠핑장, 가평·양평·포천·홍천·태안 유명 사립 캠핑장과 예약처·지도를 안내합니다."
    )
    keywords = "국내 캠핑장 추천, 캠핑장, 국립공원 야영장, 공립 캠핑장, 사립 캠핑장, 오토캠핑, 글램핑, 설악동 야영장, 자라섬 캠핑장, 난지 캠핑장, 노을 캠핑장, 연곡 솔향기, 가평 캠핑장, 양평 캠핑장, 포천 캠핑장, 태안 캠핑장"
    regions = [r for r in TK_REGION_ORDER if any(c["region"] == r for c in CAMP_SITES)] + sorted({c["region"] for c in CAMP_SITES} - set(TK_REGION_ORDER))
    own_chips = (
        f'<button type="button" class="chip is-on" data-cp-own="전체">전체 <span class="n">{CAMP_TOTAL}</span></button>'
        + "".join(f'<button type="button" class="chip" data-cp-own="{o}">{o} <span class="n">{CAMP_COUNT[o]}</span></button>' for o in OWNERSHIPS)
    )
    reg_chips = '<button type="button" class="chip is-on" data-cp-reg="all">전체 <span class="n">' + str(CAMP_TOTAL) + '</span></button>' + "".join(
        f'<button type="button" class="chip" data-cp-reg="{attr(r)}">{esc(r)} <span class="n">{sum(1 for c in CAMP_SITES if c["region"] == r)}</span></button>'
        for r in regions
    )
    cards = "".join(camp_card_html(c, i) for i, c in enumerate(CAMP_SITES))
    items = [
        {"@type": "ListItem", "position": i + 1, "name": c["name"], "url": f"{url}#camp-{c['id']}",
         "item": {"@type": "Campground", "name": c["name"], "description": c["highlight"], "address": c["area"],
                  "geo": {"@type": "GeoCoordinates", "latitude": c["lat"], "longitude": c["lng"]}, "url": c["official_url"]}}
        for i, c in enumerate(CAMP_SITES)
    ]
    webpage = {"@context": "https://schema.org", "@type": "WebPage", "@id": url, "url": url, "name": title, "description": desc,
               "inLanguage": "ko-KR", "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": f"{BASE}/"},
               "breadcrumb": {"@type": "BreadcrumbList", "itemListElement": [
                   {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{BASE}/"},
                   {"@type": "ListItem", "position": 2, "name": "캠핑지", "item": url}]}}
    itemlist = {"@context": "https://schema.org", "@type": "ItemList", "name": f"국내 캠핑지 {CAMP_TOTAL}곳 — 국립·공립·사립", "url": url,
                "numberOfItems": len(items), "itemListElement": items}
    h = head(title=title, desc=desc, canonical=url, prefix="../", og_image="assets/images/og/og-default.jpg",
             jsonld=[webpage, itemlist], keywords=keywords)
    body = f"""
<section class="page-head">
  <div class="grid-bg" aria-hidden="true"></div>
  <div class="wrap">
    <p class="kicker kicker--light"><span class="rule"></span>CAMPING · 국립 · 공립 · 사립 국내 캠핑지</p>
    <h1 class="page-mega"><span class="heavy">CAMP &amp; SOAK</span><span class="thin">{CAMP_TOTAL} SITES</span></h1>
    <p class="page-ko">국내 유명 캠핑지 {CAMP_TOTAL}곳 — 국립 {CAMP_COUNT['국립']} · 공립 {CAMP_COUNT['공립']} · 사립 {CAMP_COUNT['사립']}</p>
    <p class="lede">한국관광공사 고캠핑, 국립공원공단 예약시스템, 지자체·시설관리공단, 캠핑장 공식 페이지를 확인해 고른 국내 캠핑지입니다.
      <strong>국립</strong>은 국립공원공단이 운영하는 국립공원 야영장 {CAMP_COUNT['국립']}곳, <strong>공립</strong>은 지자체·시설관리공단이 운영하는 야영장 {CAMP_COUNT['공립']}곳,
      <strong>사립</strong>은 전국적으로 이름난 오토캠핑·글램핑장 {CAMP_COUNT['사립']}곳입니다.
      캠핑지마다 예약처와 공식 페이지, 가까운 사우나·온천을 함께 적었습니다. <strong>지도에서 보기 ↑</strong>를 누르면 <a href="../map/">사우나 지도</a>에 같은 위치와 국립·공립·사립 구분이 표시됩니다.
      요금·운영 기간·예약 방식은 바뀔 수 있으니 방문 전 공식 페이지와 예약처에서 확인하세요.</p>
  </div>
</section>

<section class="tk-sec" aria-label="캠핑지 목록">
  <div class="wrap">
    <div class="tk-filters">
      <div class="chips" id="cpOwnChips" role="group" aria-label="운영 주체 필터">{own_chips}</div>
      <div class="chips" id="cpRegChips" role="group" aria-label="지역 필터">{reg_chips}</div>
      <p class="tk-status" id="cpStatus" role="status" aria-live="polite">전체 {CAMP_TOTAL}곳 · 국립 {CAMP_COUNT['국립']} · 공립 {CAMP_COUNT['공립']} · 사립 {CAMP_COUNT['사립']}</p>
    </div>
    <div class="tk-grid" id="cpGrid">{cards}</div>
    <p class="tk-note">{esc(CAMP["note"])} 함께 보기 · <a href="../trekking/">국내 트레킹 코스 {TREK_TOTAL}선</a> · <a href="../map/">전국 사우나 지도</a> · <a href="../#scent-table">사우나 오일 원소표</a></p>
  </div>
</section>
<script>
(function(){{
  var cards = Array.prototype.slice.call(document.querySelectorAll('#cpGrid .tk-card'));
  var ownB = Array.prototype.slice.call(document.querySelectorAll('#cpOwnChips [data-cp-own]'));
  var regB = Array.prototype.slice.call(document.querySelectorAll('#cpRegChips [data-cp-reg]'));
  var st = document.getElementById('cpStatus');
  var f = {{ own: '전체', reg: 'all' }};
  function apply(){{
    var n = 0;
    cards.forEach(function(c){{
      var ok = (f.own === '전체' || c.getAttribute('data-own') === f.own) && (f.reg === 'all' || c.getAttribute('data-region') === f.reg);
      c.hidden = !ok; if (ok) n++;
    }});
    ownB.forEach(function(b){{ var on = b.getAttribute('data-cp-own') === f.own; b.classList.toggle('is-on', on); b.setAttribute('aria-pressed', on ? 'true' : 'false'); }});
    regB.forEach(function(b){{ var on = b.getAttribute('data-cp-reg') === f.reg; b.classList.toggle('is-on', on); b.setAttribute('aria-pressed', on ? 'true' : 'false'); }});
    if (st) st.textContent = (f.own === '전체' ? '전체' : f.own) + ' · ' + (f.reg === 'all' ? '전국' : f.reg) + ' · ' + n + '곳';
  }}
  ownB.forEach(function(b){{ b.addEventListener('click', function(){{ f.own = b.getAttribute('data-cp-own'); apply(); }}); }});
  regB.forEach(function(b){{ b.addEventListener('click', function(){{ f.reg = b.getAttribute('data-cp-reg'); apply(); }}); }});
  apply();
}})();
</script>
"""
    out = page_shell(prefix="../", active="camp", head_html=h, body=body, body_attrs='data-page="camping"')
    d = WEB / "camping"
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(out, encoding="utf-8")


# ------------------------------------------------------------------ TEA 차 저널 (2027-01-02 신설)
def tea_reading_time(t) -> int:
    if t.get("read_min"):
        return int(t["read_min"])
    chars = sum(len(b.get("v", "")) for b in (t.get("body") or t.get("blocks") or []) if b["t"] in ("p", "h", "quote", "memo"))
    return max(2, round(chars / 480))


def tea_alt(cap: str, fallback: str) -> str:
    if not cap:
        return fallback
    a = cap.split(" 사진 · ")[0].strip()
    return a or fallback


def tea_sources_html(t) -> str:
    groups = t.get("sources") or []
    if not groups:
        return ""
    out = [
        '<section class="tea-sources" id="sources" aria-labelledby="teaSourcesTitle">',
        '<h2 class="tea-sources-title" id="teaSourcesTitle">사진 출처 · 참고 자료</h2>',
        '<p class="tea-sources-note">사진은 자유 라이선스와 공공 도메인 자료만 사용했고, 각 사진 아래 캡션에도 작가와 라이선스를 적었습니다. 본문의 역사·제다·화학 수치는 아래 자료로 확인했습니다.</p>',
    ]
    for g in groups:
        out.append(f'<h3 class="tea-src-h">{esc(g.get("group", ""))}</h3><ul class="tea-src-list">')
        for it in g.get("items", []):
            label = esc(it.get("label", ""))
            if it.get("url"):
                out.append(f'<li><a href="{attr(it["url"])}" target="_blank" rel="noopener">{label}</a></li>')
            else:
                out.append(f'<li>{label}</li>')
        out.append("</ul>")
    out.append("</section>")
    return "".join(out)


def tea_card_html(t) -> str:
    url = f'{t["slug"]}/'
    return (
        f'<a class="tea-card" href="{attr(url)}">'
        f'<div class="tea-card-media"><img src="{img_src(t["hero"], "../")}" alt="{attr(tea_alt(t.get("heroCap", ""), t["title"]))}" loading="lazy" decoding="async" width="1600" height="1067"></div>'
        f'<div class="tea-card-body">'
        f'<div class="tea-card-top"><span class="tea-no">ISSUE {t["num"]:02d}</span><span class="tea-cat">{esc(t.get("category", ""))}</span></div>'
        f'<h2 class="tea-card-title">{esc(t["title"])}</h2>'
        f'<p class="tea-card-sub">{esc(t.get("subtitle", ""))}</p>'
        f'<p class="tea-card-dek">{esc(t.get("dek", ""))}</p>'
        f'<div class="tea-card-foot"><span>{esc(t.get("dateLabel") or t.get("date", ""))} · {esc(iso_date(t.get("datePublished") or t.get("date")))}</span>'
        f'<span>읽는 데 {tea_reading_time(t)}분</span><span class="tea-go">읽기 <span aria-hidden="true">→</span></span></div>'
        f'</div></a>'
    )


def build_tea_index():
    url = absurl("tea/")
    title = f'TEA · 차 저널 | {NAME_KO}'
    desc = TEA.get("description") or "차나무 한 잎에서 여섯 차류로 갈라지는 차의 지도와 제다, 물과 다구, 사우나 뒤의 한 잔을 연재하는 차 저널입니다."
    keywords = "차 저널, 차, 6대 차류, 녹차, 백차, 황차, 우롱차, 홍차, 흑차, 제다, 차밭, 사우나 차, 더 로일리 사우나 가이드"
    cards = "".join(tea_card_html(t) for t in reversed(TEA_ISSUES))
    webpage = {
        "@context": "https://schema.org", "@type": "CollectionPage", "@id": url, "url": url, "name": title, "description": desc,
        "inLanguage": "ko-KR", "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": f"{BASE}/"},
        "breadcrumb": {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{BASE}/"},
            {"@type": "ListItem", "position": 2, "name": "TEA · 차 저널", "item": url}]},
    }
    blog = {
        "@context": "https://schema.org", "@type": "Blog", "@id": url, "url": url, "name": f"TEA · 차 저널 | {NAME_KO}", "description": desc,
        "inLanguage": "ko-KR", "publisher": {"@type": "Organization", "name": SITE_NAME, "url": f"{BASE}/"},
        "blogPost": [
            {"@type": "BlogPosting", "headline": t["title"], "url": absurl(f'tea/{t["slug"]}/'),
             "datePublished": iso_date(t.get("datePublished") or t.get("date")), "image": img_abs(t["hero"]),
             "articleSection": t.get("category", ""), "description": t.get("dek") or t.get("subtitle", "")}
            for t in TEA_ISSUES
        ],
    }
    h = head(title=title, desc=desc, canonical=url, prefix="../", og_image="assets/images/og/tea.jpg",
             jsonld=[webpage, blog], keywords=keywords)
    body = f"""
<section class="page-head">
  <div class="grid-bg" aria-hidden="true"></div>
  <div class="wrap">
    <p class="kicker kicker--light"><span class="rule"></span>TEA · 차 저널</p>
    <h1 class="page-mega"><span class="heavy">TEA JOURNAL</span><span class="thin">ONE LEAF, SIX ROADS</span></h1>
    <p class="page-ko">차 저널 — 같은 잎이 여섯 갈래로 갈라지는 시간</p>
    <p class="lede">차나무 한 그루, 카멜리아 시넨시스의 잎에서 나오는 여섯 차류(녹차·백차·황차·청차(우롱)·홍차·흑차)를 에세이로 풀어내는 차 저널입니다.
      찻잎 세포 속 효소와 물 분자, 그리고 실크로드와 런던 찻집을 오가며 차의 지도를 그리고, 사우나·온천 뒤의 한 잔으로 돌아옵니다.
      <strong>매주 월·수·금 낮 12시</strong>에 새 편이 올라갑니다. 사우나 저널은 <a href="../#journal">홈 저널</a>에서 이어집니다.</p>
  </div>
</section>

<section class="tk-sec tea-sec" aria-label="차 저널 목록">
  <div class="wrap">
    <div class="tea-list" id="teaList">{cards}</div>
    <p class="tk-note">{esc(TEA.get("note", ""))} 함께 보기 · <a href="../#journal">사우나 저널</a> · <a href="../map/">전국 사우나 지도</a> · <a href="../#scent-table">사우나 오일 원소표</a> · <a href="../trekking/">국내 트레킹 코스</a></p>
  </div>
</section>
"""
    out = page_shell(prefix="../", active="tea", head_html=h, body=body, body_attrs='data-page="tea"')
    d = WEB / "tea"
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(out, encoding="utf-8")


def build_tea_issue(t):
    slug = t["slug"]
    prefix = "../../"
    url = absurl(f"tea/{slug}/")
    title = f'{t["title"]} | TEA · 차 저널 | {NAME_KO}'
    desc = t.get("dek") or t.get("subtitle") or ""
    hero_abs = img_abs(t["hero"])
    date_pub = iso_date(t.get("datePublished") or t.get("date"))
    date_mod = iso_date(t.get("dateModified") or date_pub)
    date_iso = f"{date_pub}T12:00:00+09:00"
    date_mod_iso = f"{date_mod}T12:00:00+09:00"
    author = t.get("author") or TEA_AUTHOR

    article = {
        "@context": "https://schema.org", "@type": "Article",
        "headline": t["title"], "description": desc, "image": [hero_abs], "url": url,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "datePublished": date_iso, "dateModified": date_mod_iso, "inLanguage": "ko-KR",
        "articleSection": f'TEA · 차 저널', "genre": "차 에세이",
        "keywords": ["차 저널", "6대 차류", "차", "제다", t.get("category", ""), t["title"]] + list(t.get("keywords") or []),
        "author": {"@type": "Organization", "name": author, "url": absurl("about/")},
        "publisher": {"@type": "Organization", "name": SITE_NAME, "url": f"{BASE}/", "logo": {"@type": "ImageObject", "url": absurl("assets/brand/favicon.png")}},
        "isPartOf": {"@type": "Blog", "name": f"TEA · 차 저널 | {NAME_KO}", "url": absurl("tea/")},
    }
    breadcrumb = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{BASE}/"},
            {"@type": "ListItem", "position": 2, "name": "TEA · 차 저널", "item": absurl("tea/")},
            {"@type": "ListItem", "position": 3, "name": t["title"], "item": url},
        ],
    }
    h = head(
        title=title, desc=desc, canonical=url, prefix=prefix, og_image=f"assets/images/og/tea-{slug}.jpg", og_type="article",
        jsonld=[article, breadcrumb],
        keywords=f'{t["title"]}, ' + ", ".join(list(t.get("keywords") or [])[:8]),
        article_meta={"article:published_time": date_iso, "article:modified_time": date_mod_iso,
                      "article:section": "TEA · 차 저널", "article:author": author},
    )

    parts = []
    for b in (t.get("body") or t.get("blocks") or []):
        bt = b.get("t")
        if bt == "p":
            cls = ' class="lead"' if b.get("lead") else ""
            parts.append(f"<p{cls}>{esc(b.get('v', ''))}</p>")
        elif bt == "h":
            parts.append(f'<h2 class="art-h">{esc(b.get("v", ""))}</h2>')
        elif bt == "quote":
            parts.append(f'<blockquote class="art-quote"><p>{esc(b.get("v", ""))}</p></blockquote>')
        elif bt == "memo":
            parts.append(
                f'<aside class="tea-memo" role="note"><span class="tea-memo-k">{esc(b.get("title", "백과사전 메모"))}</span>'
                f'<p>{esc(b.get("v", ""))}</p></aside>'
            )
        elif bt == "img":
            cap = b.get("cap", "")
            parts.append(
                f'<figure class="art-fig wide"><img src="{img_src(b["src"], prefix)}" alt="{attr(tea_alt(cap, t["title"]))}" loading="lazy" decoding="async">'
                f"<figcaption>{esc(cap)}</figcaption></figure>"
            )

    idx = [x["slug"] for x in TEA_ISSUES].index(slug)
    pager_html = ""
    if TEA_TOTAL > 1:
        prev_t = TEA_ISSUES[idx - 1] if idx > 0 else TEA_ISSUES[-1]
        next_t = TEA_ISSUES[idx + 1] if idx < TEA_TOTAL - 1 else TEA_ISSUES[0]

        def pg(x, direction):
            return (
                f'<a class="{direction}" href="{prefix}tea/{x["slug"]}/">'
                f'<span class="pg-img"><img src="{img_src(x["hero"], prefix)}" alt="" loading="lazy" decoding="async"></span>'
                f'<span><span class="pg-k">{"← 이전 차 저널" if direction == "prev" else "다음 차 저널 →"} · {x["num"]:02d}</span>'
                f'<span class="pg-t" style="display:block">{esc(x["title"])}</span></span></a>'
            )
        pager_html = f'<nav class="pager" aria-label="다른 차 저널">{pg(prev_t, "prev")}{pg(next_t, "next")}</nav>'

    body = f"""
<div class="read-bar" id="readBar" aria-hidden="true"></div>
<article class="art tea-art" itemscope itemtype="https://schema.org/Article">
  <header class="art-head">
    <div class="grid-bg" aria-hidden="true"></div>
    <span class="reg reg--tl" aria-hidden="true"></span>
    <span class="reg reg--tr" aria-hidden="true"></span>
    <div class="wrap">
      <div class="art-head-in">
        <nav class="crumbs" aria-label="현재 위치">
          <a href="{prefix}">홈</a><span class="sep">/</span>
          <a href="{prefix}tea/">TEA · 차 저널</a><span class="sep">/</span>
          <span class="now">Issue {t["num"]:02d}</span>
        </nav>
        <p class="kicker kicker--light art-eyebrow"><span class="rule"></span>TEA JOURNAL {t["num"]:02d} · {esc(t.get("category", ""))}</p>
        <h1 class="art-title" itemprop="headline">{esc(t["title"])}</h1>
        <p class="art-dek" itemprop="description">{esc(desc)}</p>
        <div class="art-meta">
          <b itemprop="author">{esc(author)}</b><span class="sep"></span>
          <time datetime="{date_pub}" itemprop="datePublished">{esc(t.get("dateLabel") or date_pub)} <span lang="en">({date_pub})</span></time><span class="sep"></span>
          <span>읽는 데 {tea_reading_time(t)}분</span><span class="sep"></span>
          <span>차 저널 {t["num"]:02d}</span>
        </div>
      </div>
    </div>
  </header>

  <div class="art-hero">
    <figure>
      <img src="{img_src(t["hero"], prefix)}" alt="{attr(tea_alt(t.get("heroCap", ""), t["title"]))}" fetchpriority="high" decoding="async" itemprop="image">
      <figcaption>{esc(t.get("heroCap", ""))}</figcaption>
    </figure>
  </div>

  <div class="art-body">
    <div class="wrap">
      <div class="art-body-in tea-body" itemprop="articleBody">
        {''.join(parts)}
        {tea_sources_html(t)}
      </div>
    </div>
  </div>

  <footer class="art-foot">
    <div class="wrap">
      <div class="art-foot-in">
        <div class="author-box">
          {MARK}
          <div>
            <div class="ab-k">Written by</div>
            <div class="ab-n">{esc(author)}</div>
            <div class="ab-d">자연환경과 사람의 회복을 연구하는 FEI · HEL과 썬베어가 차와 사우나의 문화를 기록합니다.</div>
          </div>
          <a class="textlink" href="{prefix}about/">소개 보기 <span aria-hidden="true">→</span></a>
        </div>
        {pager_html}
        <div class="pager-cta">
          <a class="btn btn--ghost btn--sm" href="{prefix}tea/">차 저널 전체 보기</a>
          <a class="btn btn--ghost btn--sm" href="{prefix}#journal">사우나 저널 보기 <span class="arr" aria-hidden="true">→</span></a>
          <a class="btn btn--ghost btn--sm" href="{prefix}map/">사우나 지도에서 보기 <span class="arr" aria-hidden="true">→</span></a>
        </div>
      </div>
    </div>
  </footer>
</article>
{comments_section(prefix, f"tea/{slug}", t["title"])}
"""
    script = """<script>
(function(){var bar=document.getElementById('readBar');if(!bar)return;var body=document.querySelector('.art-body-in');
function upd(){var r=body.getBoundingClientRect(),h=r.height-window.innerHeight+320,top=-r.top+120;var p=h>0?Math.max(0,Math.min(1,top/h)):0;bar.style.width=(p*100).toFixed(1)+'%';}
window.addEventListener('scroll',upd,{passive:true});window.addEventListener('resize',upd);upd();})();
</script>""" + comments_script(prefix)
    out = page_shell(prefix=prefix, active="tea", head_html=h, body=body, extra_scripts=script, body_attrs='data-page="tea-issue"')
    d = WEB / "tea" / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(out, encoding="utf-8")


def build_sitemap():
    def _mod(j):
        return iso_date(j.get("dateModified") or j.get("datePublished"))
    latest_date = max(max(iso_date(j.get("datePublished")) for j in JOURNALS), max(_mod(j) for j in JOURNALS))
    rows = []
    rows.append(f"""  <url>
    <loc>{BASE}/</loc>
    <lastmod>{latest_date}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>1.0</priority>
    <image:image><image:loc>{absurl('assets/images/og/og-default.jpg')}</image:loc><image:title>{saxutils.escape(NAME_KO)} — 사우나 추천 · 프라이빗 사우나 지도</image:title></image:image>
  </url>""")
    rows.append(f"""  <url>
    <loc>{absurl('map/')}</loc>
    <lastmod>{latest_date}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.9</priority>
  </url>""")
    rows.append(f"""  <url>
    <loc>{absurl('about/')}</loc>
    <lastmod>{latest_date}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.6</priority>
  </url>""")
    for tslug, tpri in (("trekking", "0.9"), ("camping", "0.9")):
        rows.append(f"""  <url>
    <loc>{absurl(tslug + '/')}</loc>
    <lastmod>{iso_date("2026-12-29")}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>{tpri}</priority>
  </url>""")
    if TEA_ISSUES:
        tea_latest = max(iso_date(t.get("datePublished") or t.get("date")) for t in TEA_ISSUES)
        rows.append(f"""  <url>
    <loc>{absurl('tea/')}</loc>
    <lastmod>{tea_latest}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.9</priority>
  </url>""")
        for t in TEA_ISSUES:
            rows.append(f"""  <url>
    <loc>{absurl('tea/' + t["slug"] + '/')}</loc>
    <lastmod>{iso_date(t.get("datePublished") or t.get("date"))}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
    <image:image><image:loc>{img_abs(t["hero"])}</image:loc><image:title>{saxutils.escape(t["title"])} — {saxutils.escape(NAME_KO)}</image:title></image:image>
  </url>""")
    for gslug, gpri in (("private-sauna", "0.9"), ("scent-blending", "0.9")):
        rows.append(f"""  <url>
    <loc>{absurl(f'guide/{gslug}/')}</loc>
    <lastmod>{latest_date}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>{gpri}</priority>
  </url>""")
    for rslug, _rname, _ren, _ritems in region_pages():
        rows.append(f"""  <url>
    <loc>{absurl(f'guide/{rslug}-sauna/')}</loc>
    <lastmod>{latest_date}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.8</priority>
  </url>""")
    for j in JOURNALS:
        d = _mod(j)
        rows.append(f"""  <url>
    <loc>{absurl(f'journal/{j["id"]}/')}</loc>
    <lastmod>{d}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
    <image:image><image:loc>{img_abs(j["hero"])}</image:loc><image:title>{saxutils.escape(j["title"])} — {saxutils.escape(NAME_KO)}</image:title></image:image>
  </url>""")
    for slug in ("privacy", "terms"):
        rows.append(f"""  <url>
    <loc>{absurl(slug + '/')}</loc>
    <lastmod>{LEGAL_EFFECTIVE}</lastmod>
    <changefreq>yearly</changefreq>
    <priority>0.3</priority>
  </url>""")
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">
{chr(10).join(rows)}
</urlset>
"""
    (WEB / "sitemap.xml").write_text(xml, encoding="utf-8")


def rss_description_html(j) -> str:
    out = [f"<p><strong>{esc(j['dek'])}</strong></p>"]
    out.append(f'<p><img src="{img_abs(j["hero"])}" alt="{attr(alt_from_cap(j["heroCap"], j["title"]))}" /></p>')
    out.append(f"<p>{esc(j['heroCap'])}</p>")
    for b in j["blocks"]:
        t = b.get("t")
        if t == "p":
            out.append(f"<p>{esc(b.get('v', ''))}</p>")
        elif t == "h":
            out.append(f"<h3>{esc(b.get('v', ''))}</h3>")
        elif t == "quote":
            by = f" — {esc(b.get('by'))}" if b.get("by") else ""
            out.append(f"<blockquote><p>{esc(b.get('v', ''))}</p><p>{by}</p></blockquote>")
    out.append(f"<p>글 · {esc(AUTHOR)} | {absurl(f'journal/{j['id']}/')}</p>")
    return "\n".join(out)


def tea_rss_html(t) -> str:
    out = [f"<p><strong>{esc(t.get('subtitle', ''))}</strong></p>"]
    out.append(f'<p><img src="{img_abs(t["hero"])}" alt="{attr(tea_alt(t.get("heroCap", ""), t["title"]))}" /></p>')
    out.append(f"<p>{esc(t.get('heroCap', ''))}</p>")
    for b in (t.get("body") or t.get("blocks") or []):
        bt = b.get("t")
        if bt in ("p", "memo"):
            out.append(f"<p>{esc(b.get('v', ''))}</p>")
        elif bt == "h":
            out.append(f"<h3>{esc(b.get('v', ''))}</h3>")
        elif bt == "quote":
            out.append(f"<blockquote><p>{esc(b.get('v', ''))}</p></blockquote>")
    out.append(f"<p>글 · {esc(t.get('author') or TEA_AUTHOR)} | {absurl('tea/' + t['slug'] + '/')}</p>")
    return "\n".join(out)


def build_rss():
    items = []
    for t in reversed(TEA_ISSUES):  # 차 저널 최신순
        link = absurl(f'tea/{t["slug"]}/')
        d = iso_date(t.get("datePublished") or t.get("date"))
        desc_html = tea_rss_html(t).replace("]]>", "]]&gt;")
        items.append(f"""  <item>
    <title>{saxutils.escape(t["title"])}</title>
    <link>{link}</link>
    <guid isPermaLink="true">{link}</guid>
    <pubDate>{rfc822(d, 12, 0)}</pubDate>
    <dc:creator>{saxutils.escape(t.get("author") or TEA_AUTHOR)}</dc:creator>
    <category>차 저널</category>
    <category>{saxutils.escape(t.get("category", ""))}</category>
    <description><![CDATA[{desc_html}]]></description>
  </item>""")
    for j in reversed(JOURNALS):  # 최신순
        link = absurl(f'journal/{j["id"]}/')
        d = iso_date(j.get("datePublished"))
        desc_html = rss_description_html(j).replace("]]>", "]]&gt;")
        items.append(f"""  <item>
    <title>{saxutils.escape(j["title"])}</title>
    <link>{link}</link>
    <guid isPermaLink="true">{link}</guid>
    <pubDate>{rfc822(d)}</pubDate>
    <dc:creator>{saxutils.escape(AUTHOR)}</dc:creator>
    <category>사우나 저널</category>
    <category>{saxutils.escape(j["country"])}</category>
    <category>{saxutils.escape(j["place"])}</category>
    <description><![CDATA[{desc_html}]]></description>
  </item>""")
    latest = max([iso_date(j.get("datePublished")) for j in JOURNALS] + [iso_date(t.get("datePublished") or t.get("date")) for t in TEA_ISSUES])
    rss = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel>
  <title>{saxutils.escape(NAME_KO)} | {NAME_EN} — 사우나 저널 · TEA 차 저널</title>
  <link>{BASE}/</link>
  <atom:link href="{absurl('rss.xml')}" rel="self" type="application/rss+xml" />
  <description>{saxutils.escape(desc_rss := "프라이빗 사우나와 핀란드식 사우나, 온천을 기록하는 사우나 저널과 차(茶) 저널. 사우나·온천 에세이와 월·수·금 연재하는 TEA 차 저널을 함께 싣습니다.")}</description>
  <language>ko-KR</language>
  <lastBuildDate>{rfc822(latest)}</lastBuildDate>
  <generator>THE LÖYLY SAUNA GUIDE static builder</generator>
  <image>
    <url>{absurl('assets/brand/favicon.png')}</url>
    <title>{saxutils.escape(NAME_KO)} | {NAME_EN}</title>
    <link>{BASE}/</link>
  </image>
{chr(10).join(items)}
</channel>
</rss>
"""
    (WEB / "rss.xml").write_text(rss, encoding="utf-8")


def build_robots():
    txt = f"""# 더 로일리 사우나 가이드 | THE LÖYLY SAUNA GUIDE — robots.txt
# 네이버 서치어드바이저(Yeti)와 일반 검색 로봇 모두에게 전체 공개합니다.

User-agent: *
Allow: /

User-agent: Yeti
Allow: /

Sitemap: {absurl('sitemap.xml')}
RSS: {absurl('rss.xml')}
"""
    (WEB / "robots.txt").write_text(txt, encoding="utf-8")


def build_font():
    """사이트에 쓰인 글자만 모아 Noto Serif CJK KR 서브셋(Joyly Serif)을 만든다."""
    font_src = Path("/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.ttf")
    out = WEB / "assets" / "fonts" / "loyly-serif-sub.woff"
    if not font_src.exists():
        print("  font: 원본 서체 없음 — 시스템 서체로 대체")
        return
    text = []
    for p in list(WEB.glob("*.html")) + list(WEB.glob("*/*.html")) + list(WEB.glob("*/*/*.html")):
        if p.name == "404.html":
            continue
        text.append(re.sub(r"<[^>]+>", " ", p.read_text(encoding="utf-8")))
    for p in DATA.glob("*.json"):
        text.append(p.read_text(encoding="utf-8"))
    text.append((ASSETS / "js" / "map.js").read_text(encoding="utf-8"))
    text.append((ASSETS / "js" / "comments.js").read_text(encoding="utf-8"))
    chars = sorted(set(c for c in " ".join(text) if ord(c) >= 0x20 and c not in "\n\r\t"))
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        from fontTools.subset import main as subset_main
        tmp = out.with_suffix(".tmp.woff")
        charfile = WEB / "assets" / "fonts" / ".chars.txt"
        charfile.write_text("".join(chars), encoding="utf-8")
        subset_main([str(font_src), f"--text-file={charfile}", "--flavor=woff", f"--output-file={tmp}", "--layout-features=*", "--no-hinting", "--desubroutinize"])
        if tmp.exists():
            tmp.replace(out)
        charfile.unlink(missing_ok=True)
        print(f"  font: loyly-serif-sub.woff {out.stat().st_size/1024:.0f} KB (glyph chars {len(chars)})")
    except Exception as e:  # noqa
        print("  font subset skipped:", e)


def build_404():
    out = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>페이지를 찾을 수 없습니다 | {esc(NAME_KO)}</title>
<meta name="robots" content="noindex,follow">
{f'<meta name="naver-site-verification" content="{attr(NAVER_VERIFY)}">' if NAVER_VERIFY else ''}
<link rel="stylesheet" href="{BASE}/assets/css/site.css?v={CSS_V}">
</head>
<body>
<main class="nf">
  <div class="grid-bg" aria-hidden="true"></div>
  <p class="kicker kicker--light"><span class="rule"></span>404 · NOT FOUND · THE LÖYLY SAUNA GUIDE</p>
  <h1 class="nf-title"><span class="heavy">LOST IN STEAM</span><span class="thin">PAGE NOT FOUND</span></h1>
  <p>찾으시는 페이지가 없거나, 주소가 바뀌었습니다.</p>
  <a class="btn btn--white" href="{BASE}/">더 로일리 사우나 가이드 홈으로 <span class="arr" aria-hidden="true">→</span></a>
</main>
</body>
</html>
"""
    (WEB / "404.html").write_text(out, encoding="utf-8")


def main():
    print("더 로일리 사우나 가이드 웹 저널 빌드")
    build_og_images()
    build_home()
    for j in JOURNALS:
        build_journal(j)
    build_map()
    build_about()
    build_guide_private_sauna()
    build_guide_scent_blending()
    build_region_pages()
    build_trekking()
    build_camping()
    build_tea_index()
    for t in TEA_ISSUES:
        build_tea_issue(t)
    build_privacy()
    build_terms()
    build_sitemap()
    build_rss()
    build_robots()
    build_404()
    build_font()
    (WEB / ".nojekyll").write_text("", encoding="utf-8")
    # 요약
    pages = ["index.html", "map/index.html", "about/index.html", "privacy/index.html", "terms/index.html", "guide/private-sauna/index.html", "guide/scent-blending/index.html", "trekking/index.html", "camping/index.html", "tea/index.html"] + [f"guide/{s}-sauna/index.html" for s, _n, _e, _i in region_pages()] + [f"journal/{j['id']}/index.html" for j in JOURNALS] + [f"tea/{t['slug']}/index.html" for t in TEA_ISSUES]
    total = 0
    for p in pages:
        fp = WEB / p
        total += fp.stat().st_size
    print(f"  pages: {len(pages)} (html {total/1024:.0f} KB)")
    print(f"  journals: {len(JOURNALS)}, places: {len(PLACES)}, springs: {len(SPRINGS)}, overseas: {len(OVERSEAS)} → total {ALL_TOTAL}")
    print("  sitemap.xml · rss.xml · robots.txt · 404.html · assets/js/map-data.js · OG images 생성 완료")


if __name__ == "__main__":
    main()
