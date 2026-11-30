#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""바깥 HTTPS 받기 도우미 — urllib.request.urlopen 과 같게 쓰되, 새로 깐 윈도의 인증서 실패를 한 번 풀어 준다.

왜(11-30 Sandbox 재현): 윈도는 루트 인증서를 처음 쓸 때(브라우저·PowerShell 이 그 사이트에 붙을 때) 받아 오는데,
파이썬(OpenSSL)은 저장소에 이미 든 것만 읽는다 → 새 윈도에서 수집 추가·받기가 CERTIFICATE_VERIFY_FAILED 로 막혔다.
그래서 인증서 실패면 PowerShell 로 그 주소(사이트 뿌리)를 한 번 열어 윈도가 루트를 받게 한 뒤, SSL 문맥을 새로 만들어 한 번만 다시 시도한다.
새 의존 없음 · PowerShell 은 창 없이 · 한도를 넘기면 끄고 5초만 더 기다림 · 같은 호스트는 한 번만.

  import netfetch; netfetch.urlopen(req_or_url, timeout=30)
"""
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_warmed = set()
HOST = re.compile(r"^[A-Za-z0-9.\-]+(:\d{1,5})?$")


def cert_failed(e):
    """인증서 검증 실패인가(URLError 로 싸인 것 포함)."""
    r = getattr(e, "reason", e)
    return isinstance(r, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(r)


def warm_roots(url, timeout=20):
    """윈도에 그 사이트의 루트 인증서를 받게 한다(PowerShell Invoke-WebRequest HEAD · 창 없음). 해 봤으면 True · 윈도 아님·한 번 했음·주소 꼴 이상 = False."""
    if sys.platform != "win32":
        return False
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or not HOST.match(u.netloc or "") or u.netloc in _warmed:
        return False
    _warmed.add(u.netloc)
    origin = "https://%s/" % u.netloc
    cmd = ("[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072; "
           "try { Invoke-WebRequest -UseBasicParsing -Method Head -TimeoutSec %d -Uri '%s' | Out-Null } catch { }" % (timeout, origin))
    try:
        p = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NOWIN)
    except OSError:
        return False
    try:
        p.wait(timeout=timeout + 10)
    except subprocess.TimeoutExpired:
        p.kill()
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
    return True


def _note(msg):
    """다시 시도 기록 한 줄(stderr) — stdout(JSON 등)은 안 더럽힘 · cp949 콘솔·stderr 없음(pyw)에서도 안 죽음."""
    if sys.stderr is None:
        return
    try:
        print(msg, file=sys.stderr, flush=True)
    except Exception:
        try:
            sys.stderr.buffer.write(msg.encode(getattr(sys.stderr, "encoding", None) or "utf-8", "replace") + b"\n")
            sys.stderr.flush()
        except Exception:
            pass


def urlopen(req, timeout=30, context=None):
    """urllib.request.urlopen 과 같다 — 인증서 실패면 윈도 루트 받기(warm_roots) 뒤 새 SSL 문맥으로 한 번 더."""
    try:
        return urllib.request.urlopen(req, timeout=timeout, context=context)
    except (urllib.error.URLError, ssl.SSLError) as e:
        if not cert_failed(e):
            raise
        url = req.full_url if isinstance(req, urllib.request.Request) else str(req)
        # 이 호스트를 이미 받아 봤으면(같은 일의 앞 받기 · 예: robots.txt) PowerShell 없이 다시 시도만 — 윈도가 루트를 조금 늦게 넣는다(11-30 probe 잼)
        host = urllib.parse.urlsplit(url).netloc
        warmed = warm_roots(url)
        if not warmed and host not in _warmed:
            raise
        last = e
        for n, wait in enumerate((0, 1, 2, 4), 1):
            time.sleep(wait)
            try:
                r = urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context())
                _note("netfetch: %s 인증서 실패 → 루트 받기%s → 다시 %d 됨" % (host, "" if warmed else "(앞에서 함)", n))
                return r
            except (urllib.error.URLError, ssl.SSLError) as e2:
                if not cert_failed(e2):
                    _note("netfetch: %s 인증서 실패 → 루트 받기%s → 다시 %d 다른 오류" % (host, "" if warmed else "(앞에서 함)", n))
                    raise
                last = e2
        _note("netfetch: %s 인증서 실패 → 루트 받기%s → 다시 4 모두 실패" % (host, "" if warmed else "(앞에서 함)"))
        raise last


if __name__ == "__main__":
    # 손 확인: py -3 3_시스템/netfetch.py <https 주소> — 받은 상태·바이트 수 한 줄
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8")
    with urlopen(urllib.request.Request(sys.argv[1], headers={"User-Agent": "Mozilla/5.0 BrainNetfetch/0.1"}), timeout=30) as r:
        print(r.status, len(r.read()), "바이트")
