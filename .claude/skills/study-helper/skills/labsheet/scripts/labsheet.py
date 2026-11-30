#!/usr/bin/env python3
"""labsheet — Brain Sheet(.sheet, Univer 스냅샷) 실험 기록시트 공용 라이브러리 + 정적 검사기.

실험별 스펙 스크립트(ex_논리진리표.py · 만든 expN_*.py)가 `from labsheet import *` 로 쓴다.
요약: python labsheet.py api            → 스펙 작성용 공개 API(전문을 읽지 않는다)
      python labsheet.py map SPEC.py     → 예제 스펙의 구간 지도(필요한 구간만 읽는다)
검사: python labsheet.py check FILE.sheet [--show '시트!A1,시트!B2']
      → 수식 파싱 · Univer 검증 함수 목록 · 참조 범위 · 전 수식 평가(오류 셀 보고).
computer use 없이 검증한다(2026-09-17 실사용 지시). 평가기는 Excel 의미론을 따르며,
Brain Sheet(Univer 1.0.3) 계산·Excel 재계산과 기존 시트 3개 수식 2,574개 불일치 0(2026-10-08),
이산 예제 수식 110개 불일치 0(2026-10-13).
"""
import json
import math
import re
import sys

# ───────────────────────── 주소 ─────────────────────────


def ci(col):
    n = 0
    for ch in col:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def cl(i):
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def rc(addr):
    m = re.match(r"\$?([A-Z]+)\$?(\d+)$", addr)
    return int(m.group(2)) - 1, ci(m.group(1))


def rng(a1):
    a, b = a1.split(":")
    r1, c1 = rc(a)
    r2, c2 = rc(b)
    return dict(startRow=r1, endRow=r2, startColumn=c1, endColumn=c2)


# ───────────────────────── 워크북 ─────────────────────────


class WB:
    def __init__(self):
        self.styles, self._key, self.sheets = {}, {}, []

    def st(self, **kw):
        k = json.dumps(kw, sort_keys=True, ensure_ascii=False)
        if k not in self._key:
            sid = "s%d" % len(self._key)
            self._key[k] = sid
            self.styles[sid] = kw
        return self._key[k]

    def sheet(self, sid, name, rows, cols, tab):
        s = SH(sid, name, rows, cols, tab)
        self.sheets.append(s)
        return s

    def snapshot(self, name, unit_id):
        # 파란 칸(FILL_IN) = 입력 칸 표시(custom.bsIn) — Brain Sheet 에서 원본 보호를 켜면 이 칸에만 값이 들어간다(brain-source 0.37 · 11-19)
        inp = {sid for sid, st in self.styles.items() if (st.get("bg") or {}).get("rgb") == FILL_IN}
        for s in self.sheets:
            for row in s.cells.values():
                for cell in row.values():
                    if cell.get("s") in inp and "f" not in cell:
                        cell.setdefault("custom", {})["bsIn"] = 1
        cf = {s.id: s.cf for s in self.sheets if s.cf}
        return {
            "id": unit_id, "name": name, "appVersion": "0.10.0", "locale": "enUS",
            "styles": self.styles,
            "sheetOrder": [s.id for s in self.sheets],
            "sheets": {s.id: s.data() for s in self.sheets},
            "resources": [{"name": "SHEET_CONDITIONAL_FORMATTING_PLUGIN",
                           "data": json.dumps(cf, ensure_ascii=False)}],
        }

    def write(self, out, vault_path, unit_id):
        """Brain Sheet .sheet 형식: 프론트매터 + ```sheet JSON``` + ```multiSheet```(감싸개 글자는 바꾸지 않는다 — 기준작 바이트 동일성)."""
        body = json.dumps(self.snapshot(vault_path, unit_id), ensure_ascii=False, separators=(",", ":"))
        tabs = '{"tabs":[{"key":"sheet","type":"sheet","label":"Sheet"}],"defaultActiveKey":"sheet"}'
        text = ("---\n\nexcel-pro-plugin: parsed\n\n---\n\n```sheet\n" + body +
                "\n```\n\n```multiSheet\n" + tabs + "\n```")
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        nf = sum(1 for s in self.sheets for r in s.cells.values() for c in r.values() if "f" in c)
        print("wrote", out, len(text), "bytes;", nf, "formulas")


class SH:
    def __init__(self, sid, name, rows, cols, tab):
        self.id, self.name, self.rows, self.cols, self.tab = sid, name, rows, cols, tab
        self.cells, self.merges, self.cw, self.rh, self.cf = {}, [], {}, {}, []

    def put(self, addr, v=None, f=None, st=None):
        r, c = rc(addr)
        cell = {}
        if f is not None:
            cell["f"] = f if f.startswith("=") else "=" + f
        elif v is not None:
            cell["v"] = v
            cell["t"] = 2 if isinstance(v, (int, float)) and not isinstance(v, bool) else (
                4 if re.fullmatch(r"[\d-]+", str(v)) else 1)
        if st:
            cell["s"] = st
        self.cells.setdefault(r, {})[c] = cell

    def m(self, a1, v=None, f=None, st=None):
        """병합 + 값. 병합 영역 전체에 같은 스타일(테두리·배경)을 깐다."""
        a, b = a1.split(":")
        r1, c1 = rc(a)
        r2, c2 = rc(b)
        if (r1, c1) != (r2, c2):
            self.merges.append(rng(a1))
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                if st:
                    self.cells.setdefault(r, {})[c] = {"s": st}
        self.put(a, v, f, st)

    def setv(self, addr, val):
        r, c = rc(addr)
        cell = self.cells.setdefault(r, {}).setdefault(c, {})
        cell["v"] = val
        cell["t"] = 2

    def width(self, **kw):
        for col, w in kw.items():
            self.cw[ci(col)] = w

    def height(self, row, h):
        self.rh[row - 1] = h

    def verdict_cf(self, col, r1, r2):
        for i, (txt, bg, fg) in enumerate(VERDICT_COLORS):
            self.cf.append({
                "cfId": "%s-%s%d-%d" % (self.id, col, r1, i),
                "ranges": [rng("%s%d:%s%d" % (col, r1, col, r2))],
                "stopIfTrue": False,
                "rule": {"type": "highlightCell", "subType": "text", "operator": "containsText",
                         "value": txt, "style": {"bg": {"rgb": bg}, "cl": {"rgb": fg}, "bl": 1}},
            })

    def data(self):
        return {
            "id": self.id, "name": self.name, "tabColor": self.tab, "hidden": 0,
            "rowCount": self.rows, "columnCount": self.cols, "zoomRatio": 1,
            "freeze": {"xSplit": 0, "ySplit": 0, "startRow": -1, "startColumn": -1},
            "scrollTop": 0, "scrollLeft": 0,
            "defaultColumnWidth": 80, "defaultRowHeight": 24,
            "mergeData": self.merges,
            "cellData": {str(r): {str(c): v for c, v in row.items()} for r, row in self.cells.items()},
            "rowData": {str(r): {"h": h} for r, h in self.rh.items()},
            "columnData": {str(c): {"w": w} for c, w in self.cw.items()},
            "showGridlines": 1,
            "rowHeader": {"width": 40, "hidden": 0},
            "columnHeader": {"height": 20, "hidden": 0},
            "rightToLeft": 0,
        }


VERDICT_COLORS = [("재실험", "#FFC7CE", "#9C0006"), ("장치점검", "#FCE4D6", "#843C0C"),
                  ("재측정", "#FFEB9C", "#7F6000"), ("통과", "#C6EFCE", "#006100")]

# ───────────────────────── 스타일 (생성 순서 = 스타일 id, 바꾸지 말 것) ─────────────────────────
wb = WB()


def bd(col):
    return {k: {"s": 1, "cl": {"rgb": col}} for k in "tblr"}


FILL_IN, FILL_CALC = "#DDEBF7", "#F2F2F2"
S = {
    "title": wb.st(fs=15, bl=1, cl={"rgb": "#FFFFFF"}, bg={"rgb": "#1F3864"}, vt=2, ht=1),
    "sub": wb.st(fs=10, cl={"rgb": "#1F3864"}, bg={"rgb": "#EEF3FA"}, vt=2, ht=1, tb=3),
    "sec": wb.st(fs=12, bl=1, cl={"rgb": "#1F3864"}, bg={"rgb": "#D9E1F2"}, vt=2, ht=1),
    "th": wb.st(fs=10, bl=1, cl={"rgb": "#FFFFFF"}, bg={"rgb": "#44546A"}, vt=2, ht=2, tb=3, bd=bd("#FFFFFF")),
    "thh": wb.st(fs=9, cl={"rgb": "#FFFFFF"}, bg={"rgb": "#A6A6A6"}, vt=2, ht=2, tb=3, bd=bd("#FFFFFF")),
    "lab": wb.st(fs=10, vt=2, ht=1, tb=3, bd=bd("#BFBFBF")),
    "labb": wb.st(fs=10, bl=1, vt=2, ht=1, tb=3, bd=bd("#BFBFBF")),
    "sym": wb.st(fs=10, it=1, vt=2, ht=2, bd=bd("#BFBFBF")),
    "in": wb.st(fs=11, bg={"rgb": FILL_IN}, vt=2, ht=2, bd=bd("#9BC2E6")),
    "in_t": wb.st(fs=10, bg={"rgb": FILL_IN}, vt=2, ht=1, tb=3, bd=bd("#9BC2E6")),
    "in_p": wb.st(fs=11, bg={"rgb": FILL_IN}, vt=2, ht=2, bd=bd("#9BC2E6"), n={"pattern": "0%"}),
    "c2": wb.st(fs=10, bg={"rgb": FILL_CALC}, vt=2, ht=2, bd=bd("#D9D9D9"), n={"pattern": "0.00"}),
    "c3": wb.st(fs=10, bg={"rgb": FILL_CALC}, vt=2, ht=2, bd=bd("#D9D9D9"), n={"pattern": "0.000"}),
    "c4": wb.st(fs=10, bg={"rgb": FILL_CALC}, vt=2, ht=2, bd=bd("#D9D9D9"), n={"pattern": "0.0000"}),
    "ce": wb.st(fs=10, bg={"rgb": FILL_CALC}, vt=2, ht=2, bd=bd("#D9D9D9"), n={"pattern": "0.000E+00"}),
    "cp": wb.st(fs=10, bg={"rgb": FILL_CALC}, vt=2, ht=2, bd=bd("#D9D9D9"), n={"pattern": "0.0%"}),
    "ci": wb.st(fs=10, bg={"rgb": FILL_CALC}, vt=2, ht=2, bd=bd("#D9D9D9"), n={"pattern": "0"}),
    "ct": wb.st(fs=10, bg={"rgb": FILL_CALC}, vt=2, ht=1, tb=3, bd=bd("#D9D9D9")),
    "ctb": wb.st(fs=10, bl=1, bg={"rgb": FILL_CALC}, vt=2, ht=1, tb=3, bd=bd("#D9D9D9")),
    "vd": wb.st(fs=10, bl=1, vt=2, ht=2, bd=bd("#BFBFBF")),
    "note": wb.st(fs=9, cl={"rgb": "#595959"}, vt=2, ht=1, tb=3, bd=bd("#BFBFBF")),
    "warn": wb.st(fs=10, cl={"rgb": "#7F6000"}, bg={"rgb": "#FFF2CC"}, vt=2, ht=1, tb=3),
    "hp": wb.st(fs=9, cl={"rgb": "#A6A6A6"}, vt=2, ht=2, n={"pattern": "0.000"}),
    "sw_in": wb.st(fs=10, bg={"rgb": FILL_IN}, vt=2, ht=2, bd=bd("#9BC2E6")),
    "sw_c": wb.st(fs=10, bg={"rgb": FILL_CALC}, vt=2, ht=2, bd=bd("#D9D9D9")),
}

LEGEND = "파란 칸 = 현장에서 채운다 · 회색 칸 = 자동 계산(건드리지 않는다) · 회색 글씨 열 = 피팅용 보조 계산"
LEGEND_MODES = LEGEND + " · n 열은 자리표시 — 실제로 센 배 개수로 고쳐 쓴다 · 이론 f_n 열 = 그 n 의 공명 예상 진동수(찾을 때 참고)"


def z(ref):
    """빈 문자열이면 0 — 비교 연산에 빈칸이 끼지 않게."""
    return 'IF(%s="",0,%s)' % (ref, ref)


def tally(col, r1, r2, kinds=("통과", "재측정", "재실험", "장치점검")):
    parts = ['"%s "&COUNTIF(%s%d:%s%d,"%s")' % (k, col, r1, col, r2, k) for k in kinds]
    return "=" + '&" · "&'.join(parts)


def header(sh, last, title, desc, legend=LEGEND):
    sh.m("A1:%s1" % last, title, st=S["title"])
    sh.height(1, 34)
    sh.m("A2:%s2" % last, desc, st=S["sub"])
    sh.height(2, 40)
    sh.m("A3:%s3" % last, legend, st=S["sub"])


def constants(sh, row, last, items):
    """items: (key, 이름, 기호, 단위, kind, 기본값|수식, 설명) → ({key: '$E$7'}, 마지막 행)
    kind: in(숫자 입력) · text · pct(임계값) · calc(수식 0.000) · calce(수식 지수표기)"""
    sh.m("A%d:%s%d" % (row, last, row), "① 상수 — 실험 시작 전 한 번 (실험실을 나오면 다시 못 잰다)", st=S["sec"])
    h = row + 1
    sh.m("A%d:C%d" % (h, h), "무엇을", st=S["th"])
    sh.put("D%d" % h, "기호", st=S["th"])
    sh.put("E%d" % h, "값", st=S["th"])
    sh.put("F%d" % h, "단위", st=S["th"])
    sh.m("G%d:%s%d" % (h, last, h), "어떻게 재나", st=S["th"])
    ref = {}
    for i, (key, name, sym, unit, kind, val, how) in enumerate(items):
        r = h + 1 + i
        ref[key] = "$E$%d" % r
        sh.m("A%d:C%d" % (r, r), name, st=S["lab"])
        sh.put("D%d" % r, sym, st=S["sym"])
        if kind == "calc":
            sh.put("E%d" % r, f=val, st=S["c3"])
        elif kind == "calce":
            sh.put("E%d" % r, f=val, st=S["ce"])
        elif kind == "pct":
            sh.put("E%d" % r, v=val, st=S["in_p"])
        elif kind == "text":
            sh.put("E%d" % r, v=val, st=S["in_t"])
        else:
            sh.put("E%d" % r, v=val, st=S["in"])
        sh.put("F%d" % r, unit, st=S["lab"])
        sh.m("G%d:%s%d" % (r, last, r), how, st=S["note"])
    return ref, h + len(items)


# ─────────── 조화 모드 표: f_n = n·f₁ 형 실험(줄·용수철·공명관 등) 공통 블록 ───────────
MODE_HEAD = ["n\n(배 개수)", "마디 수\n(= n+1)", "f 1회 ↑\n(Hz)", "f 2회 ↓\n(Hz)", "f 3회\n(Hz)",
             "평균 f̄\n(Hz)", "표준편차\n(Hz)", "반복편차", "피팅값\nan+b (Hz)", "피팅 잔차",
             "이론 f_n\n(Hz)", "이론 오차", "판정", "메모", "n\n(피팅용)"]


def mode_block(sh, r0, K, th_f1, cond, rows=8):
    """r0 = 조건 제목 행(호출자가 채움). 헤더 r0+3, 모드 r0+4.., 피팅 r0+12, 집계 r0+14 (rows=8 기준).
    th_f1 = 이 조건의 이론 f₁ 절대주소. K 에 T1·T2 필요. 반환 (첫 모드행, 끝 모드행, 피팅행)."""
    hr = r0 + 3
    for i, t in enumerate(MODE_HEAD):
        col = chr(65 + i)
        sh.put("%s%d" % (col, hr), t, st=S["thh"] if col == "O" else S["th"])
    sh.height(hr, 40)
    a, b = hr + 1, hr + rows
    fit = b + 1
    for i in range(rows):
        r = a + i
        sh.put("A%d" % r, v=i + 1, st=S["in"])
        sh.put("B%d" % r, f='IF(A{r}="","",A{r}+1)'.format(r=r), st=S["ci"])
        for c in "CDE":
            sh.put("%s%d" % (c, r), st=S["in"])
        sh.put("F%d" % r, f='IF(COUNT(C{r}:E{r})=0,"",AVERAGE(C{r}:E{r}))'.format(r=r), st=S["c2"])
        sh.put("G%d" % r, f='IF(COUNT(C{r}:E{r})<2,"",STDEV.S(C{r}:E{r}))'.format(r=r), st=S["c2"])
        sh.put("H%d" % r, f='IF(G{r}="","",G{r}/F{r})'.format(r=r), st=S["cp"])
        sh.put("I%d" % r, f='IF(OR(F{r}="",$C${fit}=""),"",$C${fit}*A{r}+$F${fit})'.format(r=r, fit=fit), st=S["c2"])
        sh.put("J%d" % r, f='IF(I{r}="","",ABS(F{r}-I{r})/I{r})'.format(r=r), st=S["cp"])
        sh.put("K%d" % r, f='IF(OR(A{r}="",{th}=""),"",A{r}*{th})'.format(r=r, th=th_f1), st=S["c2"])
        sh.put("L%d" % r, f='IF(OR(F{r}="",K{r}=""),"",ABS(F{r}-K{r})/K{r})'.format(r=r), st=S["cp"])
        sh.put("M%d" % r, f=verdict2(r, "J", "H", "L", K), st=S["vd"])
        sh.put("N%d" % r, st=S["in_t"])
        sh.put("O%d" % r, f='IF(OR(A{r}="",F{r}=""),"",A{r})'.format(r=r), st=S["hp"])
    sh.verdict_cf("M", a, b)
    Fr, Or = "F%d:F%d" % (a, b), "O%d:O%d" % (a, b)
    sh.m("A%d:B%d" % (fit, fit), "기울기 a (Hz)", st=S["labb"])
    sh.put("C%d" % fit, f='IF(COUNT({o})<3,"",SLOPE({f},{o}))'.format(o=Or, f=Fr), st=S["c3"])
    sh.m("D%d:E%d" % (fit, fit), "절편 b (Hz)", st=S["labb"])
    sh.put("F%d" % fit, f='IF(C{r}="","",INTERCEPT({f},{o}))'.format(r=fit, o=Or, f=Fr), st=S["c3"])
    sh.m("G%d:H%d" % (fit, fit), "R²", st=S["labb"])
    sh.put("I%d" % fit, f='IF(C{r}="","",RSQ({f},{o}))'.format(r=fit, o=Or, f=Fr), st=S["c4"])
    sh.m("J%d:K%d" % (fit, fit), "피팅에 쓴 모드 수", st=S["labb"])
    sh.put("L%d" % fit, f="COUNT(%s)" % Or, st=S["ci"])
    sh.m("M%d:N%d" % (fit, fit), "모드 3개부터 피팅·잔차가 뜬다", st=S["note"])
    sh.m("A%d:B%d" % (fit + 2, fit + 2), "판정 집계 (%s)" % cond, st=S["labb"])
    sh.m("C%d:N%d" % (fit + 2, fit + 2), f=tally("M", a, b), st=S["ctb"])
    return a, b, fit


def verdict2(r, resid, cv, theory, K):
    """2단 판정 수식. resid·cv·theory = 열 문자(theory=None 이면 1단만: 이론이 틀리는 게 결과인 실험)."""
    J, H = z("%s%d" % (resid, r)), z("%s%d" % (cv, r))
    tail = ('IF(%s>%s,"장치점검","통과")' % (z("%s%d" % (theory, r)), K["T2"])) if theory else '"통과"'
    return 'IF(F{r}="","",IF({J}>{T2},"재실험",IF(OR({J}>{T1},{H}>{T1}),"재측정",{tail})))'.format(
        r=r, J=J, H=H, T1=K["T1"], T2=K["T2"], tail=tail)


LEGEND_MATCH = ("파란 칸 = 현장에서 채운다(본 값 그대로 — LED 켜짐 1 · 꺼짐 0, 표시 글자) · 회색 칸 = 자동 · "
                "판정: 기대와 같으면 통과 · 다르면 재측정(입력을 다시 걸고 다시 읽어 ‘다시 읽은 값’ 칸에) · 다시 읽어도 다르면 장치점검")


def verdict_match(obs, exp, recheck=None):
    """일치 판정(진리표·상태 순서·표시값 같은 이산 결과). obs·exp·recheck = 셀 주소 하나 또는 목록(출력이 여럿이면 모두 같아야 통과).
    관측이 하나라도 비면 "" · 같으면 통과 · 다르면 재측정 · 다시 읽은 값(recheck)이 기대와 같으면 통과(처음 값은 잘못 읽음), 그래도 다르면 장치점검.
    비교는 글자로 한다(1 과 "1" 같음 · 대소문자 무시) — 표시값(16진 A~F)과 숫자 입력이 섞여도 된다."""
    as_list = lambda x: [x] if isinstance(x, str) else list(x)  # noqa: E731
    obs, exp = as_list(obs), as_list(exp)
    assert len(obs) == len(exp), "관측·기대 칸 수가 다름"

    def same(cells):
        parts = ['(""&%s)=(""&%s)' % (o, e) for o, e in zip(cells, exp)]
        return parts[0] if len(parts) == 1 else "AND(%s)" % ",".join(parts)

    def blank(cells):
        parts = ['%s=""' % c for c in cells]
        return parts[0] if len(parts) == 1 else "OR(%s)" % ",".join(parts)

    tail = '"재측정"'
    if recheck is not None:
        rc_ = as_list(recheck)
        assert len(rc_) == len(exp), "다시 읽은 칸 수가 다름"
        tail = 'IF(%s,"재측정",IF(%s,"통과","장치점검"))' % (blank(rc_), same(rc_))
    return 'IF(%s,"",IF(%s,"통과",%s))' % (blank(obs), same(obs), tail)


def width_modes(sh):
    sh.width(A=64, B=60, C=64, D=64, E=64, F=66, G=64, H=62, I=68, J=62, K=66, L=62, M=70, N=150, O=52)


# ─────────── 장비 파일(PASCO 등) 원자료 탭 · 점검 탭 (2026-10-08) ───────────
RAW_ROWS = dict(run=5, q=6, n=7, mean=8, sd=9, se=10, rel=11, paste=12, first=13)


def raw_tab(sid, name, tab, title, desc, runs, qty, nmax=300):
    """장비 파일 원자료 붙여넣기 탭 → {(run, key): {n, mean, sd, se, rel}: '시트'!$X$r}. 블록 = run 하나 × qty 열.
    qty = [(key, 열 머리)]. 7–11행 = 개수·평균·표준편차·표준오차·흔들림(SD/평균) 자동, 13행부터 붙여넣기."""
    R = RAW_ROWS
    nq = len(qty)
    last = cl(nq * len(runs))
    sh = wb.sheet(sid, name, R["first"] + nmax, nq * len(runs) + 1, tab)
    header(sh, last, title, desc,
           "파란 머리 열 = 붙여넣기 · 회색 칸 = 자동 요약 · 머리글·시간 열은 빼고 값 열만, 안정 구간만 붙인다(글자는 자동으로 무시된다)")
    sh.width(A=120, **{cl(i + 1): 76 for i in range(nq * len(runs))})
    for lab, k in (("run (매뉴얼 No.)", "run"), ("값", "q"), ("개수 n", "n"), ("평균", "mean"), ("표준편차", "sd"),
                   ("표준오차", "se"), ("흔들림 SD/평균", "rel")):
        sh.put("A%d" % R[k], lab, st=S["labb"])
    sh.m("A%d:%s%d" % (R["paste"], last, R["paste"]),
         "붙여넣기 ↓ — run 마다 그 열에. 장비에서 내보낸 파일(txt·csv)을 엑셀·메모장으로 열어 값 열을 복사한다", st=S["warn"])
    out = {}
    end = R["first"] + nmax - 1
    for i, run in enumerate(runs):
        c0 = 1 + i * nq
        sh.m("%s%d:%s%d" % (cl(c0), R["run"], cl(c0 + nq - 1), R["run"]), str(run), st=S["th"])
        for j, (key, lab) in enumerate(qty):
            c = cl(c0 + j)
            sh.put("%s%d" % (c, R["q"]), lab, st=S["sw_in"])
            col = "%s%d:%s%d" % (c, R["first"], c, end)
            a = {k: "$%s$%d" % (c, R[k]) for k in ("n", "mean", "sd", "se", "rel")}
            sh.put("%s%d" % (c, R["n"]), f="COUNT(%s)" % col, st=S["ci"])
            sh.put("%s%d" % (c, R["mean"]), f='IF({n}=0,"",AVERAGE({c}))'.format(n=a["n"], c=col), st=S["c4"])
            sh.put("%s%d" % (c, R["sd"]), f='IF({n}<2,"",STDEV.S({c}))'.format(n=a["n"], c=col), st=S["c4"])
            sh.put("%s%d" % (c, R["se"]), f='IF({s}="","",{s}/SQRT({n}))'.format(s=a["sd"], n=a["n"]), st=S["c4"])
            sh.put("%s%d" % (c, R["rel"]), f='IF(OR({s}="",{m}=""),"",IF({m}=0,"",ABS({s}/{m})))'.format(s=a["sd"], m=a["mean"]),
                   st=S["cp"])
            out[(run, key)] = {k: "'%s'!%s" % (name, v) for k, v in a.items()}
    sh.height(R["paste"], 30)
    return out


CHECK_HEAD = ["구분", "무엇을", "어디", "필요", "됨", "상태", "확인\n(O 입력)", "메모"]


def checklist(sh, r0, items):
    """점검 표 — 매뉴얼이 요구한 값을 매뉴얼 횟수만큼 다 적고 쟀는지. 반환 = (요약 칸, 마지막 행).
    items: (구분, 무엇을, 어디, 필요, kind, src). kind: count(src 범위의 숫자 개수) · check(G 열에 O) · zero(src 식 = 남은 개수)."""
    r1, r2 = r0 + 2, r0 + 1 + len(items)
    sh.m("A%d:B%d" % (r0, r0), "남은 항목", st=S["labb"])
    sh.m("C%d:H%d" % (r0, r0), f='"남은 항목 "&({N}-COUNTIF(F{a}:F{b},"완료"))&" / {N}"'.format(N=len(items), a=r1, b=r2),
         st=S["ctb"])
    sh.height(r0, 30)
    for col, t in zip("ABCDEFGH", CHECK_HEAD):
        sh.put("%s%d" % (col, r0 + 1), t, st=S["th"])
    sh.height(r0 + 1, 32)
    for i, (grp, what, where, need, kind, src) in enumerate(items):
        r = r1 + i
        sh.put("A%d" % r, grp, st=S["labb"])
        sh.put("B%d" % r, what, st=S["lab"])
        sh.put("C%d" % r, where, st=S["note"])
        sh.put("D%d" % r, v=need, st=S["ci"])
        if kind == "count":
            sh.put("E%d" % r, f="COUNT(%s)" % src, st=S["ci"])
        elif kind == "check":
            sh.put("E%d" % r, f='COUNTIF(G%d,"O")' % r, st=S["ci"])
        else:
            sh.put("E%d" % r, f=src, st=S["ci"])
        if kind == "zero":
            sh.put("F%d" % r, f='IF(E{r}=0,"완료",E{r}&"개 남음")'.format(r=r), st=S["vd"])
        else:
            sh.put("F%d" % r, f='IF(E{r}>=D{r},"완료","부족 "&(D{r}-E{r}))'.format(r=r), st=S["vd"])
        sh.put("G%d" % r, st=S["in_t"]) if kind == "check" else sh.put("G%d" % r, "—", st=S["sym"])
        sh.put("H%d" % r, st=S["in_t"])
        sh.height(r, 34 if len(what) > 30 else 28)
    for i, (txt, bg, fg) in enumerate([("완료", "#C6EFCE", "#006100"), ("부족", "#FFC7CE", "#9C0006"),
                                       ("남음", "#FFC7CE", "#9C0006")]):
        sh.cf.append({"cfId": "%s-chk%d" % (sh.id, i), "ranges": [rng("F%d:F%d" % (r1, r2))], "stopIfTrue": False,
                      "rule": {"type": "highlightCell", "subType": "text", "operator": "containsText", "value": txt,
                               "style": {"bg": {"rgb": bg}, "cl": {"rgb": fg}, "bl": 1}}})
    return "C%d" % r0, r2


# ═════════════════════════ 정적 검사기 (Excel 의미론 부분집합) ═════════════════════════
# Brain Sheet(Univer 1.0.3)에서 실측으로 동작을 확인한 함수(2026-10-08 · 16개 전부 실측 시트에 쓰임). 이 밖의 함수는 경고한다.
VERIFIED_FUNCS = {"IF", "OR", "AND", "COUNT", "AVERAGE", "STDEV.S", "ABS", "SQRT", "SLOPE", "INTERCEPT", "RSQ",
                  "COUNTIF", "LN", "EXP", "ROUND", "MAX"}


class Err(str):
    pass


DIV0, VALUE, NUM, REF, NAME = Err("#DIV/0!"), Err("#VALUE!"), Err("#NUM!"), Err("#REF!"), Err("#NAME?")

TOK = re.compile(r"""\s*(?:
 (?P<str>"(?:[^"]|"")*")
|(?P<ref>(?:'(?:[^']|'')+'!|[A-Za-z0-9_가-힣]+!)?\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)(?![A-Za-z0-9_.(])
|(?P<fn>[A-Z][A-Z0-9.]*)\(
|(?P<num>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)
|(?P<op><=|>=|<>|[-+*/^&=<>(),])
)""", re.X)


def tokenize(f):
    out, i = [], 0
    s = f[1:] if f.startswith("=") else f
    while i < len(s):
        if s[i].isspace():
            i += 1
            continue
        m = TOK.match(s, i)
        if not m or m.end() == i:
            raise SyntaxError("토큰 오류 @%d: %r" % (i, s[i:i + 15]))
        kind = m.lastgroup
        out.append((kind, m.group(kind)))
        if kind == "fn":
            out.append(("op", "("))
        i = m.end()
    return out


class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def eat(self, val=None):
        k, v = self.peek()
        if val is not None and v != val:
            raise SyntaxError("기대 %r, 실제 %r" % (val, v))
        self.i += 1
        return k, v

    def parse(self):
        e = self.cmp()
        if self.i != len(self.t):
            raise SyntaxError("남은 토큰 %r" % (self.t[self.i:],))
        return e

    def cmp(self):
        e = self.cat()
        while self.peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.eat()[1]
            e = ("bin", op, e, self.cat())
        return e

    def cat(self):
        e = self.add()
        while self.peek()[1] == "&":
            self.eat()
            e = ("bin", "&", e, self.add())
        return e

    def add(self):
        e = self.mul()
        while self.peek()[1] in ("+", "-"):
            op = self.eat()[1]
            e = ("bin", op, e, self.mul())
        return e

    def mul(self):
        e = self.pw()
        while self.peek()[1] in ("*", "/"):
            op = self.eat()[1]
            e = ("bin", op, e, self.pw())
        return e

    def pw(self):
        e = self.unary()
        while self.peek()[1] == "^":
            self.eat()
            e = ("bin", "^", e, self.unary())
        return e

    def unary(self):
        if self.peek()[1] in ("-", "+"):
            op = self.eat()[1]
            e = self.unary()
            return ("neg", e) if op == "-" else e
        return self.prim()

    def prim(self):
        k, v = self.eat()
        if k == "num":
            return ("num", float(v))
        if k == "str":
            return ("str", v[1:-1].replace('""', '"'))
        if k == "ref":
            return ("ref", v)
        if k == "fn":
            self.eat("(")
            args = []
            if self.peek()[1] != ")":
                args.append(self.cmp())
                while self.peek()[1] == ",":
                    self.eat()
                    args.append(self.cmp())
            self.eat(")")
            return ("fn", v, args)
        if v == "(":
            e = self.cmp()
            self.eat(")")
            return e
        raise SyntaxError("예상 밖 토큰 %r" % v)


class Book:
    def __init__(self, path):
        text = open(path, encoding="utf-8").read()
        j = json.loads(re.search(r"```sheet\n(.*?)\n```", text, re.S).group(1))
        self.sheets = {}
        for sid in j["sheetOrder"]:
            sh = j["sheets"][sid]
            cells = {}
            for r, row in sh["cellData"].items():
                for c, cell in row.items():
                    cells[(int(r), int(c))] = cell
            self.sheets[sh["name"]] = dict(cells=cells, rows=sh["rowCount"], cols=sh["columnCount"])
        self.memo, self.stack, self.problems = {}, set(), []

    def cell(self, sheet, r, c):
        key = (sheet, r, c)
        if key in self.memo:
            return self.memo[key]
        sh = self.sheets.get(sheet)
        if sh is None:
            return REF
        if r >= sh["rows"] or c >= sh["cols"]:
            self.problems.append("범위 밖 참조 %s!%s%d" % (sheet, cl(c), r + 1))
            return REF
        cell = sh["cells"].get((r, c), {})
        if "f" in cell:
            if key in self.stack:
                self.problems.append("순환 참조 %s!%s%d" % (sheet, cl(c), r + 1))
                return REF
            self.stack.add(key)
            try:
                val = self.ev(Parser(tokenize(cell["f"])).parse(), sheet)
            except SyntaxError as e:
                self.problems.append("파싱 실패 %s!%s%d: %s" % (sheet, cl(c), r + 1, e))
                val = NAME
            self.stack.discard(key)
            if isinstance(val, list):
                val = val[0] if val else None
        else:
            val = cell.get("v")
            if cell.get("t") == 4 and val is not None:
                val = str(val)
        self.memo[key] = val
        return val

    def ref(self, text, sheet):
        if "!" in text:
            sn, addr = text.rsplit("!", 1)
            sheet = sn[1:-1].replace("''", "'") if sn.startswith("'") else sn
            if sheet not in self.sheets:
                self.problems.append("없는 시트 참조 %r" % sheet)
                return REF, None
        else:
            addr = text
        if ":" in addr:
            a, b = addr.split(":")
            r1, c1 = rc(a)
            r2, c2 = rc(b)
            return [self.cell(sheet, r, c) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)], True
        r, c = rc(addr)
        return self.cell(sheet, r, c), False

    # ── 형 변환 ──
    @staticmethod
    def num(v):
        if isinstance(v, Err):
            return v
        if v is None:
            return 0.0
        if isinstance(v, bool):
            return float(v)
        if isinstance(v, (int, float)):
            return float(v)
        try:
            return float(v)
        except ValueError:
            return VALUE

    @staticmethod
    def txt(v):
        if v is None:
            return ""
        if isinstance(v, bool):
            return "TRUE" if v else "FALSE"
        if isinstance(v, float):
            return str(int(v)) if v == int(v) and abs(v) < 1e15 else "%.15g" % v
        return str(v)

    def truth(self, v):
        if isinstance(v, Err):
            return v
        if v is None:
            return False
        if isinstance(v, (bool, int, float)):
            return bool(v)
        return VALUE

    @staticmethod
    def nums(vals):
        return [float(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]

    def ev(self, node, sheet):
        k = node[0]
        if k in ("num", "str"):
            return node[1]
        if k == "ref":
            v, _ = self.ref(node[1], sheet)
            return v
        if k == "neg":
            x = self.num(self.ev(node[1], sheet))
            return x if isinstance(x, Err) else -x
        if k == "bin":
            return self.binop(node[1], self.scalar(self.ev(node[2], sheet)), self.scalar(self.ev(node[3], sheet)))
        if k == "fn":
            return self.call(node[1], node[2], sheet)
        raise ValueError(node)

    @staticmethod
    def scalar(v):
        return v[0] if isinstance(v, list) and v else (None if isinstance(v, list) else v)

    def binop(self, op, a, b):
        for x in (a, b):
            if isinstance(x, Err):
                return x
        if op == "&":
            return self.txt(a) + self.txt(b)
        if op in ("=", "<>", "<", ">", "<=", ">="):
            def rank(x):
                if x is None:
                    return None
                return 1 if isinstance(x, str) else (2 if isinstance(x, bool) else 0)
            ra, rb = rank(a), rank(b)
            if ra is None:
                a, ra = ("" if rb == 1 else (False if rb == 2 else 0.0)), (rb if rb is not None else 0)
            if rb is None:
                b, rb = ("" if ra == 1 else (False if ra == 2 else 0.0)), ra
            if ra != rb:
                c = (ra > rb) - (ra < rb)
            else:
                x, y = (a.lower(), b.lower()) if ra == 1 else (a, b)
                c = (x > y) - (x < y)
            return {"=": c == 0, "<>": c != 0, "<": c < 0, ">": c > 0, "<=": c <= 0, ">=": c >= 0}[op]
        x, y = self.num(a), self.num(b)
        for v in (x, y):
            if isinstance(v, Err):
                return v
        if op == "+":
            return x + y
        if op == "-":
            return x - y
        if op == "*":
            return x * y
        if op == "/":
            return DIV0 if y == 0 else x / y
        if op == "^":
            try:
                r = x ** y
                return NUM if isinstance(r, complex) else r
            except (OverflowError, ZeroDivisionError):
                return NUM

    def call(self, name, args, sheet):
        if name not in VERIFIED_FUNCS:
            self.problems.append("Univer 미검증 함수 %s — 시트에서 한 번 눈으로 확인 필요" % name)
        if name == "IF":
            c = self.truth(self.scalar(self.ev(args[0], sheet)))
            if isinstance(c, Err):
                return c
            if c:
                return self.ev(args[1], sheet) if len(args) > 1 else True
            return self.ev(args[2], sheet) if len(args) > 2 else False
        vals = [self.ev(a, sheet) for a in args]

        def flat():
            out = []
            for v in vals:
                out.extend(v if isinstance(v, list) else [v])
            return out
        for v in flat():
            if isinstance(v, Err) and name not in ("COUNT", "COUNTIF"):
                return v
        if name in ("OR", "AND"):
            bs = []
            for a, v in zip(args, vals):
                if isinstance(v, list):
                    bs += [bool(x) for x in v if isinstance(x, (bool, int, float))]
                else:
                    t = self.truth(v)
                    if isinstance(t, Err):
                        return t
                    bs.append(t)
            if not bs:
                return VALUE
            return any(bs) if name == "OR" else all(bs)
        if name == "COUNT":
            return float(len(self.nums(flat())))
        if name == "COUNTIF":
            crit = self.scalar(vals[1])
            rg = vals[0] if isinstance(vals[0], list) else [vals[0]]
            if isinstance(crit, str):
                return float(sum(1 for x in rg if isinstance(x, str) and x.lower() == crit.lower()))
            return float(sum(1 for x in rg if isinstance(x, (int, float)) and x == crit))
        if name == "AVERAGE":
            ns = self.nums(flat())
            return DIV0 if not ns else sum(ns) / len(ns)
        if name == "STDEV.S":
            ns = self.nums(flat())
            if len(ns) < 2:
                return DIV0
            m = sum(ns) / len(ns)
            return math.sqrt(sum((x - m) ** 2 for x in ns) / (len(ns) - 1))
        if name in ("MAX", "MIN"):
            ns = self.nums(flat())
            return 0.0 if not ns else (max(ns) if name == "MAX" else min(ns))
        if name in ("SLOPE", "INTERCEPT", "RSQ"):
            ys = vals[0] if isinstance(vals[0], list) else [vals[0]]
            xs = vals[1] if isinstance(vals[1], list) else [vals[1]]
            if len(xs) != len(ys):
                return Err("#N/A")
            pts = [(float(x), float(y)) for x, y in zip(xs, ys)
                   if isinstance(x, (int, float)) and isinstance(y, (int, float))
                   and not isinstance(x, bool) and not isinstance(y, bool)]
            n = len(pts)
            if n < 2:
                return DIV0
            mx, my = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
            sxx = sum((p[0] - mx) ** 2 for p in pts)
            sxy = sum((p[0] - mx) * (p[1] - my) for p in pts)
            syy = sum((p[1] - my) ** 2 for p in pts)
            if sxx == 0:
                return DIV0
            if name == "SLOPE":
                return sxy / sxx
            if name == "INTERCEPT":
                return my - sxy / sxx * mx
            return DIV0 if syy == 0 else sxy * sxy / (sxx * syy)
        x = self.num(self.scalar(vals[0])) if vals else VALUE
        if isinstance(x, Err):
            return x
        if name == "ABS":
            return abs(x)
        if name == "SQRT":
            return NUM if x < 0 else math.sqrt(x)
        if name == "LN":
            return NUM if x <= 0 else math.log(x)
        if name == "EXP":
            return math.exp(x)
        if name == "ROUND":
            d = int(self.num(self.scalar(vals[1])))
            return float(round(x + (1e-12 if x >= 0 else -1e-12), d))
        self.problems.append("평가기 미구현 함수 %s" % name)
        return NAME

    def run(self):
        """전 수식 평가 → (수식 수, 오류 셀 목록)."""
        errs, n = [], 0
        for name, sh in self.sheets.items():
            for (r, c), cell in sorted(sh["cells"].items()):
                if "f" in cell:
                    n += 1
                    v = self.cell(name, r, c)
                    if isinstance(v, Err):
                        errs.append("%s!%s%d = %s   ← %s" % (name, cl(c), r + 1, v, cell["f"][:90]))
        return n, errs

    def get(self, ref):
        sn, addr = ref.rsplit("!", 1)
        r, c = rc(addr)
        return self.cell(sn, r, c)


def check(path, expect=None, tol=5e-4, show=()):
    """수식 전부 평가. expect = {'시트!A1': 값} 이면 대조(숫자는 상대오차 tol). 실패 수 반환."""
    b = Book(path)
    n, errs = b.run()
    probs = sorted(set(b.problems))
    fail = 0
    print("[check] %s — 수식 %d개 · 오류 셀 %d · 경고 %d" % (path, n, len(errs), len(probs)))
    for e in errs[:30]:
        print("  ERR ", e)
    for p in probs[:30]:
        print("  WARN", p)
    fail += len(errs) + sum(1 for p in probs if not p.startswith("Univer 미검증"))
    mism = 0
    for ref, want in (expect or {}).items():
        got = b.get(ref)
        ok = (isinstance(want, str) and got == want) or (
            isinstance(want, (int, float)) and isinstance(got, (int, float)) and not isinstance(got, bool)
            and abs(got - want) <= tol * max(1.0, abs(want)))
        if not ok:
            mism += 1
            print("  MISMATCH %s: 기대 %r, 계산 %r" % (ref, want, got))
    if expect:
        print("  기대값 대조 %d건 · 불일치 %d" % (len(expect), mism))
    fail += mism
    for ref in show:
        print("  %s = %r" % (ref, b.get(ref)))
    return fail


def api():
    """스펙 작성에 필요한 공개 API 요약 — 전문(약 2.8만 자)을 읽지 않게 한다. 코드에서 바로 뽑아 어긋날 일이 없다."""
    import ast, inspect
    src = open(__file__, encoding="utf-8").read()
    tree = ast.parse(src)
    skip = {"tokenize", "Parser", "Book", "Err", "api", "smap"}   # 수식 평가기 내부
    out = ["# labsheet API (python labsheet.py api)", "",
           "스타일 S[...]: " + " ".join(S), "판정 문자열: " + " · ".join(k for k, _, _ in VERDICT_COLORS),
           "수식에 쓸 수 있는 함수(VERIFIED_FUNCS): " + " ".join(sorted(VERIFIED_FUNCS)),
           "상수: FILL_IN FILL_CALC LEGEND LEGEND_MODES LEGEND_MATCH MODE_HEAD VERDICT_COLORS · 전역 wb = WB()", ""]
    def sig(fn):
        a = ast.unparse(fn.args)
        a = a[6:] if a.startswith("self, ") else ("" if a == "self" else a)
        doc = ast.get_docstring(fn)
        return "%s(%s)%s" % (fn.name, a, ("  — " + doc.splitlines()[0]) if doc else "")
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name not in skip and not node.name.startswith("_"):
            out.append("def " + sig(node))
        elif isinstance(node, ast.ClassDef) and node.name not in skip:
            out.append("class %s:" % node.name)
            for f in node.body:
                if isinstance(f, ast.FunctionDef) and (not f.name.startswith("_") or f.name == "__init__"):
                    out.append("    " + sig(f))
    print("\n".join(out))


def smap(path):
    """예제 스펙의 구간 지도 — `# ──` 구간 머리·최상위 def·main 의 줄 범위. 필요한 구간만 offset/limit 로 읽는다."""
    lines = open(path, encoding="utf-8").read().splitlines()
    marks = [(i + 1, l.strip("# ─").strip() or l) for i, l in enumerate(lines)
             if l.startswith("# ──") or l.startswith("def ") or l.startswith("if __name__")]
    print("# %s — %d줄" % (path, len(lines)))
    for k, (ln, title) in enumerate(marks):
        end = marks[k + 1][0] - 1 if k + 1 < len(marks) else len(lines)
        print("%5d–%-5d %s" % (ln, end, title[:80]))


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "api":
        api(); sys.exit(0)
    if len(sys.argv) >= 3 and sys.argv[1] == "map":
        smap(sys.argv[2]); sys.exit(0)
    if len(sys.argv) >= 3 and sys.argv[1] == "check":
        show = []
        if "--show" in sys.argv:
            show = sys.argv[sys.argv.index("--show") + 1].split(",")
        sys.exit(1 if check(sys.argv[2], show=show) else 0)
    print(__doc__)
