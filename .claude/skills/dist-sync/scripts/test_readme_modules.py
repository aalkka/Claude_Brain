"""readme_modules 시험 — 다시 돌려도 바뀜 0 · 가짜 모듈(갈래에만·README 에만) · 설명 빠짐 · 표지 없음.
  py -3 test_readme_modules.py"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import readme_modules as rm  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
fails = 0


def ok(cond, what):
    global fails
    print(("✓ " if cond else "✗ ") + what)
    fails += 0 if cond else 1


def make(root, branches, desc, readme):
    d = os.path.join(root, ".claude", "skills", "dist-sync")
    os.makedirs(d, exist_ok=True)
    json.dump({"갈래": branches, "설명": desc}, open(os.path.join(d, "report.json"), "w", encoding="utf-8"), ensure_ascii=False)
    open(os.path.join(root, "README.md"), "w", encoding="utf-8", newline="").write(readme)


SKEL = "# 제목\n\n## 모듈\n\n<!-- modules:start · x -->\n<!-- modules:end -->\n\n## 다음\n"
with tempfile.TemporaryDirectory() as t:
    make(t, {"a": "https://github.com/o/A-Module"}, {"a": "에이"}, SKEL)
    ok(rm.gaps(t) != [], "빈 목록 = 어긋남")
    ok(rm.write(t) == 1 and rm.write(t) == 0, "처음 쓰면 1 · 다시 돌리면 0")
    ok(rm.gaps(t) == [], "맞춘 뒤 어긋남 0")
    text = open(os.path.join(t, "README.md"), encoding="utf-8").read()
    ok("| a | 에이 | [o/A-Module](https://github.com/o/A-Module) |" in text and text.endswith("## 다음\n"), "줄 꼴 · 뒤 글 그대로")
    make(t, {"a": "https://github.com/o/A-Module", "fake": "https://github.com/o/Fake"}, {"a": "에이", "fake": "가짜"}, text)
    g = rm.gaps(t)
    ok(any("갈래에만: fake" in x for x in g), "갈래에만 있는 가짜 모듈을 잡음")
    make(t, {"a": "https://github.com/o/A-Module"}, {"a": "에이"}, text.replace("<!-- modules:end -->", "| fake | 가짜 | [o/Fake](https://github.com/o/Fake) |\n<!-- modules:end -->"))
    ok(any("README 에만: fake" in x for x in rm.gaps(t)), "README 에만 있는 가짜 줄을 잡음")
    make(t, {"a": "https://github.com/o/A-Module", "b": "https://github.com/o/B"}, {"a": "에이"}, text)
    ok(any("«설명»에 b 없음" in x for x in rm.gaps(t)), "설명 빠짐을 잡음")
    make(t, {"a": "https://github.com/o/A-Module"}, {"a": "에이"}, "# 제목\n")
    ok(any("표지" in x for x in rm.gaps(t)), "표지 없음을 잡음")
    crlf = SKEL.replace("\n", "\r\n")
    make(t, {"a": "https://github.com/o/A-Module"}, {"a": "에이"}, crlf)
    rm.write(t)
    b = open(os.path.join(t, "README.md"), "rb").read()
    ok(b.count(b"\n") == b.count(b"\r\n") and rm.write(t) == 0, "CRLF README 는 CRLF 그대로 · 다시 0")
    os.remove(os.path.join(t, ".claude", "skills", "dist-sync", "report.json"))
    ok(rm.gaps(t) == [], "report.json 없으면 잴 것 없음")
print("통과" if not fails else "실패 %d" % fails)
sys.exit(1 if fails else 0)
