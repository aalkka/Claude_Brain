#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ingest-lecture: 로컬 영상/오디오 파일 → faster-whisper 전사(자막 없을 때).
자막 있는 YouTube는 자막경로(yt-dlp + clean_vtt.py)가 더 경량·정확. 이건 자막 없는/로컬 영상용.

  py transcribe_av.py <입력.mp4|mp3|...> <출력.txt> [--model base|small|medium] [--lang ko] [--device cpu|cuda]

지원 확장자(ffmpeg/av 디코드): 영상 mp4·mkv·avi·mov·webm·flv·wmv·m4v / 오디오 mp3·m4a·wav·flac·aac·ogg·opus.
모델 크기(정확도↑·속도↓): base(빠름·검증됨) < small < medium. 6GB급 GPU = medium까지(CUDA 시). CPU면 base~small 권장.
UTF-8/LF preflight.
"""
import sys, argparse
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("out")
ap.add_argument("--model", default="base")
ap.add_argument("--lang", default="ko")
ap.add_argument("--device", default="cpu")  # cpu 검증됨. cuda는 CUDA/cuDNN 필요
args = ap.parse_args()

from faster_whisper import WhisperModel
ct = "int8" if args.device == "cpu" else "float16"
print(f"모델 로드: {args.model} ({args.device}/{ct}) — 첫 실행 시 모델 다운로드", flush=True)
m = WhisperModel(args.model, device=args.device, compute_type=ct)

segs, info = m.transcribe(args.src, language=args.lang, beam_size=1, vad_filter=True)
print(f"감지언어: {info.language} ({info.language_probability:.2f})", flush=True)

lines = []
for s in segs:
    t = s.text.strip()
    if t:
        lines.append(t)
        print(f"[{s.start:6.1f}] {t}", flush=True)

text = "\n".join(lines) + "\n"
outp = Path(args.out); outp.parent.mkdir(parents=True, exist_ok=True)
with open(outp, "w", encoding="utf-8", newline="\n") as f:
    f.write(text)
print(f"\nOK: {len(lines)}줄 → {outp}  (⚠ ASR — organize가 문맥 교정)")
