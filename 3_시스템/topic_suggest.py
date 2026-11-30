"""**topic_suggest** — 주제 없는 노트에 등록된 주제 하나를 권한다(LLM 0 · 권하기만 · 사용자 11-29 «C · 권하기만» · 보이는 곳 «A+C»).

엔진: 주제가 붙은 노트(«주제:» 값 또는 주제 자리 폴더 = roles.topic_of)의 제목 + 본문 → 글자 2~4그램 + 낱말 TF-IDF
→ 주제별 평균(중심)과 코사인 · 1·2등 점수 차(틈)가 GAP 보다 작으면 «모름»(권하지 않음). 노트가 MIN_NOTES 개 미만인 주제는 못 배우므로 권하지 않는다.
머리 칸·경로는 입력에서 뺀다(자리 폴더가 곧 답이라). sensitive: true 노트는 배우지도 권하지도 않는다.
잰 값(11-29 · 주제 붙은 403 노트 5겹 교차 검증 · GAP 0.03): 맞힘 90.3% · 모름 7.9% · 틀림 1.7%.

쓰기:
  py -3 3_시스템/topic_suggest.py scan [--json]            주제 없는 노트마다 권함(없으면 null = 모름) · 결과는 _index 에 담아 둠(노트가 바뀌면 다시 셈)
  py -3 3_시스템/topic_suggest.py one <노트> [--json]       노트 하나의 권함(노트 머리 줄이 부름)
  py -3 3_시스템/topic_suggest.py apply <노트> [--topic 이름] [--by …]   권함(또는 고른 주제)을 «주제:» 로 붙임 — fileops 장부(되돌리기 됨)
  py -3 3_시스템/topic_suggest.py undo <노트> [--by …]      그 노트에 마지막으로 붙인 주제를 되돌림(fileops undo)
읽기만 하는 것은 scan·one. 노트 본문은 바꾸지 않는다(머리 «주제:» 한 칸만).
"""
import argparse
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VAULT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import roles  # noqa: E402
import topic_register as tr  # noqa: E402

GAP = 0.03
MIN_NOTES = 3
GROUP_SIM = 0.08   # 새 주제 무리 — 무리 안 평균 닮음(_groups 머리말의 잰 값)
GROUP_MIN = 3
NAMES = os.path.join(HERE, "_index", "topic_names.json")   # 무리 id → Claude 가 권한 {이름, 영역}(누를 때만 · 다시 셈에도 남음)
CACHE = os.path.join(HERE, "_index", "topic_suggest.json")
FM = re.compile(r"\A﻿?---\r?\n(.*?)\r?\n---\r?\n?", re.S)
SENS = re.compile(r"^sensitive:\s*true\s*$", re.M | re.I)
LINK = re.compile(r"\[\[[^\]|]*\|?([^\]]*)\]\]")


def _read(rel):
    raw = open(os.path.join(VAULT, *rel.split("/")), encoding="utf-8", errors="replace").read()
    m = FM.match(raw)
    fm = m.group(1) if m else ""
    body = raw[m.end():] if m else raw
    title = os.path.splitext(os.path.basename(rel))[0]
    return bool(SENS.search(fm)), title + "\n" + title + "\n" + LINK.sub(r"\1", body)[:6000]


def _sig(rels):
    h = hashlib.sha1()
    for r in rels:
        try:
            h.update(("%s|%d\n" % (r, int(os.path.getmtime(os.path.join(VAULT, *r.split("/")))))).encode("utf-8"))
        except OSError:
            pass
    h.update(json.dumps(roles.topics(), ensure_ascii=False, sort_keys=True, default=str).encode("utf-8"))   # 등록부가 바뀌면(이름·별칭) 다시 셈
    return h.hexdigest()


def build():
    """→ {"sig", "items": {rel: [주제|None, 틈]}, "topics": [배운 주제], "groups": [{id, notes}]} — 주제 없는 노트만 권함을 담는다 · «모름» 무리는 새 주제 후보."""
    out = _build()
    return _with_groups(out, out.pop("_ldocs", {}), out.pop("_fit", []))


def _build():
    rels = tr.notes()
    train, gold, loose, ldocs = [], [], [], []
    for rel in rels:
        try:
            sens, doc = _read(rel)
        except OSError:
            continue
        if sens:
            continue
        t = roles.topic_of(rel)
        if t:
            train.append(doc); gold.append(t)
        else:
            loose.append(rel); ldocs.append(doc)
    cnt = {}
    for g in gold:
        cnt[g] = cnt.get(g, 0) + 1
    labs = sorted(t for t, n in cnt.items() if n >= MIN_NOTES)
    out = {"sig": _sig(rels), "items": {r: [None, 0.0] for r in loose}, "topics": labs, "_ldocs": dict(zip(loose, ldocs)), "_fit": train + ldocs}
    if len(labs) < 2 or not loose:
        return out
    try:
        import numpy as np
        from scipy.sparse import hstack
        from sklearn.feature_extraction.text import TfidfVectorizer
    except ImportError:
        out["error"] = "sklearn 없음 — 권함 없이 모름"
        return out
    keep = [i for i, g in enumerate(gold) if g in labs]
    docs = [train[i] for i in keep]
    y = [gold[i] for i in keep]
    a = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True, min_df=2, max_features=200000)
    b = TfidfVectorizer(analyzer="word", token_pattern=r"(?u)\b\w\w+\b", sublinear_tf=True, min_df=1)
    X = hstack([a.fit_transform(docs), b.fit_transform(docs)]).tocsr()

    def norm(M):
        n = np.sqrt(np.asarray(M.multiply(M).sum(1))).ravel()
        n[n == 0] = 1
        return M.multiply(1 / n[:, None]).tocsr()

    X = norm(X)
    C = np.vstack([np.asarray(X[[j for j, g in enumerate(y) if g == l]].mean(0)).ravel() for l in labs])
    C = C / np.maximum(np.linalg.norm(C, axis=1, keepdims=True), 1e-9)
    T = norm(hstack([a.transform(ldocs), b.transform(ldocs)]).tocsr())
    S = T @ C.T
    for i, rel in enumerate(loose):
        o = np.argsort(-S[i])
        gap = float(S[i, o[0]] - S[i, o[1]])
        out["items"][rel] = [labs[o[0]] if gap >= GAP and S[i, o[0]] > 0 else None, round(gap, 4)]
    return out


def _groups(rels, docs, fit=None):
    """«모름» 노트끼리 무리 짓기(LLM 0 · 새 주제 만들기 · 11-30) — 같은 TF-IDF · 평균 연결 · 무리 안 평균 닮음 ≥ GROUP_SIM · GROUP_MIN 개 이상만.
    잰 값(11-30 · 진짜 볼트 · 낱말 무게 = 노트 전체 · 대조 = 주제 붙은 작은 주제 10개 60 노트를 가려 섞음): 0.08 = 순도 1.00 · 덮음 0.78 · 진짜 모름 30 → 무리 5(9·5·4·3·3)
    (0.06 = 덮음 0.86 이나 모름이 16·9 두 덩이로 뭉침 · 0.10 = 0.76 · 0.15 = 0.55)."""
    if len(rels) < GROUP_MIN:
        return []
    import numpy as np
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.sparse import hstack
    from scipy.spatial.distance import squareform
    from sklearn.feature_extraction.text import TfidfVectorizer
    a = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True, min_df=1)
    b = TfidfVectorizer(analyzer="word", token_pattern=r"(?u)\b\w\w+\b", sublinear_tf=True, min_df=1)
    a.fit(fit or docs)                 # 낱말 무게(idf)는 볼트 노트 전체로 — 모름 노트끼리만 맞추면 함께 쓰는 말이 흔하다고 가벼워진다
    b.fit(fit or docs)
    X = hstack([a.transform(docs), b.transform(docs)]).tocsr()
    n = np.sqrt(np.asarray(X.multiply(X).sum(1))).ravel()
    n[n == 0] = 1
    X = X.multiply(1 / n[:, None]).tocsr()
    D = np.clip(1 - (X @ X.T).toarray(), 0, 2)
    np.fill_diagonal(D, 0)
    lab = fcluster(linkage(squareform(D, checks=False), "average"), t=1 - GROUP_SIM, criterion="distance")
    out = []
    for k in sorted(set(lab)):
        rs = sorted(rels[i] for i in range(len(rels)) if lab[i] == k)
        if len(rs) >= GROUP_MIN:
            out.append({"id": hashlib.sha1("\n".join(rs).encode("utf-8")).hexdigest()[:10], "notes": rs})
    out.sort(key=lambda g: -len(g["notes"]))
    return out


def _with_groups(out, ldocs_by_rel, fit=None):
    unk = [r for r, v in out["items"].items() if v[0] is None and r in ldocs_by_rel]
    try:
        out["groups"] = _groups(unk, [ldocs_by_rel[r] for r in unk], fit)
    except ImportError:
        out["groups"] = []
    return out


LOCK = CACHE + ".busy"


def _save(c):
    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        tmp = CACHE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False)
        os.replace(tmp, CACHE)
    except OSError:
        pass


def _refresh_later():
    """다시 셈을 뒤에서(분리된 프로세스 · 창 없음) — 한 번 셈이 약 12초(노트 530 · 11-29 잼)라 홈·노트 열기를 세우지 않는다. 이미 도는 중이면(10분 안) 또 띄우지 않음 · 낮은 우선이라 PC 가 바쁘면 86초까지 잼."""
    import subprocess
    import time
    try:
        if os.path.exists(LOCK) and time.time() - os.path.getmtime(LOCK) < 600:
            return
        os.makedirs(os.path.dirname(LOCK), exist_ok=True)
        open(LOCK, "w").close()
        flags = (0x08000000 | 0x00004000) if os.name == "nt" else 0   # CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS — 창 없이 · 낮은 우선(11-29 재색인이 Normal 로 돌아 다른 일이 밀림)
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "scan", "--fresh", "--quiet"], cwd=VAULT, creationflags=flags,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    except OSError:
        pass


def _low_priority():
    """셈하는 이 프로세스를 낮은 우선으로(어느 길로 불려도) — 실패해도 셈은 한다."""
    if os.name != "nt":
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k.SetPriorityClass(k.GetCurrentProcess(), 0x00004000)   # BELOW_NORMAL_PRIORITY_CLASS
    except Exception:  # noqa: BLE001
        pass


def load(fresh=False, stale_ok=False):
    """담아 둔 권함 — 노트가 바뀌었으면 다시 셈. stale_ok = 옛 것을 바로 돌려주고 다시 셈은 뒤에서(홈·노트 머리 줄)."""
    if not fresh:
        c = None
        try:
            with open(CACHE, encoding="utf-8") as f:
                c = json.load(f)
        except (OSError, ValueError):
            pass
        if c and c.get("gap") == GAP and "groups" in c:      # «groups» 없는 옛 것(0.50.3 앞)은 다시 셈
            if c.get("sig") == _sig(tr.notes()):
                return c
            if stale_ok:
                _refresh_later()
                return c
        elif stale_ok:                      # 담아 둔 것이 아예 없음(처음) — 화면을 세우지 않고 빈 목록 · 셈은 뒤에서
            _refresh_later()
            return {"sig": "", "items": {}, "topics": [], "groups": [], "gap": GAP}
    try:
        _low_priority()
        c = build()
        c["gap"] = GAP
        _save(c)
        return c
    finally:
        if fresh and os.path.exists(LOCK):
            try:
                os.remove(LOCK)
            except OSError:
                pass


def _mark(rel, topic):
    """붙임·되돌림 뒤 담아 둔 목록만 바로 고친다(다시 셈 12초를 누름마다 하지 않음) — 노트 mtime 이 바뀌어 다음 읽기 때 뒤에서 다시 셈."""
    try:
        with open(CACHE, encoding="utf-8") as f:
            c = json.load(f)
    except (OSError, ValueError):
        return
    if topic is None:
        c["items"].pop(rel, None)
    else:
        c["items"][rel] = [topic, GAP]
    _save(c)


def scan_list(c=None):
    c = c or load()
    items = [{"path": r, "name": os.path.splitext(os.path.basename(r))[0], "topic": v[0]} for r, v in sorted(c["items"].items())]
    items.sort(key=lambda x: (x["topic"] is None, x["path"]))   # 권함 있는 것 먼저
    names = _names()
    groups = []
    try:
        import options
        new_on = options.level("topic.new") != "off"       # 기본 끔(누를 때만 Claude · 사용자 11-30) — 끄면 무리 줄 자체가 없다
    except Exception:  # noqa: BLE001
        new_on = False
    for g in (c.get("groups") or []) if new_on else []:
        ns = [r for r in g["notes"] if r in c["items"] and c["items"][r][0] is None]   # 붙인 뒤(_mark) 빠진 노트는 뺀다
        if len(ns) >= GROUP_MIN:
            groups.append({"id": g["id"], "notes": [{"path": r, "name": os.path.splitext(os.path.basename(r))[0]} for r in ns], "name": names.get(g["id"])})
    return {"items": items, "count": len(items), "sure": sum(1 for x in items if x["topic"]), "topics": c.get("topics", []), "groups": groups, "error": c.get("error")}


# ── 새 주제 만들기(11-30 · 설계 B) — 무리 = LLM 0 · 이름·영역만 Claude(누를 때만 · 기능 단계 topic.new) ──

def _names():
    try:
        with open(NAMES, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _group(gid):
    for g in scan_list(load(stale_ok=True))["groups"]:
        if g["id"] == gid:
            return g
    return None


NAME_SYSTEM = (
    "너는 개인 지식 볼트의 주제 이름을 짓는다. 아래 노트 무리(제목 · 첫 줄)를 하나로 묶는 짧은 주제 이름(2~12자 · 한국어 · 노트에 쓰인 말)과 "
    "영역 하나를 고른다. 등록된 주제 가운데 이 무리에 맞는 것이 있으면 그 이름을 그대로 쓴다. "
    'JSON 한 줄만 답한다: {"이름": "…", "영역": "배움|일|생활|분야"}')


def _first_line(rel):
    try:
        _, doc = _read(rel)
    except OSError:
        return ""
    body = doc.split("\n", 2)[2] if doc.count("\n") >= 2 else ""
    for ln in body.splitlines():
        ln = re.sub(r"^[#>\-*\s]+", "", ln).strip()
        if ln and not ln.startswith(("![", "|", "```")):
            return ln[:80]
    return ""


def name_group(gid):
    """무리 하나에 Claude 를 한 번 불러 {이름, 영역, 있음} 을 권한다 — 노트 제목·첫 줄만 보냄(sensitive 는 무리에 애초 없음)."""
    import options
    if options.level("topic.new") == "off":
        raise SystemExit("✗ 새 주제 권함이 꺼져 있음(기능 단계 topic.new)")
    g = _group(gid)
    if not g:
        raise SystemExit("✗ 무리가 없음(다시 셈에서 바뀌었을 수 있음): %s" % gid)
    reg = ", ".join("%s(%s)" % (t["이름"], t.get("영역") or "?") for t in roles.topics()) or "없음"
    lines = "\n".join("- %s — %s" % (n["name"], _first_line(n["path"])) for n in g["notes"][:20])
    import ingest_vision as iv
    why = iv.subscription()
    if why:
        raise SystemExit("✗ %s — 구독이 아니면 부르지 않는다" % why)
    text, usage, err = iv._run([{"type": "text", "text": "등록된 주제: %s\n\n노트 무리:\n%s" % (reg, lines)}], system=NAME_SYSTEM)
    if err:
        raise SystemExit("✗ 이름 권함 실패: %s" % err[:200])
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
    except ValueError:
        d = {}
    name = str(d.get("이름") or "").strip()
    area = str(d.get("영역") or "").strip()
    if not name or area not in tr.AREAS:
        raise SystemExit("✗ 이름 권함을 못 읽음: %s" % (text or "")[:200])
    have = roles.canon(name)
    r = {"이름": have or name, "영역": area, "있음": bool(have), "n": len(g["notes"])}
    names = _names()
    names[gid] = r
    os.makedirs(os.path.dirname(NAMES), exist_ok=True)
    with open(NAMES, "w", encoding="utf-8") as f:
        json.dump(names, f, ensure_ascii=False)
    return r


def create_topic(gid, name, area, by=None):
    """받아들이기 — 등록부에 새 주제(이미 있으면 그대로) + 무리 노트마다 «주제:» 를 fileops 한 묶음으로. 돌려줌 = 묶음 id(되돌리기 = undo-new <묶음>)."""
    import fileops
    g = _group(gid)
    if not g:
        raise fileops.Stop("무리가 없음(다시 셈에서 바뀌었을 수 있음): %s" % gid)
    name = name.strip()
    if area not in tr.AREAS:
        raise fileops.Stop("영역은 %s 중 하나" % "·".join(tr.AREAS))
    if not name or len(name) > 30 or re.search(r"[\\/:*?\"<>|\[\]#\n]", name):
        raise fileops.Stop("주제 이름이 알맞지 않음: %s" % name)
    ctx = fileops.Ctx(VAULT, by=by)
    try:
        have = roles.canon(name)
        if not have:
            tmpd = os.path.join(HERE, "_index", "topic_new")      # 볼트 안 임시 자리 — 장부에 사용자 Temp 절대 경로가 남지 않게
            os.makedirs(tmpd, exist_ok=True)
            tp = os.path.join(tmpd, os.path.basename(roles.path("topics")))
            with open(tp, "w", encoding="utf-8", newline="") as f:
                f.write(tr.registry_text(list(roles.topics()) + [{"이름": name, "영역": area, "별칭": [], "상태": "진행"}]))
            fileops.op_replace(ctx, tp, roles.path("topics"), "새 주제 등록(주제 추천 무리)")
            roles.forget_topics()
        topic = have or name
        for n in g["notes"]:
            if fileops.op_topic(ctx, n["path"], topic, "새 주제(주제 추천 무리)"):
                _mark(n["path"], None)
        return ctx.batch, topic, len(g["notes"])
    finally:
        if ctx.events:
            fileops.write_view(ctx)


def undo_new(batch, by=None):
    import fileops
    ctx = fileops.Ctx(VAULT, by=by)
    try:
        fileops.op_undo(ctx, batch)
        roles.forget_topics()
    finally:
        if ctx.events:
            fileops.write_view(ctx)
    _refresh_later()


def rel_of(p):
    p = p.strip().strip('"').replace("\\", "/")
    a = os.path.abspath(p if os.path.isabs(p) else os.path.join(VAULT, p))
    return os.path.relpath(a, VAULT).replace("\\", "/")


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="주제 추천(LLM 0 · 권하기만)")
    sp = ap.add_subparsers(dest="c", required=True)
    p = sp.add_parser("scan"); p.add_argument("--json", action="store_true"); p.add_argument("--fresh", action="store_true"); p.add_argument("--quiet", action="store_true")
    p = sp.add_parser("one"); p.add_argument("path"); p.add_argument("--json", action="store_true")
    p = sp.add_parser("apply"); p.add_argument("path"); p.add_argument("--topic", default=""); p.add_argument("--by", default=None)
    p = sp.add_parser("undo"); p.add_argument("path"); p.add_argument("--by", default=None)
    p = sp.add_parser("name"); p.add_argument("group"); p.add_argument("--json", action="store_true")
    p = sp.add_parser("create"); p.add_argument("group"); p.add_argument("--name", required=True); p.add_argument("--area", required=True); p.add_argument("--by", default=None)
    p = sp.add_parser("undo-new"); p.add_argument("batch"); p.add_argument("--by", default=None)
    a = ap.parse_args(argv)
    if a.c == "name":
        r = name_group(a.group)
        return print(json.dumps(r, ensure_ascii=False) if a.json else "%s · %s%s" % (r["이름"], r["영역"], " (등록된 주제)" if r["있음"] else ""))
    if a.c in ("create", "undo-new"):
        import fileops
        try:
            if a.c == "create":
                b, topic, n = create_topic(a.group, a.name, a.area, a.by)
                print("새 주제 %s · 노트 %d · 묶음 %s" % (topic, n, b))
            else:
                undo_new(a.batch, a.by)
        except fileops.Stop as e:
            print("✗ %s" % e, file=sys.stderr)
            return 1
        return
    if a.c == "scan":
        r = scan_list(load(a.fresh, stale_ok=not a.fresh))
        if a.quiet:
            return
        if a.json:
            return print(json.dumps(r, ensure_ascii=False))
        print("주제 없는 노트 %d · 권함 %d · 모름 %d" % (r["count"], r["sure"], r["count"] - r["sure"]))
        for x in r["items"][:30]:
            print("  %s → %s" % (x["path"], x["topic"] or "모름"))
        return
    rel = rel_of(a.path)
    if a.c == "one":
        c = load(stale_ok=True)
        v = c["items"].get(rel)
        r = {"path": rel, "topic": v[0] if v else None, "loose": v is not None, "topics": c.get("topics", [])}
        return print(json.dumps(r, ensure_ascii=False) if a.json else (r["topic"] or "모름"))
    import fileops
    ctx = fileops.Ctx(VAULT, by=a.by)
    try:
        if a.c == "apply":
            name = a.topic.strip()
            if not name:
                v = load(stale_ok=True)["items"].get(rel)
                name = v[0] if v else None
            if not name:
                raise fileops.Stop("권할 주제가 없음(모름): %s" % rel)
            if not roles.canon(name):
                raise fileops.Stop("등록 안 된 주제: %s" % name)
            if fileops.op_topic(ctx, rel, roles.canon(name), "주제 추천"):
                _mark(rel, None)
        else:
            evs = fileops.load_events(ctx)
            done = {e.get("undo_of") for e in evs if e.get("undo_of")}
            last = next((e for e in reversed(evs) if e.get("op") == "topic" and e.get("src") == rel and e["id"] not in done), None)
            if not last:
                raise fileops.Stop("되돌릴 주제 붙임이 없음: %s" % rel)
            fileops.op_undo(ctx, last["id"])
            if last.get("prev") is None and not last.get("had"):
                _mark(rel, last.get("to"))          # 다시 «주제 없음» 칸으로(같은 권함)
    except fileops.Stop as e:
        print("✗ %s" % e, file=sys.stderr)
        return 1
    finally:
        if ctx.events:
            fileops.write_view(ctx)


if __name__ == "__main__":
    sys.exit(main() or 0)
