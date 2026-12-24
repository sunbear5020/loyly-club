#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
뢰일리 클럽 (LÖYLY CLUB) 정적 웹 저널 빌더

    python3 projects/loyly-club-web/build.py

data/*.json 을 읽어 정적 HTML(홈·저널 8편·사우나 지도·소개), sitemap.xml, rss.xml,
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
AUTHOR = SITE["author"]
PARTNER_EMAIL = SITE["partnership_email"]
CONTACT_EMAIL = SITE["contact_email"]

JOURNALS = json.loads((DATA / "journals.json").read_text(encoding="utf-8"))
PLACES = json.loads((DATA / "places.json").read_text(encoding="utf-8"))
SPRINGS = json.loads((DATA / "springs.json").read_text(encoding="utf-8"))
OVERSEAS = json.loads((DATA / "overseas.json").read_text(encoding="utf-8"))
MAPDATA = json.loads((DATA / "map.json").read_text(encoding="utf-8"))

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


# ------------------------------------------------------------------ content stats
KR_SAUNAS = [p for p in PLACES if p["cat"] == "sauna"]
KR_FORESTS = [p for p in PLACES if p["cat"] == "forest"]
KR_ONSEN_PLACES = [p for p in PLACES if p["cat"] == "onsen"]
KR_HOTELS = [p for p in PLACES if p["cat"] == "hotel"]
KR_ONSEN_ALL = KR_ONSEN_PLACES + SPRINGS  # 2 + 12 = 14
KR_TOTAL = len(PLACES) + len(SPRINGS)      # 53
OV_BY_CC = {cc: [o for o in OVERSEAS if o["country"] == cc] for cc in CCNAME if cc != "kr"}
OV_TOTAL = len(OVERSEAS)
ALL_TOTAL = KR_TOTAL + OV_TOTAL
CC_ORDER = ["kr", "jp", "cn", "tw", "isl", "nz"]
CC_COUNT = {"kr": KR_TOTAL}
CC_COUNT.update({cc: len(v) for cc, v in OV_BY_CC.items()})

assert KR_TOTAL == 53 and len(KR_SAUNAS) == 20 and len(KR_FORESTS) == 15 and len(KR_ONSEN_ALL) == 14 and len(KR_HOTELS) == 4
assert OV_TOTAL == 61 and ALL_TOTAL == 114


# ------------------------------------------------------------------ asset version & og
def file_version(*paths: Path, n: int = 10) -> str:
    h = hashlib.sha1()
    for p in paths:
        h.update(p.read_bytes())
    return h.hexdigest()[:n]


CSS_V = file_version(ASSETS / "css" / "site.css")
JS_V = file_version(ASSETS / "js" / "map.js")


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
        src = WEB / "assets" / j["hero"]
        make_og(src, og_dir / f"{j['id']}.jpg")
    latest_og = og_dir / f"{LATEST['id']}.jpg"
    default_og = og_dir / "og-default.jpg"
    if latest_og.exists():
        shutil.copyfile(latest_og, default_og)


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
        '<meta name="theme-color" content="#F5F4F0">',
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
        f'<link rel="stylesheet" href="{prefix}assets/css/site.css?v={CSS_V}">',
    ]
    if article_meta:
        for k, v in article_meta.items():
            lines.append(f'<meta property="{k}" content="{attr(v)}">')
    if extra_head:
        lines.append(extra_head)
    for obj in jsonld:
        lines.append(ld_script(obj))
    return "\n".join(lines)


def header(prefix: str, active: str = "") -> str:
    home = prefix if prefix else "./"

    def cls(k):
        return " is-on" if active == k else ""

    return f"""<a class="skip" href="#main">본문 바로가기</a>
<header class="site-head">
  <div class="wrap head-in">
    <a class="brand" href="{home}" aria-label="{attr(NAME_KO)} 홈">
      {MARK}<span class="brand-word">LÖYLY CLUB</span><span class="brand-ko">{NAME_KO}</span>
    </a>
    <nav class="site-nav" aria-label="주요 메뉴">
      <a class="{cls('journal').strip()}" href="{home}#journal">사우나 저널</a>
      <a class="{cls('map').strip()}" href="{prefix}map/">사우나 지도</a>
      <a class="{cls('about').strip()}" href="{prefix}about/">소개</a>
    </nav>
  </div>
</header>"""


def footer(prefix: str) -> str:
    home = prefix if prefix else "./"
    return f"""<footer class="site-foot">
  <div class="wrap foot-main">
    <div class="foot-brand">
      <a class="brand" href="{home}" aria-label="{attr(NAME_KO)} 홈">
        {MARK}<span class="brand-word">LÖYLY CLUB</span><span class="brand-ko">{NAME_KO}</span>
      </a>
      <p class="foot-desc"><strong>프라이빗 사우나와 핀란드식 사우나, 온천을 기록하는 사우나 저널.</strong><br>
      뢰일리(löyly)는 사우나 돌에 물을 부을 때 피어오르는 증기입니다. 그 증기를 따라 국내외의 사우나와 온천을 찾아갑니다.<br>
      글·편집 · {esc(AUTHOR)}</p>
    </div>
    <nav class="foot-nav" aria-label="둘러보기">
      <span class="foot-label">Explore</span>
      <a href="{home}#journal">사우나 저널</a>
      <a href="{prefix}map/">사우나 지도</a>
      <a href="{prefix}about/">소개</a>
      <a href="{prefix}about/#partnership" class="foot-partner">제휴·광고 문의</a>
      <a href="{prefix}rss.xml">RSS 피드</a>
      <a href="{prefix}sitemap.xml">사이트맵</a>
    </nav>
  </div>
  <div class="wrap foot-base">
    <span>© 2026 {NAME_KO} · {NAME_EN} — 이 저널의 글과 편집 디자인은 {esc(AUTHOR)}에 있습니다.</span>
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
{extra_scripts}
</body>
</html>
"""


def jsonld_org():
    return {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": SITE_NAME,
        "alternateName": ["뢰일리 클럽", "로일리 클럽", "LÖYLY CLUB"],
        "url": f"{BASE}/",
        "logo": {"@type": "ImageObject", "url": absurl("assets/brand/favicon.png")},
        "email": CONTACT_EMAIL,
        "founder": {"@type": "Person", "name": "썬베어"},
        "description": "프라이빗 사우나와 핀란드식 사우나, 온천을 기록하는 사우나 저널이자 전국·해외 사우나 지도.",
    }


# ------------------------------------------------------------------ HOME
def build_home():
    latest = LATEST
    title = "뢰일리 클럽 | 프라이빗 사우나·핀란드식 사우나 저널, 전국 사우나 지도"
    desc = (
        "핀란드식 사우나와 프라이빗 사우나, 온천을 기록하는 사우나 저널 「뢰일리 클럽」. "
        "헬싱키 뢰일리·솜파사우나 등 해외 사우나·온천 저널 8편과 국내 프라이빗 사우나 20곳을 포함한 "
        f"6개국 {ALL_TOTAL}곳의 사우나 지도를 실었습니다."
    )
    canonical = f"{BASE}/"
    keywords = "프라이빗 사우나, 핀란드식 사우나, 사우나, 온천, 로일리, 뢰일리 클럽, 사우나 지도, 사우나 저널, 헬싱키, 솜파사우나, 자연휴양림, 치유의 숲"
    website = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": SITE_NAME,
        "alternateName": ["뢰일리 클럽", "로일리 클럽", "LÖYLY CLUB", "뢰일리 클럽 사우나 저널"],
        "url": f"{BASE}/",
        "description": desc,
        "inLanguage": "ko-KR",
        "publisher": {"@type": "Organization", "name": SITE_NAME, "url": f"{BASE}/", "logo": {"@type": "ImageObject", "url": absurl("assets/brand/favicon.png")}},
    }
    h = head(
        title=title,
        desc=desc,
        canonical=canonical,
        prefix="",
        og_image="assets/images/og/og-default.jpg",
        jsonld=[website, jsonld_org()],
        keywords=keywords,
        extra_head=f'<!-- naver-site-verification: {SITE["naver_verification"]} -->\n<!-- 네이버 서치어드바이저 소유확인: 위 주석 대신 발급받은 <meta name="naver-site-verification" content="..."> 태그를 붙여넣으세요 -->',
    )

    # archive cards newest first
    cards = []
    for j in sorted(JOURNALS, key=lambda x: -x["no"]):
        cards.append(
            f'<a class="jcard" href="journal/{j["id"]}/">'
            f'<div class="jcard-img"><img src="assets/{j["hero"]}" alt="{attr(alt_from_cap(j["heroCap"], j["title"]))}" loading="lazy" decoding="async" width="1200" height="900">'
            f'<span class="jcard-no">{j["no"]:02d}</span></div>'
            f'<div class="jcard-body">'
            f'<span class="jcard-country">{esc(j["country"])} · {esc(j["place"])}</span>'
            f'<h3 class="jcard-title">{esc(j["title"])}</h3>'
            f'<p class="jcard-dek">{esc(j["dek"])}</p>'
            f'<div class="jcard-foot"><span>Journal {j["no"]:02d}</span><span>{esc(j["date"])} · {reading_time(j)}분</span></div>'
            f"</div></a>"
        )

    countries = []
    for cc in ["kr", "jp", "isl", "nz", "cn", "tw"]:
        countries.append(
            f'<div class="t-country"><span class="cn">{CCNAME[cc]}<small>{CCEN[cc]}</small></span>'
            f'<span class="cv">{CC_COUNT[cc]}<small>곳</small></span></div>'
        )

    latest3 = sorted(JOURNALS, key=lambda x: -x["no"])[:3]
    latest_list = "".join(
        f'<li><a href="journal/{x["id"]}/"><span class="no">{x["no"]:02d}</span>'
        f'<span class="th"><img src="assets/{x["hero"]}" alt="" loading="lazy" decoding="async" width="54" height="54"></span>'
        f'<span><span class="t">{esc(x["title"])}</span><span class="m">{esc(x["country"])} · {esc(x["place"])} · {esc(x["date"])}</span></span></a></li>'
        for x in latest3
    )
    body = f"""
<section class="home-hero">
  <div class="wrap home-hero-grid">
    <div>
    <p class="eyebrow"><span>사우나 저널 · 사우나 지도</span><span class="dot"></span><span class="ko">LÖYLY CLUB</span></p>
    <h1 class="home-h1">프라이빗 사우나와 핀란드식 사우나,<br><em>온천의 기록</em></h1>
    <p class="home-lede">뢰일리 클럽은 세계의 사우나와 온천을 찾아가 그 공간의 빛과 공기, 물의 온도를 기록하는 <strong>사우나 저널</strong>입니다.
      핀란드어 ‘뢰일리(löyly)’는 사우나 돌에 물을 부을 때 피어오르는 증기를 뜻하며, ‘로일리’로 읽기도 합니다.
      머나먼 도시의 프라이빗 사우나와 핀란드식 사우나, 산 아래 온천까지 — <strong>사우나 지도</strong>와 저널에서 천천히 둘러보세요.</p>
    <div class="home-cta">
      <a class="btn" href="#journal">사우나 저널 읽기 <span class="arr">↓</span></a>
      <a class="btn btn--ghost" href="map/">사우나 지도 열기 <span class="arr">→</span></a>
    </div>
    </div>
    <aside class="hero-latest" aria-label="최근 저널">
      <p class="eyebrow">Latest Journals · 최근 저널</p>
      <ul>{latest_list}</ul>
      <a class="more" href="#journal">저널 전체 보기 →</a>
    </aside>
  </div>
</section>

<section class="feature" aria-labelledby="featured-title">
  <div class="wrap feature-grid">
    <a class="feature-media" href="journal/{latest["id"]}/" aria-label="{attr(latest["title"])} 저널 읽기">
      <img src="assets/{latest["hero"]}" alt="{attr(alt_from_cap(latest["heroCap"], latest["title"]))}" fetchpriority="high" decoding="async" width="1600" height="1067">
      <span class="feature-no">JOURNAL {latest["no"]:02d} · 이번 호</span>
    </a>
    <div class="feature-copy">
      <p class="eyebrow">Featured Journal · {esc(latest["country"])} · {esc(latest["place"])}</p>
      <h2 class="feature-title" id="featured-title"><a href="journal/{latest["id"]}/">{esc(latest["title"])}</a></h2>
      <p class="feature-dek">{esc(latest["dek"])}</p>
      <div class="feature-meta">
        <b>{esc(AUTHOR)}</b><span class="sep"></span><span>{esc(latest["date"])}</span><span class="sep"></span><span>읽는 데 {reading_time(latest)}분</span>
      </div>
      <a class="btn" href="journal/{latest["id"]}/">이번 호 읽기 <span class="arr">→</span></a>
    </div>
  </div>
</section>

<section class="statement" aria-labelledby="statement-title">
  <div class="wrap statement-grid">
    <div>
      <p class="eyebrow">About the Journal · 사우나 저널</p>
      <h2 id="statement-title">증기를 따라, 사우나와 온천을 기록합니다</h2>
      <p class="st-body">‘뢰일리’는 사우나의 목소리입니다. 뢰일리 클럽은 헬싱키의 뢰일리와 솜파사우나에서 시작해, 나가노의 호숫가, 규슈의 온천, 스웨덴 설원의 사우나, 알프스의 돌 목욕탕, 부다페스트의 온천, 아이슬란드의 우유빛 물까지 —
        사우나와 온천을 직접 찾아 기록하는 <strong>사우나 저널</strong>입니다. 시설의 나열보다 그곳을 감싼 자연환경과 사람의 감각, 회복의 시간을 씁니다.
        국내 프라이빗 사우나·핀란드식 사우나 20곳과 자연휴양림·치유의 숲, 온천을 담은 <strong>사우나 지도</strong>도 함께 실었습니다.</p>
    </div>
    <div class="stats" aria-label="뢰일리 클럽 숫자">
      <div class="stat"><b>{len(JOURNALS):02d}<small>편</small></b><span>사우나 저널<br>(매주 월·목 연재)</span></div>
      <div class="stat"><b>{ALL_TOTAL}<small>곳</small></b><span>사우나 지도<br>국내 {KR_TOTAL} · 해외 {OV_TOTAL}</span></div>
      <div class="stat"><b>06<small>개국</small></b><span>한국·일본·중국·대만<br>아이슬란드·뉴질랜드</span></div>
    </div>
  </div>
</section>

<section class="journal-sec" id="journal" aria-labelledby="journal-title">
  <div class="wrap">
    <div class="sec-head">
      <div>
        <p class="eyebrow">Journal Archive · 사우나 저널</p>
        <h2 id="journal-title">사우나 저널 — 여덟 편의 기록</h2>
        <p class="sec-sub">헬싱키의 항구와 솜파사우나에서 시작해, 나가노의 호숫가, 규슈의 온천, 스웨덴 설원의 사우나, 알프스의 돌 목욕탕, 부다페스트의 온천, 아이슬란드의 우유빛 물까지.
          매주 월요일과 목요일 아침, 새로운 저널이 올라옵니다.</p>
      </div>
      <a class="textlink" href="rss.xml">RSS로 구독하기 <span aria-hidden="true">↗</span></a>
    </div>
    <div class="jgrid">
      {''.join(cards)}
    </div>
  </div>
</section>

<section class="map-teaser" aria-labelledby="map-title">
  <div class="wrap teaser-grid">
    <div>
      <p class="eyebrow">Sauna Map · 사우나 지도</p>
      <h2 id="map-title">전국 {KR_TOTAL}곳, 해외 5개국 {OV_TOTAL}곳</h2>
      <p class="t-lede">국내는 프라이빗 사우나·핀란드식 사우나 {len(KR_SAUNAS)}곳, 자연휴양림·치유의 숲 {len(KR_FORESTS)}곳, 온천 {len(KR_ONSEN_ALL)}곳, 스파 호텔 {len(KR_HOTELS)}곳을 담았습니다.
        해외는 일본 {CC_COUNT["jp"]}곳, 아이슬란드 {CC_COUNT["isl"]}곳, 뉴질랜드 {CC_COUNT["nz"]}곳, 중국 {CC_COUNT["cn"]}곳, 대만 {CC_COUNT["tw"]}곳입니다.
        핀을 누르면 시설 설명과 함께 카카오맵(국내) 또는 구글맵(해외) 길찾기가 열립니다.</p>
      <a class="btn btn--light" href="map/">사우나 지도 둘러보기 <span class="arr">→</span></a>
    </div>
    <div>
      <div class="t-countries">
        {''.join(countries)}
      </div>
      <p class="t-foot">핀 위치는 시설 소재지의 대략값입니다. 시설 정보는 공개 자료를 바탕으로 정리했으며, 방문 전에 운영시간·요금을 확인하시길 권합니다.</p>
    </div>
  </div>
</section>

<section class="home-close" aria-labelledby="close-title">
  <div class="wrap home-close-grid">
    <div>
      <p class="eyebrow">Editorial · 편집 원칙</p>
      <h2 id="close-title">정통 사우나 문화를, 우리 일상의 리듬으로</h2>
      <p>뢰일리 클럽은 예약을 중개하지 않습니다. 직접 찾아보고 기록한 공간을 소개하는 큐레이션 미디어입니다.
        글과 사진의 출처는 각 글과 캡션에 표기하며, 제휴 콘텐츠는 스폰서 저널임을 밝힙니다.</p>
    </div>
    <a class="textlink" href="about/">뢰일리 클럽 소개와 제휴·광고 문의 <span aria-hidden="true">→</span></a>
  </div>
</section>
"""

    out = page_shell(prefix="", active="journal", head_html=h, body=body)
    (WEB / "index.html").write_text(out, encoding="utf-8")


# ------------------------------------------------------------------ JOURNAL page
def build_journal(j):
    jid = j["id"]
    prefix = "../../"
    url = absurl(f"journal/{jid}/")
    title = f'{j["title"]} | {NAME_KO} 사우나 저널'
    desc = j["dek"]
    og_img = f"assets/images/og/{jid}.jpg"
    hero_abs = absurl(f'assets/{j["hero"]}')
    date_pub = iso_date(j.get("datePublished"))
    date_iso = f"{date_pub}T09:30:00+09:00"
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
        "dateModified": date_iso,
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
            "article:section": "사우나 저널",
            "article:author": AUTHOR,
        },
    )

    # body blocks
    parts = []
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
                f'<figure class="art-fig wide"><img src="{prefix}assets/{b["src"]}" alt="{attr(alt_from_cap(cap, j["title"]))}" loading="lazy" decoding="async">'
                f"<figcaption>{esc(cap)}</figcaption></figure>"
            )

    # prev / next (circular)
    idx = [x["no"] for x in JOURNALS].index(j["no"])
    prev_j = JOURNALS[idx - 1] if idx > 0 else JOURNALS[-1]
    next_j = JOURNALS[idx + 1] if idx < len(JOURNALS) - 1 else JOURNALS[0]

    def pg(x, direction):
        return (
            f'<a class="{direction}" href="{prefix}journal/{x["id"]}/">'
            f'<span class="pg-img"><img src="{prefix}assets/{x["hero"]}" alt="" loading="lazy" decoding="async"></span>'
            f'<span><span class="pg-k">{"← 이전 저널" if direction == "prev" else "다음 저널 →"} · {x["no"]:02d}</span>'
            f'<span class="pg-t" style="display:block">{esc(x["title"])}</span></span></a>'
        )

    body = f"""
<div class="read-bar" id="readBar" aria-hidden="true"></div>
<article class="art" itemscope itemtype="https://schema.org/Article">
  <header class="art-head">
    <div class="wrap">
      <div class="art-head-in">
        <nav class="crumbs" aria-label="현재 위치">
          <a href="{prefix}">홈</a><span class="sep">/</span>
          <a href="{prefix}#journal">사우나 저널</a><span class="sep">/</span>
          <span class="now">Journal {j["no"]:02d}</span>
        </nav>
        <p class="eyebrow art-eyebrow"><span>Journal {j["no"]:02d}</span><span class="sep">·</span><span class="ko">{esc(j["country"])} · {esc(j["place"])}</span></p>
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
      <img src="{prefix}assets/{j["hero"]}" alt="{attr(alt_from_cap(j["heroCap"], j["title"]))}" fetchpriority="high" decoding="async" itemprop="image">
      <figcaption>{esc(j["heroCap"])}</figcaption>
    </figure>
  </div>

  <div class="art-body">
    <div class="wrap">
      <div class="art-body-in" itemprop="articleBody">
        {''.join(parts)}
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
"""
    script = """<script>
(function(){var bar=document.getElementById('readBar');if(!bar)return;var body=document.querySelector('.art-body-in');
function upd(){var r=body.getBoundingClientRect(),h=r.height-window.innerHeight+320,top=-r.top+120;var p=h>0?Math.max(0,Math.min(1,top/h)):0;bar.style.width=(p*100).toFixed(1)+'%';}
window.addEventListener('scroll',upd,{passive:true});window.addEventListener('resize',upd);upd();})();
</script>"""
    out = page_shell(prefix=prefix, active="journal", head_html=h, body=body, extra_scripts=script)
    d = WEB / "journal" / jid
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(out, encoding="utf-8")


# ------------------------------------------------------------------ MAP page
def map_item_html(e):
    """정적 목록(Yeti 등 크롤러가 JS 없이 읽는 섹션)."""
    iid = e["id"]
    if e["type"] == "spring":
        facts = [f'<span>온천수 · {esc(e.get("water", ""))}</span>', f'<span>{esc(e.get("fac", ""))}</span>']
        return (
            f'<li class="dir-item" id="place-{iid}">'
            f'<div class="dir-item-top"><h5>{esc(e["name"])}</h5><span class="tag">온천지구</span>'
            f'<span class="loc">{esc(e["region"])} · {esc(e["area"])}</span></div>'
            f'<p>{esc(e.get("note", ""))}</p>'
            f'<div class="facts">{"".join(facts)}</div>'
            f'<button type="button" class="goto" data-goto="{iid}">사우나 지도에서 위치 보기 ↑</button></li>'
        )
    if e["type"] == "overseas":
        facts = []
        if e.get("hours"):
            facts.append(f'<span>시간 · {esc(e["hours"])}</span>')
        if e.get("fee"):
            facts.append(f'<span>요금 · {esc(e["fee"])}</span>')
        return (
            f'<li class="dir-item" id="place-{iid}">'
            f'<div class="dir-item-top"><h5>{esc(e["name"])}</h5><span class="tag">{esc(OV_KIND.get(e["kind"], "온천"))}</span>'
            f'<span class="loc">{esc(e["region"])} · {esc(e.get("area", ""))}</span></div>'
            f'<p>{esc(e.get("feature", ""))}</p>'
            f'<div class="facts">{"".join(facts)}</div>'
            f'<button type="button" class="goto" data-goto="{iid}">사우나 지도에서 위치 보기 ↑</button></li>'
        )
    # domestic place
    facts = []
    if not (float(e.get("lat") or 0) != 0 or float(e.get("lng") or 0) != 0):
        facts.append('<span>지도 좌표 확인 전(목록에만 표시)</span>')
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
        f'<div class="dir-item-top"><h5>{esc(e["name"])}</h5><span class="tag">{esc(e.get("catLabel") or CAT_LABEL[e["cat"]])}</span>'
        f'<span class="loc">{esc(e["region"])} · {esc(e["area"])}</span></div>'
        f'<p>{esc(e.get("why", ""))}</p>'
        f'<div class="facts">{"".join(facts)}</div>'
        f'<button type="button" class="goto" data-goto="{iid}">사우나 지도에서 위치 보기 ↑</button></li>'
    )


def build_map():
    title = f"사우나 지도 — 전국 프라이빗 사우나 {len(KR_SAUNAS)}곳·온천·자연휴양림 {KR_TOTAL}곳 &amp; 해외 5개국 {OV_TOTAL}곳 | {NAME_KO}"
    title = title.replace("&amp;", "&")
    desc = (
        f"전국 프라이빗 사우나·핀란드식 사우나 {len(KR_SAUNAS)}곳, 자연휴양림·치유의 숲 {len(KR_FORESTS)}곳, 온천 {len(KR_ONSEN_ALL)}곳, 스파 호텔 {len(KR_HOTELS)}곳과 "
        f"일본·중국·대만·아이슬란드·뉴질랜드 {OV_TOTAL}곳까지, 6개국 {ALL_TOTAL}곳을 담은 뢰일리 클럽 사우나 지도. "
        "지역별 목록과 카카오맵·구글맵 길찾기를 함께 제공합니다."
    )
    url = absurl("map/")
    keywords = "사우나 지도, 프라이빗 사우나, 핀란드식 사우나, 사우나, 온천, 전국 사우나, 자연휴양림, 치유의 숲, 일본 온천, 아이슬란드 온천, 뉴질랜드 온천, 로일리"

    # ItemList (114)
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
        "name": f"뢰일리 클럽 사우나 지도 — 전국 {KR_TOTAL}곳, 해외 5개국 {OV_TOTAL}곳",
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
             jsonld=[webpage, itemlist], keywords=keywords)

    # tabs
    tabs = []
    for cc in CC_ORDER:
        tabs.append(f'<button type="button" class="rtab{" is-on" if cc == "kr" else ""}" data-region="{cc}" role="tab" aria-selected="{"true" if cc == "kr" else "false"}">{CCNAME[cc]} <span class="n">{CC_COUNT[cc]}</span></button>')
    # korea chips
    kf = [
        ("all", "전체", KR_TOTAL),
        ("sauna", "프라이빗 사우나", len(KR_SAUNAS)),
        ("forest", "자연휴양림", len(KR_FORESTS)),
        ("onsen", "온천", len(KR_ONSEN_ALL)),
        ("hotel", "스파 호텔", len(KR_HOTELS)),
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

    land = "".join(f'<path class="land" d="{attr(d)}"/>' for d in MAPDATA["korea"]["land"])
    korea_map = MAPDATA["korea"]["map"]
    seo = MAPDATA["korea"]["seo"]

    # static directory
    dir_html = []
    dir_html.append('<div class="dir-country" id="dir-kr">')
    dir_html.append(f'<h3>한국 <span class="cnt">{KR_TOTAL}곳 · 사우나·온천 지도</span></h3>')
    dir_html.append('<p class="dir-intro" style="margin-top:10px;font-size:13.5px;color:var(--muted);line-height:1.8;max-width:70ch">서울·수도권, 강원, 충청·전라, 경상·제주의 프라이빗 사우나와 핀란드식 사우나 20곳, 자연휴양림·치유의 숲 15곳, 온천지구·온천 스파 14곳, 스파 호텔 4곳입니다. 각 시설의 지역명과 특징을 그대로 적었습니다.</p>')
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

    body = f"""
<section class="page-head">
  <div class="wrap">
    <p class="eyebrow">Sauna Map · 사우나 지도</p>
    <h1>전국 사우나 지도,<br>그리고 해외 다섯 나라의 온천</h1>
    <p class="lede">프라이빗 사우나와 핀란드식 사우나, 자연휴양림·치유의 숲, 전통 온천까지 —
      뢰일리 클럽의 <strong>사우나 지도</strong>는 한국 {KR_TOTAL}곳과 해외 5개국 {OV_TOTAL}곳, 모두 {ALL_TOTAL}곳을 담았습니다.
      지도 위 핀을 누르면 시설의 특징과 운영 정보가 열리고, 국내는 카카오맵, 해외는 구글맵 길찾기로 이어집니다.
      지도를 움직이지 않고 읽고 싶다면 아래 <a href="#directory" style="border-bottom:1px solid var(--line2)">전체 목록</a>에서 지역명과 특징을 그대로 확인할 수 있습니다.</p>
  </div>
</section>

<section class="map-sec" aria-label="사우나 지도 도구">
  <div class="wrap">
    <div class="map-shell">
      <div class="map-top">
        <div class="rtabs" id="regionTabs" role="tablist" aria-label="지역 선택">
          {''.join(tabs)}
        </div>
        <div class="maptools">
          <div class="chips" id="kFilters" role="group" aria-label="국내 분류">
            {kchips}
          </div>
          <div class="chips" id="jpFilters" role="group" aria-label="일본 분류" hidden>
            {jpchips}
          </div>
          <div class="legend" id="legendKr">
            <span><i class="lg-sauna"></i>프라이빗·핀란드식 사우나</span>
            <span><i class="lg-forest"></i>자연휴양림·치유의 숲</span>
            <span><i class="lg-onsen"></i>온천·온천지구</span>
            <span><i class="lg-hotel"></i>스파 호텔</span>
          </div>
          <div class="legend" id="legendOv" hidden>
            <span><i class="lg-onsen"></i>온천</span>
            <span><i class="lg-sauna"></i>사우나</span>
            <span><i class="lg-hotel"></i>스파호텔</span>
          </div>
        </div>
      </div>

      <div class="map-layout">
        <div class="map-col map-col--main">
          <div class="map-stage" id="kmapWrap">
            <svg class="kmap" id="kmap" viewBox="0 0 340 360" role="img" aria-label="대한민국 사우나·온천 지도 — 전국 53곳">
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

          <div class="map-stage" id="ovMapWrap" hidden>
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
          <p class="spot-note" id="mapNote">핀은 시설 소재지의 대략적 위치이며, 가까운 곳은 조금씩 어긋나게 찍었습니다.</p>
        </div>

        <div class="map-col map-col--side">
          <div class="spot-card" id="spotCard" aria-live="polite"></div>
          <div class="spot-list-wrap">
            <div class="spot-list-head"><strong id="listTitle">한국 · 전체 <span>53곳</span></strong><span>목록에서 골라도 지도에 표시됩니다</span></div>
            <div class="spot-list" id="spotList"></div>
          </div>
        </div>
      </div>
    </div>
  </div>
</section>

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
      국내 시설은 카카오맵, 해외 시설은 구글맵으로 연결됩니다. 해외 사진은 위키미디어 공용 등의 자유 이용 라이선스 자료이며 출처를 사진 아래에 적었습니다.</p>
  </div>
</section>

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
        "places": PLACES,
        "springs": SPRINGS,
        "overseas": OVERSEAS,
    }
    js = "window.LOYLY = " + json.dumps(map_js_obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + ";\n"
    (ASSETS / "js" / "map-data.js").write_text(js, encoding="utf-8")


# ------------------------------------------------------------------ ABOUT page
def build_about():
    title = f"소개 — 정통 사우나 문화를 전하는 사우나 저널 | {NAME_KO}"
    desc = (
        "뢰일리 클럽은 핀란드식 사우나와 프라이빗 사우나, 온천을 기록하는 사우나 저널입니다. "
        "정통 사우나 문화를 전하는 취지와 편집 원칙, Formula for Environmental Intelligence (FEI) · 썬베어 소개, "
        "그리고 제휴·스폰서 저널·광고 문의를 안내합니다."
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
             keywords="뢰일리 클럽 소개, 사우나 저널, 프라이빗 사우나, 핀란드식 사우나, 온천, 제휴, 스폰서 저널, 광고 문의, FEI, 썬베어, 로일리")

    body = f"""
<section class="about-head">
  <div class="wrap">
    <p class="eyebrow">About · 소개</p>
    <h1>정통 사우나 문화를,<br>우리의 일상으로</h1>
    <p class="lede">뢰일리 클럽은 프라이빗 사우나와 핀란드식 사우나, 온천을 찾아 기록하는 <strong>사우나 저널</strong>이자 <strong>사우나 지도</strong>입니다.
      예약을 중개하기보다, 사우나를 둘러싼 자연과 공기, 사람의 회복을 오래 읽히는 글로 남기는 일을 합니다.</p>
  </div>
</section>

<div class="about-body">
  <div class="wrap">

    <section class="about-grid" aria-labelledby="about-what">
      <div class="side"><p class="eyebrow">01 · Journal</p><h2 id="about-what">뢰일리 클럽은</h2></div>
      <div class="about-prose">
        <p>‘뢰일리(löyly)’는 핀란드어로 사우나 돌에 물을 부을 때 피어오르는 증기, 곧 사우나가 내는 목소리입니다. ‘로일리’로 읽기도 합니다.
          뢰일리 클럽은 그 증기를 따라 세계의 사우나와 온천을 찾아가, 공간의 빛과 어둠, 물의 온도, 나무와 돌의 냄새를 에세이로 기록합니다.</p>
        <p>저널은 매주 월요일과 목요일 아침에 새 편이 올라옵니다. 헬싱키의 뢰일리와 솜파사우나, 나가노의 호숫가 사우나, 규슈의 온천, 스웨덴 설원의 사우나, 알프스의 돌 목욕탕, 부다페스트의 온천, 아이슬란드의 우유빛 물까지 —
          지금까지 8편을 실었고, 앞으로도 한 편씩 이어 갑니다.</p>
        <p><strong>사우나 지도</strong>에는 국내 프라이빗 사우나·핀란드식 사우나 20곳, 자연휴양림·치유의 숲 15곳, 온천 14곳, 스파 호텔 4곳과 해외 5개국 61곳, 모두 {ALL_TOTAL}곳을 담았습니다.
          핀란드식 사우나 문화를 우리나라에 함께 전하고, 좋은 사우나와 온천을 찾는 사람에게 정확한 길잡이가 되고자 합니다.</p>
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
          <li><b>저널</b> — 세계의 사우나·온천을 직접 찾아 쓰는 에세이. 매주 월·목요일 연재.</li>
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
          <li><b>예약을 중개하지 않습니다.</b> 뢰일리 클럽은 사우나·온천·호텔·자연휴양림을 소개하는 웹 저널·큐레이션 미디어입니다. 지도는 카카오맵·구글맵 길찾기로만 연결됩니다.</li>
          <li><b>광고와 콘텐츠를 구분합니다.</b> 제휴로 발행하는 글에는 ‘스폰서 저널’임을 본문에 표시하며, 편집 내용은 광고주가 아닌 뢰일리 클럽이 정합니다.</li>
        </ul>
      </div>
    </section>

    <section class="about-grid" id="partnership" aria-labelledby="about-partner">
      <div class="side"><p class="eyebrow">04 · Partnership</p><h2 id="about-partner">제휴 · 스폰서 저널 · 광고 문의</h2></div>
      <div class="about-prose">
        <p>뢰일리 클럽은 <strong>프라이빗 사우나·온천·호텔·자연휴양림·웰니스 브랜드</strong>와 함께, 과한 배너 대신 읽을거리로 브랜드를 소개하는 에디토리얼 협업을 합니다.
          아래 세 가지 형태로 제안드립니다.</p>
        <div class="collab-list">
          <div class="collab">
            <span class="no">01</span>
            <h3>브랜드·공간 스폰서 저널 발행</h3>
            <p>브랜드의 공간과 철학을 뢰일리 클럽의 저널 형식으로 취재·발행합니다. 글과 사진 구성, 발행 시점을 함께 설계하며, 스폰서 저널임을 본문에 명확히 표시합니다.</p>
          </div>
          <div class="collab">
            <span class="no">02</span>
            <h3>전국·해외 사우나 지도 큐레이션 및 노출</h3>
            <p>전국 {KR_TOTAL}곳·해외 {OV_TOTAL}곳 사우나 지도와 시설 목록에 브랜드의 공간을 소개하거나, 지역·주제별 큐레이션에 참여할 수 있습니다. 위치와 운영 정보, 공식 링크를 정확하게 안내합니다.</p>
          </div>
          <div class="collab">
            <span class="no">03</span>
            <h3>디스플레이 · 뉴스레터 파트너십</h3>
            <p>사이트 지면과 앞으로 발행할 뉴스레터(준비 중)에 브랜드 메시지를 에디토리얼 톤에 맞게 소개합니다. 배너는 최소화하고, 읽는 사람에게 도움이 되는 정보와 함께 싣습니다.</p>
          </div>
        </div>
        <div class="partner-box">
          <div class="pk">Partnership Contact · 제휴 문의</div>
          <div class="pm"><a href="mailto:{PARTNER_EMAIL}?subject=%EB%A2%B0%EC%9D%BC%EB%A6%AC%20%ED%81%B4%EB%9F%BD%20%EC%A0%9C%ED%9C%B4%20%EB%AC%B8%EC%9D%98">{PARTNER_EMAIL}</a></div>
          <p>이메일로 회사·브랜드명, 공간 소개, 원하시는 협업 형태와 일정을 적어 보내 주세요. 영업일 기준 2~3일 안에 답장드립니다.</p>
          <p class="note">스폰서 저널과 지도 노출은 모두 ‘광고·제휴’ 표시와 함께 게재하며, 사실과 다른 내용이나 방문객에게 오해를 줄 표현은 싣지 않습니다.</p>
        </div>
      </div>
    </section>

    <section class="about-grid" aria-labelledby="about-contact">
      <div class="side"><p class="eyebrow">05 · Contact</p><h2 id="about-contact">연락 · 저작권</h2></div>
      <div class="about-prose">
        <dl class="contact-dl">
          <dt>문의 이메일</dt><dd><a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a></dd>
          <dt>제휴·광고</dt><dd><a href="mailto:{PARTNER_EMAIL}">{PARTNER_EMAIL}</a> — <a href="#partnership">제휴 안내 보기 ↑</a></dd>
          <dt>운영</dt><dd>{esc(AUTHOR)}</dd>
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


# ------------------------------------------------------------------ sitemap / rss / robots / 404
def build_sitemap():
    latest_date = max(iso_date(j.get("datePublished")) for j in JOURNALS)
    rows = []
    rows.append(f"""  <url>
    <loc>{BASE}/</loc>
    <lastmod>{latest_date}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>1.0</priority>
    <image:image><image:loc>{absurl('assets/images/og/og-default.jpg')}</image:loc></image:image>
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
    for j in JOURNALS:
        d = iso_date(j.get("datePublished"))
        rows.append(f"""  <url>
    <loc>{absurl(f'journal/{j["id"]}/')}</loc>
    <lastmod>{d}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
    <image:image><image:loc>{absurl('assets/' + j["hero"])}</image:loc></image:image>
  </url>""")
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">
{chr(10).join(rows)}
</urlset>
"""
    (WEB / "sitemap.xml").write_text(xml, encoding="utf-8")


def rss_description_html(j) -> str:
    out = [f"<p><strong>{esc(j['dek'])}</strong></p>"]
    out.append(f'<p><img src="{absurl("assets/" + j["hero"])}" alt="{attr(alt_from_cap(j["heroCap"], j["title"]))}" /></p>')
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


def build_rss():
    items = []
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
    latest = max(iso_date(j.get("datePublished")) for j in JOURNALS)
    rss = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel>
  <title>{saxutils.escape(NAME_KO)} | {NAME_EN} — 사우나 저널</title>
  <link>{BASE}/</link>
  <atom:link href="{absurl('rss.xml')}" rel="self" type="application/rss+xml" />
  <description>{saxutils.escape(desc_rss := "프라이빗 사우나와 핀란드식 사우나, 온천을 기록하는 사우나 저널. 헬싱키 뢰일리·솜파사우나 등 세계의 사우나와 온천 에세이를 매주 월·목요일 연재합니다.")}</description>
  <language>ko-KR</language>
  <lastBuildDate>{rfc822(latest)}</lastBuildDate>
  <generator>LÖYLY CLUB static builder</generator>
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
    txt = f"""# 뢰일리 클럽 | LÖYLY CLUB — robots.txt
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
<link rel="stylesheet" href="/loyly-club/assets/css/site.css?v={CSS_V}">
</head>
<body>
<main class="nf wrap">
  <p class="eyebrow">404 · Not Found</p>
  <h1>길을 잃었습니다</h1>
  <p>찾으시는 페이지가 없거나, 주소가 바뀌었습니다.</p>
  <a class="btn" href="/loyly-club/">뢰일리 클럽 홈으로</a>
</main>
</body>
</html>
"""
    (WEB / "404.html").write_text(out, encoding="utf-8")


def main():
    print("뢰일리 클럽 웹 저널 빌드")
    build_og_images()
    build_home()
    for j in JOURNALS:
        build_journal(j)
    build_map()
    build_about()
    build_sitemap()
    build_rss()
    build_robots()
    build_404()
    build_font()
    (WEB / ".nojekyll").write_text("", encoding="utf-8")
    # 요약
    pages = ["index.html", "map/index.html", "about/index.html"] + [f"journal/{j['id']}/index.html" for j in JOURNALS]
    total = 0
    for p in pages:
        fp = WEB / p
        total += fp.stat().st_size
    print(f"  pages: {len(pages)} (html {total/1024:.0f} KB)")
    print(f"  journals: {len(JOURNALS)}, places: {len(PLACES)}, springs: {len(SPRINGS)}, overseas: {len(OVERSEAS)} → total {ALL_TOTAL}")
    print("  sitemap.xml · rss.xml · robots.txt · 404.html · assets/js/map-data.js · OG images 생성 완료")


if __name__ == "__main__":
    main()
