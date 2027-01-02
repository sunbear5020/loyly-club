#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
뢰일리 클럽 미니앱(mini-apps/saunaroad/index.html)에서 데이터·사진을 뽑아
projects/loyly-club-web/data/*.json 과 assets/images/* 로 동기화한다.

사용:
    python3 projects/loyly-club-web/tools/sync_from_miniapp.py            # 전체 동기화
    python3 projects/loyly-club-web/tools/sync_from_miniapp.py --journals # 저널만 동기화(새 호 발행 시)

새 저널 발행 절차:
    1) 미니앱 index.html 의 JOURNAL 배열에 새 에세이가 추가된 것 확인
    2) python3 projects/loyly-club-web/tools/sync_from_miniapp.py --journals
    3) python3 projects/loyly-club-web/build.py
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # /workspace
WEB = Path(__file__).resolve().parents[1]           # projects/loyly-club-web
MINIAPP = ROOT / "mini-apps" / "saunaroad" / "index.html"
APP_IMG = ROOT / "projects" / "loyly-club-app" / "assets" / "images"
MINI_IMG = ROOT / "mini-apps" / "saunaroad" / "images"
DATA = WEB / "data"
IMG = WEB / "assets" / "images"

# 1~8호 발행일(JSON-LD datePublished·sitemap lastmod 용). 새 호는 동기화 시 오늘 날짜(Asia/Seoul)로 기록된다.
PUBLISHED = {
    "loyly": "2026-12-14",
    "nojiri": "2026-12-14",
    "ureshino": "2026-12-14",
    "kiruna": "2026-12-14",
    "vals": "2026-12-14",
    "szechenyi": "2026-12-14",
    "bluelagoon": "2026-12-21",
    "sompasauna": "2026-12-24",
    "rajaportti": "2026-12-25",
    "waterpia": "2026-12-29",
    "seokmodo": "2026-12-29",
    "kiwispa": "2026-12-30",
    "devbarotea": "2026-12-31",
    "kimsooja": "2026-12-31",
    "seogwipo": "2027-01-01",
    "yogaculture": "2027-01-01",
    "vitro": "2027-01-02",
    "cimer": "2027-01-02",
}



# 웹에서 영업 종료(폐업)로 확인해 뺀 시설. 미니앱 원본 PLACES 에 남아 있어도
# 동기화 때 다시 넣지 않는다. (id: 사유)
EXCLUDED_PLACE_IDS = {
    "weekenders": "위크엔더스 바쓰 — 2025-12-25 폐업(네이버 플레이스 페이지 삭제), 2026-12-28 웹에서 제거",
}


def is_excluded_place(place: dict) -> bool:
    return str(place.get("id") or "") in EXCLUDED_PLACE_IDS


# 웹 저널에서 따로 바로잡은 내용(오기 수정 등). 미니앱 원문보다 우선한다.
# sync 때마다 미니앱의 옛 문장으로 되돌아가지 않도록 여기서 덮어쓴다.
WEB_OVERRIDES = {
    'ureshino': {
        'place': "Takeo, Saga",
        'title': "사가 다케오, 약초탕과 100도의 방 — 라칸노유",
        'dek': "100도에 가까운 사우나. 어둠 속에서 빛이 흐르고, 방을 나서면 약초탕과 찬물이 기다립니다.",
        'heroCap': "우레시노 온천의 강가 — 라칸노유가 있는 사가현 다케오시에서 차로 15분 남짓 떨어진 이웃 온천 마을이다. 자료 사진 · Totti / 위키미디어 공용 (CC BY-SA 4.0)",
        'dateModified': "2026-12-27",
        'correction': "2026-12-27 정정: 이 글의 첫 발행본은 라칸노유의 소재지를 우레시노로 적었습니다. 라칸노유는 사가현 다케오시(武雄市)의 미후네야마 라쿠엔 호텔(御船山楽園ホテル)에 있습니다. 글과 제목을 바로잡았고, 사진은 시설 내부가 아니라 이웃한 우레시노 온천 마을과 일본 목욕탕의 자료 사진입니다.",
        'blocks': {
            0: {
                'v': "다케오는 규슈 사가현의 서쪽, 산으로 둘러싸인 온천 마을입니다. 마을 뒤로 미후네산이 서 있고, 그 기슭에 1845년에 조성된 정원 미후네야마 라쿠엔(御船山楽園)이 있습니다. 라칸노유는 그 정원 입구에 선 호텔, 미후네야마 라쿠엔 호텔(御船山楽園ホテル)의 대욕장입니다. JR 武雄温泉역에서 차로 5분 남짓. 골목을 지나 숲이 가까워지면, 증기가 오르는 방이 그 안에 있습니다. 이 글에 곁들인 사진은 시설 내부가 아니라, 이웃한 우레시노 온천 마을과 일본 목욕탕의 자료 사진입니다.",
            },
            1: {
                'cap': "우레시노 온천 혼도리. 라칸노유가 있는 다케오에서 차로 15분 남짓 떨어진 이웃 온천 마을의 거리다. 자료 사진 · 위키미디어 공용",
            },
            2: {
                'v': "라칸노유는 사우나와 온천을 함께 쓰는 시설입니다. 사우나의 온도는 100도에 가깝습니다. 예약한 시간에 맞춰 들어가면 방은 아직 어둡습니다. 벽과 천장, 앉는 자리가 돌과 나무로 둘러싸여 있습니다. 돌은 열을 오래 머금습니다.",
            },
            4: {
                'v': "호텔 안과 정원의 폐허가 된 옛 목욕탕에서는 빛이 움직입니다. 팀랩(teamLab)의 미디어아트 ‘폐허와 유적: 린칸차노유(淋汗茶の湯)’가 안개와 벽면을 따라 흐르고, 어둠 속에서 그 빛만 남습니다. 사우나에서 흔히 기대하는 것은 열과 땀인데, 이 숲은 그 위에 시간을 얹습니다. 빛이 한 번 지나가는 동안 숨을 두 번 고르게 됩니다.",
            },
            6: {
                'v': "이 시설의 사우나는 사우나슈란에서 2019~2021년 3년 연속 일본 1위에 오른 뒤 명예의 전당에 올랐습니다. 기록으로 남을 만한 이유는 온도나 설비보다, 방을 나선 뒤의 동선에 있는 듯합니다. 사우나에서 나오면 곧바로 약초탕이 있고, 그 옆에 찬물이 있습니다. 뜨거움과 차가움 사이에 다른 재료가 하나 더 끼어 있는 셈입니다.",
            },
            7: {
                'cap': "창가에 앉은 손님. 사우나와 탕 사이의 이 자리가 이웃 온천 마을에서는 오래 머무는 곳이다. 자료 사진 · Yukiko Yamamoto / 위키미디어 공용 (CC BY 2.0)",
            },
            8: {
                'v': "다케오의 물은 오래전부터 ‘피부에 좋은 물’로 불려 왔다. 그 말의 근거를 확인하러 온 것이 아니라, 그 말이 만들어진 시간을 느끼러 왔다.",
                'by': "Takeo, 12월",
            },
            9: {
                'v': "약초탕은 색이 짙습니다. 다케오의 온천은 자극이 적은 약알칼리성 단순 온천으로, 물이 부드러워 ‘미인의 물’로 불려 왔습니다. 약초 스팀 사우나에는 다케오에서 캔 쑥을 바탕으로 한 약초를 쓰고, 드라이 사우나의 뢰일리에는 이웃 우레시노에서 나는 호지차를 씁니다. 향은 강하지 않지만, 코끝에 오래 남습니다. 사우나의 열을 씻어내는 데는 이 향이 잘 맞습니다.",
            },
            10: {
                'cap': "우레시노 온천 마을의 족욕장. 나무 기둥 아래 돌로 만든 발 담그는 자리가 있다. 자료 사진 · Peka / 위키미디어 공용 (CC BY-SA 4.0)",
            },
            11: {
                'v': "이웃 우레시노에는 족욕장이 여럿 있습니다. 저녁이 되면 사람들이 신발을 벗고 나란히 앉아, 말없이 발만 담그고 있습니다. 온천 마을의 풍경은 대개 이렇습니다. 큰 시설보다 작은 탕과 긴 의자가 기억에 남습니다.",
            },
            12: {
                'cap': "우레시노의 저녁 온천 거리. 자료 사진 · 위키미디어 공용",
            },
            13: {
                'v': "돌아오는 길에 옷에서 약초 냄새가 납니다. 사우나의 열은 빨리 잊히지만, 물에 남은 향은 오래갑니다. 다케오에서 기억해야 할 것은 온도가 아니라 아마 이 향일 것입니다.",
            },
            14: {
                'cap': "우레시노의 온천수로 만든 두부. 마을 식당의 마지막 접시. 자료 사진 · Yukiko Yamamoto / 위키미디어 공용 (CC BY 2.0)",
            },
            15: {
                'v': "차로 15분 남짓 떨어진 우레시노에서는 온천수로 두부를 만듭니다. 물이 부드러워서인지 두부도 부드럽다는 말을 그 마을에서 처음 들었습니다. 근거를 확인할 방법은 없지만, 그 말이 오래된 마을에서 오래 쓰였다는 사실만으로도 한 끼가 됩니다.",
            },
        },
    },
}


def apply_override(entry: dict) -> dict:
    ov = WEB_OVERRIDES.get(entry.get("id"))
    if not ov:
        return entry
    for k in ("flag", "country", "place", "date", "title", "dek", "heroCap", "dateModified", "correction"):
        if k in ov:
            entry[k] = ov[k]
    for idx, patch in (ov.get("blocks") or {}).items():
        entry["blocks"][idx].update(patch)
    return entry

# ------------------------------------------------------------------ JS literal parser
class JSParseError(ValueError):
    pass


class _JS:
    """미니앱 안의 JS 객체/배열 리터럴을 그대로 읽는 작은 파서."""

    def __init__(self, s: str, i: int = 0):
        self.s = s
        self.i = i
        self.n = len(s)

    def ws(self):
        s, n = self.s, self.n
        while self.i < n:
            c = s[self.i]
            if c in " \t\r\n\ufeff":
                self.i += 1
            elif c == "/" and self.i + 1 < n and s[self.i + 1] == "/":
                j = s.find("\n", self.i)
                self.i = n if j < 0 else j + 1
            elif c == "/" and self.i + 1 < n and s[self.i + 1] == "*":
                j = s.find("*/", self.i + 2)
                if j < 0:
                    raise JSParseError("unterminated comment")
                self.i = j + 2
            else:
                break

    def value(self):
        self.ws()
        if self.i >= self.n:
            raise JSParseError("eof")
        c = self.s[self.i]
        if c == "{":
            return self.obj()
        if c == "[":
            return self.arr()
        if c in "'\"`":
            return self.string()
        if c in "-+0123456789.":
            return self.number()
        # identifier / keyword
        m = re.match(r"[A-Za-z_$][\w$]*", self.s[self.i:self.i + 40])
        if m:
            w = m.group(0)
            self.i += len(w)
            if w == "true":
                return True
            if w == "false":
                return False
            if w == "null":
                return None
            if w == "undefined":
                return None
            raise JSParseError(f"unknown identifier {w!r} at {self.i}")
        raise JSParseError(f"unexpected {c!r} at {self.i}")

    def string(self):
        q = self.s[self.i]
        self.i += 1
        out = []
        s, n = self.s, self.n
        while self.i < n:
            c = s[self.i]
            if c == "\\":
                self.i += 1
                e = s[self.i]
                if e == "n":
                    out.append("\n")
                elif e == "t":
                    out.append("\t")
                elif e == "r":
                    out.append("\r")
                elif e == "b":
                    out.append("\b")
                elif e == "f":
                    out.append("\f")
                elif e == "u":
                    out.append(chr(int(s[self.i + 1:self.i + 5], 16)))
                    self.i += 4
                elif e == "\n":
                    pass
                else:
                    out.append(e)
                self.i += 1
            elif c == q:
                self.i += 1
                return "".join(out)
            else:
                out.append(c)
                self.i += 1
        raise JSParseError("unterminated string")

    def number(self):
        m = re.match(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?", self.s[self.i:])
        if not m:
            raise JSParseError("bad number")
        self.i += m.end()
        t = m.group(0)
        if any(ch in t for ch in ".eE"):
            return float(t)
        return int(t)

    def arr(self):
        self.i += 1
        out = []
        while True:
            self.ws()
            if self.i >= self.n:
                raise JSParseError("unterminated array")
            if self.s[self.i] == "]":
                self.i += 1
                return out
            out.append(self.value())
            self.ws()
            if self.i < self.n and self.s[self.i] == ",":
                self.i += 1
                continue
            if self.i < self.n and self.s[self.i] == "]":
                self.i += 1
                return out
            raise JSParseError(f"expected , or ] at {self.i}")

    def key(self):
        self.ws()
        c = self.s[self.i]
        if c in "'\"`":
            return self.string()
        m = re.match(r"[A-Za-z_$][\w$-]*", self.s[self.i:self.i + 60])
        if not m:
            raise JSParseError(f"bad key at {self.i}")
        self.i += m.end()
        return m.group(0)

    def obj(self):
        self.i += 1
        out = {}
        while True:
            self.ws()
            if self.i >= self.n:
                raise JSParseError("unterminated object")
            if self.s[self.i] == "}":
                self.i += 1
                return out
            k = self.key()
            self.ws()
            if self.s[self.i] != ":":
                raise JSParseError(f"expected : at {self.i}")
            self.i += 1
            out[k] = self.value()
            self.ws()
            if self.i < self.n and self.s[self.i] == ",":
                self.i += 1
                continue
            if self.i < self.n and self.s[self.i] == "}":
                self.i += 1
                return out
            raise JSParseError(f"expected , or }} at {self.i}")


def _match_literal_end(s: str, start: int) -> int:
    """start의 [ 또는 { 에서 시작해 짝이 맞는 끝 다음 위치를 돌려준다."""
    i = start
    depth = 0
    q = None
    n = len(s)
    while i < n:
        c = s[i]
        if q:
            if c == "\\":
                i += 2
                continue
            if c == q:
                q = None
            i += 1
            continue
        if c in "'\"`":
            q = c
            i += 1
            continue
        if c == "/" and i + 1 < n and s[i + 1] == "/" and depth == 0:
            j = s.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        if c in "[{(":
            depth += 1
        elif c in "]})":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise JSParseError("unbalanced literal")


def parse_var(html: str, name: str):
    m = re.search(r"var\s+" + re.escape(name) + r"\s*=", html)
    if not m:
        raise KeyError(name)
    i = m.end()
    while i < len(html) and html[i] in " \t\r\n":
        i += 1
    if html[i] in "'\"":
        j = i + 1
        while html[j] != html[i] or html[j - 1] == "\\":
            j += 1
        return _JS(html, i).value()
    end = _match_literal_end(html, i)
    return _JS(html, i).value()


# ------------------------------------------------------------------ images
def save_bytes(dst: Path, data: bytes):
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)


def data_uri_bytes(src: str) -> bytes:
    return base64.b64decode(src.split(",", 1)[1])


def asset_bytes(name: str) -> bytes | None:
    """미니앱 파일 기반 이미지(images/xxx.jpg)를 앱 자산 또는 미니앱 폴더에서 찾는다."""
    base = Path(name).name
    for folder in (APP_IMG, MINI_IMG):
        p = folder / base
        if p.exists():
            return p.read_bytes()
    return None


def image_ref_to_bytes(src: str, inline: dict | None = None) -> bytes:
    if src.startswith("data:"):
        return data_uri_bytes(src)
    if inline and src in inline:
        return data_uri_bytes(inline[src])
    b = asset_bytes(src)
    if b is None:
        raise FileNotFoundError(f"image not found: {src}")
    return b


# ------------------------------------------------------------------ sync
def sync_journals(html: str, inline: dict):
    js = parse_var(html, "JOURNAL")
    out_dir = IMG / "journal"
    old = {}
    jp = DATA / "journals.json"
    if jp.exists():
        for e in json.loads(jp.read_text(encoding="utf-8")):
            old[e["id"]] = e
    result = []
    for idx, e in enumerate(js, 1):
        jid = e["id"]
        old_e = old.get(jid, {})
        hero_dir = out_dir / jid
        # 이전 동기화에서 같은 소스→파일명 매핑이 있었으면 재사용한다.
        prev_map = old_e.get("_srcmap", {})
        srcmap = dict(prev_map)
        counter = len([k for k in prev_map if k != (e.get("hero") or "")])

        def src_key(src: str) -> str:
            # 미니앱에 인라인으로 박힌 data: 사진은 원문 대신 짧은 지문을 키로 저장해
            # journals.json 이 base64 로 불어나지 않게 한다.
            if src.startswith("data:"):
                return "inline:" + hashlib.sha1(src.encode("utf-8")).hexdigest()[:20]
            return src

        def convert(src: str, is_hero: bool = False) -> str:
            nonlocal counter
            key = src_key(src)
            if key in srcmap:
                return srcmap[key]
            raw = image_ref_to_bytes(src, inline)
            if is_hero:
                fname = "hero.jpg"
            else:
                counter += 1
                fname = f"{counter:02d}.jpg"
            dst = hero_dir / fname
            if not dst.exists() or dst.stat().st_size == 0:
                save_bytes(dst, raw)
            rel = f"images/journal/{jid}/{fname}"
            srcmap[key] = rel
            return rel

        hero_rel = convert(e["hero"], is_hero=True)
        blocks = []
        for b in e["blocks"]:
            t = b.get("t")
            if t == "img":
                nb = dict(b)
                nb["src"] = convert(b["src"])
                blocks.append(nb)
            else:
                blocks.append(dict(b))
        entry = {
            "no": idx,
            "id": jid,
            "flag": e.get("flag", ""),
            "country": e.get("country", ""),
            "place": e.get("place", ""),
            "date": e.get("date", ""),
            "datePublished": old_e.get("datePublished")
            or PUBLISHED.get(jid)
            or dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d"),
            "title": e["title"],
            "dek": e["dek"],
            "hero": hero_rel,
            "heroCap": e.get("heroCap", ""),
            "blocks": blocks,
            "_srcmap": srcmap,
        }
        entry = apply_override(entry)
        result.append(entry)
        print(f"  journal {idx:02d} {jid}: photos={1 + sum(1 for b in blocks if b.get('t') == 'img')}")
    # 미니앱 JOURNAL 에 없는 웹 전용 저널(뮤즈가 data/journals.json 에 직접 올린 글)은
    # 기존 호 번호 자리에 그대로 남겨, --journals 동기화가 그 글을 지우지 않게 한다.
    mini_ids = {e["id"] for e in result}
    extra = [e for e in old.values() if e.get("id") not in mini_ids]
    if extra:
        max_no = max([e.get("no") or 0 for e in old.values()] or [0])
        keyed = []
        for pos, e in enumerate(result):
            k = old.get(e["id"], {}).get("no")
            if k is None:
                k = max_no + 1 + pos / 1000.0
            keyed.append((k, e))
        for e in extra:
            keyed.append((e.get("no") or max_no + 0.5, e))
        keyed.sort(key=lambda t: t[0])
        for i, (_, e) in enumerate(keyed, 1):
            e["no"] = i
        result = [e for _, e in keyed]
        print(f"  kept web-only journals: {[e['id'] for e in extra]}")
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "journals.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def sync_places(html: str, inline: dict):
    places = parse_var(html, "PLACES")
    out_dir = IMG / "places"
    # 웹에서 검증해 채운 예약 링크(booking_url·booking_type)는 미니앱 원본 PLACES 에 없으므로
    # 기존 data/places.json 의 값을 id 별로 이어 받아 동기화 때 사라지지 않게 한다.
    prev = {}
    if (DATA / "places.json").exists():
        try:
            prev = {p.get("id"): p for p in json.loads((DATA / "places.json").read_text(encoding="utf-8"))}
        except Exception:
            prev = {}
    result = []
    skipped = []
    for p in places:
        if is_excluded_place(p):
            skipped.append(str(p.get("id")))
            continue
        src = p["img"]
        raw = image_ref_to_bytes(src, inline)
        dst = out_dir / f"{p['id']}.jpg"
        if not dst.exists() or dst.stat().st_size == 0:
            save_bytes(dst, raw)
        np = dict(p)
        np["img"] = f"images/places/{p['id']}.jpg"
        pv = prev.get(p["id"], {}) if isinstance(prev.get(p["id"]), dict) else {}
        for k in ("booking_url", "booking_type"):
            if not np.get(k) and pv.get(k):
                np[k] = pv[k]
        result.append(np)
    (DATA / "places.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    # 2026-12-28 발굴 40곳은 data/places_extra.json 에 따로 두고 build.py 가 합쳐 읽는다.
    # 여기서는 미니앱 원본인 places.json 만 다시 쓰므로 places_extra.json 은 덮어써지지 않는다.
    extra_p = DATA / "places_extra.json"
    n_extra = len(json.loads(extra_p.read_text(encoding="utf-8"))) if extra_p.exists() else 0
    print(f"  places: {len(result)} (+ places_extra.json {n_extra} = {len(result) + n_extra})")
    if skipped:
        for sid in skipped:
            print(f"  places: 제외 {sid} — {EXCLUDED_PLACE_IDS.get(sid, '')}")
    return result


def sync_springs(html: str):
    springs = parse_var(html, "SPRINGS")
    (DATA / "springs.json").write_text(json.dumps(springs, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  springs: {len(springs)}")
    return springs


def sync_overseas(html: str):
    overseas = parse_var(html, "OVERSEAS")
    out_dir = IMG / "overseas"
    result = []
    for o in overseas:
        key = o.get("imgKey") or f"o_{o['id']}.jpg"
        raw = asset_bytes(key)
        if raw is None:
            # 앱 자산에 없으면 미니앱 OVERSEAS_IMG data URI 사용
            ovimg = parse_var(html, "OVERSEAS_IMG") if not hasattr(sync_overseas, "_imgs") else sync_overseas._imgs
            sync_overseas._imgs = ovimg
            if o["id"] in ovimg:
                raw = data_uri_bytes(ovimg[o["id"]])
            elif key in ovimg:
                raw = data_uri_bytes(ovimg[key])
        if raw is None:
            raise FileNotFoundError(f"overseas image missing: {o['id']} ({key})")
        dst = out_dir / key
        if not dst.exists() or dst.stat().st_size == 0:
            save_bytes(dst, raw)
        no = dict(o)
        no["img"] = f"images/overseas/{key}"
        result.append(no)
    (DATA / "overseas.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  overseas: {len(result)}")
    return result


def sync_map(html: str):
    MAP = parse_var(html, "MAP")
    SEO = parse_var(html, "SEO")
    m = re.search(r'<g class="landgrp">(.*?)</g>', html, re.S)
    land = re.findall(r'd="([^"]+)"', m.group(1)) if m else []
    riv = re.search(r'class="inset-river"\s+d="([^"]+)"', html)
    overseas_maps = parse_var(html, "OVERSEAS_MAPS")
    out = {
        "korea": {
            "map": MAP,
            "seo": SEO,
            "land": land,
            "river": riv.group(1) if riv else "M5 52 C 42 60 76 44 112 52 S 158 61 176 56",
        },
        "overseas": overseas_maps,
    }
    (DATA / "map.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  map: land paths={len(land)}, overseas maps={list(overseas_maps)}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--journals", action="store_true", help="저널만 동기화")
    args = ap.parse_args()

    if not MINIAPP.exists():
        sys.exit(f"미니앱 파일이 없습니다: {MINIAPP}")
    html = MINIAPP.read_text(encoding="utf-8")
    inline = parse_var(html, "INLINE_IMG")
    for d in (DATA, IMG / "journal", IMG / "places", IMG / "overseas"):
        d.mkdir(parents=True, exist_ok=True)

    print("미니앱 → 웹 데이터 동기화")
    sync_journals(html, inline)
    if not args.journals:
        sync_places(html, inline)
        sync_springs(html)
        sync_overseas(html)
        sync_map(html)
    print("완료. 다음: python3 projects/loyly-club-web/build.py")


if __name__ == "__main__":
    main()
