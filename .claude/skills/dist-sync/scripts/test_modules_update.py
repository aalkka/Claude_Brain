#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""modules_update.py 시험 — 임시 폴더의 가짜 모듈 저장소(진짜 원격·진짜 모듈 안 씀).

  py -3 test_modules_update.py        끝 코드 0 = 다 통과

M1 새 판 = «빨리 감기» · 판 0.1 → 0.2
M2 apply = 머리가 원격으로 · after_update 차례대로(run 둘 순서) · «사람 몫» 줄 · git 밖 개인 파일 그대로
M3 앞섬(로컬 커밋) = 멈춤 · 머리 그대로 · after_update 안 돎
M4 고친 추적 파일 = 멈춤 · 고친 글 그대로
M5 ZIP(받을 곳 앎) = 안내 줄만 · after_update 안 돎 · 로컬(받을 곳 모름) = 건너뜀
M6 --yes 없으면 아무것도 안 함
M7 after <모듈> --yes = after_update 만
M4 고친 파일 이름이 잘리지 않음(첫 줄 앞 칸 strip 사고)
M8 옛 판에 없던 after_update = 받은 뒤 새 판의 단계가 돎(mobility 0.4.7 → 0.4.8 꼴)
M9 옛 판·새 판 단계가 다르면 새 판 것만
M10 module.json 깨짐 = 조용히 빼지 않고 «멈춤» 줄
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import modules_update as mu  # noqa: E402

MAIL = "t" + chr(64) + "example.invalid"   # 시험 커밋 작성자(가짜 · 글자 그대로 쓰면 개인 값 꼴에 걸림)
res = []


def ok(name, cond, detail=""):
    res.append(bool(cond))
    print(("통과 " if cond else "실패 ") + name + ("" if cond else "  " + str(detail)[:500]))


def g(d, *a):
    r = subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError("git %s: %s" % (a, r.stderr))
    return r.stdout.strip()


def run(argv, mods):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = mu.main(argv, mods=mods)
    return code, buf.getvalue()


def write(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


def module_json(marker):
    step = lambda tag: ["{py}", "-c", "import sys;open(sys.argv[1],'a',encoding='utf-8').write(sys.argv[2])", marker, tag]
    return json.dumps({"schema": 1, "contributes": {"after_update": [
        {"name": "하나", "run": step("1")}, {"name": "사람 일", "사람": "폰 옵시디언 두 번 다시 켜기"}, {"name": "둘", "run": step("2")}]}}, ensure_ascii=False)


def ident(d):
    g(d, "config", "user.email", MAIL)
    g(d, "config", "user.name", "t")


def main():
    tmp = tempfile.mkdtemp(prefix="modupd-")
    vault = os.path.join(tmp, "vault")
    skills = os.path.join(vault, ".claude", "skills")
    os.makedirs(skills)
    marker = os.path.join(tmp, "after.txt")
    bare, author = os.path.join(tmp, "remote.git"), os.path.join(tmp, "author")
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", bare], check=True)
    subprocess.run(["git", "clone", "-q", bare, author], check=True, capture_output=True)
    ident(author)
    write(os.path.join(author, "module.json"), module_json(marker))
    write(os.path.join(author, ".claude-plugin", "plugin.json"), '{"version": "0.1.0"}')
    write(os.path.join(author, "scripts", "a.py"), "print(1)\n")
    write(os.path.join(author, ".git" + "ignore"),  # 가짜 모듈 저장소의 무시 목록(이름 조립 = 볼트 코어 파일 참조로 안 읽히게)
 "personal/\n*.local.json\n")
    g(author, "add", "-A"); g(author, "commit", "-qm", "0.1"); g(author, "push", "-q", "origin", "main")
    fake = os.path.join(skills, "fakemod")
    subprocess.run(["git", "clone", "-q", bare, fake], check=True, capture_output=True)
    ident(fake)
    write(os.path.join(fake, "personal", "keys.json"), '{"내 값": 1}')
    write(os.path.join(fake, "my.local.json"), '{"설정": 2}')
    write(os.path.join(author, ".claude-plugin", "plugin.json"), '{"version": "0.2.0"}')
    write(os.path.join(author, "scripts", "a.py"), "print(2)\n")
    g(author, "commit", "-qam", "0.2"); g(author, "push", "-q", "origin", "main")
    new_head = g(author, "rev-parse", "--short", "HEAD")

    def mods():
        return [{"id": "fakemod", "dir": fake, "json": json.load(open(os.path.join(fake, "module.json"), encoding="utf-8"))}]

    old = g(fake, "rev-parse", "--short", "HEAD")
    code, out = run(["--vault", vault, "apply"], mods())
    ok("M6 --yes 없으면 안 함", code == 2 and g(fake, "rev-parse", "--short", "HEAD") == old and not os.path.exists(marker), out)
    code, out = run(["--vault", vault, "scan"], mods())
    ok("M1 새 판 = 빨리 감기 · 0.1.0 → 0.2.0", code == 0 and "빨리 감기" in out and "0.1.0 → 0.2.0" in out, out)
    code, out = run(["--vault", vault, "apply", "--yes"], mods())
    mk = open(marker, encoding="utf-8").read() if os.path.exists(marker) else ""
    ok("M2 apply = 머리 원격으로 · after 차례(1→2) · 사람 몫 · 개인 파일 그대로", code == 0 and g(fake, "rev-parse", "--short", "HEAD") == new_head and mk == "12"
       and "사람 몫" in out and "폰 옵시디언 두 번" in out and open(os.path.join(fake, "personal", "keys.json"), encoding="utf-8").read() == '{"내 값": 1}'
       and os.path.isfile(os.path.join(fake, "my.local.json")) and open(os.path.join(fake, "scripts", "a.py"), encoding="utf-8").read() == "print(2)\n", (code, mk, out))
    os.remove(marker)
    write(os.path.join(fake, "scripts", "mine.py"), "x=1\n"); g(fake, "add", "scripts/mine.py"); g(fake, "commit", "-qm", "로컬")
    write(os.path.join(author, ".claude-plugin", "plugin.json"), '{"version": "0.3.0"}'); g(author, "commit", "-qam", "0.3"); g(author, "push", "-q", "origin", "main")
    h = g(fake, "rev-parse", "HEAD")
    code, out = run(["--vault", vault, "apply", "--yes"], mods())
    ok("M3 앞섬 = 멈춤 · 머리 그대로 · after 안 돎", code == 1 and "앞섬" in out and g(fake, "rev-parse", "HEAD") == h and not os.path.exists(marker), out)
    g(fake, "reset", "-q", "--hard", "HEAD~1")   # 시험 사본 되돌림(임시 폴더)
    write(os.path.join(fake, "scripts", "a.py"), "print('손으로 고침')\n")
    h = g(fake, "rev-parse", "HEAD")
    code, out = run(["--vault", vault, "apply", "--yes"], mods())
    ok("M4 고친 파일 = 멈춤 · 이름 그대로 · 고친 글 그대로", code == 1 and "고친" in out and "scripts/a.py" in out and g(fake, "rev-parse", "HEAD") == h and "손으로 고침" in open(os.path.join(fake, "scripts", "a.py"), encoding="utf-8").read() and not os.path.exists(marker), out)
    src_id = next(iter((json.load(open(os.path.join(mu.MOD, "report.json"), encoding="utf-8")).get("갈래") or {"x": 0})))
    zdir, ldir = os.path.join(skills, src_id), os.path.join(skills, "handmade")
    for d in (zdir, ldir):
        write(os.path.join(d, "module.json"), module_json(marker))
    zm = [{"id": src_id, "dir": zdir, "json": json.load(open(os.path.join(zdir, "module.json"), encoding="utf-8"))},
          {"id": "handmade", "dir": ldir, "json": json.load(open(os.path.join(ldir, "module.json"), encoding="utf-8"))}]
    code, out = run(["--vault", vault, "apply", "--yes"], zm)
    ok("M5 ZIP = 안내만 · 로컬 = 건너뜀 · after 안 돎", "안내" in out and "받을 곳 = http" in out and "건너뜀" in out and not os.path.exists(marker), out)
    code, out = run(["--vault", vault, "after", src_id, "--yes"], zm)
    mk = open(marker, encoding="utf-8").read() if os.path.exists(marker) else ""
    ok("M7 after = after_update 만", code == 0 and mk == "12" and "사람 몫" in out, (code, mk, out))

    # M8·M9 after_update 는 받은 뒤 새 판 module.json 의 것(11-30 격리 E2E: 옛 json 으로 돌아 새 단계 0·옛 단계만 돎)
    m8 = os.path.join(tmp, "m8.txt")

    def step8(tag):
        return {"name": "표시 " + tag, "run": ["{py}", "-c", "import sys;open(sys.argv[1],'a',encoding='utf-8').write(sys.argv[2])", m8, tag]}

    bare2, author2 = os.path.join(tmp, "remote2.git"), os.path.join(tmp, "author2")
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", bare2], check=True)
    subprocess.run(["git", "clone", "-q", bare2, author2], check=True, capture_output=True)
    ident(author2)
    write(os.path.join(author2, "module.json"), json.dumps({"schema": 1}))
    write(os.path.join(author2, ".claude-plugin", "plugin.json"), '{"version": "1.0.0"}')
    g(author2, "add", "-A"); g(author2, "commit", "-qm", "1.0"); g(author2, "push", "-q", "origin", "main")
    fake2 = os.path.join(skills, "fakemod2")
    subprocess.run(["git", "clone", "-q", bare2, fake2], check=True, capture_output=True)

    def push2(ver, steps):
        write(os.path.join(author2, "module.json"), json.dumps({"schema": 1, "contributes": {"after_update": steps}}, ensure_ascii=False))
        write(os.path.join(author2, ".claude-plugin", "plugin.json"), '{"version": "%s"}' % ver)
        g(author2, "commit", "-qam", ver); g(author2, "push", "-q", "origin", "main")

    def mods2():
        return [{"id": "fakemod2", "dir": fake2, "json": json.load(open(os.path.join(fake2, "module.json"), encoding="utf-8"))}]

    def read8():
        return open(m8, encoding="utf-8").read() if os.path.exists(m8) else ""

    push2("1.1.0", [step8("A")])
    code, out = run(["--vault", vault, "apply", "--yes"], mods2())
    mk = read8()
    ok("M8 옛 판에 없던 after_update = 새 판 단계가 돎", code == 0 and mk == "A", (code, mk, out))
    if os.path.exists(m8):
        os.remove(m8)
    push2("1.2.0", [step8("B")])
    code, out = run(["--vault", vault, "apply", "--yes"], mods2())
    mk = read8()
    ok("M9 옛 판 단계 말고 새 판 단계만", code == 0 and mk == "B", (code, mk, out))
    code, out = run(["--vault", vault, "scan", "--no-fetch"], [{"id": "broken", "dir": os.path.join(skills, "broken"), "json": None}])
    ok("M10 module.json 깨짐 = 멈춤 줄(조용히 안 뺌)", code == 0 and "broken" in out and "멈춤" in out and "module.json" in out, out)

    shutil.rmtree(tmp, ignore_errors=True)
    print("== %d/%d" % (sum(res), len(res)))
    return 0 if all(res) else 1


if __name__ == "__main__":
    sys.exit(main())
