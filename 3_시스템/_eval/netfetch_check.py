"""netfetch 시험 — 인증서 실패(새 윈도 흉내) → 윈도 루트 받기 → 새 SSL 문맥으로 한 번 더 · 다른 실패는 그대로 올림 · 같은 호스트는 한 번만.
가짜 urlopen 으로 흉내(네트워크 0) + (윈도면) 진짜 warm_roots 한 번이 창 없이 끝나는지(사설 주소 · 바깥으로 안 나감).
    py -3 3_시스템/_eval/netfetch_check.py
"""
import os
import ssl
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import netfetch as N  # noqa: E402

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8")
fails = []


def ok(name, c, got=""):
    print(("통과 " if c else "실패 ") + name + ("" if c else " — %s" % (got,)))
    c or fails.append(name)


real_open, real_warm = urllib.request.urlopen, N.warm_roots
calls = []


def fake_open(req, timeout=None, context=None):
    calls.append(context)
    if len(calls) == 1:
        raise urllib.error.URLError(ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] unable to get local issuer certificate"))
    return "열림"


urllib.request.urlopen = fake_open
warmed = []
N.warm_roots = lambda url, timeout=20: warmed.append(url) or True
r = N.urlopen("https://example.org/a", timeout=5)
ok("인증서 실패 → 윈도 받기 한 번 → 다시 시도 = 열림", r == "열림" and warmed == ["https://example.org/a"] and len(calls) == 2, (r, warmed, len(calls)))
ok("다시 시도 = SSL 문맥을 새로 만듦", calls[0] is None and isinstance(calls[1], ssl.SSLContext), calls)
calls.clear(); warmed.clear()


def fake_other(req, timeout=None, context=None):
    raise urllib.error.URLError(ConnectionRefusedError("거절"))


urllib.request.urlopen = fake_other
try:
    N.urlopen("https://example.org/b", timeout=5)
    ok("인증서 아닌 실패 = 그대로 올림(받기 안 함)", False, "안 올림")
except urllib.error.URLError:
    ok("인증서 아닌 실패 = 그대로 올림(받기 안 함)", warmed == [], warmed)
urllib.request.urlopen = fake_open
calls.clear()
N.warm_roots = lambda url, timeout=20: False   # 이미 받아 봤음·윈도 아님
try:
    N.urlopen("https://example.org/c", timeout=5)
    ok("받기를 못 하면 처음 오류를 그대로", False, "안 올림")
except urllib.error.URLError as e:
    ok("받기를 못 하면 처음 오류를 그대로", N.cert_failed(e) and len(calls) == 1, (e, len(calls)))
calls.clear()
N._warmed.add("example.org")   # 같은 일의 앞 받기(robots.txt)가 이미 받아 봄
r = N.urlopen("https://example.org/d", timeout=5)
ok("이미 받아 본 호스트 = PowerShell 없이 새 문맥으로 다시 시도", r == "열림" and len(calls) == 2, len(calls))
N._warmed.discard("example.org")
urllib.request.urlopen, N.warm_roots = real_open, real_warm
ok("주소 꼴 거름: http·이상한 호스트는 안 받음", not N.warm_roots("http://example.org/") and not N.warm_roots("https://a b'c/"))
if sys.platform == "win32":
    t0 = time.time()
    did = N.warm_roots("https://127.0.0.1:9/", timeout=5)   # 닫힌 내 문 — 바깥으로 안 나감 · PowerShell 이 창 없이 돌고 끝나는지
    dt = time.time() - t0
    ok("진짜 받기 한 번: 창 없는 PowerShell 이 한도 안에 끝남", did and dt < 20, "%.1f초" % dt)
    ok("같은 호스트는 한 번만", N.warm_roots("https://127.0.0.1:9/x", timeout=5) is False)
print("실패 %d" % len(fails) if fails else "전부 통과")
sys.exit(1 if fails else 0)
