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
}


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

        def convert(src: str, is_hero: bool = False) -> str:
            nonlocal counter
            if src in srcmap:
                return srcmap[src]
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
            srcmap[src] = rel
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
        result.append(entry)
        print(f"  journal {idx:02d} {jid}: photos={1 + sum(1 for b in blocks if b.get('t') == 'img')}")
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "journals.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def sync_places(html: str, inline: dict):
    places = parse_var(html, "PLACES")
    out_dir = IMG / "places"
    result = []
    for p in places:
        src = p["img"]
        raw = image_ref_to_bytes(src, inline)
        dst = out_dir / f"{p['id']}.jpg"
        if not dst.exists() or dst.stat().st_size == 0:
            save_bytes(dst, raw)
        np = dict(p)
        np["img"] = f"images/places/{p['id']}.jpg"
        result.append(np)
    (DATA / "places.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  places: {len(result)}")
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
