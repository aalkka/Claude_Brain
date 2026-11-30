#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ingest-lecture: YouTube 자동자막 VTT → 정제 전사 텍스트.
롤링 자막(인라인 <time><c> 타이밍 + prefix 중복) 제거. UTF-8/LF preflight.

  py clean_vtt.py <입력.vtt> <출력.txt>
"""
import sys, re
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

src = Path(sys.argv[1])
out = Path(sys.argv[2])
raw = src.read_text(encoding="utf-8")

stripped = []
for ln in raw.splitlines():
    if "-->" in ln or ln.startswith(("WEBVTT", "Kind:", "Language:")):
        continue
    s = re.sub(r"<[^>]+>", "", ln).strip()  # 인라인 타이밍 태그 제거
    if not s:
        continue
    stripped.append(s)

# 롤링 중복 제거: 이전 줄이 현재의 prefix면(연장판) 교체, 아니면 추가
merged = []
for s in stripped:
    if merged and (s.startswith(merged[-1]) or merged[-1].startswith(s)):
        if len(s) > len(merged[-1]):
            merged[-1] = s
    else:
        merged.append(s)

text = "\n".join(merged) + "\n"
out.parent.mkdir(parents=True, exist_ok=True)
with open(out, "w", encoding="utf-8", newline="\n") as f:
    f.write(text)
print(f"OK: {len(merged)}줄 → {out}")
