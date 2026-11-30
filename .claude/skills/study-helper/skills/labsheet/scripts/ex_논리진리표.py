#!/usr/bin/env python3
"""예제(이산·논리형 본보기) — 논리회로 실험 기록시트: 고정 진리표 + 현장에서 고르는 시험 벡터.

특정 과목 시트가 아니다. 진리표·상태 순서·표시값처럼 «기대값과 같은가» 로 판정하는 실험의 뼈대다.
정량 측정(이론값·피팅·오차예산)은 labsheet.py api 의 constants·mode_block·verdict2 (만든 실험 스펙 exp*.py 가 있으면 그것도 본보기).

python ex_논리진리표.py OUT.sheet VAULT_PATH [--sample]   → 시트 생성 (--sample = 검증용 가짜 값)
python ex_논리진리표.py --selftest                        → 가짜 값으로 만들고 독립 계산과 대조(볼트에 쓰지 않음)

구조 = 개요 → 점검 → 실험1_전가산기(입력 8조합 고정 · 기대 = 진리표 상수) → 실험2_4비트덧셈(입력을 현장에서 고름 · 기대 = 수식) → 보고서.
판정 = verdict_match: 같으면 통과 · 다르면 재측정 · 다시 읽어도 다르면 장치점검. 행마다 사진 번호 칸(사진에 없는 결과는 보고서에 못 쓴다).
실제 과목에 쓸 때 바꿀 곳 = HEAD(보고서 양식 머리칸) · 실험 파트(매뉴얼 진리표 그대로) · 출력 열(LED·7-segment 개수) · 점검 항목.
"""
import os
import sys
import tempfile


def _lib():
    """labsheet.py 자리 — 스펙 옆(옛 자리) 또는 위로 올라가며 볼트의 스킬 폴더. 스펙을 어디에 두어도 돈다."""
    d = os.path.dirname(os.path.abspath(__file__))
    if os.path.isfile(os.path.join(d, "labsheet.py")):
        return d
    while True:
        p = os.path.join(d, ".claude", "skills", "study-helper", "skills", "labsheet", "scripts")
        if os.path.isfile(os.path.join(p, "labsheet.py")):
            return p
        up = os.path.dirname(d)
        if up == d:
            sys.exit("labsheet.py 를 못 찾음 — 볼트 안에 스펙을 두거나 labsheet.py 옆에 둔다")
        d = up


sys.path.insert(0, _lib())
from labsheet import *  # noqa: E402,F401,F403

N1, N2 = "실험1_전가산기", "실험2_4비트덧셈"
KINDS = ("통과", "재측정", "장치점검")  # 이산형에는 «재실험» 이 없다(결과가 결정적 — 다시 읽기·배선 점검뿐)
# 보고서 양식 머리칸 — 과목마다 다르다(예: 실험A = Name·Student ID·Team No.·Date·Starting/End Time·Lecturer's Signature).
HEAD = [("Name", None), ("Department", None), ("Student ID", None), ("Course", None), ("Date", None)]

# 표 열 (두 실험 탭 공통): 번호 · 입력 3 · 기대 2 · 관측 2 · 다시 읽은 값 2 · 사진 · 판정 · 메모
COLS = dict(no="A", a="B", b="C", cin="D", es="E", ec="F", os="G", oc="H", rs="I", rcc="J", ph="K", vd="L", memo="M")
LAST = "M"
HEAD_ROW, FIRST = 6, 7


def table_head(sh, r, in_labels):
    heads = ["No."] + in_labels + ["기대 S", "기대 Cout", "관측 S", "관측 Cout", "다시 읽은 S", "다시 읽은 Cout",
                                   "사진 번호", "판정", "메모"]
    for col, t in zip("ABCDEFGHIJKLM", heads):
        sh.put("%s%d" % (col, r), t, st=S["th"])
    sh.height(r, 32)


def widths(sh):
    sh.width(A=40, B=64, C=64, D=56, E=64, F=70, G=64, H=70, I=78, J=84, K=80, L=72, M=200)


def counts_formula(rng_):
    return "+".join('COUNTIF(%s,"%s")' % (rng_, k) for k in KINDS)


def tally_ref(rng_):
    """다른 탭 범위의 판정 집계 — tally() 는 같은 탭 열 문자만 받는다('시트'!L7:L14 를 만들 수 없다)."""
    return "=" + '&" · "&'.join('"%s "&COUNTIF(%s,"%s")' % (k, rng_, k) for k in KINDS)


# ───────────────────────── 실험1: 전가산기 진리표 (입력 고정) ─────────────────────────
TT = [(a, b, c) for a in (0, 1) for b in (0, 1) for c in (0, 1)]
s1 = wb.sheet("t1", N1, 24, 13, "#2E75B6")
widths(s1)
header(s1, LAST, "실험1 — 전가산기 (Full Adder) 진리표",
       "입력 A·B·Cin 을 스위치로 걸고(ON = 1) 출력 S·Cout 의 LED 를 읽는다(켜짐 = 1). 기대 = 진리표(S = A⊕B⊕Cin · Cout = 다수결).",
       LEGEND_MATCH)
s1.m("A5:%s5" % LAST, "① 진리표 — 행 순서 = 매뉴얼 표 그대로", st=S["sec"])
table_head(s1, HEAD_ROW, ["A", "B", "Cin"])
R1A, R1B = FIRST, FIRST + len(TT) - 1
for i, (a, b, c) in enumerate(TT):
    r = FIRST + i
    s1.put("A%d" % r, i + 1, st=S["ci"])
    for col, v in zip("BCD", (a, b, c)):
        s1.put("%s%d" % (col, r), v, st=S["ci"])
    s1.put("E%d" % r, (a + b + c) % 2, st=S["ci"])
    s1.put("F%d" % r, 1 if a + b + c >= 2 else 0, st=S["ci"])
    for col in "GHIJ":
        s1.put("%s%d" % (col, r), st=S["in"])
    s1.put("K%d" % r, st=S["in_t"])
    s1.put("L%d" % r, f=verdict_match(["G%d" % r, "H%d" % r], ["E%d" % r, "F%d" % r], ["I%d" % r, "J%d" % r]), st=S["vd"])
    s1.put("M%d" % r, st=S["in_t"])
s1.verdict_cf("L", R1A, R1B)
T1_TALLY = R1B + 1
s1.m("A%d:K%d" % (T1_TALLY, T1_TALLY), "판정 집계", st=S["labb"])
s1.put("L%d" % T1_TALLY, f=tally("L", R1A, R1B, KINDS), st=S["ctb"])
s1.m("A%d:%s%d" % (T1_TALLY + 2, LAST, T1_TALLY + 2),
     "재측정 = 입력 스위치를 다시 걸고 LED 를 다시 읽어 ‘다시 읽은 값’ 칸에. 다시 읽은 값도 다르면 장치점검 = 핀 배치·배선·칩 방향·전원부터. "
     "처음 값은 지우지 않는다(무엇을 잘못 읽었는지 남는다).", st=S["warn"])
s1.height(T1_TALLY + 2, 44)

# ───────────────────────── 실험2: 4비트 덧셈 시험 벡터 (입력을 현장에서 고름) ─────────────────────────
NV = 6
s2 = wb.sheet("t2", N2, 24, 13, "#548235")
widths(s2)
header(s2, LAST, "실험2 — 4비트 덧셈기 시험 벡터",
       "A·B(0–15)·Cin 을 골라 걸고, 합 S 를 7-segment 에서 10진수로 읽는다(A~F 로 보이면 10~15). 기대 = A + B + Cin 의 아래 4비트와 자리올림.",
       LEGEND_MATCH)
s2.m("A5:%s5" % LAST, "① 시험 벡터 — 경계값(0·15·자리올림)을 하나씩은 넣는다", st=S["sec"])
table_head(s2, HEAD_ROW, ["A (0–15)", "B (0–15)", "Cin"])
R2A, R2B = FIRST, FIRST + NV - 1
for i in range(NV):
    r = FIRST + i
    tot = "(B{r}+C{r}+{c})".format(r=r, c=z("D%d" % r))
    s2.put("A%d" % r, i + 1, st=S["ci"])
    for col in "BCD":
        s2.put("%s%d" % (col, r), st=S["in"])
    s2.put("E%d" % r, f='IF(OR(B{r}="",C{r}=""),"",{t}-16*IF({t}>15,1,0))'.format(r=r, t=tot), st=S["ci"])
    s2.put("F%d" % r, f='IF(OR(B{r}="",C{r}=""),"",IF({t}>15,1,0))'.format(r=r, t=tot), st=S["ci"])
    for col in "GHIJ":
        s2.put("%s%d" % (col, r), st=S["in"])
    s2.put("K%d" % r, st=S["in_t"])
    v = verdict_match(["G%d" % r, "H%d" % r], ["E%d" % r, "F%d" % r], ["I%d" % r, "J%d" % r])
    s2.put("L%d" % r, f='IF(OR(B{r}="",C{r}=""),"",{v})'.format(r=r, v=v), st=S["vd"])
    s2.put("M%d" % r, st=S["in_t"])
s2.verdict_cf("L", R2A, R2B)
T2_TALLY = R2B + 1
s2.m("A%d:K%d" % (T2_TALLY, T2_TALLY), "판정 집계", st=S["labb"])
s2.put("L%d" % T2_TALLY, f=tally("L", R2A, R2B, KINDS), st=S["ctb"])
s2.m("A%d:%s%d" % (T2_TALLY + 2, LAST, T2_TALLY + 2),
     "입력(A·B)이 비면 기대·판정도 비운다. Cin 이 비면 0 으로 친다. 같은 벡터를 두 번 걸어야 하면 행을 새로 쓴다.", st=S["note"])

# ───────────────────────── 점검 (개요 바로 뒤) ─────────────────────────
V1, V2 = "'%s'!L%d:L%d" % (N1, R1A, R1B), "'%s'!L%d:L%d" % (N2, R2A, R2B)
sc = wb.sheet("chk", "점검", 20, 8, "#7F7F7F")
sc.width(A=70, B=260, C=150, D=50, E=50, F=90, G=70, H=200)
header(sc, "H", "점검 — 나가기 전에 남은 항목 0",
       "매뉴얼이 요구한 표를 다 채웠는지 · 재측정·장치점검이 남지 않았는지 · 현장 일(사진·반납)을 했는지", LEGEND)
CHK_SUM, _chk_last = checklist(sc, 5, [
    ("실험1", "진리표 8행 관측(S·Cout)", "실험1 G·H 열", 8, "zero", "8-(%s)" % counts_formula(V1)),
    ("실험1", "재측정·장치점검 0", "실험1 판정 열", 0, "zero", 'COUNTIF({v},"재측정")+COUNTIF({v},"장치점검")'.format(v=V1)),
    ("실험2", "시험 벡터 4개 이상(경계값 포함)", "실험2 B 열", 4, "count", "'%s'!B%d:B%d" % (N2, R2A, R2B)),
    ("실험2", "재측정·장치점검 0", "실험2 판정 열", 0, "zero", 'COUNTIF({v},"재측정")+COUNTIF({v},"장치점검")'.format(v=V2)),
    ("현장", "판정 난 행마다 사진(입력 스위치와 출력이 한 장에 보이게) — 사진 번호 칸", "두 실험 K 열", 1, "check", None),
    ("현장", "핀 배치표와 보드 연결 대조 · 보드·전원 정리", "", 1, "check", None),
])

# ───────────────────────── 개요 (맨 앞) ─────────────────────────
s0 = wb.sheet("home", "개요", 30, 8, "#1F3864")
s0.width(A=150, B=110, C=80, D=80, E=80, F=80, G=170, H=90)
s0.m("A1:H1", "예제 — 논리회로 실험 · 현장 기록시트", st=S["title"])
s0.height(1, 34)
s0.m("A2:H2", "실험일 · 장소 · 조 — 과목 정보 노트에서 채운다", st=S["sub"])
s0.m("A3:H3", "보고서 마감 · 제출 형식 · 채점 규칙 — 과목 정보 노트에서 채운다", st=S["sub"])
s0.m("A5:H5", "보고서 양식 머리칸", st=S["sec"])
for i, (lab, val) in enumerate(HEAD):
    r = 6 + i
    s0.put("A%d" % r, lab, st=S["labb"])
    s0.m("B%d:D%d" % (r, r), val, st=S["in_t"])
RJ = 6 + len(HEAD) + 1
s0.m("A%d:H%d" % (RJ, RJ), "판정 읽는 법", st=S["sec"])
rules = [("통과", "관측(또는 다시 읽은 값)이 기대와 같다"),
         ("재측정", "기대와 다르다 → 입력을 다시 걸고 다시 읽어 ‘다시 읽은 값’ 칸에(잘못 읽음·스위치 덜 눌림이 대부분)"),
         ("장치점검", "다시 읽어도 다르다 → 핀 배치·배선·칩 방향·전원·코드 할당부터. 고친 뒤 새 행에 다시 적는다")]
for i, (k, d) in enumerate(rules):
    r = RJ + 1 + i
    s0.put("A%d" % r, k, st=S["vd"])
    s0.m("B%d:H%d" % (r, r), d, st=S["lab"])
    s0.height(r, 30)
s0.verdict_cf("A", RJ + 1, RJ + len(rules))
RP = RJ + len(rules) + 2
s0.m("A%d:H%d" % (RP, RP), "진행 현황 (자동)", st=S["sec"])
for col, t in zip("ABCDEFG", ["실험", "판정 난 행", "통과", "재측정", "장치점검", "필요", "다음 할 일"]):
    s0.put("%s%d" % (col, RP + 1), t, st=S["th"])
PARTS = [("1 전가산기", V1, 8), ("2 4비트 덧셈", V2, 4)]
for i, (lab, v, need) in enumerate(PARTS):
    r = RP + 2 + i
    s0.put("A%d" % r, lab, st=S["labb"])
    s0.put("B%d" % r, f="C{r}+D{r}+E{r}".format(r=r), st=S["ci"])
    for col, k in zip("CDE", KINDS):
        s0.put("%s%d" % (col, r), f='COUNTIF(%s,"%s")' % (v, k), st=S["ci"])
    s0.put("F%d" % r, need, st=S["ci"])
    s0.put("G%d" % r, f=('IF(B{r}=0,"측정 전",IF(E{r}>0,"장치점검 먼저",IF(D{r}>0,"재측정",'
                         'IF(B{r}<F{r},"행 더 ("&F{r}&"개까지)","완료"))))').format(r=r), st=S["vd"])
RN = RP + 2 + len(PARTS)
s0.m("A%d:B%d" % (RN, RN), "점검 탭", st=S["labb"])
s0.m("C%d:H%d" % (RN, RN), f="'점검'!%s" % CHK_SUM, st=S["ctb"])
for i, (txt, bg, fg) in enumerate([("완료", "#C6EFCE", "#006100"), ("장치점검", "#FCE4D6", "#843C0C"),
                                   ("재측정", "#FFEB9C", "#7F6000"), ("더", "#FFEB9C", "#7F6000")]):
    s0.cf.append({"cfId": "home-next%d" % i, "ranges": [rng("G%d:G%d" % (RP + 2, RP + 1 + len(PARTS)))], "stopIfTrue": False,
                  "rule": {"type": "highlightCell", "subType": "text", "operator": "containsText", "value": txt,
                           "style": {"bg": {"rgb": bg}, "cl": {"rgb": fg}, "bl": 1}}})

# ───────────────────────── 보고서 ─────────────────────────
# 보고서 표 = 관측 진리표. 다시 읽은 값이 있으면 그 값(처음 값은 잘못 읽음). 순서 = 보고서 양식(예: 직전 보고서 목차) 그대로.
s5 = wb.sheet("report", "보고서", 30, 9, "#C00000")
s5.width(A=60, B=60, C=60, D=60, E=70, F=80, G=90, H=160, I=60)
s5.m("A1:H1", "보고서 재료 — 관측 진리표 · 판정 요약", st=S["title"])
s5.height(1, 34)
s5.m("A2:H2", "숫자는 실험 탭에서 자동으로 끌어온다. 사진 번호가 빈 행은 보고서에 싣지 않는다(사진에 없는 결과).", st=S["sub"])
s5.m("A4:H4", "실험1 전가산기 — 관측 진리표", st=S["sec"])
for col, t in zip("ABCDEFG", ["A", "B", "Cin", "S", "Cout", "판정", "사진 번호"]):
    s5.put("%s5" % col, t, st=S["th"])
RR1 = 6
for i in range(len(TT)):
    r, src = RR1 + i, FIRST + i
    q = "'%s'!" % N1
    s5.put("A%d" % r, f="%sB%d" % (q, src), st=S["ci"])
    s5.put("B%d" % r, f="%sC%d" % (q, src), st=S["ci"])
    s5.put("C%d" % r, f="%sD%d" % (q, src), st=S["ci"])
    s5.put("D%d" % r, f='IF({q}I{s}="",IF({q}G{s}="","",{q}G{s}),{q}I{s})'.format(q=q, s=src), st=S["ci"])
    s5.put("E%d" % r, f='IF({q}J{s}="",IF({q}H{s}="","",{q}H{s}),{q}J{s})'.format(q=q, s=src), st=S["ci"])
    s5.put("F%d" % r, f="%sL%d" % (q, src), st=S["vd"])
    s5.put("G%d" % r, f='IF({q}K{s}="","",{q}K{s})'.format(q=q, s=src), st=S["ct"])
s5.verdict_cf("F", RR1, RR1 + len(TT) - 1)
RS = RR1 + len(TT) + 1
s5.m("A%d:H%d" % (RS, RS), "판정 요약", st=S["sec"])
for i, (lab, v) in enumerate([("실험1", V1), ("실험2", V2)]):
    r = RS + 1 + i
    s5.put("A%d" % r, lab, st=S["labb"])
    s5.m("B%d:H%d" % (r, r), f=tally_ref(v), st=S["ctb"])


# ───────────────────────── 검증용 가짜 값 ─────────────────────────
# 실험1: 행 = (관측 S, 관측 Cout, 다시 S, 다시 Cout, 사진) — 3행 = 잘못 읽고 다시 읽어 통과 · 5행 = 재측정 · 6행 = 다시 읽어도 틀림(장치점검) · 8행 = 아직 비움
SAMPLE1 = [(0, 0, None, None, "IMG_01"), (1, 0, None, None, "IMG_02"), (0, 0, 1, 0, "IMG_03"), (0, 1, None, None, "IMG_04"),
           (1, 1, None, None, None), (0, 0, 0, 0, "IMG_06"), (0, 1, None, None, "IMG_07"), None]
# 실험2: (A, B, Cin, 관측 S, 관측 Cout, 다시 S, 다시 Cout) — 3행 = 재측정 · 5행 = Cin 빈칸(0 으로 침) · 6행 = 비움
SAMPLE2 = [(3, 4, 0, 7, 0, None, None), (9, 8, 0, 1, 1, None, None), (15, 15, 1, 14, 1, None, None),
           (7, 8, 1, 0, 1, None, None), (5, 6, None, 11, 0, None, None), None]


def fill_sample():
    for i, row in enumerate(SAMPLE1):
        if row is None:
            continue
        r = FIRST + i
        for col, v in zip("GHIJ", row[:4]):
            if v is not None:
                s1.setv("%s%d" % (col, r), v)
        if row[4]:
            s1.put("K%d" % r, row[4], st=S["in_t"])
    for i, row in enumerate(SAMPLE2):
        if row is None:
            continue
        r = FIRST + i
        for col, v in zip("BCDGHIJ", row):
            if v is not None:
                s2.setv("%s%d" % (col, r), v)


# ───────────────────────── 독립 계산 (스펙 수식을 거치지 않는다) ─────────────────────────
def py_verdict(obs, exp, re_):
    if any(o is None for o in obs):
        return ""
    if list(obs) == list(exp):
        return "통과"
    if any(x is None for x in re_):
        return "재측정"
    return "통과" if list(re_) == list(exp) else "장치점검"


def build_expect():
    E = {}
    vd1, vd2 = [], []
    for i, (a, b, c) in enumerate(TT):
        r, row = FIRST + i, SAMPLE1[i]
        exp = ((a + b + c) % 2, 1 if a + b + c >= 2 else 0)
        E["%s!E%d" % (N1, r)], E["%s!F%d" % (N1, r)] = exp
        v = py_verdict(row[:2], exp, row[2:4]) if row else ""
        E["%s!L%d" % (N1, r)] = v
        if v:
            vd1.append(v)
        rep_s = (row[2] if row[2] is not None else row[0]) if row else ""
        rep_c = (row[3] if row[3] is not None else row[1]) if row else ""
        E["보고서!D%d" % (RR1 + i)] = rep_s
        E["보고서!E%d" % (RR1 + i)] = rep_c
        E["보고서!G%d" % (RR1 + i)] = (row[4] or "") if row else ""
    for i, row in enumerate(SAMPLE2):
        r = FIRST + i
        if row is None:
            E["%s!E%d" % (N2, r)] = E["%s!F%d" % (N2, r)] = E["%s!L%d" % (N2, r)] = ""
            continue
        a, b, c = row[0], row[1], row[2] or 0
        t = a + b + c
        exp = (t % 16, 1 if t > 15 else 0)
        E["%s!E%d" % (N2, r)], E["%s!F%d" % (N2, r)] = exp
        v = py_verdict(row[3:5], exp, row[5:7])
        E["%s!L%d" % (N2, r)] = v
        vd2.append(v)
    tal = lambda vd: " · ".join("%s %d" % (k, vd.count(k)) for k in KINDS)  # noqa: E731
    E["%s!L%d" % (N1, T1_TALLY)] = tal(vd1)
    E["%s!L%d" % (N2, T2_TALLY)] = tal(vd2)
    E["보고서!B%d" % (RS + 1)] = tal(vd1)
    E["보고서!B%d" % (RS + 2)] = tal(vd2)
    for i, (vd, need) in enumerate(((vd1, 8), (vd2, 4))):
        r = RP + 2 + i
        E["개요!B%d" % r] = len(vd)
        for col, k in zip("CDE", KINDS):
            E["개요!%s%d" % (col, r)] = vd.count(k)
        E["개요!G%d" % r] = ("측정 전" if not vd else "장치점검 먼저" if "장치점검" in vd else "재측정" if "재측정" in vd
                           else "행 더 (%d개까지)" % need if len(vd) < need else "완료")
    # 점검: 실험1 관측 남음 = 8 − 판정 난 행 · 재측정·장치점검 · 실험2 벡터 수 · 현장 2개(O 미입력)
    rem1 = 8 - len(vd1)
    bad1 = vd1.count("재측정") + vd1.count("장치점검")
    nvec = sum(1 for row in SAMPLE2 if row)
    bad2 = vd2.count("재측정") + vd2.count("장치점검")
    st = ["완료" if rem1 == 0 else "%d개 남음" % rem1, "완료" if bad1 == 0 else "%d개 남음" % bad1,
          "완료" if nvec >= 4 else "부족 %d" % (4 - nvec), "완료" if bad2 == 0 else "%d개 남음" % bad2, "부족 1", "부족 1"]
    for i, s in enumerate(st):
        E["점검!F%d" % (7 + i)] = s
    left = sum(1 for s in st if s != "완료")
    E["점검!C5"] = "남은 항목 %d / %d" % (left, len(st))
    E["개요!C%d" % RN] = E["점검!C5"]
    return E


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        fill_sample()
        tmp = os.path.join(tempfile.gettempdir(), "labsheet_ex_logic_selftest.sheet")
        wb.write(tmp, "selftest.sheet", "ex-logic")
        sys.exit(1 if check(tmp, build_expect()) else 0)
    out = sys.argv[1]
    vault_path = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else out
    if "--sample" in sys.argv:
        fill_sample()
    wb.write(out, vault_path, "ex-logic")
