# -*- coding: utf-8 -*-
"""볼트 경로 → 누르면 그 파일이 옵시디언에서 열리는 링크(11-20 사용자 «대화창에서 볼트로 바로 가는 링크 · 컴퓨터·모바일 둘 다»).

꼴:
  web = https://<PC>.ts.net/open?file=<볼트 경로>   기본 · Claude 앱(폰·PC)이 누를 수 있는 꼴 · 서버 /open 쪽이 누른 기기의 옵시디언으로 넘김
        (폰 = obsidian://brain-server · PC = obsidian://open) · tailnet 안 기기만 열림 · 서버(mobility)가 꺼져 있으면 안 열림
  any = obsidian://brain-server?file=<볼트 경로>    폰 brain-server 0.7.6~ · PC brain-base 0.49.24~ — 옵시디언 안(볼트클로드·노트)에서 쓰는 꼴
  pc  = obsidian://open?vault=<볼트 이름>&file=<경로>  옵시디언 기본 주소 · PC 만
  Claude 앱은 obsidian:// 링크를 누를 수 없게 그린다(11-20 폰 잼) — 대화 답에는 web 꼴을 단다.

  py -3 3_시스템/vaultlink.py <경로> [<경로> …]             # 마크다운 링크 한 줄씩(기본 web)
  py -3 3_시스템/vaultlink.py <경로> --form web|any|pc --url  # 주소만
경로는 볼트 상대 · 절대 경로(C:\\Claude_Brain\\…)·역슬래시·«.md» 생략도 받는다. 볼트에 없으면 오류 줄(종료 코드 1).
web 꼴의 앞(https://<PC>.ts.net)은 Tailscale 이 아는 이 PC 이름 — 처음 한 번 재서 _index/server/base.txt 에 둔다(모르면 any 꼴로 대신 · 오류 줄).
"""
import argparse
import os
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
VAULT = os.path.dirname(HERE)
NAME = os.path.basename(VAULT)
BASE_FILE = os.path.join(HERE, '_index', 'server', 'base.txt')


def rel(p):
    """볼트 상대 경로(앞뒤 따옴표·역슬래시·절대 경로·«.md» 생략 정리) — 없으면 None"""
    s = p.strip().strip('"\'`').replace('\\', '/')
    root = VAULT.replace('\\', '/')
    if s.lower().startswith(root.lower() + '/'):
        s = s[len(root) + 1:]
    if s.startswith('./'):
        s = s[2:]
    s = s.lstrip('/').rstrip('/')
    for c in (s, s + '.md'):
        if c and os.path.exists(os.path.join(VAULT, c)):
            return c
    return None


def base():
    """https://<PC>.ts.net — 둔 값 → 없으면 mobility pair.base_url() 로 재서 둔다 · 모르면 None"""
    try:
        with open(BASE_FILE, encoding='utf-8') as f:
            b = f.read().strip()
        if b.startswith('https://'):
            return b
    except OSError:
        pass
    sys.path.insert(0, os.path.join(VAULT, '.claude', 'skills', 'mobility', 'scripts'))
    try:
        import pair
        b = pair.base_url()
    except Exception:  # noqa: BLE001 — mobility 없음(모듈 안 깜) · Tailscale 없음 → any 꼴
        return None
    if b:
        os.makedirs(os.path.dirname(BASE_FILE), exist_ok=True)
        with open(BASE_FILE, 'w', encoding='utf-8') as f:
            f.write(b + '\n')
    return b


def url(path, form='web'):
    q = urllib.parse.quote(path, safe='')
    if form == 'web':
        b = base()
        if b:
            return f"{b}/open?file={q}"
        print('web 꼴 앞(Tailscale 이름)을 모름 — any 꼴로 대신', file=sys.stderr)
    if form == 'pc':
        return f"obsidian://open?vault={urllib.parse.quote(NAME, safe='')}&file={q}"
    return f"obsidian://brain-server?file={q}"


def md(path, form='web'):
    name = os.path.basename(path)
    if name.endswith('.md'):
        name = name[:-3]
    return f"[{name}]({url(path, form)})"


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('paths', nargs='+')
    ap.add_argument('--form', choices=['web', 'any', 'pc'], default='web')
    ap.add_argument('--url', action='store_true')
    a = ap.parse_args(argv)
    bad = 0
    for p in a.paths:
        r = rel(p)
        if r is None:
            print(f"없음: {p}", file=sys.stderr)
            bad += 1
            continue
        print(url(r, a.form) if a.url else md(r, a.form))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
