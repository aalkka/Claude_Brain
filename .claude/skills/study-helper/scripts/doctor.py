"""study-helper 건강 검사 — 외부뇌 brain.py doctor 가 부른다(module.json contributes.doctor).

마지막 줄 = 건강 한 줄 · 종료 0 = 도구 다 있음 · 1 = 어떤 스킬이 쓸 도구가 없음.
스킬 대부분은 도구 없이도 돈다(모델이 직접 읽고 씀) — 여기서 재는 것은 결정론 도구(검산·PDF·전사)만.
가져오지 않고 찾기만 한다(빠름 · 부작용 0). 기준 = 이 대본을 돌린 파이썬(스킬은 `py -3` 로 부름).
"""
import importlib.util
import shutil
import sys

# 스킬 → [(보이는 이름, 찾을 이름, 종류)] — INSTALL.md 표와 같게
NEED = {
    "grade·solve": [("sympy", "sympy", "py"), ("pillow", "PIL", "py")],
    "mock-exam": [("typst", "typst", "bin"), ("mpmath", "mpmath", "py"), ("poppler", "pdftoppm", "bin")],
    "ingest-lecture": [("yt-dlp", "yt_dlp", "py"), ("faster-whisper", "faster_whisper", "py"), ("imageio-ffmpeg", "imageio_ffmpeg", "py")],
}


def have(name, kind):
    if kind == "bin":
        return shutil.which(name) is not None
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    missing = {}
    for skill, tools in NEED.items():
        for shown, name, kind in tools:
            if not have(name, kind):
                missing.setdefault(skill, []).append(shown)
    py = "파이썬 %d.%d" % sys.version_info[:2]
    if not missing:
        print("도구 다 있음(%s)" % py)
        return 0
    print("없음: " + " · ".join("%s(%s)" % ("·".join(v), k) for k, v in missing.items()) + " — INSTALL.md · " + py)
    return 1


if __name__ == "__main__":
    sys.exit(main())
