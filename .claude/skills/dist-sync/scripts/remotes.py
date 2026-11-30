# -*- coding: utf-8 -*-
"""볼트 원격 바로 세우기 — origin = 내 개인 저장소 · dist = 배포판(템플릿) 받기만(11-29 G116 보안).

왜: README 1단계대로 clone 하면 origin 이 공개 템플릿이다. 그대로 두면 자동 push·Claude 의 push 가 템플릿으로 간다
  (템플릿 주인 계정이면 실제로 올라간다). 그래서 설치 때 origin → dist 로 이름을 바꾸고 dist 의 push 주소를 막는다.
  받기(fetch)는 그대로라 업데이트는 된다. 마지막 그물 = pre-push 훅(원격 이름과 상관없이 템플릿 주소 push 거절).
템플릿 주소 = ../template.json «주소» ∪ dist 원격 주소.

  py -3 .claude/skills/dist-sync/scripts/remotes.py              지금 상태 한 줄(JSON) · 끝 코드 0 = 바름 · 1 = 고칠 것
  py -3 .claude/skills/dist-sync/scripts/remotes.py fix          origin 이 템플릿이면 dist 로 바꾸고 dist push 를 막음(여러 번 쳐도 같음)
  py -3 .claude/skills/dist-sync/scripts/remotes.py set-origin <개인 저장소 주소>
                                                                 fix 뒤 origin 을 그 주소로(템플릿 주소면 거절 · 끝 코드 2)
  --repo <폴더>  볼트가 아닌 저장소에 할 때(기본 = 이 대본의 볼트)
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VAULT = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
TEMPLATE_JSON = os.path.join(HERE, "..", "template.json")
NO_PUSH = "no-push://dist-is-fetch-only"
SCP = re.compile(r"^[\w.-]+" + "@" + r"([\w.-]+):(.*)$")   # scp 꼴(계정 골뱅이 호스트 쌍점 경로)


def norm(url):
    """주소 비교용 — 스킴·계정·.git·끝 / 를 떼고 소문자. scp 꼴과 https 꼴을 같게 본다. 로컬 경로는 절대 경로."""
    u = (url or "").strip()
    if not u:
        return ""
    if u.startswith("file://"):
        u = u[7:]
    m = SCP.match(u)
    if m and not re.match(r"^[a-z]:[\\/]", u, re.I):
        u = m.group(1) + "/" + m.group(2)
    elif re.match(r"^[a-z][a-z0-9+.-]*://", u, re.I):
        u = re.sub(r"^[a-z][a-z0-9+.-]*://", "", u, flags=re.I)
        u = re.sub(r"^[^@/]*@", "", u)                    # 계정 떼기
    else:
        u = os.path.abspath(u)
    u = u.replace("\\", "/").rstrip("/")
    if u.lower().endswith(".git"):
        u = u[:-4]
    return u.rstrip("/").lower()


def git(repo, *a):
    r = subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout.strip()


def conf(repo, key):
    rc, out = git(repo, "config", "--get", key)
    return out if rc == 0 else ""


def templates(repo):
    s = set()
    try:
        with open(TEMPLATE_JSON, encoding="utf-8") as f:
            s |= {norm(x) for x in json.load(f).get("주소", []) if x}
    except (OSError, ValueError):
        pass
    d = conf(repo, "remote.dist.url")
    if d:
        s.add(norm(d))
    s.discard("")
    return s


def state(repo):
    t = templates(repo)
    o, d, dp = conf(repo, "remote.origin.url"), conf(repo, "remote.dist.url"), conf(repo, "remote.dist.pushurl")
    o_tpl = bool(o) and norm(o) in t
    blocked = (not d) or dp == NO_PUSH
    return {"origin": o or None, "origin_is_template": o_tpl, "dist": d or None,
            "dist_push_blocked": blocked, "ok": (not o_tpl) and blocked}


def fix(repo):
    done = []
    s = state(repo)
    if s["origin_is_template"]:
        if s["dist"]:
            git(repo, "remote", "remove", "origin")
            done.append("origin(템플릿) 지움 — dist 가 이미 있음")
        else:
            rc, _ = git(repo, "remote", "rename", "origin", "dist")
            if rc:
                raise SystemExit("git remote rename origin dist 실패")
            done.append("origin → dist 이름 바꿈")
    if conf(repo, "remote.dist.url") and conf(repo, "remote.dist.pushurl") != NO_PUSH:
        git(repo, "remote", "set-url", "--push", "dist", NO_PUSH)
        done.append("dist push 막음(받기는 그대로)")
    return done


def main(argv):
    repo = VAULT
    if "--repo" in argv:
        i = argv.index("--repo")
        repo = os.path.abspath(argv[i + 1])
        del argv[i:i + 2]
    cmd = argv[0] if argv else "check"
    if cmd == "check":
        s = state(repo)
        print(json.dumps(s, ensure_ascii=False))
        return 0 if s["ok"] else 1
    if cmd == "fix":
        done = fix(repo)
        print(" · ".join(done) if done else "이미 바름")
        print(json.dumps(state(repo), ensure_ascii=False))
        return 0
    if cmd == "set-origin":
        if len(argv) < 2:
            print("주소가 없다: set-origin <개인 저장소 주소>", file=sys.stderr)
            return 2
        url = argv[1]
        if norm(url) in templates(repo):
            print("❌ 거절 — 그 주소는 배포판(템플릿) 저장소다. origin 은 내 비공개 개인 저장소 주소로 둔다(GitHub 에서 새 Private 저장소를 만들고 그 주소).", file=sys.stderr)
            return 2
        done = fix(repo)
        if conf(repo, "remote.origin.url"):
            git(repo, "remote", "set-url", "origin", url)
            done.append("origin 주소 바꿈")
        else:
            git(repo, "remote", "add", "origin", url)
            done.append("origin 더함")
        print(" · ".join(done))
        print(json.dumps(state(repo), ensure_ascii=False))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):   # 한국어 윈도(cp949) 파이프에서 «»·— 같은 글자로 죽지 않게(11-30)
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
