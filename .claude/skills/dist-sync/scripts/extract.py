#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""extract — 볼트 → 배포판 후보 폴더(안 A 투영 · 바이트 그대로 복사).

  py -3 extract.py <출력 폴더> [--vault <볼트>] [--against <배포판 저장소> [--rev HEAD]] [--json]

뽑는 것 = 배포 목록(ship.json)에 실린 코어·미분류 층 파일과 CLAUDE 층(개인 층 · 개인화 파트 personal/ · 씨앗 저장소는 빼고)
        + 씨앗 저장소(dist-diff.SEED_STORE · seed/<경로> → <경로> · «.seed» 붙은 git 이름은 떼고)
        · 절 씨앗(seed/<경로>.sect) = 볼트 판에서 같은 머리(«## <첫 낱말>»)의 절만 바꿔 넣음 — 머리를 못 찾으면 멈춘다(개인 절을 그대로 싣지 않게).
안 뽑는 것 = 볼트 씨앗 자리(사용자 항목이 든 판 — 저장소 판이 대신 감) · 안 싣기로 적은 판(dist-check --ack · 목록만 알림).
판 해시 표(known-hashes.json)는 뽑지 않는다 — 출시 때 dist-diff 가 배포판 이력으로 만든다.
--against = 뽑은 폴더를 배포판 저장소의 그 판(--rev · 기본 HEAD)과 견줌(줄끝 LF 로 맞춤) — 같음 · 다름 · 뽑기에만 · 배포판에만.
출력 폴더는 없거나 비어 있어야 한다. 볼트·배포판 저장소는 읽기만 한다.
"""
import argparse, importlib.util, json, os, re, shutil, subprocess, sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
VAULT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))


def _load(name, fn):
    sp = importlib.util.spec_from_file_location(name, os.path.join(HERE, fn))
    m = importlib.util.module_from_spec(sp)
    sys.modules.setdefault(name, m)
    sp.loader.exec_module(m)
    return m


dd = _load("dist_diff", "dist-diff.py")
dc = _load("dist_check", "dist-check.py")


def plan(vault):
    """{배포판 경로: 볼트 쪽 원본} · 안 뽑은 것 {갈래: [경로]}."""
    ship, ack = dd.load_ship(vault), dc.load_ack(vault)
    picked, left = {}, {"고정(ack)": [], "볼트 씨앗(저장소 판이 감)": []}
    for rel, p in sorted(dd.walk(vault).items()):
        lay = dd.layer(rel)
        if lay == "씨앗":
            left["볼트 씨앗(저장소 판이 감)"].append(rel)
            continue
        if lay not in ("코어", dd.L_CLAUDE, "미분류") or rel == dd.KNOWN_REL:
            continue
        if lay != dd.L_CLAUDE and dd.shipped(ship, rel) is None:
            if lay == "코어" and not dc.acked(ack, rel, dd.sha(p)):   # 끝 검사(11-30): 볼트에만 있고 ship.json·ack 어디에도 없는 코어 파일 = 투영이 말없이 빠뜨림 → 줄로 알린다
                left.setdefault("설명 안 됨(ship.json·ack 에 없음)", []).append(rel)
            continue
        if dc.acked(ack, rel, dd.sha(p)):
            left["고정(ack)"].append(rel)
            continue
        picked[rel] = p
    for rel, p in dd.seed_store(vault).items():
        picked[rel] = p          # 저장소 판이 같은 자리 볼트 판보다 앞선다
    # 끝 검사(11-30): ship.json «본체» 기능에 적힌 파일이 볼트에 있는데 안 뽑히면 멈춘다 — ack «자리째»와 엇갈려 본체 파일 둘이 공개판에서 빠졌다(열여섯째)
    miss = sorted(x for x, feat in (ship or {}).items() if feat.startswith("본체") and not x.endswith("/")
                  and os.path.isfile(os.path.join(vault, *x.split("/"))) and x not in picked
                  and dc.ack_key(ack.get(x)) in (None, dc.ALWAYS))   # 판 ack(이 판은 안 싣고 배포판 익명판을 지킴)은 빠짐이 아니다(11-30 · 진단 기록 셋이 멈춤)
    if miss:
        raise SystemExit("ship.json 본체인데 투영에서 빠짐 %d — %s (ack «자리째»와 엇갈리면 ack 쪽을 고친다)" % (len(miss), " · ".join(miss[:8])))
    return picked, left


def splice(text, sect):
    """text 에서 sect 첫 줄과 같은 머리(«## » 뒤 첫 낱말)의 절을 sect 로 바꾼다 — 절 = 그 머리 줄부터 다음 «## » 줄 앞까지."""
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.replace("\r\n", "\n").split("\n")
    sl = sect.replace("\r\n", "\n").rstrip("\n").split("\n")
    if not sl or not sl[0].startswith("## "):
        raise SystemExit("절 씨앗의 첫 줄이 «## » 머리가 아님")
    key = sl[0][3:].split()[0]
    at = [i for i, ln in enumerate(lines) if ln.startswith("## ") and ln[3:].split()[:1] == [key]]
    if len(at) != 1:
        raise SystemExit("볼트 판에서 «## %s» 절을 %d 개 찾음(1 이어야 함) — 개인 절을 그대로 싣지 않으려고 멈춤" % (key, len(at)))
    i = at[0]
    j = next((k for k in range(i + 1, len(lines)) if lines[k].startswith("## ")), len(lines))
    body = sl + ([""] if j < len(lines) else [])
    return nl.join(lines[:i] + body + lines[j:])


SL_HEAD = "%%sl%%"     # search.py --link-write 가 노트 끝에 다시 쓰는 «관련 노트» 블록의 표지(볼트마다 다른 파생 글)
LINK = re.compile(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]")


def ship_links(text, names):
    """«관련 노트» 블록에서 실리는 노트로 가는 링크만 남긴다 — 다 빠지면 블록과 그 앞 빈 줄을 뗀다.
    볼트 판은 그대로 둔다(링크는 볼트 안에서 쓴다 · 재색인이 다시 쓴다) · 배포판에는 받는 사람 볼트에 없는 노트 이름이 안 간다."""
    if SL_HEAD not in text:
        return text
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.replace("\r\n", "\n").split("\n")
    out, i = [], 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith(">") and SL_HEAD in ln:
            j = i + 1
            while j < len(lines) and lines[j].startswith(">"):
                j += 1
            keep = [m.group(0) for body in lines[i + 1:j] for m in LINK.finditer(body)
                    if m.group(1).strip().rsplit("/", 1)[-1] in names]
            if keep:
                out += [ln, "> " + " · ".join(keep)]
            elif out and out[-1] == "":
                out.pop()
            i = j
            continue
        out.append(ln)
        i += 1
    return nl.join(out)


def write(out, picked, sections=None):
    if os.path.isdir(out) and os.listdir(out):
        raise SystemExit("출력 폴더가 비어 있지 않다: %s" % out)
    names = {os.path.basename(r)[:-3] for r in picked if r.endswith(".md")}
    seed = os.sep + os.path.join(*dd.SEED_STORE.rstrip("/").split("/")) + os.sep
    for rel, p in picked.items():
        dst = os.path.join(out, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if rel in (sections or {}):
            text = splice(open(p, encoding="utf-8", newline="").read(), open(sections[rel], encoding="utf-8").read())
            with open(dst, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        elif rel.endswith(".md") and seed not in os.path.abspath(p) and SL_HEAD.encode() in open(p, "rb").read():   # 씨앗은 이미 견본 판이라 손대지 않음
            with open(dst, "w", encoding="utf-8", newline="") as f:
                f.write(ship_links(open(p, encoding="utf-8", newline="").read(), names))
        else:
            shutil.copyfile(p, dst)


def against(picked, repo, rev, out):
    run = lambda *a: subprocess.run(["git", "-c", "core.quotepath=off", *a], cwd=repo, capture_output=True)
    dist = [r for r in run("ls-tree", "-r", "--name-only", rev).stdout.decode("utf-8").splitlines() if r != dd.KNOWN_REL]
    lf = lambda b: b.replace(b"\r\n", b"\n")
    res = {"같음": [], "다름": [], "뽑기에만": [], "배포판에만": []}
    for rel in sorted(set(picked) | set(dist)):
        if rel in picked and rel in dist:
            same = lf(open(os.path.join(out, *rel.split("/")), "rb").read()) == lf(run("show", "%s:%s" % (rev, rel)).stdout)
            res["같음" if same else "다름"].append(rel)
        else:
            res["뽑기에만" if rel in picked else "배포판에만"].append(rel)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="볼트 → 배포판 후보 폴더(투영)")
    ap.add_argument("out")
    ap.add_argument("--vault", default=VAULT)
    ap.add_argument("--against")
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    vault = os.path.abspath(a.vault)
    picked, left = plan(vault)
    sections = {k: v for k, v in dd.seed_sections(vault).items() if k in picked}
    out = os.path.abspath(a.out)
    write(out, picked, sections)
    r = {"뽑음": len(picked), "씨앗 저장소": len(dd.seed_store(vault)), "절 바꿈": sorted(sections), "안 뽑음": left}
    if a.against:
        r["견줌"] = against(picked, a.against, a.rev, out)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print("뽑음 %d(씨앗 저장소 %d · 절 바꿈 %s)" % (r["뽑음"], r["씨앗 저장소"], " · ".join(r["절 바꿈"]) or "없음"))
        for k, v in left.items():
            print("안 뽑음 · %s %d" % (k, len(v)))
        for k, v in (r.get("견줌") or {}).items():
            print("%s %d%s" % (k, len(v), (" — " + " · ".join(v[:20])) if k != "같음" and v else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
