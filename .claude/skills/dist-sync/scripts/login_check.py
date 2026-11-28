"""기본 세팅 «Claude 로그인» 줄의 확인(external.json) — 볼트 폴더 신뢰 + 구독 로그인 둘 다 됐나. 종료 0 = 둘 다 됨 · 1 = 하나라도 안 됨.

신뢰 = ~/.claude.json projects[<볼트 경로>].hasTrustDialogAccepted(역슬래시·빗금 두 꼴) — 볼트 폴더에서 claude 를 켜 «Yes, I trust this folder» 를 고르면 적힌다.
로그인 = `claude auth status --json` 의 loggedIn(모델 호출 0 · 1초 안). 실행 파일은 claude_bin.newest()(PATH 가 옵시디언에 아직 안 들어와도 찾음).
읽기만 한다(상태 파일·설정을 안 씀). 어느 쪽이 안 됐는지 한 줄을 낸다.

사용:  py -3 .claude/skills/dist-sync/scripts/login_check.py [--vault <볼트>]
"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
VAULT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))


def trusted(vault):
    f = os.path.join(os.path.expanduser("~"), ".claude.json")
    try:
        with open(f, encoding="utf-8") as fh:
            projects = json.load(fh).get("projects") or {}
    except (OSError, ValueError):
        return False
    for k in {vault, vault.replace("\\", "/")}:
        v = projects.get(k)
        if isinstance(v, dict) and v.get("hasTrustDialogAccepted"):
            return True
    return False


def logged_in(vault):
    sys.path.insert(0, os.path.join(vault, "3_시스템"))
    try:
        import claude_bin
        exe = claude_bin.newest()
        flags = claude_bin.NO_WINDOW
    except Exception:
        exe, flags = "claude", getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = subprocess.run([exe, "auth", "status", "--json"], capture_output=True, text=True, encoding="utf-8", timeout=30, creationflags=flags)
        return bool(json.loads(r.stdout or "{}").get("loggedIn"))
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    vault = os.path.abspath(sys.argv[sys.argv.index("--vault") + 1]) if "--vault" in sys.argv else os.getcwd()
    t, l = trusted(vault), logged_in(vault)
    print("신뢰 %s · 로그인 %s" % ("됨" if t else "안 됨", "됨" if l else "안 됨"))
    sys.exit(0 if t and l else 1)


if __name__ == "__main__":
    main()
