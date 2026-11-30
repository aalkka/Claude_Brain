#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""mock-exam 산출물 자동 검사 — 스타일·배점·난이도·렌더설정 게이트.

사용:
    python check_exam.py 시험지.typ 해설지.typ [--baseline baseline.json] [--total 100]
    python check_exam.py 기출.typ --emit-baseline baseline.json    # 기출 계량 저장

기계로 판정 가능한 것만 검사한다. 물리적 타당성·스타일 뉘앙스는 사람/모델 몫.
근거 = SKILL.md 난이도 게이트.
"""
import sys, io, re, json, argparse, os

sys.stdout.reconfigure(encoding="utf-8")

# 서약서 첫 구절은 과목마다 다르다 → 기준선 JSON 의 pledge_key 로 받는다(없으면 검사 생략).
FAIL, WARN, OK = "FAIL", "WARN", "OK"


def read(p):
    return io.open(p, encoding="utf-8").read()


def split_problems(src):
    """== Problem N: 제목 [Xpt] 단위로 쪼갠다."""
    out = []
    # 헤딩 레벨(=, ==, ===)·[20pt]/[20 pt] 표기 차이를 모두 받는다.
    # (실측: Exam A는 '=== Problem 1: ... #h(1fr) [20 pt]', Exam B는 '== ... [20pt]')
    pat = re.compile(r'^=+\s*Problem\s*(\d+)\s*:\s*(.*?)\s*(?:#h\([^)]*\)\s*)?\[(\d+)\s*pt\]',
                     re.M)
    ms = list(pat.finditer(src))
    for i, m in enumerate(ms):
        body = src[m.end(): ms[i + 1].start() if i + 1 < len(ms) else len(src)]
        out.append({"n": int(m.group(1)), "title": m.group(2),
                    "pt": int(m.group(3)), "body": body})
    return out


def count_subitems(body):
    """줄머리 '+' = Typst enum 항목."""
    return len(re.findall(r'^\s*\+\s', body, re.M))


def count_display_eqs(body):
    """$ ... $ 블록(디스플레이 수식) 개수 — 유도 단계 수의 프록시."""
    return len(re.findall(r'(?<!\S)\$\s[^$]*?\s\$(?!\S)', body, re.S))


def verb_profile(body):
    """동사 분포 — 유도 / 검증 / 서술."""
    low = body.lower()
    derive = len(re.findall(r'\b(derive|compute|evaluate|calculate|find|construct|obtain|extend)\b', low))
    verify = len(re.findall(r'\b(verify|show that|check|confirm|test whether|prove)\b', low))
    state = len(re.findall(r'\b(explain|state|describe|discuss|identify|comment)\b', low))
    return {"derive": derive, "verify": verify, "state": state}


def measure(src, sol_src=None):
    """난이도 계량.

    ⚠ 설계 교훈(2026-07-27 회귀테스트): 유도 단계 수를 **시험지** 수식으로 세면
    드리프트를 못 잡는다(v1·v2 모두 52로 동일 → 통과시킴). 시험지 수식은
    '문제에 적힌 식'이지 '풀이에 필요한 분량'이 아니다. **해설지**에서 세야
    실제 난이도를 반영한다(v1 33 → v2 39 = 118%).
    """
    probs = split_problems(src)
    per = []
    for p in probs:
        per.append({
            "n": p["n"], "title": p["title"], "pt": p["pt"],
            "subitems": count_subitems(p["body"]),
            "display_eqs": count_display_eqs(p["body"]),
            "verbs": verb_profile(p["body"]),
        })
    tv = {"derive": 0, "verify": 0, "state": 0}
    for p in per:
        for k in tv:
            tv[k] += p["verbs"][k]
    exam_eqs = sum(p["display_eqs"] for p in per)
    sol_eqs = count_display_eqs(sol_src) if sol_src else None
    return {
        "problems": per,
        "n_problems": len(per),
        "points": [p["pt"] for p in per],
        "total_points": sum(p["pt"] for p in per),
        "total_subitems": sum(p["subitems"] for p in per),
        "exam_display_eqs": exam_eqs,
        # ① 유도 단계 수 = 해설지 수식 수 (실제 풀이 분량)
        "solution_display_eqs": sol_eqs,
        # ③ 주어진 것/유도할 것 = 시험지 수식 ÷ 해설지 수식. 낮을수록 좋다.
        #    높으면 문제에 많이 주고 풀이는 짧다 = 떠먹임. (v1 1.58 vs v2 1.33)
        "given_over_derived": round(exam_eqs / sol_eqs, 3) if sol_eqs else None,
        "verbs_total": tv,
        "figures": len(re.findall(r'#figure\(', src)),
    }


def check(exam_path, sol_path, baseline, total_expected):
    res = []          # (level, label, detail)
    ex = read(exam_path)
    sol_src = read(sol_path) if (sol_path and os.path.exists(sol_path)) else None
    m = measure(ex, sol_src)

    def add(level, label, detail):
        res.append((level, label, detail))

    # ── 스타일 지문 (기계 판정 가능한 것) ────────────────────────────
    key = (baseline or {}).get("pledge_key")
    if key:
        add(OK if key in ex else FAIL, "서약서 verbatim",
            "포함" if key in ex else "누락 — 기출 서약서 전문을 그대로 넣어라")
    else:
        add(WARN, "서약서 verbatim", "기준선에 pledge_key 없음 — 검사 생략(기출에 서약서가 있으면 첫 구절을 넣어라)")

    for pat, label, fix in [
        (r'#set\s+enum\([^)]*numbering:\s*"\(a\)"', "소문항 라벨 (a)(b)(c)",
         '#set enum(numbering: "(a)") 누락 → 1. 2. 3. 으로 렌더된다'),
        (r'#set\s+ref\(\s*supplement:\s*none', "식 참조 표기",
         '#set ref(supplement: none) 누락 → "Eq. (Equation 3)"로 렌더된다'),
        (r'#set\s+math\.equation\([^)]*numbering', "수식 번호",
         '#set math.equation(numbering: "(1)") 누락'),
    ]:
        hit = re.search(pat, ex) is not None
        add(OK if hit else FAIL, label, "설정됨" if hit else fix)

    # ── 배점 ────────────────────────────────────────────────────────
    add(OK if m["total_points"] == total_expected else FAIL, "시험지 배점 합",
        f'{m["total_points"]} / 기대 {total_expected}  배열={m["points"]}')

    if sol_path and os.path.exists(sol_path):
        sol = read(sol_path)
        sub_pts = [int(x) for x in re.findall(r'\*\[(\d+)\s*pt\]\*', sol)]
        add(OK if sum(sub_pts) == total_expected else FAIL, "해설지 소문항 배점 합",
            f'{sum(sub_pts)} / 기대 {total_expected}  ({len(sub_pts)}개 소문항)')
        # 문항별 배점 대조
        sol_probs = re.findall(r'^=+\s*Problem\s*(\d+).*?\[(\d+)\s*pt\]', sol, re.M)
        if sol_probs:
            sol_pts = [int(p[1]) for p in sol_probs]
            add(OK if sol_pts == m["points"] else FAIL, "시험지↔해설지 배점 일치",
                f'시험지 {m["points"]} vs 해설지 {sol_pts}')
        has_vtable = "검증 기록" in sol or "검증기록" in sol
        add(OK if has_vtable else FAIL, "해설지 검증 기록 표",
            "있음" if has_vtable else "누락 — 문항×검증경로 표를 반드시 실어라")
        fake = re.findall(r'검증됨|verified', sol)
        n_paths = len(re.findall(r'경로\s*\d|✓', sol))
        add(OK if n_paths >= len(m["points"]) * 2 else WARN, "검증 경로 밀도",
            f'✓/경로 표기 {n_paths}건 (문항당 2경로 이상 권장)')
    else:
        add(WARN, "해설지", "경로 없음 — 배점·검증 대조 생략")

    # ── 도해 ────────────────────────────────────────────────────────
    abs_place = len(re.findall(r'#place\(\s*dx:', ex))
    uses_cetz = "cetz" in ex
    if abs_place and not uses_cetz:
        add(WARN, "도해 좌표 방식",
            f'절대좌표 #place(dx:) {abs_place}회, CeTZ 미사용 — 선 틀어짐·라벨 겹침 위험. '
            f'CeTZ 앵커/상대좌표 권장')
    else:
        add(OK, "도해 좌표 방식", "CeTZ 사용" if uses_cetz else "절대좌표 없음")

    # ── 난이도 게이트 (기준선 대비) ─────────────────────────────────
    if baseline:
        b = baseline
        add(OK if m["n_problems"] == b["n_problems"] else WARN, "문항 수",
            f'{m["n_problems"]} vs 기출 {b["n_problems"]}')
        add(OK if m["points"] == b["points"] else WARN, "배점 배열",
            f'{m["points"]} vs 기출 {b["points"]}')
        add(OK if m["figures"] >= b["figures"] else WARN, "그림 장수",
            f'{m["figures"]} vs 기출 {b["figures"]}')

        # ① 유도 단계 수 = 해설지 수식 수 (실제 풀이 분량) — 기준선 대비 ≥100%
        if m["solution_display_eqs"] and b.get("solution_display_eqs"):
            r_eq = m["solution_display_eqs"] / b["solution_display_eqs"]
            add(OK if r_eq >= 1.0 else FAIL, "① 유도 단계 수(해설지)",
                f'{m["solution_display_eqs"]} vs 기준 {b["solution_display_eqs"]} = {r_eq:.0%} (합격 ≥100%)')
        else:
            add(WARN, "① 유도 단계 수(해설지)", "해설지 없음 또는 기준선에 해설지 정보 없음")

        # ② 동사 비율 — 유도 비중이 기출보다 낮으면 쉬워진 것
        def share(v):
            t = sum(v.values()) or 1
            return v["derive"] / t
        s_new, s_old = share(m["verbs_total"]), share(b["verbs_total"])
        add(OK if s_new >= s_old - 0.10 else FAIL, "② 유도 동사 비중",
            f'{s_new:.0%} vs 기출 {s_old:.0%} (기출 −10%p 이내)')

        # ③ 주어진 것/유도할 것 = 시험지 수식 ÷ 해설지 수식 — 초과 금지
        g_new, g_old = m["given_over_derived"], b.get("given_over_derived")
        if g_new and g_old:
            add(OK if g_new <= g_old + 0.05 else FAIL, "③ 주어진 것/유도할 것",
                f'{g_new:.2f} vs 기준 {g_old:.2f} (초과 금지 — 문제에 많이 주고 풀이가 짧으면 떠먹인 것)')
        else:
            add(WARN, "③ 주어진 것/유도할 것", "해설지 없음 — 판정 불가")

        # ④ 소문항 밀도
        add(OK if m["total_subitems"] >= b["total_subitems"] else WARN, "④ 소문항 수",
            f'{m["total_subitems"]} vs 기출 {b["total_subitems"]}')
    else:
        add(WARN, "난이도 게이트", "기준선 없음 — 기출로 --emit-baseline 먼저 실행하라")

    return res, m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("exam")
    ap.add_argument("solution", nargs="?")
    ap.add_argument("--baseline")
    ap.add_argument("--emit-baseline")
    ap.add_argument("--total", type=int, default=100)
    a = ap.parse_args()

    if a.emit_baseline:
        sol = read(a.solution) if (a.solution and os.path.exists(a.solution)) else None
        if sol is None:
            print("⚠ 해설지를 함께 주지 않으면 ①·③ 지표가 기준선에 안 들어간다 "
                  "(시험지만으로는 난이도를 못 잰다 — 실측 교훈).")
        b = measure(read(a.exam), sol)
        io.open(a.emit_baseline, "w", encoding="utf-8", newline="\n").write(
            json.dumps(b, ensure_ascii=False, indent=2))
        print("기준선 저장:", a.emit_baseline)
        print(json.dumps({k: v for k, v in b.items() if k != "problems"},
                         ensure_ascii=False, indent=2))
        return 0

    baseline = json.loads(read(a.baseline)) if a.baseline else None
    res, m = check(a.exam, a.solution, baseline, a.total)

    w = max(len(l) for _, l, _ in res) + 1
    nf = nw = 0
    print("=" * 78)
    print("mock-exam 산출물 검사 —", os.path.basename(a.exam))
    print("=" * 78)
    for lv, label, detail in res:
        mark = {OK: "  OK  ", WARN: " WARN ", FAIL: " FAIL "}[lv]
        print(f"[{mark}] {label:<{w}} {detail}")
        nf += lv == FAIL
        nw += lv == WARN
    print("-" * 78)
    print(f"FAIL {nf} · WARN {nw} · 총 {len(res)}항목")
    if nf:
        print("\n⚠ FAIL 항목을 고치기 전에는 산출물을 확정하지 마라.")
    print("\n※ 기계 검사 범위 밖(사람/모델이 직접 확인): 물리적 타당성 · 정답키 다중검증 실행 ·"
          " PDF 렌더 육안 확인 · 2층 스코프 · 소스 오타 미전파 · 커버리지 빈 절")
    return 1 if nf else 0


if __name__ == "__main__":
    sys.exit(main())
