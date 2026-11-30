"""SymPy 검산 한 길 — grade(채점)와 노트 대화(탭 곁창)가 함께 쓴다(두 벌 금지 · 11-21).

식은 글로 받아 파서로만 읽는다(임의 코드 실행 없음): 허용 글자 밖·밑줄 둘(__)·속성 접근(.이름)은 거절.
사용(결과는 사람이 읽는 한 줄):
  py -3 symcheck.py eq   "<식1>" "<식2>"          같은가(차이를 간단히 한 값 · 행렬도 됨)
  py -3 symcheck.py simp "<식>"                   간단히
  py -3 symcheck.py solve "<식 = 식>" [변수…]      풀기
  py -3 symcheck.py num  "<식>"                   수치
  py -3 symcheck.py rank|null|col|rref|det|inv|eig "<행렬 [[1,2],[3,4]]>"
  py -3 symcheck.py --selftest
식 꼴: ^ = 거듭제곱 · 2x = 2*x(곱 생략 됨) · sqrt sin cos exp log pi I E oo · 행렬 = [[..],[..]].
"""
import re
import sys

import sympy as sp
from sympy.parsing.sympy_parser import (convert_xor, function_exponentiation, implicit_application, implicit_multiplication,
                                        parse_expr, standard_transformations)

OK_CHARS = re.compile(r"^[A-Za-z0-9_\s+\-*/^().,=\[\]]*$")
ALLOWED = ("sqrt sin cos tan cot sec csc asin acos atan sinh cosh tanh exp log ln pi E I oo Abs factorial binomial "
           "Matrix diff integrate limit summation Sum Integral Derivative re im conjugate floor ceiling Rational sign").split()
# 글자 쪼개기(split_symbols)는 뺀다 — z1·x0 같은 아래 첨자 이름이 z*1 로 쪼개지지 않게
TR = standard_transformations + (implicit_multiplication, implicit_application, function_exponentiation, convert_xor)


class Bad(Exception):
    pass


def _g():
    g = {n: getattr(sp, n) for n in ALLOWED if hasattr(sp, n)}
    g["ln"] = sp.log
    for n in ("Symbol", "Integer", "Float", "Rational", "Function", "Matrix", "Number"):
        g[n] = getattr(sp, n)
    g["__builtins__"] = {}
    return g


def parse(s):
    s = s.strip()
    if not s or len(s) > 2000 or not OK_CHARS.match(s) or "__" in s or re.search(r"[A-Za-z_)\]]\s*\.", s):
        raise Bad(f"읽을 수 없는 식: {s[:80]}")
    if s.startswith("["):
        s = f"Matrix({s})"
    try:
        return parse_expr(s, global_dict=_g(), local_dict={}, transformations=TR)
    except Exception as e:  # noqa: BLE001 — 파서 오류는 한 줄로
        raise Bad(f"식 오류: {type(e).__name__}: {str(e)[:80]}")


def show(x):
    if isinstance(x, sp.MatrixBase):
        return "[" + ", ".join("[" + ", ".join(str(v) for v in row) + "]" for row in x.tolist()) + "]"
    if isinstance(x, (list, tuple)):
        return "[" + ", ".join(show(v) for v in x) + "]"
    return str(x).replace("**", "^")


def run(cmd, args):
    if cmd == "eq":
        a, b = parse(args[0]), parse(args[1])
        d = sp.simplify(a - b)
        same = d.is_zero_matrix if isinstance(d, sp.MatrixBase) else d == 0
        return f"같음 ({show(a)} = {show(b)})" if same else f"다름 — 차이 = {show(d)}"
    if cmd == "simp":
        return show(sp.simplify(parse(args[0])))
    if cmd == "num":
        return show(sp.N(parse(args[0]), 8))
    if cmd == "solve":
        eq = args[0]
        if eq.count("=") == 1:
            l, r = eq.split("=")
            e = parse(l) - parse(r)
        else:
            e = parse(eq)
        vs = [sp.Symbol(v) for v in args[1:]] or sorted(e.free_symbols, key=str)
        return show(sp.solve(e, *vs, dict=True))
    M = parse(args[0])
    if not isinstance(M, sp.MatrixBase):
        raise Bad("행렬이 아님")
    if cmd == "rank":
        return str(M.rank())
    if cmd == "null":
        n = M.nullspace()
        return "{0} (영벡터만)" if not n else "span" + show([list(v) for v in n])
    if cmd == "col":
        return "span" + show([list(v) for v in M.columnspace()])
    if cmd == "rref":
        r, piv = M.rref()
        return f"{show(r)} · 피벗 열 {list(piv)}"
    if cmd == "det":
        return show(sp.simplify(M.det()))
    if cmd == "inv":
        return show(M.inv())
    if cmd == "eig":
        return show({k: v for k, v in M.eigenvals().items()})
    raise Bad(f"모르는 명령: {cmd}")


def _selftest():
    t = [(("eq", "(x+1)^2", "x^2+2x+1"), "같음"), (("eq", "2(z1+z2)", "2z1-2z2"), "다름"), (("null", "[[1,2],[2,4]]"), "span"),
         (("null", "[[1,0],[0,1]]"), "영벡터만"), (("rank", "[[1,2],[2,4]]"), "1"), (("solve", "x^2=4", "x"), "-2"),
         (("simp", "open(1)"), "open")]  # 내장 함수는 없다 — 그냥 기호 open 으로 읽힘
    bad = ["__import__('os')", "x.func", "a;b", "x.__class__"]
    ok = 0
    for (c, *a), want in t:
        got = run(c, a)
        ok += want in got
        print(("✓" if want in got else "✗"), c, a, "→", got)
    for b in bad:
        try:
            r = run("simp", [b])
            print("✗ 막아야 함", b, "→", r)
        except Bad:
            ok += 1
            print("✓ 막음", b)
        except Exception as e:  # noqa: BLE001
            print("✗ 다른 오류", b, e)
    n = len(t) + len(bad)
    print(f"{ok}/{n}")
    return 0 if ok == n else 1


def main():
    a = sys.argv[1:]
    if a[:1] == ["--selftest"]:
        return _selftest()
    if len(a) < 2:
        print(__doc__)
        return 2
    try:
        print(run(a[0], a[1:]))
        return 0
    except Bad as e:
        print("검산 못 함 — " + str(e))
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"검산 못 함 — {type(e).__name__}: {str(e)[:120]}")
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
