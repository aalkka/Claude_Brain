"""README «공개된 모듈» 목록을 원본(report.json «갈래»·«설명»)에서 맞춘다.

  py -3 readme_modules.py              README.md 의 <!-- modules:start --> … <!-- modules:end --> 사이를 다시 쓴다(같으면 안 씀)
  py -3 readme_modules.py --check      어긋남만 잰다(어긋나면 1) — dist-check ⑪ 이 같은 함수를 부른다
  --root <볼트·배포판 뿌리>            기본 = 이 대본이 든 볼트

원본: .claude/skills/dist-sync/report.json — «갈래» = 모듈 이름 → 공개 저장소 · «설명» = 모듈 이름 → README 에 보일 한 줄.
모듈을 공개하면 두 칸에 한 줄씩 더하고 이 대본을 돌린다(publish SKILL). 목록은 손으로 고치지 않는다.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VAULT = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
CONF_REL = os.path.join(".claude", "skills", "dist-sync", "report.json")
START = "<!-- modules:start · dist-sync readme_modules.py 가 report.json «갈래»·«설명»에서 채운다 · 손으로 고치지 않는다 -->"
END = "<!-- modules:end -->"
START_RE = re.compile(r"<!-- modules:start\b[^\n]*?-->")
REPO_RE = re.compile(r"^https://github\.com/([^/\s]+/[^/\s]+?)(?:\.git)?/?$")


def load(root):
    """→ (갈래 dict, 설명 dict) · report.json 이 없으면 None(잴 것 없음)"""
    p = os.path.join(root, CONF_REL)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        conf = json.load(f)
    return conf.get("갈래") or {}, conf.get("설명") or {}


def block(branches, desc):
    """원본 → README 목록 글(표 머리 + 모듈마다 한 줄 · 이름 차례)"""
    rows = ["| 모듈 | 하는 일 | 저장소 |", "|---|---|---|"]
    for name in sorted(branches):
        url = branches[name]
        m = REPO_RE.match(url or "")
        label = m.group(1) if m else url
        rows.append("| %s | %s | [%s](%s) |" % (name, (desc.get(name) or "").replace("|", "/"), label, url))
    if len(rows) == 2:
        rows.append("| (아직 없음) | | |")
    return "\n".join(rows)


def problems(branches, desc):
    out = []
    for name in sorted(branches):
        if not (desc.get(name) or "").strip():
            out.append("report.json «설명»에 %s 없음" % name)
        if not REPO_RE.match(branches[name] or ""):
            out.append("report.json «갈래» %s 의 저장소가 https://github.com/<주인>/<이름> 꼴이 아님" % name)
    for name in sorted(set(desc) - set(branches)):
        out.append("report.json «설명»의 %s 가 «갈래»에 없음" % name)
    return out


def current(text):
    """README 의 목록 칸 → (앞, 안, 뒤) · 표지가 없으면 None"""
    m = START_RE.search(text)
    if not m:
        return None
    e = text.find(END, m.end())
    if e < 0:
        return None
    return text[:m.start()], text[m.end():e].strip("\n"), text[e + len(END):]


def gaps(root):
    """dist-check ⑪ — README 목록 ≠ 원본 · 원본 칸 빠짐 → [글] · report.json 이 없으면 []"""
    src = load(root)
    if src is None:
        return []
    branches, desc = src
    out = problems(branches, desc)
    readme = os.path.join(root, "README.md")
    try:
        with open(readme, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return out + ["README.md 없음"]
    cur = current(text)
    if cur is None:
        return out + ["README.md 에 모듈 목록 표지(<!-- modules:start … --> · <!-- modules:end -->) 없음"]
    want = block(branches, desc)
    if cur[1] != want:
        have = {ln.split("|")[1].strip() for ln in cur[1].splitlines()[2:] if ln.startswith("|")}
        have.discard("(아직 없음)")
        extra, miss = sorted(have - set(branches)), sorted(set(branches) - have)
        why = " · ".join(x for x in ("README 에만: " + ", ".join(extra) if extra else "",
                                     "갈래에만: " + ", ".join(miss) if miss else "") if x) or "줄 글이 다름"
        out.append("README 모듈 목록 ≠ report.json «갈래»(%s) — 고치기 = py -3 .claude/skills/dist-sync/scripts/readme_modules.py" % why)
    return out


def write(root):
    """→ 바뀐 수(0·1) · 원본 칸이 비면 예외"""
    src = load(root)
    if src is None:
        raise SystemExit("report.json 없음: " + os.path.join(root, CONF_REL))
    branches, desc = src
    bad = problems(branches, desc)
    if bad:
        raise SystemExit("원본을 먼저 채운다: " + " · ".join(bad))
    readme = os.path.join(root, "README.md")
    with open(readme, encoding="utf-8", newline="") as f:
        text = f.read()
    cur = current(text)
    if cur is None:
        raise SystemExit("README.md 에 모듈 목록 표지가 없다 — «## 모듈» 절에 %s … %s 를 먼저 둔다" % (START, END))
    nl = "\r\n" if "\r\n" in text else "\n"
    new = cur[0] + START + nl + block(branches, desc).replace("\n", nl) + nl + END + cur[2]
    if new == text:
        return 0
    with open(readme, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    return 1


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="README «공개된 모듈» 목록 = report.json «갈래»·«설명»")
    ap.add_argument("--root", default=VAULT)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    if a.check:
        g = gaps(root)
        for x in g:
            print("✗ " + x)
        print("README 모듈 목록 어긋남 %d" % len(g))
        return 1 if g else 0
    print("README 모듈 목록 바뀜 %d" % write(root))
    return 0


if __name__ == "__main__":
    sys.exit(main())
