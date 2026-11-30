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
    """→ {"sig", "items": {rel: [주제|None, 틈]}, "topics": [배운 주제]} — 주제 없는 노트만 권함을 담는다."""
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
    out = {"sig": _sig(rels), "items": {r: [None, 0.0] for r in loose}, "topics": labs}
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
        if c and c.get("gap") == GAP:
            if c.get("sig") == _sig(tr.notes()):
                return c
            if stale_ok:
                _refresh_later()
                return c
        elif stale_ok:                      # 담아 둔 것이 아예 없음(처음) — 화면을 세우지 않고 빈 목록 · 셈은 뒤에서
            _refresh_later()
            return {"sig": "", "items": {}, "topics": [], "gap": GAP}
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
    return {"items": items, "count": len(items), "sure": sum(1 for x in items if x["topic"]), "topics": c.get("topics", []), "error": c.get("error")}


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
    a = ap.parse_args(argv)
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
