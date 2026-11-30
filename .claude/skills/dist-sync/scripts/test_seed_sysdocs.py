"""시스템 문서 둘(설계노트·사용자설명서 · 씨앗) 업데이트 규칙 시험 — dist-diff sysdocs + 판 해시 표 자리(core_zone).
  py -3 test_seed_sysdocs.py
안 고친 판 → 새 판으로 · 한 줄 더한 판 → 그대로 + 알림 줄 · 시스템 «관련 노트» 칸만 붙은 판 → 새 판으로 · 없는 판 → 넣음 · 같은 판 → 할 일 없음 · 자리가 다른 볼트 → 그 자리로."""
import importlib.util
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("dist_diff_t", os.path.join(HERE, "dist-diff.py"))
dd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dd)
ROLES = os.path.join(HERE, "..", "..", "..", "..", "3_시스템", "roles.json")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
fails = 0


def ok(cond, what):
    global fails
    print(("✓ " if cond else "✗ ") + what)
    fails += 0 if cond else 1


def vault(root, docs, with_roles=True):
    os.makedirs(os.path.join(root, "3_시스템"), exist_ok=True)
    if with_roles:
        shutil.copy(ROLES, os.path.join(root, "3_시스템", "roles.json"))
    for rel, text in docs.items():
        p = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8", newline="").write(text)


DOC = "2_지식/일/외부뇌/설계노트.md"  # mf:allow-path — 임시 시험 볼트 안 가짜 자리
MAN = "2_지식/일/외부뇌/사용자설명서.md"  # mf:allow-path — 임시 시험 볼트 안 가짜 자리
OLD_D, NEW_D = "# 설계노트\n\n옛 판 본문\n", "# 설계노트\n\n새 판 본문\n"
OLD_M, NEW_M = "# 사용자설명서\n\n옛 목차\n", "# 사용자설명서\n\n새 목차\n"
SEM = "\n\n> [!info]- 관련 노트 %%sl%%\n> [[무엇]] · [[다른 것]]\n"
known = {DOC: {dd.key_of(DOC, OLD_D.encode()): "x"}, MAN: {dd.key_of(MAN, OLD_M.encode()): "y"}}

ok(dd.core_zone(DOC) and dd.core_zone("2_지식/설계노트.md") and not dd.core_zone("2_지식/일/외부뇌/다른노트.md"), "판 해시 표 자리 = 지식 칸의 두 이름(옛 자리 포함) · 다른 노트는 아님")  # mf:allow-path — 임시 시험 볼트 안 가짜 자리


def plan(b_docs, b_roles=True):
    with tempfile.TemporaryDirectory() as t:
        A, B = os.path.join(t, "a"), os.path.join(t, "b")
        vault(A, {DOC: NEW_D, MAN: NEW_M})
        vault(B, b_docs, b_roles)
        ops, kept = [], []

        def stash(kind, rel, data):
            return "<%s>/%s" % (kind, rel)
        dd.sysdocs(A, B, known, ops, kept, stash)
        return ops, kept


ops, kept = plan({DOC: OLD_D, MAN: OLD_M})
ok(sorted((o["rel"], o["why"]) for o in ops) == sorted([(DOC, dd.WHY_REPLACE), (MAN, dd.WHY_REPLACE)]) and not kept, "안 고친 판 → 둘 다 새 판으로")
ops, kept = plan({DOC: OLD_D + "내가 더한 줄\n", MAN: OLD_M})
ok([o["rel"] for o in ops] == [MAN] and len(kept) == 1 and kept[0].startswith(DOC) and "새 판 있음 · 내가 고친 판이라 그대로 둠 · 새 판 = <새 판>/" in kept[0],
   "한 줄 더한 판 → 그대로 + «새 판 있음 · 내가 고친 판이라 그대로 둠 · 새 판 자리»")
ops, kept = plan({DOC: OLD_D.rstrip("\n") + SEM, MAN: OLD_M.replace("\n", "\r\n")})
ok(sorted(o["rel"] for o in ops) == sorted([DOC, MAN]) and all(o["why"] == dd.WHY_REPLACE for o in ops) and not kept, "«관련 노트» 칸만 붙은 판·줄바꿈만 다른 판 → 새 판으로")
ops, kept = plan({MAN: OLD_M})
ok(any(o["rel"] == DOC and o["why"] == dd.WHY_SEED for o in ops) and not kept, "없는 판 → 넣음")
ops, kept = plan({DOC: NEW_D + SEM, MAN: NEW_M})
ok(ops == [] and kept == [], "이미 새 판(관련 노트 칸 붙음) → 할 일 없음(다시 돌려도 0)")
ops, kept = plan({"2_지식/설계노트.md": OLD_D, MAN: OLD_M})  # mf:allow-path — 임시 시험 볼트 안 가짜 자리
ok(any(o["rel"] == "2_지식/설계노트.md" and o["why"] == dd.WHY_REPLACE for o in ops), "자리가 다른 볼트 → 그 볼트의 자리로 바꿈(이름으로 찾음)")  # mf:allow-path — 임시 시험 볼트 안 가짜 자리
ops, kept = plan({"2_지식/notes/설계노트.md": OLD_D, "2_지식/notes/사용자설명서.md": OLD_M}, b_roles=False)  # mf:allow-path — 임시 시험 볼트 안 가짜 자리
ok(sorted(o["rel"] for o in ops) == ["2_지식/notes/사용자설명서.md", "2_지식/notes/설계노트.md"], "역할 표 없는 옛 판 볼트 → 이름으로 찾아 그 자리로(안 죽음)")  # mf:allow-path — 임시 시험 볼트 안 가짜 자리
print("통과" if not fails else "실패 %d" % fails)
sys.exit(1 if fails else 0)
