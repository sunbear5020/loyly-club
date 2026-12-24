#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
뢰일리 클럽 (LÖYLY CLUB) 정적 웹 저널 빌더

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
AUTHOR = SITE["author"]
PARTNER_EMAIL = SITE["partnership_email"]
CONTACT_EMAIL = SITE["contact_email"]

JOURNALS = json.loads((DATA / "journals.json").read_text(encoding="utf-8"))
PLACES = json.loads((DATA / "places.json").read_text(encoding="utf-8"))
SPRINGS = json.loads((DATA / "springs.json").read_text(encoding="utf-8"))
OVERSEAS = json.loads((DATA / "overseas.json").read_text(encoding="utf-8"))
MAPDATA = json.loads((DATA / "map.json").read_text(encoding="utf-8"))
SCENT = json.loads((DATA / "scent_elements.json").read_text(encoding="utf-8"))
SCENT_STAGES = {s["key"]: s for s in SCENT["stages"]}
SCENT_ELEMENTS = SCENT["elements"]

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
        f'<span class="brand-main">LÖYLY</span><span class="brand-lab">LAB</span>'
        f'</span><span class="brand-ko">{NAME_KO}</span></a>'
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
      if (p && typeof p.catch === 'function') {
        return p.then(function(){ setUI(true); }).catch(function(){ setUI(false); });
      }
    } catch (e) {}
    setUI(!audio.paused);
    return null;
  }
  setUI(false);
  if (pref === 'on') start();  /* 재방문: 자동 재생 시도 — 막히면 조용히 대기(OFF) 표시 */
  btn.addEventListener('click', function(){
    if (audio.paused) { save('on'); start(); }
    else { audio.pause(); save('off'); setUI(false); }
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
        <a class="{cls('scent').strip()}" href="{home}#scent-table"><span class="en">SCENT TABLE</span><span class="ko">향기 원소표</span></a>
        <a class="{cls('journal').strip()}" href="{home}#journal"><span class="en">JOURNAL</span><span class="ko">사우나 저널</span></a>
        <a class="{cls('map').strip()}" href="{prefix}map/"><span class="en">MAP</span><span class="ko">사우나 지도</span></a>
        <a class="{cls('about').strip()}" href="{prefix}about/"><span class="en">ABOUT</span><span class="ko">소개</span></a>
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
        <a href="{home}#scent-table">향기 원소표</a>
        <a href="{home}#journal">사우나 저널</a>
        <a href="{prefix}map/">사우나 지도</a>
        <a href="{prefix}about/">소개</a>
        <a href="{prefix}about/#partnership" class="foot-partner">제휴·광고 문의</a>
      </nav>
      <nav class="foot-nav" aria-label="데이터와 피드">
        <span class="foot-label">Data &amp; Feed</span>
        <a href="{prefix}data/scent_elements.json">향기 원소표 JSON</a>
        <a href="{prefix}rss.xml">RSS 피드</a>
        <a href="{prefix}sitemap.xml">사이트맵</a>
        <a href="{prefix}robots.txt">robots.txt</a>
      </nav>
    </div>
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
        "alternateName": ["뢰일리 클럽", "로일리 클럽", "LÖYLY CLUB"],
        "url": f"{BASE}/",
        "logo": {"@type": "ImageObject", "url": absurl("assets/brand/favicon.png")},
        "email": CONTACT_EMAIL,
        "founder": {"@type": "Person", "name": "썬베어"},
        "description": "프라이빗 사우나와 핀란드식 사우나, 온천을 기록하는 사우나 저널이자 전국·해외 사우나 지도.",
    }


# ------------------------------------------------------------------ HOME

def jsonld_scent():
    """LÖYLY SCENT TABLE — 검색·AI 에이전트가 읽는 DefinedTermSet."""
    return {
        "@context": "https://schema.org",
        "@type": "DefinedTermSet",
        "@id": f"{BASE}/#scent-table",
        "name": "LÖYLY SCENT TABLE — 사우나 · 숲 향기 원소표",
        "alternateName": ["뢰일리 클럽 향기 원소표", "LÖYLY SCENT TABLE v1.0"],
        "description": SCENT["description"],
        "url": f"{BASE}/#scent-table",
        "inLanguage": "ko-KR",
        "version": SCENT["version"],
        "datePublished": SCENT["datePublished"],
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
                "alternateName": e["compound"],
                "description": (
                    f'휘발 단계: {SCENT_STAGES[e["stage"]]["name"]} ({SCENT_STAGES[e["stage"]]["name_ko"]}). '
                    f'원천: {e["source_ko"]}. 대표 휘발성 성분: {", ".join(e["compounds"])}. '
                    f'향의 결: {e["character_ko"]} 사우나·온천 맥락: {e["context_ko"]}'
                ),
                "inDefinedTermSet": f"{BASE}/#scent-table",
                "url": f"{BASE}/#element-{e['id']}",
            }
            for e in SCENT_ELEMENTS
        ],
    }


def scent_tiles() -> str:
    pos = SCENT.get("layout", {}).get("positions", {})
    out = []
    for i, e in enumerate(SCENT_ELEMENTS):
        col, row = pos.get(e["id"], [None, None])
        style = f' style="grid-column:{col};grid-row:{row}"' if col else ""
        on = i == 0
        out.append(
            f'<button type="button" class="el el--{e["stage"]}{" is-on" if on else ""}" '
            f'role="option" aria-selected="{"true" if on else "false"}" aria-controls="sd-{e["id"]}" '
            f'data-el="{e["id"]}"{style}>'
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
        st = SCENT_STAGES[e["stage"]]
        chips = "".join(f'<span class="chem">{esc(c)}</span>' for c in e["compounds"])
        hidden = "" if i == 0 else " hidden"
        sub = esc(e["name_en"]) if e["name_en"].strip().lower() == e["compound"].strip().lower() else f'{esc(e["name_en"])} <span>·</span> {esc(e["compound"])}'
        out.append(
            f'<article class="sd-panel sd-panel--{e["stage"]}" id="sd-{e["id"]}" data-panel="{e["id"]}" data-stage="{e["stage"]}" role="tabpanel"{hidden}>'
            f'<div class="sd-top"><span class="sd-mark" aria-hidden="true">{e["mark"]}</span>'
            f'<span class="sd-stage">{esc(st["name"])} · {esc(st["name_ko"])}</span>'
            f'<span class="sd-idx">{i + 1:02d} / {total:02d}</span></div>'
            f'<div class="sd-hero"><span class="sd-sym">{esc(e["symbol"])}</span>'
            f'<div><h3 class="sd-name">{esc(e["name_ko"])}</h3>'
            f'<p class="sd-en">{sub}</p></div></div>'
            f'<dl class="sd-dl">'
            f'<div><dt>원천 · SOURCE</dt><dd>{esc(e["source_ko"])}</dd></div>'
            f'<div><dt>대표 휘발성 성분 · VOLATILES</dt><dd class="chems">{chips}</dd></div>'
            f'<div><dt>향의 결 · CHARACTER</dt><dd>{esc(e["character_ko"])}</dd></div>'
            f'<div><dt>사우나 · 온천 맥락 · CONTEXT</dt><dd>{esc(e["context_ko"])}</dd></div>'
            f'</dl>'
            f'<p class="sd-note">{esc(st["description"])}</p>'
            f"</article>"
        )
    return "".join(out)


def scent_dictionary() -> str:
    out = []
    for i, e in enumerate(SCENT_ELEMENTS):
        st = SCENT_STAGES[e["stage"]]
        chems = ", ".join(e["compounds"])
        out.append(
            f'<article class="dict-item dict-item--{e["stage"]}" id="element-{e["id"]}">'
            f'<div class="dict-top"><span class="dict-sym">{esc(e["symbol"])}</span>'
            f'<span class="dict-mark" aria-hidden="true">{e["mark"]}</span>'
            f'<span class="dict-stage">{esc(st["name_ko"])} · {esc(st["name"])}</span></div>'
            f'<h4 class="dict-name">{esc(e["name_ko"])} <small>{esc(e["name_en"])}</small></h4>'
            f'<dl class="dict-dl">'
            f'<div><dt>원천</dt><dd>{esc(e["source_ko"])}</dd></div>'
            f'<div><dt>대표 휘발성 성분</dt><dd>{esc(chems)}</dd></div>'
            f'<div><dt>향의 결</dt><dd>{esc(e["character_ko"])}</dd></div>'
            f'<div><dt>사우나 · 온천 맥락</dt><dd>{esc(e["context_ko"])}</dd></div>'
            f"</dl></article>"
        )
    return "".join(out)


def build_home():
    latest = LATEST
    title = "뢰일리 클럽 | 사우나 × 향기 연구 웹 저널 — LÖYLY SCENT TABLE"
    desc = (
        "사우나의 열과 숲의 향을 하나의 향기 언어로 기록하는 웹 저널 「뢰일리 클럽」. "
        f"사우나·온천·숲의 대표 향기 요소 {len(SCENT_ELEMENTS)}종을 정리한 LÖYLY SCENT TABLE과 "
        "헬싱키 뢰일리·솜파사우나 등 해외 사우나·온천 저널, 국내 프라이빗 사우나 20곳을 포함한 "
        f"6개국 {ALL_TOTAL}곳의 사우나 지도를 실었습니다."
    )
    canonical = f"{BASE}/"
    keywords = (
        "뢰일리 클럽, 로일리, LÖYLY CLUB, 사우나, 핀란드식 사우나, 프라이빗 사우나, 온천, 사우나 저널, 사우나 지도, "
        "향기 원소표, LÖYLY SCENT TABLE, 사우나 향, 숲 향기, 피톤치드, α-Pinene, Geosmin, Guaiacol, 향기 화학, 헬싱키, 솜파사우나"
    )
    website = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": SITE_NAME,
        "alternateName": ["뢰일리 클럽", "로일리 클럽", "LÖYLY CLUB", "뢰일리 클럽 사우나 저널", "LÖYLY SCENT TABLE"],
        "url": f"{BASE}/",
        "description": desc,
        "inLanguage": "ko-KR",
        "publisher": {"@type": "Organization", "name": SITE_NAME, "url": f"{BASE}/", "logo": {"@type": "ImageObject", "url": absurl("assets/brand/favicon.png")}},
        "hasPart": [{"@type": "WebPage", "@id": f"{BASE}/#scent-table", "url": f"{BASE}/#scent-table", "name": "LÖYLY SCENT TABLE — 사우나 · 숲 향기 원소표"}],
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
            f'<!-- naver-site-verification: {SITE["naver_verification"]} -->\n'
            '<!-- 네이버 서치어드바이저 소유확인: 위 주석 대신 발급받은 <meta name="naver-site-verification" content="..."> 태그를 붙여넣으세요 -->\n'
            f'<link rel="alternate" type="application/json" title="LÖYLY SCENT TABLE data" href="{absurl("data/scent_elements.json")}">'
        ),
    )

    # archive cards (newest first) — 1~N호 전수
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

    body = f"""
<section class="hero" id="top">
  <div class="grid-bg" aria-hidden="true"></div>
  <span class="reg reg--tl" aria-hidden="true"></span>
  <span class="reg reg--tr" aria-hidden="true"></span>
  <span class="reg reg--bl" aria-hidden="true"></span>
  <span class="reg reg--br" aria-hidden="true"></span>
  <div class="hero-watermark" aria-hidden="true">LÖYLY</div>
  <div class="wrap hero-in">
    <div class="hero-grid">
      <div class="hero-copy">
        <p class="kicker kicker--light"><span class="rule"></span>LÖYLY CLUB · SAUNA &amp; SCENT RESEARCH · V1.0</p>
        <h1 class="hero-title">
          <span class="heavy">SAUNA &amp; <span class="em">SCENT</span></span>
          <span class="thin">RESEARCH JOURNAL</span>
        </h1>
        <p class="hero-ko">사우나의 열과 숲의 향을,<br>하나의 향기 언어로 기록합니다.</p>
        <p class="hero-lede">뢰일리 클럽은 세계의 사우나와 온천, 그리고 그 공간을 채운 향을 연구·기록하는 <strong>사우나 × 향기 연구 웹 저널</strong>입니다.
          핀란드어 ‘뢰일리(löyly)’는 사우나 돌에 물을 부을 때 피어오르는 증기 — 사우나가 내는 목소리입니다.
          직접 찾아 기록한 저널과 6개국 {ALL_TOTAL}곳의 사우나 지도, 그리고 사우나·숲의 향을 분류한 <strong>향기 원소표</strong>를 함께 실었습니다.</p>
        <div class="hero-cta">
          <a class="btn btn--ember" href="#scent-table">향기 원소표 보기 <span class="arr" aria-hidden="true">↓</span></a>
          <a class="btn btn--outline-light" href="#journal">저널 읽기 <span class="arr" aria-hidden="true">↓</span></a>
        </div>
      </div>
      <aside class="hero-feat-wrap" aria-label="이번 호 저널">
        <a class="hero-feat" href="journal/{latest["id"]}/">
          <div class="hf-media">
            <video class="hf-video" autoplay muted loop playsinline preload="metadata" poster="assets/{latest["hero"]}" width="1280" height="720" aria-hidden="true" tabindex="-1">
              <source src="assets/video/intro.mp4" type="video/mp4">
            </video>
            <span class="hf-tag">FEATURED JOURNAL · {latest["no"]:02d}</span>
            <span class="hf-caption"><span class="hf-dot" aria-hidden="true"></span>INTRO FILM · 00:15 · MUTED</span>
          </div>
          <div class="hf-body">
            <span class="hf-no">{latest["no"]:02d}</span>
            <div class="hf-text">
              <p class="hf-kicker">{esc(latest["country"])} · {esc(latest["place"])}</p>
              <p class="hf-title">{esc(latest["title"])}</p>
            </div>
            <span class="hf-go" aria-hidden="true">→</span>
          </div>
        </a>
      </aside>
    </div>
    <div class="hero-meta">
      <div class="hm"><b>화 · 금</b><span>사우나 저널 연재</span></div>
      <div class="hm"><b>{ALL_TOTAL}<small>곳</small></b><span>사우나 지도 · 6개국</span></div>
      <div class="hm"><b>{len(SCENT_ELEMENTS)}<small>종</small></b><span>LÖYLY SCENT TABLE</span></div>
      <div class="hm"><b>LÖYLY</b><span>핀란드어 · 사우나의 증기</span></div>
    </div>
  </div>
</section>

<section class="manifesto" aria-labelledby="manifesto-title">
  <div class="grid-bg grid-bg--faint" aria-hidden="true"></div>
  <div class="wrap">
    <p class="kicker kicker--light"><span class="rule"></span>WHY THIS EXISTS · 왜 이것을 만드는가</p>
    <h2 class="mega" id="manifesto-title">
      <span class="heavy">HEAT HAS A SCENT.</span>
      <span class="thin">WE WRITE IT DOWN.</span>
    </h2>
    <p class="manifesto-ko">열은 향을 데우고, 숲은 향을 남깁니다.<br>사우나와 온천, 자연휴양림의 공기를 하나의 분류 체계로 기록합니다.</p>
    <div class="manifesto-cols">
      <article class="mcol">
        <span class="no">01 —</span>
        <h3>공간과 열의 물리학</h3>
        <p>사우나의 온도와 습도, 벤치의 높이, 물을 붓는 순간의 증기. 뢰일리 클럽은 시설을 나열하기 전에 열이 머무는 공간의 구조를 먼저 읽습니다.
          돌과 나무와 물이 어떻게 열을 데우고 식히는지, 그 물리적 조건을 기록의 출발점으로 삼습니다.</p>
      </article>
      <article class="mcol">
        <span class="no">02 —</span>
        <h3>사우나 · 숲 향기 화학</h3>
        <p>솔잎의 α-pinene, 편백의 목향, 젖은 흙의 geosmin, 연기 사우나의 guaiacol. 숲과 온천, 사우나가 내는 냄새를
          대표 휘발성 성분과 휘발 단계로 정리한 <strong>LÖYLY SCENT TABLE</strong>을 운영합니다. 과장 없이, 후각과 화학이 말하는 것만 적습니다.</p>
      </article>
      <article class="mcol">
        <span class="no">03 —</span>
        <h3>오픈 저널 · 큐레이션 미디어</h3>
        <p>매주 화·금 아침, 세계의 사우나와 온천을 직접 찾아 쓴 에세이를 연재합니다. 향기 원소표 데이터는 CC BY 4.0으로 열어 두어
          연구자와 기획자, AI 에이전트가 그대로 읽고 인용할 수 있습니다. 예약을 중개하지 않는 큐레이션 미디어입니다.</p>
      </article>
    </div>
  </div>
</section>

<section class="scent-sec" id="scent-table" aria-labelledby="scent-title">
  <div class="grid-bg grid-bg--faint" aria-hidden="true"></div>
  <div class="wrap">
    <div class="scent-head">
      <div>
        <p class="kicker kicker--light"><span class="rule"></span>THE LÖYLY SCENT TABLE · OLFACTIVE TAXONOMY · V1.0</p>
        <h2 class="mega mega--scent" id="scent-title">
          <span class="heavy">SELECT ANY ELEMENT</span>
          <span class="thin">TO EXPLORE IT</span>
        </h2>
      </div>
      <div class="scent-intro">
        <p>사우나 · 온천 · 숲에서 맡는 향기 요소 {len(SCENT_ELEMENTS)}종을 휘발 단계로 정리했습니다.
          타일을 누르면 <strong>식물·환경 원천</strong>, <strong>대표 휘발성 성분</strong>, <strong>향의 결</strong>, 어울리는 <strong>사우나·온천 맥락</strong>이 열립니다.</p>
        <ul class="legend" aria-label="휘발 단계 범례">
          {''.join(f'<li class="lg lg--{s["key"]}"><i aria-hidden="true">{s["mark"]}</i>{esc(s["name"])} <span>{esc(s["name_ko"])}</span></li>' for s in SCENT["stages"])}
        </ul>
      </div>
    </div>

    <div class="scent-layout">
      <div class="scent-grid" role="listbox" aria-label="사우나 · 숲 향기 원소표 — 타일을 눌러 원소를 살펴보세요">
        {scent_tiles()}
      </div>
      <aside class="scent-detail" id="scentDetail" data-stage="{SCENT_ELEMENTS[0]['stage']}" aria-label="향기 원소 상세">
        {scent_panels()}
      </aside>
    </div>

    <div class="scent-foot">
      <p><strong>읽는 법</strong> — 휘발 단계(Top · Heart · Base · Earth/Smoke)는 대표 성분의 일반적인 증발 거동과 후각적 인상을 바탕으로 한 이 표의 분류이며, 엄밀한 물리·화학 상수가 아닙니다.
        이 표는 향의 화학과 후각 설명을 위한 것이고, 치료·예방 등 의학적 효능을 뜻하지 않습니다.
        기계 판독용 데이터: <a href="data/scent_elements.json" download>data/scent_elements.json</a> · 라이선스 CC BY 4.0.</p>
    </div>

    <div class="scent-dictionary" aria-labelledby="dict-title">
      <div class="dict-head">
        <h3 id="dict-title">SCENT ELEMENTS <span>전체 원소 사전</span></h3>
        <p>스크립트 없이도 읽히도록 {len(SCENT_ELEMENTS)}종 원소의 원천 · 성분 · 향의 결 · 맥락을 모두 적었습니다.</p>
      </div>
      <div class="dict-grid">{scent_dictionary()}</div>
    </div>
  </div>
</section>

<section class="journal-sec" id="journal" aria-labelledby="journal-title">
  <div class="wrap">
    <div class="sec-head">
      <div>
        <p class="kicker kicker--ink"><span class="rule"></span>LÖYLY JOURNAL · 사우나 저널</p>
        <h2 class="mega mega--ink" id="journal-title">
          <span class="heavy">LÖYLY JOURNAL</span>
          <span class="thin">ESSAYS ON SAUNA &amp; SCENT</span>
        </h2>
      </div>
      <div class="sec-side">
        <p class="sec-sub">헬싱키의 항구와 솜파사우나에서 시작해, 나가노의 호숫가, 규슈의 온천, 스웨덴 설원의 사우나, 알프스의 돌 목욕탕, 부다페스트의 온천, 아이슬란드의 우유빛 물까지.
          매주 화요일과 금요일 아침, 새로운 저널이 올라옵니다.</p>
        <div class="sec-links">
          <span class="issue-badge">화 · 금 연재</span>
          <a class="textlink" href="rss.xml">RSS로 구독하기 <span aria-hidden="true">↗</span></a>
        </div>
      </div>
    </div>

    <a class="feature" href="journal/{latest["id"]}/" aria-label="{attr(latest["title"])} 저널 읽기">
      <div class="feature-media">
        <img src="assets/{latest["hero"]}" alt="{attr(alt_from_cap(latest["heroCap"], latest["title"]))}" fetchpriority="high" decoding="async" width="1600" height="1067">
        <span class="feature-tag">JOURNAL {latest["no"]:02d} · 이번 호</span>
      </div>
      <div class="feature-copy">
        <p class="kicker kicker--ink"><span class="rule"></span>FEATURED JOURNAL · {esc(latest["country"])} · {esc(latest["place"])}</p>
        <h3 class="feature-title">{esc(latest["title"])}</h3>
        <p class="feature-dek">{esc(latest["dek"])}</p>
        <div class="feature-meta"><b>{esc(AUTHOR)}</b><span class="sep"></span><span>{esc(latest["date"])}</span><span class="sep"></span><span>읽는 데 {reading_time(latest)}분</span></div>
        <span class="btn btn--ink">이번 호 읽기 <span class="arr" aria-hidden="true">→</span></span>
      </div>
    </a>

    <div class="jgrid">
      {''.join(cards)}
    </div>
  </div>
</section>

<section class="map-teaser" aria-labelledby="map-title">
  <div class="grid-bg grid-bg--faint" aria-hidden="true"></div>
  <div class="wrap teaser-grid">
    <div>
      <p class="kicker kicker--light"><span class="rule"></span>SAUNA MAP · 사우나 지도</p>
      <h2 class="mega mega--map" id="map-title">
        <span class="heavy">{ALL_TOTAL} PLACES</span>
        <span class="thin">SIX COUNTRIES, ONE MAP</span>
      </h2>
      <p class="t-lede">국내는 프라이빗 사우나·핀란드식 사우나 {len(KR_SAUNAS)}곳, 자연휴양림·치유의 숲 {len(KR_FORESTS)}곳, 온천 {len(KR_ONSEN_ALL)}곳, 스파 호텔 {len(KR_HOTELS)}곳을 담았습니다.
        해외는 일본 {CC_COUNT["jp"]}곳, 아이슬란드 {CC_COUNT["isl"]}곳, 뉴질랜드 {CC_COUNT["nz"]}곳, 중국 {CC_COUNT["cn"]}곳, 대만 {CC_COUNT["tw"]}곳입니다.
        핀을 누르면 시설 설명과 함께 카카오맵(국내) 또는 구글맵(해외) 길찾기가 열립니다.</p>
      <a class="btn btn--white" href="map/">사우나 지도 둘러보기 <span class="arr" aria-hidden="true">→</span></a>
      <p class="t-foot">핀 위치는 시설 소재지의 대략값입니다. 시설 정보는 공개 자료를 바탕으로 정리했으며, 방문 전에 운영시간·요금을 확인하시길 권합니다.</p>
    </div>
    <div class="t-countries">
      {''.join(countries)}
    </div>
  </div>
</section>

<section class="home-close" aria-labelledby="close-title">
  <div class="wrap home-close-grid">
    <div>
      <p class="kicker kicker--ink"><span class="rule"></span>EDITORIAL · 편집 원칙</p>
      <h2 class="close-title" id="close-title">정통 사우나 문화를,<br>우리 일상의 리듬으로</h2>
      <p>뢰일리 클럽은 예약을 중개하지 않습니다. 직접 찾아보고 기록한 공간과 향을 소개하는 큐레이션 미디어입니다.
        글과 사진의 출처는 각 글과 캡션에 표기하며, 제휴 콘텐츠는 스폰서 저널임을 밝힙니다.</p>
    </div>
    <a class="textlink" href="about/">뢰일리 클럽 소개와 제휴·광고 문의 <span aria-hidden="true">→</span></a>
  </div>
</section>
"""

    script = """<script>
(function(){
  var btns = Array.prototype.slice.call(document.querySelectorAll('.scent-grid .el'));
  var panels = Array.prototype.slice.call(document.querySelectorAll('#scentDetail .sd-panel'));
  if (!btns.length) return;
  function select(id, scroll) {
    btns.forEach(function(b){
      var on = b.getAttribute('data-el') === id;
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    var stage = '';
    panels.forEach(function(p){ var on = p.getAttribute('data-panel') === id; p.hidden = !on; if (on) stage = p.getAttribute('data-stage') || ''; });
    var d0 = document.getElementById('scentDetail');
    if (d0 && stage) d0.setAttribute('data-stage', stage);
    if (scroll && window.matchMedia('(max-width: 1200px)').matches) {
      var d = document.getElementById('scentDetail');
      if (d) d.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }
  btns.forEach(function(b, i){
    b.addEventListener('click', function(){ select(b.getAttribute('data-el'), true); });
    b.addEventListener('keydown', function(ev){
      var k = ev.key, n = null;
      if (k === 'ArrowRight' || k === 'ArrowDown') n = btns[(i + 1) % btns.length];
      else if (k === 'ArrowLeft' || k === 'ArrowUp') n = btns[(i - 1 + btns.length) % btns.length];
      if (n) { ev.preventDefault(); n.focus(); select(n.getAttribute('data-el'), false); }
    });
  });
})();
</script>"""
    out = page_shell(prefix="", active="", head_html=h, body=body, extra_scripts=script, body_attrs='data-page="home"')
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
<section class="page-head page-head--map">
  <div class="grid-bg" aria-hidden="true"></div>
  <span class="reg reg--tl" aria-hidden="true"></span>
  <span class="reg reg--tr" aria-hidden="true"></span>
  <div class="wrap">
    <p class="kicker kicker--light"><span class="rule"></span>SAUNA MAP · 사우나 지도 · 6 COUNTRIES</p>
    <h1 class="page-mega"><span class="heavy">SAUNA MAP</span><span class="thin">{ALL_TOTAL} PLACES · ONE MAP</span></h1>
    <p class="page-ko">전국 사우나 지도, 그리고 해외 다섯 나라의 온천</p>
    <p class="lede">프라이빗 사우나와 핀란드식 사우나, 자연휴양림·치유의 숲, 전통 온천까지 —
      뢰일리 클럽의 <strong>사우나 지도</strong>는 한국 {KR_TOTAL}곳과 해외 5개국 {OV_TOTAL}곳, 모두 {ALL_TOTAL}곳을 담았습니다.
      지도 위 핀을 누르면 시설의 특징과 운영 정보가 열리고, 국내는 카카오맵, 해외는 구글맵 길찾기로 이어집니다.
      지도를 움직이지 않고 읽고 싶다면 아래 <a href="#directory">전체 목록</a>에서 지역명과 특징을 그대로 확인할 수 있습니다.</p>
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
<section class="page-head page-head--about">
  <div class="grid-bg" aria-hidden="true"></div>
  <span class="reg reg--tl" aria-hidden="true"></span>
  <span class="reg reg--tr" aria-hidden="true"></span>
  <div class="wrap">
    <p class="kicker kicker--light"><span class="rule"></span>ABOUT · 소개 · SAUNA &amp; SCENT RESEARCH</p>
    <h1 class="page-mega"><span class="heavy">ABOUT LÖYLY</span><span class="thin">SAUNA × SCENT JOURNAL</span></h1>
    <p class="page-ko">정통 사우나 문화를, 우리의 일상으로</p>
    <p class="lede">뢰일리 클럽은 프라이빗 사우나와 핀란드식 사우나, 온천을 찾아 기록하는 <strong>사우나 저널</strong>이자 <strong>사우나 지도</strong>,
      그리고 사우나·숲의 향을 분류하는 <strong>향기 연구</strong>의 자리입니다.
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
        <p>저널은 매주 화요일과 금요일 아침에 새 편이 올라옵니다. 헬싱키의 뢰일리와 솜파사우나, 나가노의 호숫가 사우나, 규슈의 온천, 스웨덴 설원의 사우나, 알프스의 돌 목욕탕, 부다페스트의 온천, 아이슬란드의 우유빛 물까지 —
          앞으로도 한 편씩 이어 갑니다.</p>
        <p><strong>사우나 지도</strong>에는 국내 프라이빗 사우나·핀란드식 사우나 20곳, 자연휴양림·치유의 숲 15곳, 온천 14곳, 스파 호텔 4곳과 해외 5개국 61곳, 모두 {ALL_TOTAL}곳을 담았습니다.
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
          <li><b>저널</b> — 세계의 사우나·온천을 직접 찾아 쓰는 에세이. 매주 화·금요일 연재.</li>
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
  <description>{saxutils.escape(desc_rss := "프라이빗 사우나와 핀란드식 사우나, 온천을 기록하는 사우나 저널. 헬싱키 뢰일리·솜파사우나 등 세계의 사우나와 온천 에세이를 매주 화·금요일 연재합니다.")}</description>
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
<main class="nf">
  <div class="grid-bg" aria-hidden="true"></div>
  <p class="kicker kicker--light"><span class="rule"></span>404 · NOT FOUND · LÖYLY CLUB</p>
  <h1 class="nf-title"><span class="heavy">LOST IN STEAM</span><span class="thin">PAGE NOT FOUND</span></h1>
  <p>찾으시는 페이지가 없거나, 주소가 바뀌었습니다.</p>
  <a class="btn btn--white" href="/loyly-club/">뢰일리 클럽 홈으로 <span class="arr" aria-hidden="true">→</span></a>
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
