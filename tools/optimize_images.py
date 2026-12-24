#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""사이트 사진 용량 다듬기 — 120KB를 넘는 JPEG를 최대 1280px·품질 82로 다시 저장한다.
미니앱·앱 원본은 건드리지 않고 웹 사이트의 assets/images 복사본만 다룬다."""
import io
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "assets" / "images"
DIRS = ["journal", "places", "overseas"]
MAXW = 1280
LIMIT = 120 * 1024
QUALITY = 82

total_before = total_after = 0
changed = 0
for d in DIRS:
    for p in sorted((ROOT / d).rglob("*.jpg")):
        before_bytes = p.read_bytes()
        before = len(before_bytes)
        total_before += before
        raw = before_bytes
        if before > LIMIT:
            try:
                im = Image.open(io.BytesIO(before_bytes))
                w, h = im.size
                if w > MAXW:
                    im = im.resize((MAXW, round(h * MAXW / w)), Image.LANCZOS)
                im = im.convert("RGB")
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=QUALITY, optimize=True, progressive=True)
                if buf.tell() < before:
                    raw = buf.getvalue()
                    changed += 1
            except Exception as e:
                print("skip", p, e)
        if raw is not before_bytes:
            p.write_bytes(raw)
        total_after += len(raw)

print(f"optimized {changed} files — {total_before/1048576:.1f} MB → {total_after/1048576:.1f} MB")
