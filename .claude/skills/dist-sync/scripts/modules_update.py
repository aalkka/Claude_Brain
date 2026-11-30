#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""깔린 모듈 업데이트 — 본체 업데이트(dist-sync:update)가 안 건드리는 모듈(.claude/skills/<모듈>/ 의 따로 받은 저장소·ZIP)을 함께 본다.

  py -3 modules_update.py scan [--json] [--no-fetch]       켜진 모듈마다 깔린 판 vs 원격 판 → 할 일 한 줄(빨리 감기 · 멈춤 · 최신 · ZIP 안내 · 볼트가 다룸)
  py -3 modules_update.py apply --yes [--only 모듈…]        사람 승인 뒤 — 빨리 감기만(fetch + merge --ff-only) · 된 모듈의 after_update 를 차례로
  py -3 modules_update.py after <모듈> --yes                after_update 만(ZIP 을 손으로 풀어 넣은 뒤 등)

갈래(모듈 폴더 꼴):
  git   = 폴더에 .git(따로 clone) → 원격 가지(@{u})와 견줌. 앞섬(로컬 커밋)·고친 추적 파일이 있으면 멈추고 알림(합치지 않음).
          추적 안 되는 개인 파일(personal/ · 설정·출시물 등 git 밖)은 그대로 — 새 판이 같은 이름을 추적하게 되면 git 이 거절해 멈춤.
  볼트  = 배포 목록(ship.json)에 실린 모듈(배포판과 한 몸) → 본체 업데이트가 다룸(여기선 안 함).
  zip   = .git 없고 배포 목록에도 없고 받을 곳(report.json «갈래» 의 공개 저장소)을 앎 → 받을 주소·풀 자리 한 줄 안내만(자동 덮어쓰기 안 함).
  로컬  = 받을 곳 모름(이 볼트에서 만든·손으로 넣은 모듈) → 건너뜀.
업데이트 뒤 할 일 = 모듈 module.json `contributes.after_update`: [{"name": 글, "run": ["{py}", 대본, …]} | {"name": 글, "사람": 글}]
  단계는 받은 뒤 새 판 module.json 의 것 · run = 볼트 뿌리에서 차례로(하나 상한 10분 · 창 없음 · 실패하면 그 모듈의 남은 단계 멈춤) · 사람 = 끝 보고에 모음.
"""
import argparse
import json
import os
import subprocess
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
VAULT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LIMIT = 600


def git(d, *a, timeout=120):
    try:
        r = subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, creationflags=NOWIN)
        return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)


def modules(vault):
    """켜진 모듈 [{id, dir, json}] — 켬·끔은 코어 roles 한 곳 · module.json 이 깨진 모듈도 넣는다(json=None → scan 이 «멈춤»으로 알림 · 조용히 빼지 않음)"""
    sys.path.insert(0, os.path.join(vault, "3_시스템"))
    import roles  # noqa: E402
    return roles.modules(on_only=True, vault=vault)


def plugin_ver(text):
    try:
        return json.loads(text).get("version") or "?"
    except (ValueError, AttributeError):
        return "?"


def source_of(mid, mod=MOD):
    try:
        with open(os.path.join(mod, "report.json"), encoding="utf-8") as f:
            return (json.load(f).get("갈래") or {}).get(mid)
    except (OSError, ValueError):
        return None


def shipped(mid, mod=MOD):
    """배포 목록(ship.json «기능»)에 그 모듈 폴더가 실렸나"""
    try:
        with open(os.path.join(mod, "ship.json"), encoding="utf-8") as f:
            feats = json.load(f).get("기능") or {}
    except (OSError, ValueError):
        return False
    want = ".claude/skills/%s/" % mid
    return any(isinstance(v, list) and want in v for v in feats.values())


def scan_one(vault, m, fetch=True):
    d, mid = m["dir"], m["id"]
    row = {"모듈": mid, "자리": os.path.relpath(d, vault).replace("\\", "/")}
    try:
        with open(os.path.join(d, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            row["깔린 판"] = plugin_ver(f.read())
    except OSError:
        row["깔린 판"] = "?"
    if not isinstance(m.get("json"), dict):
        row.update(갈래="?", 할일="멈춤", 까닭="module.json 을 못 읽음(JSON 꼴 깨짐) — 고친 뒤 다시")
        return row
    if os.path.exists(os.path.join(d, ".git")):
        row["갈래"] = "git"
        if fetch:
            rc, _o, e = git(d, "fetch", "--quiet")
            if rc:
                row.update(할일="멈춤", 까닭="받기 실패: %s" % e[:160])
                return row
        rc, up, _e = git(d, "rev-parse", "--abbrev-ref", "@{u}")
        if rc:
            row.update(할일="멈춤", 까닭="원격 가지 없음(@{u})")
            return row
        _, behind, _ = git(d, "rev-list", "--count", "HEAD..@{u}")
        _, ahead, _ = git(d, "rev-list", "--count", "@{u}..HEAD")
        _, dirty, _ = git(d, "status", "--porcelain", "--untracked-files=no")
        _, head, _ = git(d, "rev-parse", "--short", "HEAD")
        _, rhead, _ = git(d, "rev-parse", "--short", "@{u}")
        _, rpj, _ = git(d, "show", "@{u}:.claude-plugin/plugin.json")
        row.update(원격=up, 머리=head, 원격머리=rhead, 원격판=plugin_ver(rpj), 뒤짐=int(behind or 0), 앞섬=int(ahead or 0), 고침=bool(dirty))
        if not row["뒤짐"]:
            row["할일"] = "최신"
        elif row["앞섬"]:
            row.update(할일="멈춤", 까닭="로컬 커밋 %d개가 앞섬 — 합치지 않음(사람이 정함)" % row["앞섬"])
        elif row["고침"]:
            row.update(할일="멈춤", 까닭="고친 추적 파일이 있음 — 덮지 않음: " + ", ".join(l[2:].lstrip() for l in dirty.splitlines()[:5]))   # git() 가 출력 전체를 strip 해 첫 줄 « M» 의 앞 칸이 빠짐 → l[3:] 은 이름 첫 글자를 자름
        else:
            row["할일"] = "빨리 감기"
        return row
    if shipped(mid):   # 배포판에 실리는 모듈 = 본체와 한 몸(볼트 git 추적 여부로 가르면 ZIP 을 푼 뒤 자동 커밋된 모듈도 «볼트»로 잘못 셈)
        row.update(갈래="볼트", 할일="본체 업데이트가 다룸")
        return row
    src = source_of(mid)
    if not src:   # 받을 곳을 모르는 모듈 = 이 볼트에서 만든·손으로 넣은 것 — 업데이트할 원본이 없다
        row.update(갈래="로컬", 할일="건너뜀", 까닭="받을 곳 모름(report.json «갈래»에 없음)")
        return row
    row.update(갈래="zip", 할일="안내", 까닭="받을 곳 = %s (최신 출시·main ZIP) · 풀 자리 = %s/ (개인 파일 personal/ 등은 두고 덮음) · 푼 뒤 modules_update.py after %s --yes"
               % (src, row["자리"], mid))
    return row


def fill(argv, vault):
    return [sys.executable if t == "{py}" else t.replace("{vault}", vault) for t in argv]


def run_after(vault, m, out=print):
    """after_update 차례 → (됨 여부, 사람 몫 [글])"""
    steps = ((m.get("json") or {}).get("contributes") or {}).get("after_update") or []
    people = []
    for st in steps:
        if not isinstance(st, dict):
            continue
        if st.get("사람"):
            people.append("%s — %s" % (m["id"], st["사람"]))
            continue
        c = st.get("run")
        if not (isinstance(c, list) and all(isinstance(t, str) for t in c)):
            out("  %s · %s: 명령 꼴이 아님 — 멈춤" % (m["id"], st.get("name")))
            return False, people
        try:
            r = subprocess.run(fill(c, vault), cwd=vault, capture_output=True, timeout=LIMIT, creationflags=NOWIN,
                               env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1"))
            code, tail = r.returncode, [l for l in (r.stdout + r.stderr).decode("utf-8", "replace").splitlines() if l.strip()][-2:]
        except (OSError, subprocess.TimeoutExpired) as e:
            code, tail = None, [str(e)[:200]]
        out("  %s · %s: %s%s" % (m["id"], st.get("name"), "됨" if code == 0 else "실패(%s)" % code, (" · " + " / ".join(tail)) if tail else ""))
        if code != 0:
            return False, people
    return True, people


def cmd_scan(a, mods):
    rows = [scan_one(a.vault, m, not a.no_fetch) for m in mods]
    if a.json:
        print(json.dumps(rows, ensure_ascii=False))
    else:
        for r in rows:
            ver = ("%s → %s" % (r["깔린 판"], r.get("원격판"))) if r.get("뒤짐") else r["깔린 판"]
            print("%s · %s · %s · %s%s" % (r["모듈"], r.get("갈래"), ver, r["할일"], (" — " + r["까닭"]) if r.get("까닭") else ""))
        if not rows:
            print("켜진 모듈 없음")
    return 0


def cmd_apply(a, mods):
    if not a.yes:
        print("--yes 없음 — 업데이트 계획을 사람이 승인한 뒤에만", file=sys.stderr)
        return 2
    bad, people = 0, []
    for m in mods:
        if a.only and m["id"] not in a.only:
            continue
        r = scan_one(a.vault, m, True)
        if r["할일"] != "빨리 감기":
            print("%s: %s%s" % (m["id"], r["할일"], (" — " + r["까닭"]) if r.get("까닭") else ""))
            bad += r["할일"] == "멈춤"
            continue
        rc, _o, e = git(m["dir"], "merge", "--ff-only", "@{u}")
        if rc:
            print("%s: 빨리 감기 실패 — 멈춤: %s" % (m["id"], e[:300]))
            bad += 1
            continue
        _, head, _ = git(m["dir"], "rev-parse", "--short", "HEAD")
        print("%s: %s → %s (%s)" % (m["id"], r["머리"], head, r.get("원격판")))
        try:   # after_update = 받은 뒤 새 판의 것 — 받기 전에 읽어 둔 json 은 옛 판(옛 판에 없던 단계가 안 돌고 옛 단계가 돎 · 11-30 격리 E2E 잼)
            with open(os.path.join(m["dir"], "module.json"), encoding="utf-8") as f:
                m = dict(m, json=json.load(f))
        except (OSError, ValueError) as e:
            print("  %s: 새 판 module.json 을 못 읽음 — after_update 멈춤: %s" % (m["id"], str(e)[:200]))
            bad += 1
            continue
        ok, ppl = run_after(a.vault, m)
        people += ppl
        bad += not ok
    if people:
        print("사람 몫:")
        for p in people:
            print("  - " + p)
    return 1 if bad else 0


def cmd_after(a, mods):
    if not a.yes:
        print("--yes 없음", file=sys.stderr)
        return 2
    m = next((m for m in mods if m["id"] == a.module), None)
    if not m:
        print("켜진 모듈 아님: %s" % a.module, file=sys.stderr)
        return 2
    if not isinstance(m.get("json"), dict):
        print("%s: module.json 을 못 읽음(JSON 꼴 깨짐) — 고친 뒤 다시" % a.module, file=sys.stderr)
        return 1
    ok, people = run_after(a.vault, m)
    for p in people:
        print("사람 몫: " + p)
    return 0 if ok else 1


def main(argv=None, mods=None):
    ap = argparse.ArgumentParser(description="깔린 모듈 업데이트(빨리 감기만)")
    ap.add_argument("--vault", default=VAULT)
    sub = ap.add_subparsers(dest="act", required=True)
    p = sub.add_parser("scan")
    p.add_argument("--json", action="store_true")
    p.add_argument("--no-fetch", action="store_true")
    p = sub.add_parser("apply")
    p.add_argument("--yes", action="store_true")
    p.add_argument("--only", nargs="*")
    p = sub.add_parser("after")
    p.add_argument("module")
    p.add_argument("--yes", action="store_true")
    a = ap.parse_args(argv)
    a.vault = os.path.abspath(a.vault)
    mods = modules(a.vault) if mods is None else mods
    return {"scan": cmd_scan, "apply": cmd_apply, "after": cmd_after}[a.act](a, mods)


if __name__ == "__main__":
    sys.exit(main())
