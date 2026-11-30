---
name: ingest-lecture
description: 강의 영상·유튜브·오디오·녹화 강의·로컬 동영상을 학습자료로 — "이 강의 정리해줘"·"유튜브 강의 전사"·"영상 자료 소화"·"강의 노트로"·"이 동영상 정리"(URL·파일 첨부). 영상/오디오 → 전사 MD.
---
# /study-helper:ingest-lecture — 강의 영상/오디오 → 전사 마크다운

역할 = 전사만. 아래 `<스킬 폴더>` = 이 스킬 폴더. 명령의 `py -3` 은 Windows — 그 밖은 `python3`.

| 입력 | 경로 |
|---|---|
| YouTube 자막 있음 | A. 자막(가장 가볍고 정확) |
| YouTube 자막 없음 · 로컬 파일 | B. Whisper |
| 기타 사이트 | yt-dlp 지원이면 A, 자막 없으면 B |

B 디코드 확장자: 영상 mp4 mkv avi mov webm flv wmv m4v · 오디오 mp3 m4a wav flac aac ogg opus.

## A — 자막
```bash
py -3 -m yt_dlp --skip-download --list-subs --print "TITLE: %(title)s || DUR: %(duration>%H:%M:%S)s" "<URL>"
py -3 -m yt_dlp --skip-download --write-auto-subs --sub-langs "ko,ko-orig,en" --sub-format vtt -o "<scratch>/lec.%(ext)s" "<URL>"
py -3 "<스킬 폴더>/scripts/clean_vtt.py" "<scratch>/lec.ko-orig.vtt" "<out>/transcript.txt"
```
`429`(rate limit)면 언어 하나만·잠시 후. `No JS runtime`/`impersonation` 경고는 대개 무해.

## B — Whisper (설치: `pip install faster-whisper imageio-ffmpeg yt-dlp` · torch 불요)
```bash
FFEXE=$(py -3 -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"); cp "$FFEXE" "<scratch>/ffmpeg.exe"   # yt-dlp 는 표준명 'ffmpeg' 를 찾는다
py -3 -m yt_dlp -f worstaudio --ffmpeg-location "<scratch>" -o "<scratch>/audio.%(ext)s" "<URL>"   # 섹션 다운은 403 잦음 — 전체 다운. 로컬 파일이면 생략
py -3 "<스킬 폴더>/scripts/transcribe_av.py" "<audio_or_video>" "<out>/transcript.txt" --model base --lang ko --device cpu
```
모델 base(빠름) < small < medium(정확). CPU 면 base~small, CUDA/cuDNN 이 있으면 `--device cuda` 로 medium(6GB급 GPU). 실측: 45초 강의 ko 확률 1.00, 자동자막보다 깔끔.

## 절차
1. 입력 분류 → A 우선, 없으면 B.
2. 전사 → 캐시 `3_시스템/_index/study-helper/transcripts/`(출처·⚠ASR 명시).
3. 전사는 원문 보존 — 교정은 정리할 때 문맥으로(불확실 `[?]`). 지어내지 않는다.
4. 정리까지 원하면 전사본으로 노트를 쓰고 원본 링크를 단다.

한계: ASR 오류(구어·전문용어·악조건 음성)는 원 강의 손실분 복원 불가 · CPU 전사는 10분 영상에 수 분 · CUDA 가속은 CUDA/cuDNN 런타임 필요(없으면 CPU).
