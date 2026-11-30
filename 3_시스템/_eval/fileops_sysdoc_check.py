# -*- coding: utf-8 -*-
"""fileops 시스템 문서 예외 점검(11-30 «A») — 업데이터는 그 볼트에서 이름으로 찾은 두 자리(설계노트·사용자설명서)에만 넣고 바꾼다.
  py -3 3_시스템/_eval/fileops_sysdoc_check.py
① 두 자리 바꿈 = 허용 · 되돌리기도 됨 ② 지식 칸의 다른 노트 = 거절 ③ 다른 폴더의 같은 이름 = 거절 ④ 빼기 = 거절 ⑤ 볼트에 없으면 배포판 자리에 넣음
⑥ update 아닌 길(사람 mv)은 그대로. 모든 쓰기는 임시 폴더 안."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FO = os.path.join(HERE, "..", "fileops.py")
ROLES = os.path.join(HERE, "..", "roles.json")
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", FILEOPS_NO_OBSIDIAN="1", PYTHONDONTWRITEBYTECODE="1")
ENV.pop("CLAUDE_PROJECT_DIR", None)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
fails = 0
DOC, MAN = "2_지식/일/외부뇌/설계노트.md", "2_지식/일/외부뇌/사용자설명서.md"
OTHER, DECOY = "2_지식/일/외부뇌/다른노트.md", "2_지식/일/외부뇌/옛/설계노트.md"


def ok(cond, what):
    global fails
    print(("✓ " if cond else "✗ ") + what)
    fails += 0 if cond else 1


def put(root, rel, text):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8", newline="\n").write(text)


def read(root, rel):
    p = os.path.join(root, *rel.split("/"))
    return open(p, encoding="utf-8").read() if os.path.exists(p) else None


def fo(vault, *a):
    r = subprocess.run([sys.executable, FO, "--vault", vault, *a], capture_output=True, env=ENV, timeout=120)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


with tempfile.TemporaryDirectory() as t:
    A, B = os.path.join(t, "dist"), os.path.join(t, "vault")
    for root in (A, B):
        os.makedirs(os.path.join(root, "3_시스템"))
        shutil.copy(ROLES, os.path.join(root, "3_시스템", "roles.json"))
    for rel in (DOC, MAN, OTHER, DECOY):
        put(A, rel, "새 판 %s\n" % rel)
        put(B, rel, "옛 판 %s\n" % rel)

    def plan(name, ops):
        p = os.path.join(t, name + ".json")
        json.dump({"source": A, "version": "t", "ops": [dict(o, src=os.path.join(A, *o["rel"].split("/"))) if o["op"] == "put" else o for o in ops],
                   "conflicts": []}, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        return p

    rc, out = fo(B, "update", plan("ok", [{"op": "put", "rel": DOC, "why": "새 판으로 바꿈"}, {"op": "put", "rel": MAN, "why": "새 판으로 바꿈"}]), "--apply")
    ok(rc == 0 and read(B, DOC).startswith("새 판") and read(B, MAN).startswith("새 판"), "① 두 자리 = 바꿈 허용(rc %d)" % rc)
    batch = next((ln.split("undo ")[-1].strip() for ln in out.splitlines() if "되돌리기 = undo" in ln), None)
    rc, out = fo(B, "undo", batch or "?")
    ok(rc == 0 and read(B, DOC).startswith("옛 판") and read(B, MAN).startswith("옛 판"), "① 되돌리기 = 옛 판 제자리(rc %d)" % rc)
    rc, out = fo(B, "update", plan("other", [{"op": "put", "rel": OTHER, "why": "x"}]), "--apply")
    ok(rc != 0 and read(B, OTHER).startswith("옛 판") and "업데이터가 쓰지 않는 자리" in out, "② 지식 칸의 다른 노트 = 거절")
    rc, out = fo(B, "update", plan("decoy", [{"op": "put", "rel": DECOY, "why": "x"}]), "--apply")
    ok(rc != 0 and read(B, DECOY).startswith("옛 판"), "③ 다른 폴더의 같은 이름 = 거절")
    rc, out = fo(B, "update", plan("rm", [{"op": "remove", "rel": DOC, "why": "x"}]), "--apply")
    ok(rc != 0 and read(B, DOC) is not None and "빼지 않음" in out, "④ 시스템 문서 빼기 = 거절")
    os.remove(os.path.join(B, *MAN.split("/")))
    rc, out = fo(B, "update", plan("new", [{"op": "put", "rel": MAN, "why": "없는 씨앗 넣음"}]), "--apply")
    ok(rc == 0 and (read(B, MAN) or "").startswith("새 판"), "⑤ 볼트에 없으면 배포판 자리에 넣음(rc %d)" % rc)
    rc, out = fo(B, "mv", DOC, "2_지식/일/외부뇌/설계노트-옮김.md", "--why", "사람이 옮김")
    ok(rc == 0 and read(B, "2_지식/일/외부뇌/설계노트-옮김.md") is not None, "⑥ update 아닌 길(사람 mv)은 그대로(rc %d)" % rc)
    os.remove(os.path.join(B, "3_시스템", "roles.json"))        # 역할 표가 없는 옛 판 볼트
    put(B, DOC, "옛 판\n")
    rc, out = fo(B, "update", plan("noroles", [{"op": "put", "rel": DOC, "why": "새 판으로 바꿈"}]), "--apply")
    ok(rc == 0 and read(B, DOC).startswith("새 판"), "⑦ 역할 표 없는 옛 판 볼트 = 이름으로 찾은 자리만 허용(rc %d)" % rc)
print("통과" if not fails else "실패 %d" % fails)
sys.exit(1 if fails else 0)
