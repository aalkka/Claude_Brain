"""ahead_check ⑥ 시험(py -3 test_ahead_check.py · 임시 폴더만 씀) — pub_merge(②)가 놓친 볼트 고침을 dist-check ① 이 잡아 앞섬으로 막는가(심은 꼴 = 열두째 ingest.py 짝 PDF)."""
import importlib.util, io, os, subprocess, sys, tempfile, time, contextlib

S = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("ahead", os.path.join(S, "ahead_check.py"))
ah = importlib.util.module_from_spec(spec); spec.loader.exec_module(ah)

REL = ".claude/skills/fake/ingest.py"
ok = 0; n = 0
def t(name, cond):
    global ok, n
    n += 1; ok += bool(cond); print(("통과 " if cond else "실패 ") + name)

with tempfile.TemporaryDirectory() as d:
    A, B = os.path.join(d, "vault"), os.path.join(d, "cand")
    for r in (A, B):
        os.makedirs(os.path.join(r, *REL.split("/")[:-1]))
        subprocess.run(["git", "init", "-q", r]); subprocess.run(["git", "-C", r, "config", "core.autocrlf", "false"]); subprocess.run(["git", "-C", r, "config", "user.email", "t@t"]); subprocess.run(["git", "-C", r, "config", "user.name", "t"])
    open(os.path.join(B, *REL.split("/")), "w", newline="\n").write("def run():\n    return 1\n")
    subprocess.run(["git", "-C", B, "add", "-A"]); subprocess.run(["git", "-C", B, "commit", "-qm", "c"], env=dict(os.environ, GIT_COMMITTER_DATE="2026-11-01T00:00:00", GIT_AUTHOR_DATE="2026-11-01T00:00:00"))
    open(os.path.join(A, *REL.split("/")), "w", newline="\n").write("def run():\n    skip_pair_pdf()\n    return 1\n")
    subprocess.run(["git", "-C", A, "add", "-A"]); subprocess.run(["git", "-C", A, "commit", "-qm", "v"])
    ah.V = A
    ah.TABLE = os.path.join(d, "ahead.json")
    ah.SHA.clear()
    got = ah.c1(B)
    t("① 이 심은 고침을 잡음", any(k.startswith(REL + "@") for k, _ in got))
    # ② 가 놓친 꼴(pub_merge «손 고침만» → 줄 없음) 그대로 main 을 돌려 막는가
    ah.plugins = lambda dist, old: []
    ah.files = lambda dist, old: []
    sys.argv = ["ahead_check.py", "--dist", B]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = ah.main()
    out = buf.getvalue()
    t("② 가 비어도 종료 1(막음)", rc == 1)
    t("출력에 dist-check ① 줄", REL in out and "dist-check ①" in out)
    # 판정을 적으면 통과
    with contextlib.redirect_stdout(io.StringIO()):
        ah.mark(REL, "실음", "시험")
        rc2 = ah.main()
    t("판정 적은 뒤 종료 0", rc2 == 0)
    # 같은 내용이면 ① 은 안 잡음
    open(os.path.join(B, *REL.split("/")), "w", newline="\n").write(open(os.path.join(A, *REL.split("/"))).read())
    ah.SHA.clear()
    t("후보와 같으면 ① 0", not [k for k, _ in ah.c1(B) if k.startswith(REL)])
    # 겹침 합치기: ② 와 ⑥ 에 같은 경로 = 줄 하나
    m = ah.merge([(REL + "@aaa", "파일 · 합침")], [(REL + "@aaa", "파일 · dist-check ① 고침")])
    t("같은 경로는 한 줄로", len(m) == 1 and "① 도 잡음" in m[0][1])
    # ① 을 못 재면 막음
    ah.V = os.path.join(d, "없는곳")
    real = importlib.util.spec_from_file_location
    importlib.util.spec_from_file_location = lambda *a, **k: (_ for _ in ()).throw(OSError("심은 실패"))
    try:
        bad = ah.c1(B)
    finally:
        importlib.util.spec_from_file_location = real
    t("못 재면 «못 잼» 줄", bad and bad[0][0] == "dist-check:①")
print("%d/%d" % (ok, n))
sys.exit(0 if ok == n else 1)
