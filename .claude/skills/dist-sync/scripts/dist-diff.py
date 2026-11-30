#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dist-sync — 두 볼트의 코어 괴리를 층별로 진단하고 업데이트 계획을 낸다.

  py -3 dist-diff.py --a <원본볼트> --b <대상볼트> --mode update|publish [--out <파일>]
  py -3 dist-diff.py --a <배포판> --b <대상볼트> --apply-plugins      (승인 뒤에만)
  py -3 dist-diff.py --a <배포판> --b <대상볼트> --mode update --plan-out <계획.json>
      (P1 · 2026-10-29 볼트 개혁 R3) 계획만 쓴다 — 볼트 내용을 바꾸는 것은 배포판의 `3_시스템/fileops.py update`
      (옛 판은 휴지통 · 장부 · 묶음 하나로 되돌리기). 이 대본은 여전히 볼트 내용을 쓰지 않는다.
  py -3 dist-diff.py --build-known <배포판 worktree>
      (publish 때) 배포판 이력에서 판 해시 표를 만든다 — 안 고친 파일과 사용자가 고친·만든 파일을 가르는 근거.

**진단은 볼트 내용을 고치지 않는다.** 계획·합본은 `3_시스템/_index/dist-sync/` 에만 쓴다.
볼트 쓰기는 `--apply-plugins` 하나뿐이다(2026-10-23) — 배포 플러그인 폴더를 배포판과 같게 하고
배포판이 거둔 플러그인을 지운다. 있는 data.json(사용자 설정)은 건드리지 않는다.

층 분류 근거 → `외부뇌-dist-sync-모듈`(제작자 노트 · 배포판에 없음) · ADR-012.
module-forge 스캐폴드 보일러플레이트 ①~⑤는 실측 인시던트 대응이라 지우지 말 것.
"""
import sys, os, re, argparse, hashlib, fnmatch, datetime, json, shutil, filecmp, subprocess, difflib, tempfile

# ① stdout/stderr UTF-8 강제 — Windows 콘솔 기본 cp949 → 한글 출력 시 크래시.
#    (incident-2026-07-04-search-stdout-cp949 계열)
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

# ② 플러그인 루트 = 이 파일 기준 상대. ${CLAUDE_PLUGIN_ROOT}와 동형(이식성).
HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN_ROOT = os.path.abspath(os.path.join(HERE, ".."))
# 내용 층 자리는 역할로(볼트 개혁 R6 · 3_시스템/roles.json) — 시스템 문서 둘은 이름으로 찾는다(옮겨도 따라감)
sys.path.insert(0, os.path.abspath(os.path.join(PLUGIN_ROOT, "..", "..", "..", "3_시스템")))
import roles  # noqa: E402
_CONTENT = [p + "/*" for p in roles.group("content")]
_SYSDOCS = [roles.find_note("설계노트") or roles.path("notes", "설계노트.md"), roles.find_note("사용자설명서") or roles.path("notes", "사용자설명서.md")]
# 시스템 문서 둘(씨앗) — 업데이트가 판 해시 표로 가른다(11-30 «A»): 안 고친 판이면 새 판으로 · 고쳤으면 그대로 두고 알림 · 없으면 넣음.
# 자리는 볼트마다 다를 수 있어 이름으로 찾는다(roles.find_note) · 표에는 지식 칸 안 그 이름의 모든 자리를 올린다.
SYSDOC_NAMES = ("설계노트", "사용자설명서")

# ── 층 분류. 위에서부터 먼저 맞는 것을 쓴다 ───────────────────────────────
# 개인: 읽지도 않는다. 목록조차 만들지 않는다.
KNOWLEDGE = "2_지식"  # mf:allow-path  (뿌리의 씨앗·원본 목록만 보러 들어가는 칸)
PERSONAL = [
    "1_수집/*", *_CONTENT, "3_시스템/_index/*",  # mf:allow-path
    "3_시스템/door-app/door.cfg", "3_시스템/door-app/install-menu.log",  # mf:allow-path  — 받는 문 설치가 이 PC 값으로 쓰는 둘
    "3_시스템/door-app/*.exe", "3_시스템/door-app/*.dll", "3_시스템/door-app/*.msix", "3_시스템/door-app/*.part",  # mf:allow-path  — 구동부 실행 파일 = 릴리스 첨부(저장소 밖 · 11-26 사용자) · 해시 표 release.json 만 싣는다
    "3_시스템/_claude-memory/*", ".obsidian/*", ".git/*", "__pycache__/*",  # mf:allow-path
    "3_시스템/hooks/approve/used/*",  # mf:allow-path  — 폰 명령 승인 쓴 기록(git 밖 · 실행 기록) · 11-21 새 기록마다 ⑤ 에 뜸
    # DoD 검증(2026-09-12)이 잡은 결함 — settings.local.json 은 개인 권한 설정이고
    # gitignore 대상인데 `.claude/skills/*` 형제라 코어로 분류됐다. 적용 단계였다면 유출.
    ".claude/settings.local.json", "_변환본/*",  # mf:allow-path
    # 2026-10-23 — 작업 폴더(ADR-014 계열)·금고·글씨체 사전은 사용자 것. 금고 파일이 «미분류»로 리포트에 올라왔다.
    "0_작업/*", "3_시스템/vault/*", "3_시스템/handwriting/samples/*",  # mf:allow-path
    "3_시스템/handwriting/profile.md", "3_시스템/handwriting/samples.json",  # mf:allow-path
    # 2026-10-29 볼트 개혁(ADR-018) — 행위 장부에는 개인 경로·파일명·까닭이 든다. 장부 보기도 사용자 것.
    "3_시스템/ledger/*", "2_지식/장부.md",  # mf:allow-path
    # 2026-11-03 볼트 개혁 반영 — 개인 일정 · 옛 노트 자리 · 제작자 모듈(eye = 개인 프로젝트 · study-helper = 공개 저장소가 따로)
    # 학교 수집(LMS·공지 조리법·판정)·보고서 대본은 특정 학교·과제에 묶여 있다 · 행위는 optional 이라 없어도 고장이 아니다
    "2_지식/일정/*", "2_지식/notes/*", ".claude/skills/eye/*",  # mf:allow-path  (study-helper 는 11-30 본체 흡수 · ship.json «모듈 · study-helper» · 개인 수업 대본은 ack)
    "3_시스템/lms/*", "3_시스템/lms-*", "3_시스템/collect/*",  # mf:allow-path  (수집 엔진 web-collect·notice-filter 는 코어로 · 11-09)
    "3_시스템/sort/*",  # mf:allow-path  (분류 체계·태그 사전 = 사용자 것 · 빈 틀 = 3_시스템/sort-examples · 11-19)
    "3_시스템/collect-ext/ext-state.json", "3_시스템/collect-ext/known-*.json",  # mf:allow-path  (확장 폴더의 PC 파생물 · 출처 호스트·과목 번호 · .gitignore 와 같음 · S7 — 폴더째 실리는 collect-ext/ 안이라 ① 에 «새 파일»로 떴다)
    # 2026-11-09 — 배포판에 안 싣는 모듈(빅보스·로드맵·폰 연결 mobility) · 이 PC 의 값 · 그래프 색표 · LMS 예약·깨우기 시험
    ".claude/skills/bigboss/*", ".claude/skills/interactive_roadmap/*", "3_시스템/*.local.json", "3_시스템/graph_topics.json",  # mf:allow-path
    ".claude/skills/mobility/*",  # mf:allow-path  (폰 연결 모듈 · 11-16 — 폰 앱·폰 플러그인이 배포판에 없음)
    # 개인 층 대상(학교 LMS 대본·서버·lms-intake·로그인 조리법 mylms)·안 싣는 모듈(로드맵·study-helper)을 돌리는 시험 · 제작자 노트를 묻는 검색 골든셋
    "3_시스템/_eval/lms_*", "3_시스템/_eval/browser_cookie_report_check.py", "3_시스템/_eval/browser_report_file_check.py", "3_시스템/_eval/collect_ext_cookie_check.py", "3_시스템/_eval/collect_ext_popup_check.mjs",  # mf:allow-path  (S7 이름 바꿈 · 옛 lms_* — 진짜 조리법·학교 쿠키 이름에 기댐)
    "3_시스템/_eval/flow_rehearsal_check.py",  # mf:allow-path
    "3_시스템/_eval/r6_intake_check.py", "3_시스템/_eval/collect_desk_off_check.py", "3_시스템/_eval/roadmap_engine_check.py", "3_시스템/_eval/module_toggle_check.py",  # mf:allow-path
    "3_시스템/_eval/golden.jsonl", "3_시스템/_eval/golden-paraphrase.jsonl",  # mf:allow-path
]
# 이 볼트만의 대본 이름(일회성 보고서 생성기·이 PC 의 예약 대본 등)은 개인화 파트 personal/layer.json {"개인 층": [glob…]} 에 둔다 — 없으면 위 목록만.
_PL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "personal", "layer.json")
if os.path.exists(_PL):
    with open(_PL, encoding="utf-8") as _f:
        PERSONAL += [g for g in json.load(_f).get("개인 층", []) if isinstance(g, str)]

# 예외 — 개인 폴더 안이지만 제작자가 배포하는 것
PERSONAL_EXCEPT = list(_SYSDOCS)

# 씨앗: 머리말(제작자 규약) + 항목(사용자 데이터)이 한 파일에 섞여 있다.
SEED = [
    "2_지식/recent.md", "2_지식/open-loops.md", "2_지식/MOC.md",  # mf:allow-path
    "2_지식/profile.md", "3_시스템/config.json",  # mf:allow-path
    *_SYSDOCS,
    "2_지식/주제.md",  # mf:allow-path  (볼트 개혁 R6 — 머리말 = 규약 · JSON 블록 = 개인 주제)
    "2_지식/보존.md",  # mf:allow-path  (볼트 개혁 R8 — 표 값은 사용자가 고침)
]
# 일반 CSS 스니펫 — `.obsidian/` 은 통째로 제외지만 이 둘은 씨앗으로 싣는다(없으면 넣음 · 있는 파일은 안 건드림 · 켜는 것은 사용자 설정).
# 개인 태그의 칠(태그 사전 «칠» → tag.py paint 가 만드는 스니펫)은 여기 적지 않는다 — 사용자마다 자기 볼트에서 만든다.
SEED_SNIPPETS = [".obsidian/snippets/canvas-card-properties.css", ".obsidian/snippets/source-index.css"]  # mf:allow-path
SEED += SEED_SNIPPETS
# 씨앗 저장소(안 A · 11-29) — 배포판에 실을 씨앗·빈 틀의 원본. 볼트의 씨앗 자리에는 사용자 항목이 들어 있어 그대로 못 싣는다.
# 자리 = seed/<배포판 경로> · git 이 규칙으로 읽는 이름(.gitignore·.gitattributes)은 «.seed» 를 붙여 둔다(볼트 저장소 안에서 먹지 않게).  # mf:allow-path — 업데이트 도구가 코어를 읽고 합침(접근 = 본체 일)
# 이 폴더 자체는 싣지 않는다(층 = 제외) — 뽑기(extract.py)가 제자리에 넣고, dist-check 는 볼트 씨앗이 이 판보다 앞서면 «씨앗 낡음»을 낸다.
REPO_ONLY = (".github/",)   # 공개 저장소 화면 몫(이슈 틀 등) — 배포판에는 싣되(뽑기) 받은 볼트로는 안 옮긴다(update · dist-check ⑤-층)
SEED_STORE = ".claude/skills/dist-sync/seed/"  # mf:allow-path
SEED_SUFFIX = ".seed"
SECT_SUFFIX = ".sect"   # <경로>.sect = 그 파일의 한 절(첫 줄 «## <머리>») — 뽑기가 볼트 판의 같은 머리 절만 이것으로 바꾼다(CLAUDE.md §0)  # mf:allow-path — 업데이트 도구가 코어를 읽고 합침(접근 = 본체 일)
GIT_NAMES = (".gitignore", ".gitattributes", ".gitmodules")  # mf:allow-path — 업데이트 도구가 코어를 읽고 합침(접근 = 본체 일)


def seed_store(root):
    """{배포판 경로: 씨앗 파일 절대 경로} — 씨앗 저장소(없으면 {})."""
    base = os.path.join(root, *SEED_STORE.rstrip("/").split("/"))
    out = {}
    for dp, dns, fns in os.walk(base):
        for fn in fns:
            if fn.endswith(SECT_SUFFIX):
                continue
            rel = os.path.relpath(os.path.join(dp, fn), base).replace("\\", "/")
            head, _, name = rel.rpartition("/")
            if name.endswith(SEED_SUFFIX) and name[:-len(SEED_SUFFIX)] in GIT_NAMES:
                rel = (head + "/" if head else "") + name[:-len(SEED_SUFFIX)]
            out[rel] = os.path.join(dp, fn)
    return out


def splice(text, sect):
    """text 에서 sect 첫 줄과 같은 머리(«## » 뒤 첫 낱말)의 절을 sect 로 바꾼다 — 절 = 그 머리 줄부터 다음 «## » 줄 앞까지."""
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.replace("\r\n", "\n").split("\n")
    sl = sect.replace("\r\n", "\n").rstrip("\n").split("\n")
    if not sl or not sl[0].startswith("## "):
        raise ValueError("절 씨앗의 첫 줄이 «## » 머리가 아님")
    key = sl[0][3:].split()[0]
    at = [i for i, ln in enumerate(lines) if ln.startswith("## ") and ln[3:].split()[:1] == [key]]
    if len(at) != 1:
        raise ValueError("볼트 판에서 «## %s» 절을 %d 개 찾음(1 이어야 함) — 개인 절을 그대로 싣지 않으려고 멈춤" % (key, len(at)))
    i = at[0]
    j = next((k for k in range(i + 1, len(lines)) if lines[k].startswith("## ")), len(lines))
    body = sl + ([""] if j < len(lines) else [])
    return nl.join(lines[:i] + body + lines[j:])


SL_HEAD = "%%sl%%"     # search.py --link-write 가 노트 끝에 다시 쓰는 «관련 노트» 블록의 표지(볼트마다 다른 파생 글)
LINK = re.compile(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]")


def ship_links(text, names):
    """«관련 노트» 블록에서 실리는 노트로 가는 링크만 남긴다 — 다 빠지면 블록과 그 앞 빈 줄을 뗀다.
    볼트 판은 그대로 둔다(링크는 볼트 안에서 쓴다 · 재색인이 다시 쓴다) · 배포판에는 받는 사람 볼트에 없는 노트 이름이 안 간다."""
    if SL_HEAD not in text:
        return text
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.replace("\r\n", "\n").split("\n")
    out, i = [], 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith(">") and SL_HEAD in ln:
            j = i + 1
            while j < len(lines) and lines[j].startswith(">"):
                j += 1
            keep = [m.group(0) for body in lines[i + 1:j] for m in LINK.finditer(body)
                    if m.group(1).strip().rsplit("/", 1)[-1] in names]
            if keep:
                out += [ln, "> " + " · ".join(keep)]
            elif out and out[-1] == "":
                out.pop()
            i = j
            continue
        out.append(ln)
        i += 1
    return nl.join(out)


def project(rel, path, root, names):
    """뽑기(extract.py)가 실을 글 바이트 — 절 씨앗이 있으면 그 절만 바꿈 · «관련 노트» 블록이면 실리는 노트 링크만 · 아니면 그대로.
    names = 실리는 노트 이름(확장자 없이). dist-check ① 이 이 글로 견준다(날 볼트 판과 견주면 투영이 다룬 차이가 «고침»으로 뜬다)."""
    raw = open(path, "rb").read()
    sect = seed_sections(root).get(rel)
    if sect:
        return splice(raw.decode("utf-8"), open(sect, encoding="utf-8").read()).encode("utf-8")
    if rel.endswith(".md") and SL_HEAD.encode() in raw:
        return ship_links(raw.decode("utf-8"), names).encode("utf-8")
    return raw


def seed_sections(root):
    """{배포판 경로: 절 파일} — 씨앗 저장소의 «<경로>.sect»."""
    base = os.path.join(root, *SEED_STORE.rstrip("/").split("/"))
    out = {}
    for dp, dns, fns in os.walk(base):
        for fn in fns:
            if fn.endswith(SECT_SUFFIX):
                rel = os.path.relpath(os.path.join(dp, fn), base).replace("\\", "/")
                out[rel[:-len(SECT_SUFFIX)]] = os.path.join(dp, fn)
    return out


# CLAUDE.md 는 단독 층 — §0(개인) + 나머지(코어)가 한 파일이다.  # mf:allow-path — 업데이트 도구가 코어를 읽고 합침(접근 = 본체 일)
# 경로 «세그먼트» 제외 — 글로브는 중첩 경로를 못 잡는다.
#   DoD 검증(2026-09-12)에서 `.claude/skills/*/scripts/__pycache__/*.pyc` 가 새어 들어왔고
#   worktree 의 `.git` 은 디렉터리가 아니라 **파일**이라 «지워질 파일» 목록에 올랐다.
#   적용 단계였다면 저장소를 지울 뻔했다.
EXCLUDE_SEG = {"__pycache__", ".git", ".obsidian", "_index", "_claude-memory", "node_modules", ".trash"}
EXCLUDE_EXT = (".pyc", ".pyo", ".lock", ".tmp")

# 배포판이 직접 만든 Obsidian 플러그인(2026-10-13 Brain Sheet) — `.obsidian/` 은 통째로 제외지만 이 폴더는 코어다.
# 남의 커뮤니티 플러그인 본체는 여전히 제외. 플러그인 설정(data.json)은 사용자 것이라 개인.
DIST_PLUGINS = [".obsidian/plugins/brain-source/", ".obsidian/plugins/brain-base/", ".obsidian/plugins/brain-calendar/"]  # mf:allow-path
DIST_PLUGIN_PERSONAL = {"data.json", "tutorial-practice.json", "tutorial-log.jsonl"}  # tutorial-log = 사용자의 튜토리얼 진행 기록(11-12 publish 때 «코어»로 잡힘)
# 배포판이 거둔 플러그인 → 대신 쓰는 것(2026-10-22 brain-sheet → brain-source · .sheet 를 이어 맡음).
# 거둔 것만 지우고 대신 쓰는 것을 켜야 한다 — 거둔 것이 «켜짐» 으로 남아 있으면 brain-source 는
# 그쪽이 .sheet 를 맡는 줄 알고 비켜서, 아무도 안 맡은 .sheet 가 탐색기에서 사라진다(10-18 버그와 같은 꼴).
RETIRED_PLUGINS = {"brain-sheet": "brain-source"}
COMMUNITY = ".obsidian/community-plugins.json"  # mf:allow-path
# 기존 볼트에 처음 들어올 때의 설정 — data.json 이 없으면 brain-base 는 새 설치로 보고 곁창·리본을 기본 배치로 바꾼다.
# 새 설치는 업데이터를 거치지 않으므로, 업데이터가 넣을 때는 사용자의 배치·기본 탐색기를 그대로 둔다(2026-11-03 사본 시험).
FIRST_ARRIVAL = {"brain-base": {"replaceExplorer": False}}

# 판 해시 표(2026-11-03) — 배포판이 실어 보낸 코어의 과거 판. 안 고친 파일과 사용자가 고친·만든 파일을 가른다.
# git 공통 조상에 기대지 않고(얕은 복제·이력 고쳐 쓰기에도 그대로) 내용 없이 해시만 싣는다. 만드는 곳 = publish(--build-known).
KNOWN_REL = ".claude/skills/dist-sync/known-hashes.json"  # mf:allow-path

# 배포 목록(2026-11-16) — publish 는 이 목록에 적힌 코어만 싣는다(기본 = 안 실음). 기능 → 파일 경로 또는 이름 붙은 폴더(끝 «/»).
#   까닭: 코어가 «자리 와일드카드 − 개인 목록»이라 코어 자리에 새로 생긴 파일·기능의 기본이 «싣기»였다. 배포판 코어 245개 중 193개가
#   와일드카드 한 줄로 실렸고(11-15 잼), 개인 목록은 아홉 번 모두 새어 나간 뒤에 늘었다 — 개인 프로젝트의 알림 대본·폰 사건 기록이 그렇게 실렸다.
#   목록이 없는 볼트(배포판을 받는 쪽)는 옛 동작이다. update 는 이 목록을 쓰지 않는다(받는 쪽 층 규칙은 그대로).
SHIP_REL = ".claude/skills/dist-sync/ship.json"  # mf:allow-path
# 여러 기능이 같이 쓰는 자리 — 폴더째 적으면 그 자리의 새 파일이 다시 기본으로 실린다
SHIP_NO_FOLDER = {"3_시스템/", "3_시스템/_ref/", "3_시스템/_eval/", "3_시스템/hooks/", "3_시스템/설명서/", "3_시스템/tutorial/",  # mf:allow-path
                  ".claude/", ".claude/skills/", ".obsidian/", ".obsidian/plugins/", "2_지식/"}  # mf:allow-path


def load_ship(root, path=None):
    """배포 목록 {경로 또는 폴더/: 기능} — 파일이 없거나 못 읽으면 None(옛 동작). path = 미리 재 볼 초안."""
    p = path or os.path.join(root, *SHIP_REL.split("/"))
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    out = {}
    for feat, items in (d.get("기능") or {}).items():
        for x in items:
            out[x.replace("\\", "/")] = feat
    return out


def shipped(ship, rel):
    """rel 을 싣는 기능 이름 · None = 목록 밖(싣지 않음) · 목록이 없으면 ""(옛 동작 — 층만 본다)."""
    if ship is None:
        return ""
    rel = rel.replace("\\", "/")
    if rel in ship:
        return ship[rel]
    for x, feat in ship.items():
        if x.endswith("/") and rel.startswith(x):
            return feat
    return None


KEEP = ".gitkeep"
SKELETON_ROOTS = ("0_작업/", "1_수집/")  # mf:allow-path  뼈대가 놓이는 개인 층 — 이 안의 .gitkeep 만 뼈대로 센다


def skeleton(A, B, apply=False):
    """폴더 뼈대 — 새 설치에 있어야 하는 빈 폴더(ship.json «뼈대» · 역할 이름)가 배포판에 `<자리>/.gitkeep` 으로 있는지 잰다.
    개인 층은 층 비교가 들어가지 않아 자리를 옮겨도 배포판에 옛 폴더가 남는다(2026-11-26: 받은함을 옮긴 뒤에도 배포판에 옛 받은함이 남아
    새 설치에서 받은함이 없었고 튜토리얼 2장이 막혔다). 돌려줌 = (없는 자리, 남은 옛 자리) · apply 면 배포판 작업 폴더를 맞춘다(커밋은 안 함)."""
    try:
        with open(os.path.join(A, *SHIP_REL.split("/")), encoding="utf-8") as f:
            names = (json.load(f).get("뼈대") or {}).get("역할") or []
    except (OSError, ValueError):
        names = []
    want = {roles.path(n, vault=A).replace("\\", "/").strip("/") + "/" + KEEP for n in names}
    have = set()
    # 받는 사람에게 가는 것은 «추적 파일»이다 — 작업 폴더에 있어도 무시 목록이 막으면 안 실린다(11-26: 만들고도 무시 목록 때문에 커밋에서 빠져 새로 받은 볼트에 폴더가 없었다)
    tracked = git_out(B, "ls-files", "-z")
    if tracked is not None and not apply:
        for p in tracked.split(b"\0"):
            rel = p.decode("utf-8", "replace")
            if rel.endswith("/" + KEEP) and rel.startswith(SKELETON_ROOTS):
                have.add(rel)
    else:
        for root in SKELETON_ROOTS:
            for dp, _, fns in os.walk(os.path.join(B, root.rstrip("/"))):
                if KEEP in fns:
                    have.add(os.path.relpath(os.path.join(dp, KEEP), B).replace("\\", "/"))
    missing, stale = sorted(want - have), sorted(have - want)
    if apply:
        for rel in missing:
            p = os.path.join(B, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").close()
        for rel in stale:
            p = os.path.join(B, *rel.split("/"))
            os.remove(p)
            try:
                os.rmdir(os.path.dirname(p))   # 빈 폴더만 지워진다
            except OSError:
                pass
    return missing, stale


def ship_problems(ship):
    """목록 자체의 잘못 — 여러 기능이 같이 쓰는 자리를 폴더째 적은 줄."""
    return sorted(x for x in (ship or {}) if x in SHIP_NO_FOLDER)


LINE_FILES = {".gitignore", ".gitattributes"}  # mf:allow-path  줄 모음 — 사용자 줄을 잃으면 숨긴 파일이 커밋된다. 겹치면 양쪽을 다 남긴다
KEEP_IF_MODIFIED = {"3_시스템/default-layout.json"}  # mf:allow-path  사용자가 «지금 배치를 기본으로» 한 결과 — 합칠 것이 아니다
RX_S0 = re.compile(r"^## §0.*?(?=^## )", re.S | re.M)
S0_MARK = "<!-- §0 -->\n"
# 찾기 색인(search.py)의 관리 칸 — 제목줄 + 이어지는 인용 줄. 색인을 만든 PC 마다 내용이 달라 판 비교에서 뺀다(2026-11-26: 첫 색인 뒤 진단 기록 26개가 «고친 파일»로 잡힘)
RX_SEMLINK = re.compile(r"\n*>[ \t]*\[!info\]-[ \t]*관련 노트[ \t]*%%sl%%(?:\n>[^\n]*)*".encode("utf-8"))
MISSING = object()
ANON_AUTHOR = "External Brain"  # 배포판 커밋 작성자 — 배포판 worktree 는 제작자 저장소와 설정을 나눠 쓴다
MIN_LIKENESS = 0.3  # 과거 판과 이보다 덜 닮으면 합치지 않고 묻는다(줄 비율 · 낮을수록 사용자가 통째로 다시 쓴 것)
UPDATE_SKILL = os.path.join(".claude", "skills", "dist-sync", "skills", "update", "SKILL.md")
# 계획 칸 `why` — 사람이 읽고 리포트가 묶는 말
WHY_NEW, WHY_REPLACE, WHY_MERGED, WHY_REMOVED, WHY_SEED = "새로 넣음", "새 판으로 바꿈", "내 수정과 합침", "배포판이 뺀 것 휴지통", "없는 씨앗 넣음"

L_CLAUDE = "CLAUDE.md"  # mf:allow-path  (층 라벨 겸 경로 — 리터럴은 여기 한 곳뿐)
SPECIAL = [L_CLAUDE]

# 코어: 통째로 교체 가능
CORE = [
    ".claude/skills/*", ".claude/settings.json", ".claude/output-styles/*",  # mf:allow-path
    "3_시스템/hooks/*", "3_시스템/search.py", "3_시스템/session-stub.py",  # mf:allow-path
    "3_시스템/tokens.py", "3_시스템/conventions.md", "3_시스템/_ref/*",  # mf:allow-path
    "3_시스템/_eval/*", "README.md", ".gitattributes", ".gitignore",  # mf:allow-path
    # 원본 형식 수용(2026-10-14) — 색인기·그림 소화·원본 목록 보기
    "3_시스템/ingest.py", "3_시스템/ingest_vision.py", "3_시스템/claude_bin.py", "2_지식/원본 목록.base",  # mf:allow-path
    "3_시스템/hwlayout.py",  # mf:allow-path  — 손글씨 줄 상자(판서 끌어 고르기 · 2026-11-02)
    "3_시스템/handwriting/README.md",  # mf:allow-path
    # 볼트 행위(2026-10-29 · ADR-018) — 단일 실행자 · 배포판 이전(migration) 파일
    "3_시스템/fileops.py", "3_시스템/migrations/*",  # mf:allow-path
    # 행위 층(볼트 개혁 R4 · 2026-10-30) — 실행기 + 코어 행위 선언(장부 ledger/actions.jsonl 은 개인)
    "3_시스템/brain.py", "3_시스템/actions.json", "3_시스템/props-sync.py",  # mf:allow-path
    # 역할 → 자리(볼트 개혁 R6 · 2026-10-30) — 코드가 자리를 박지 않고 묻는 곳(주제 목록 2_지식/주제.md 는 씨앗)
    "3_시스템/roles.py", "3_시스템/roles.json",  # mf:allow-path
    "3_시스템/설명서/*",  # mf:allow-path  — 사용자설명서의 장 노트(2026-11-03 · 목차인 사용자설명서는 씨앗)
    "3_시스템/tutorial/*",  # mf:allow-path  — 튜토리얼 대본·찾아보기(2026-11-03 · 씨앗인 사용자설명서와 달리 업데이트로 따라온다)
    # 주제 카드(R7) · 정리 후보(R8) · 구조 이전·받은함 자동 분류(R9) — 2026-10-30
    "3_시스템/topic.py", "3_시스템/cleanup.py", "3_시스템/restructure.py", "3_시스템/inbox.py",  # mf:allow-path
    # 작업 폴더 원칙 — 끝남 판정·제출본 대조·정리 계획(2026-10-31) · 근거 표·정리 규칙(보편화 2026-11-02)
    "3_시스템/work.py", "3_시스템/work.json",  # mf:allow-path
    # 따라가기 — 옵시디언 밖에서 옮기거나 지운 파일 뒤처리(설계안 §19.3 · 2026-11-03)
    "3_시스템/follow.py", "3_시스템/outside.py", "3_시스템/default-layout.json",  # mf:allow-path
    # 받는 문 — 볼트 밖 → 받은함(ADR-031 · 2026-11-03)
    "3_시스템/door.py",  # mf:allow-path
    "3_시스템/restart.py", "3_시스템/after_restart.json", "3_시스템/module_ship.py",  # mf:allow-path  — 자동 재시작(기본 끔) · 모듈 내보내기(만드는 사람 도구)
    "3_시스템/own.py", "3_시스템/claude_login.py",  # mf:allow-path  — 되찾기(11-20 범용판) · Claude 앱 로그인 풀림 읽기(건강 줄)
    # 코어 훅·행위가 부르는 대본(2026-11-03 반영 때 층 분류) — 표 고침·MOC·어긋남·기록·주간·일정·변환 · 대화창 규약 글
    "3_시스템/mdtable.py", "3_시스템/moc.py", "3_시스템/drift.py", "3_시스템/record.py", "3_시스템/weekly.py", "3_시스템/speed.py",  # mf:allow-path  (speed = weekly «속도» 칸 · 11-16)
    "3_시스템/skillstat.py", "3_시스템/schedule.py", "3_시스템/docpdf.py", "3_시스템/vault-chat/*",  # mf:allow-path
    # 공휴일 표 받기(캘린더가 읽음 · 표는 일정 폴더 — 개인) — 2026-11-03
    "3_시스템/holidays.py",  # mf:allow-path
    # 2026-11-09 반영 — 새 코어가 부르는 대본·표(기능 단계 · 코어 화면 선언 · 튜토리얼 검사 · 창 뒤 실행 ADR-044 · 그래프 색 묶음)
    "3_시스템/options.py", "3_시스템/options.registry.json", "3_시스템/views.json", "3_시스템/tutorial_lint.py",  # mf:allow-path
    "3_시스템/quietwin.py", "3_시스템/quietwin.mjs", "3_시스템/winwatch.py", "3_시스템/graph_topics.py",  # mf:allow-path
    # 수집 창(코어 화면 · 11-07 본체 통합)이 부르는 엔진 — 출처마다 다른 것은 조리법(3_시스템/collect/* · 개인)
    "3_시스템/web-collect.py", "3_시스템/notice-filter.py", "3_시스템/filter-learn.py",  # mf:allow-path
    "3_시스템/filecheck.py",  # mf:allow-path  — 받은 파일 검사(웹 수집 첨부 · 11-16 학교 LMS 대본에서 떼어 냄)
    # 3_시스템/alarms.py = 11-16 mobility 로 옮김(폰만 울림) — 볼트엔 없고 이 줄이 코어로 남아 dist-check «볼트에서 지움» → 다음 publish 가 배포판에서 지운다
    "3_시스템/alarms.py",  # mf:allow-path
    # 모아보기(.moa · 11-12) — views.json formats 가 부르는 엔진·화면. 빠지면 배포판의 .moa 가 안 열린다
    "3_시스템/gather/*",  # mf:allow-path
    # 초안 비교 한 장(스킬 draft · 11-13) — 스킬이 부르는 그리기·검사 대본과 바탕 꼴. 빠지면 배포판의 draft 가 안 돈다
    "3_시스템/draft.py", "3_시스템/draft/*",  # mf:allow-path
    # 받는 문 구동부 자리(11-26) — 그림·첫 메뉴 설치 대본·릴리스 첨부 해시 표(release.json). 실행 파일 셋은 위 개인 칸(릴리스 첨부) · 표가 빠지면 새 설치가 구동부를 못 받는다
    "3_시스템/door-app/*",  # mf:allow-path
    # 필기 읽기·보는 화면 읽개(11-26) — ingest.py(필기 쪽 조각)·brain-base 대화창 look 도구·brain-source 가 부른다. 빠지면 필기 색인과 «보는 화면» 읽기가 죽는다
    "3_시스템/inkrender.py", "3_시스템/viewlook.py", "3_시스템/ink/*",  # mf:allow-path
    # 링크 파이프 주인 재기 — 창 숨겨 띄우기(quietwin.mjs)가 격리 옵시디언을 띄우기 전에 부른다(11-26 · 빠지면 그 확인이 죽는다)
    "3_시스템/obs_pipe.py",  # mf:allow-path
    # 모듈 계약 코어(module.json uses_core · 11-18 mobility 범용화 10단계 잼) — 깨끗한 배포판에서 폰 서버가 `import nowin` 으로 못 떴다.
    # nowin = 창 없이 부르기 · autocommit = 기록 보존 순찰(M8) · sort·tag = 분류·태그 도구(알림 alert.py 가 부름)
    "3_시스템/nowin.py", "3_시스템/autocommit.py", "3_시스템/sort.py", "3_시스템/tag.py",  # mf:allow-path
    # 수집 엔진 범용화(LMS 범용화 S1~S7 · 11-16~17) — 공통 엔진·로그인 가족·예약·받은 파일·15분 확인 · 플랫폼 어댑터·크롬 확장·개인 파일 빈 틀(사용자: 가족·어댑터는 배포판 실음)
    # 새 web-collect·collect_desk 가 collectlib 를 부른다 — 빠지면 배포판 수집이 안 뜬다(11-19 publish 때 «층 미정»으로 남아 있었음)
    "3_시스템/collectlib.py", "3_시스템/collect-browser.py", "3_시스템/collect-file.py", "3_시스템/collect-schedule.py", "3_시스템/collect-tick.py",  # mf:allow-path
    "3_시스템/collect-adapters/*", "3_시스템/collect-ext/*", "3_시스템/collect-examples/*",  # mf:allow-path
    # 분류·태그 가족(스킬 sort · 11-18) — 어댑터(수집글·가격줄)·받은함 그림자·되먹임 · 가격 조회 가족(sort.py ADAPTERS 가 부름 · 키 없으면 조용히 «키 없음») · 체계 빈 틀
    "3_시스템/sort_collect.py", "3_시스템/sort_inbox.py", "3_시스템/sort_learn.py", "3_시스템/sort_price.py", "3_시스템/collect_price.py", "3_시스템/sort-examples/*",  # mf:allow-path
]

# publish 방향에서 배포판에 새어 나가면 안 되는 것 (2026-08-03 전수검사 계열)
# 실명·호칭·개인 저장소 이름은 여기 적지 않는다 — 이 스크립트도 배포되므로 패턴 자체가 샌다.
# 볼트마다 LEAK_LOCAL(gitignore)에 «정규식<TAB>이름» 을 한 줄씩 적는다. 없으면 리포트가 경고한다.
LEAK_LOCAL = os.path.join("3_시스템", "_index", "dist-sync", "leak-patterns.txt")
LEAK = [
    (r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}(?![\w.-])", "이메일"),     # 끝이 글자 2+ — npm 꾸러미@판(1.2.3)은 아님(11-22)
    (r"C--[\w-]+", "Claude 프로젝트 폴더 이름"),
    (r"C:[\\/]Users[\\/](?![<{%$])[^\s\"')]+", "사용자 홈 경로"),     # <사용자>·%USERNAME% 같은 자리표는 아님(11-22)
    # 11-26 유출 심기 시험(G104) — 위 꼴이 못 잡은 꼴 둘: JSON·파이썬 글 속 이스케이프(역슬래시 두 개)와 다른 드라이브 글자 · Git Bash·WSL 꼴(드라이브 글자를 폴더로)
    #   한 글자 이름은 시험 자료의 자리표라 뺀다({2,} · 게이트 시험 표의 두 줄이 걸렸음)
    (r"\b[A-Za-z]:\\\\Users\\\\(?![<{%$])[^\s\"')\\]{2,}|\b[D-Zd-z]:[\\/]Users[\\/](?![<{%$])[^\s\"')]{2,}", "사용자 홈 경로"),
    (r"/[A-Za-z]/Users/(?![<{%$])[^\s\"')/]{2,}", "사용자 홈 경로"),
    (r"\b[0-9a-f]{8}\b(?![0-9a-f])", "세션 id 후보(⚠ PubMed·DOI 오탐 가능)"),
    # 11-22 — 11-21 손으로 걷은 것의 꼴(값 없음 · 모양만)
    (r"session_(?<!\wsession_)[0-9A-Za-z]{24}(?![0-9A-Za-z])", "원격 세션 id"),     # 낱말 먼저(앞 \b 는 빨리 찾기를 끔)
    (r"local_(?<!\wlocal_)[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-", "로컬 세션 id"),
]
# 기계 치환이 깬 흔적 (2026-08-03 일괄치환이 남긴 `사용자이` 계열)
BROKEN = [r"사용자이\s", r"사용자은\s", r"사용자을\s", r"사용자가가", r"사용자이가"]


# ⚠ 위 목록 줄의 `mf:allow-path`는 **P0(읽기 전용)에서만 정당하다.**
#   check.py 의 I1 은 «언급»과 «접근»을 구분하지 못해 분류표를 코어 수정으로 읽는다.
#   check.py 자신도 같은 이유로 자기 CORE_PATHS 에 같은 escape 를 달았다.
#   ⛔ P1 에서 쓰기를 열면 이 escape 가 **진짜 위반을 가린다.** 그때는 escape 를 걷고
#      module-forge 가드레일과의 충돌을 정면으로 푼다(ADR-012 미결).


PERSONAL_PART = "personal"   # 기능이 밝힌 개인화 파트 폴더 이름(경로 마디) · 매니페스트 "personal" glob 은 manifest_personal()


def manifest_personal(root, rel):
    """rel 이 가까운 module.json·manifest.json 의 "personal" glob(그 기능 뿌리 기준)에 드는가."""
    segs = rel.replace("\\", "/").split("/")
    for i in range(len(segs) - 1, 0, -1):
        base = "/".join(segs[:i])
        for mf in ("module.json", "manifest.json"):
            mp = os.path.join(root, *base.split("/"), mf)
            if os.path.isfile(mp):
                try:
                    with open(mp, encoding="utf-8") as f:
                        pats = json.load(f).get("personal") or []
                except (OSError, ValueError, AttributeError):
                    pats = []
                sub = "/".join(segs[i:])
                if any(fnmatch.fnmatch(sub, g) or sub.startswith(g.rstrip("*").rstrip("/") + "/") for g in pats):
                    return True
    return False


def layer(rel):
    """경로 → 층. 제외가 가장 강하고, 그다음 개인, 예외가 개인보다 강하다."""
    p = rel.replace("\\", "/")
    segs = p.split("/")
    if PERSONAL_PART in segs[:-1]:       # 기능 옆 개인화 파트(분리 꼴 · incident-2026-11-22) — 어느 층 안에 있어도 싣지 않는다
        return "개인"
    if p.startswith(SEED_STORE):           # 씨앗 저장소 — 뽑기가 제자리에 넣는다(이 자리로는 안 실음)
        return "제외"
    for d in DIST_PLUGINS:
        if p.startswith(d):
            if p.endswith(EXCLUDE_EXT):
                return "제외"
            return "개인" if p[len(d):] in DIST_PLUGIN_PERSONAL else "코어"
    if p in SEED_SNIPPETS:
        return "씨앗"
    if EXCLUDE_SEG & set(segs) or p.endswith(EXCLUDE_EXT):
        return "제외"
    if p in PERSONAL_EXCEPT:
        return "씨앗"
    for g in PERSONAL:
        if fnmatch.fnmatch(p, g) or p.startswith(g.rstrip("*")):
            return "개인"
    if p in SPECIAL:
        return L_CLAUDE
    if p in SEED:
        return "씨앗"
    for g in CORE:
        if fnmatch.fnmatch(p, g) or p.startswith(g.rstrip("*")):
            return "코어"
    # 지식 칸의 나머지는 역할에 없어도 사용자 것이다 — 옛 판 자리(sessions·decisions)와 사용자가 만든 폴더의 이름이 리포트에 올라왔다(2026-11-03 사본 시험)
    if p.startswith(KNOWLEDGE + "/"):
        return "개인"
    # 11-29 G82 ⑫: 배포 목록(ship.json)의 본체·모듈 칸에 든 대본은 코어다 — 층 표(CORE)에만 기대면 새로 실은 대본
    # (topic_register.py 등)이 «미분류»로 업데이트에서 빠지는데, 같은 판의 스킬이 그 대본을 부른다. 목록 = 이 대본 옆 ship.json
    # (업데이트 = 새 배포판 것 · publish = 볼트 것). 어긋남은 dist-check «층 어긋남»이 잡는다.
    if p.startswith((".claude/", "3_시스템/")) and in_ship_core(p):  # mf:allow-path
        return "코어"
    return "미분류"


_SHIP_CORE = None


def in_ship_core(p):
    """p 가 이 대본 옆 배포 목록의 «본체 ·»·«모듈 ·» 칸에 드는가(경로 또는 폴더/)."""
    global _SHIP_CORE
    if _SHIP_CORE is None:
        root = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
        s = load_ship(root) or {}
        _SHIP_CORE = ({x for x, f in s.items() if f.startswith(("본체", "모듈")) and not x.endswith("/")},
                      tuple(x for x, f in s.items() if f.startswith(("본체", "모듈")) and x.endswith("/")))
    files, dirs = _SHIP_CORE
    return p in files or p.startswith(dirs)


def sha(path):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            # 줄바꿈 차이를 괴리로 세지 않는다 — .gitattributes 가 LF 고정이라
            # CRLF 는 노이즈다(오늘 status 의 4건이 전부 이것이었다).
            h.update(f.read().replace(b"\r\n", b"\n"))
    except OSError:
        return None
    return h.hexdigest()[:12]


def walk(root):
    """개인 층은 들어가지도 않는다."""
    out = {}
    for dp, dns, fns in os.walk(root):
        rel_dir = os.path.relpath(dp, root).replace("\\", "/")
        if rel_dir == ".":
            rel_dir = ""
        # 배포 플러그인으로 가는 길(.obsidian · .obsidian/plugins)은 그 폴더 하나만 보러 들어간다 — 형제 파일은 layer 가 제외한다
        dns[:] = [d for d in dns
                  if (rel_dir + "/" + d).lstrip("/") == KNOWLEDGE
                  or any(x.startswith((rel_dir + "/" + d).lstrip("/") + "/") for x in DIST_PLUGINS + SEED_SNIPPETS)
                  or layer((rel_dir + "/" + d).lstrip("/") + "/x") not in ("개인", "제외")]
        for fn in fns:
            rel = (rel_dir + "/" + fn).lstrip("/")
            if layer(rel) in ("개인", "제외") or manifest_personal(root, rel):
                continue
            out[rel] = os.path.join(dp, fn)
    return out


PROSE = re.compile(r"\.(md|py|ps1|psm1|json|sh|tsv|txt|ya?ml|toml|ini|cfg|bat|cmd)$", re.I)   # 세션 id 후보까지 셀 글(번들·마크업 밖)


def text_encoding(path, head=65536):
    """글 파일이면 읽을 인코딩, 아니면 None — 확장자를 안 본다(11-21 view.html 주석 호칭 4줄이 확장자 허용 목록 밖이라 빠짐).
    UTF-16 BOM 이면 utf-16 · 앞 64KB 에 NUL 이 있으면 바이너리 · UTF-8 로 안 읽히면(끝에 잘린 글자 빼고) 바이너리."""
    try:
        with open(path, "rb") as f:
            b = f.read(head)
    except OSError:
        return None
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16"
    if b"\0" in b:
        return None
    try:
        b.decode("utf-8")
    except UnicodeDecodeError as e:
        if e.start < len(b) - 3 or len(b) < head:
            return None
    return "utf-8-sig"


def load_allow(vault):
    """배포판이 일부러 쓰는 값(개인 층 leak-allow.txt · 한 줄에 하나 · # 뒤는 까닭) — 걸린 글이 이 값과 같으면(대소문자 무시) 안 센다."""
    p = os.path.join(vault, LEAK_ALLOW)
    if not os.path.exists(p):
        return set(ALLOW_ALWAYS)          # 허용 파일이 없는 볼트(새로 받은 배포판)도 늘 허용 값은 쓴다 — 전엔 공개 이력의 커밋 꼬리 메일 52줄이 걸렸다
    with open(p, encoding="utf-8") as f:
        return ALLOW_ALWAYS | {ln.split("#")[0].strip().lower() for ln in f if ln.split("#")[0].strip()}


ALLOW_ALWAYS = {"noreply@" "anthropic.com"}    # 커밋 꼬리 Co-Authored-By (11-22 이력 검사 거짓 표시) · 둘로 끊어 적음 = 이 줄이 메일 꼴에 안 걸리게
BUNDLE = re.compile(r"^\.obsidian/plugins/[^/]+/[^/]+\.(js|mjs|css)$|\.min\.(js|css)$")
PLUGIN_TOP = re.compile(r"^\.obsidian/plugins/[^/]+/[^/]+$")     # 플러그인 폴더 맨 위 — 번들·manifest(남의 플러그인 작성자 메일)
NOTICE = re.compile(r"(^|/)(THIRD_PARTY_NOTICES|LICENSE|NOTICE|COPYING)[^/]*$", re.I)
# 꼴 이름(머리) → 안 대 보는 파일 — 번들·마크업의 16진 8자 · 번들 안의 기능 이름(세션 이름이 곧 기능 이름인 때가 많다) ·
# 남의 꾸러미 저작권 줄의 메일(11-22 잼: 배포판 거짓 표시 66건 = THIRD_PARTY_NOTICES·번들 저작권 주석). 개인 메일은 볼트 꼴(leak-patterns)이 따로 잡는다.
SKIP_IN = (("세션 id", lambda rel, code: code), ("작업 세션 이름", lambda rel, code: bool(BUNDLE.search(rel))),
           ("이메일", lambda rel, code: bool(BUNDLE.search(rel) or PLUGIN_TOP.search(rel) or NOTICE.search(rel))))
_UESC = re.compile(r"\\u([0-9a-fA-F]{4})")


def _unesc(s):
    # 번들 js 는 한글을 \uXXXX 로 내보낸다 — 풀지 않으면 호칭·실명을 못 본다(2026-10-23 빈틈) · 제어 글자는 안 풀어 줄 번호를 지킨다
    return _UESC.sub(lambda m: chr(int(m.group(1), 16)) if int(m.group(1), 16) >= 0x20 else m.group(0), s) if "\\u" in s else s


def compile_rules(rules):
    return [(re.compile(rx), label) for rx, label in rules]


def scan_text(rel, text, comp, allow=(), with_rx=False):
    """글 한 벌 → [(줄 번호, 꼴 이름, 줄)] — 파일·git blob 이 같이 쓴다. 꼴마다 글 전체를 한 번 훑어 걸린 꼴만 줄 단위로 다시 본다
    (줄마다 꼴 백여 개를 대 보면 14MB 번들 하나에 50초 · 11-22 잼)."""
    code = not PROSE.search(rel)
    use = [(rx, lb) for rx, lb in comp if not any(lb.startswith(k) and f(rel, code) for k, f in SKIP_IN)]
    whole = _unesc(text) if code else text
    cand = [(rx, lb) for rx, lb in use if any(m.group(0).lower() not in allow for m in rx.finditer(whole))]
    out = []
    if not cand:
        return out
    for i, line in enumerate(text.splitlines(), 1):
        if code:
            line = _unesc(line)
        for rx, lb in cand:
            if any(m.group(0).lower() not in allow for m in rx.finditer(line)):
                out.append((i, lb, line.strip()[:90], rx.pattern) if with_rx else (i, lb, line.strip()[:90]))
                break
    return out


def scan_leaks(files, rules=None, allow=None):
    # 글 파일이면 다 본다(확장자 무관) — css·js 주석(2026-10-22 styles.css 7곳) · html 주석(11-21 view.html 4곳).
    hits = []
    comp = compile_rules(list(rules or LEAK))
    allow = allow or set()
    for rel, full in sorted(files.items()):
        enc = text_encoding(full)
        if not enc:
            continue
        try:
            with open(full, encoding=enc, errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        hits += [(rel, i, lb, line) for i, lb, line in scan_text(rel, text, comp, allow)]
    return hits


def scan_broken(files):
    hits = []
    for rel, full in sorted(files.items()):
        if not re.search(r"\.(md|py|ps1)$", rel):
            continue
        try:
            with open(full, encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f, 1):
                    for rx in BROKEN:
                        if re.search(rx, line):
                            hits.append((rel, i, line.strip()[:90]))
                            break
        except OSError:
            continue
    return hits


def _tab_rules(p, default):
    out = []
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for ln in f:
                ln = ln.rstrip("\n")
                if ln.strip() and not ln.startswith("#"):
                    rx, _, label = ln.partition("\t")
                    out.append((rx, label.strip() or default))
    return out


# 자동 꼴(11-22) — 손으로 걷던 개인 값을 볼트의 개인 층에서 읽어 꼴로 만든다. 값은 이 대본에 없다.
#   작업 세션 이름(빅보스 roster.json 의 name · run 폴더 이름) · 수집 출처 id(조리법 파일 이름) · 과목 이름(배움 칸 폴더 이름)
# 흔한 낱말 규칙: 세션 이름은 «-»나 숫자가 든 것만(main·check·publish·widget 같은 낱말 하나는 뺌) ·
#   볼트가 싣는 이름(모듈·스킬·플러그인 id · 추적 파일 이름)과 같으면 뺌 · 그래도 겹치는 낱말은 leak-allow.txt(개인 층 · 한 줄에 하나)
LEAK_AUTO = os.path.join("3_시스템", "_index", "dist-sync", "leak-auto.txt")
LEAK_ALLOW = os.path.join("3_시스템", "_index", "dist-sync", "leak-allow.txt")
LEAK_EXTRA = ("mobility-leak.txt",)       # 같은 꼴(«정규식<TAB>이름») · 모듈 내보내기가 쓰던 개인 꼴 — 배포판 검사도 같이 탄다
ANON_PAIRS = "anon-pairs.txt"             # «찾을 글<TAB>바꿀 글» — 찾을 글이 남아 있으면 익명화 안 된 것
def _edge(lit):
    """ASCII 낱말 경계 꼴 — 낱말을 먼저 적고 앞 글자는 뒤에서 본다(앞에 둔 lookbehind 는 정규식 엔진의 낱말 빨리 찾기를 꺼 14MB 번들에 꼴 하나 0.6초 · 11-22 잼)."""
    e = re.escape(lit)       # 뒤에 확장자(.json 등)가 붙으면 파일 이름 — 세션 이름이 상태 파일 이름과 같은 때(phone-app.json · 11-22 mobility 저장소 거짓 표시)
    return e + "(?<![A-Za-z0-9_-]" + e + r")(?![A-Za-z0-9_-]|\.[A-Za-z])"


def _shipped_names(vault):
    """볼트가 싣는 이름 — 모듈·스킬·플러그인 id 와 추적 파일의 이름(확장자 뺌 · _ 와 - 같게)."""
    names = set()
    for base in (os.path.join(vault, ".claude", "skills"), os.path.join(vault, ".obsidian", "plugins")):
        try:
            for d in os.listdir(base):
                names.add(d.lower())
                sub = os.path.join(base, d, "skills")
                if os.path.isdir(sub):
                    names.update(x.lower() for x in os.listdir(sub))
        except OSError:
            pass
    try:
        out = subprocess.run(["git", "-C", vault, "-c", "core.quotepath=off", "ls-files", "-z"], capture_output=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        out = b""
    for rel in out.decode("utf-8", "replace").split("\0"):
        if rel and layer(rel) not in ("개인", "제외"):
            for seg in rel.split("/"):
                names.add(os.path.splitext(seg)[0].lower())
    return {n.replace("_", "-") for n in names}


def auto_leaks(vault, write=True):
    """개인 층에서 만든 꼴 [(정규식, 이름)] — write 면 LEAK_AUTO 에 적는다(바뀐 때만 · 사람이 보고 leak-allow.txt 로 뺄 수 있게)."""
    allow = load_allow(vault)      # «값  # 까닭» 의 # 뒤를 떼고 읽는다(11-22 · 옛 판은 줄 통째를 견줘 허용 낱말도 꼴로 만들었다)
    shipped = _shipped_names(vault)
    rules = {}

    def common(n):
        k = n.lower().replace("_", "-")
        return len(k) < 4 or k in allow or k in shipped

    bb = os.path.join(vault, "3_시스템", "_index", "bigboss")
    sess = set()
    for run in (os.listdir(bb) if os.path.isdir(bb) else []):
        rp = os.path.join(bb, run, "roster.json")
        if not os.path.isfile(rp):
            continue
        sess.add(run)
        try:
            with open(rp, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        items = d if isinstance(d, list) else next((v for v in d.values() if isinstance(v, list)), [])
        sess.update(str(x.get("name") or "") for x in items if isinstance(x, dict))
    for n in sorted(sess):
        if n and re.search(r"[-\d]", n) and re.fullmatch(r"[A-Za-z0-9_-]+", n) and not common(n):
            rules[_edge(n)] = "작업 세션 이름"
    col = os.path.join(vault, "3_시스템", "collect")
    ex = os.path.join(vault, "3_시스템", "collect-examples")
    public = {os.path.splitext(x)[0] for x in os.listdir(ex)} if os.path.isdir(ex) else set()
    for dp, dns, fns in os.walk(col):
        dns[:] = [x for x in dns if x != "candidates"]
        for fn in fns:
            n = os.path.splitext(fn)[0]
            if fn.endswith(".json") and n not in public and re.fullmatch(r"[A-Za-z0-9_-]+", n) and not common(n):
                rules[_edge(n)] = "수집 출처 id"
    wk = os.path.join(vault, "0_작업")     # 작업 폴더 속 실제 주제 자리(0_작업/<영역>/<주제>) — 시험의 가짜 자리(0_작업/일/x)는 안 걸게 있는 폴더만
    for a in (os.listdir(wk) if os.path.isdir(wk) else []):
        for b in (os.listdir(os.path.join(wk, a)) if os.path.isdir(os.path.join(wk, a)) else []):
            if os.path.isdir(os.path.join(wk, a, b)) and ("%s/%s" % (a, b)).lower() not in allow:
                rules[re.escape("0_작업/%s/%s" % (a, b)) + r"(?![^\s/\"'`)\]|»])"] = "작업 폴더 속 경로"
    for k in ("2_지식", "0_작업"):
        bd = os.path.join(vault, k, "배움")
        for d0 in (os.listdir(bd) if os.path.isdir(bd) else []):
            n = re.sub(r"\(.*?\)", "", d0).strip()          # «과목(갈래)» → 과목
            if os.path.isdir(os.path.join(bd, d0)) and len(n) >= 4 and n.lower() not in allow:
                rules[re.escape(n)] = "과목·배움 칸 이름"
    # 숨긴 노트 경로 — 볼트 뿌리의 무시 목록에 «경로 그대로» 적힌 개인 층 파일(민감 노트). 그 목록을 배포판에 통째로 옮기면 노트 이름이 새는데
    # 위 꼴은 과목 이름이 든 한 줄만 잡았다(2026-11-26 · 10줄 중 1줄). 경로 글자 그대로를 꼴로 삼는다.
    try:
        with open(os.path.join(vault, ".gitignore"), encoding="utf-8") as f:   # mf:allow-path
            for ln in f:
                ln = ln.strip()
                if ln.startswith(("2_지식/", "0_작업/", "1_수집/")) and not re.search(r"[*?\[!]", ln) and not ln.endswith("/") and "." in ln.rsplit("/", 1)[-1] and ln.lower() not in allow:   # mf:allow-path
                    rules[re.escape(ln)] = "숨긴 노트 경로"
    except OSError:
        pass
    out = sorted(rules.items(), key=lambda x: (x[1], x[0]))
    if write:
        p = os.path.join(vault, LEAK_AUTO)
        body = "# dist-diff auto_leaks 가 만든 꼴(개인 층 · 손으로 고치지 않음 — 빼려면 leak-allow.txt 에 낱말)\n" + "".join("%s\t%s\n" % x for x in out)
        old = open(p, encoding="utf-8").read() if os.path.exists(p) else None
        if old != body and os.path.isdir(os.path.dirname(p)):
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(body)
    return out


def dist_rules(vault):
    """배포판 검사의 꼴 한 벌 — 내장(세션 id 후보 빼고) + 볼트 전용 전부. dist-diff publish · dist-check ⑨⑩ 이 같이 쓴다."""
    seen, out = set(), []
    for rx, lb in [r for r in LEAK if not r[1].startswith("세션 id")] + (load_local_leaks(vault) or []):
        if rx not in seen:
            seen.add(rx)
            out.append((rx, lb))
    return out


def load_local_leaks(vault):
    """볼트 전용 패턴 — leak-patterns.txt(실명·호칭·개인 저장소 이름) + mobility-leak.txt + 바꿈 짝의 찾을 글 + 자동 꼴.
    leak-patterns.txt 가 없어도 자동 꼴(숨긴 노트 경로·과목·작업 폴더·수집 id)과 이름 꼴(git 이름·메일 · profile 호칭)은 낸다 —
    11-26 유출 심기 시험: 패턴 파일이 없는 볼트(다른 사용자)에서 None 을 돌려 자동 꼴까지 통째로 꺼져 심은 16가지 중 3가지만 잡았다.
    «실명·호칭 검사 안 함» 경고는 has_name_patterns() 로 따로 묻는다."""
    d = os.path.join(vault, os.path.dirname(LEAK_LOCAL))
    p = os.path.join(vault, LEAK_LOCAL)
    out = _tab_rules(p, "개인 패턴") if os.path.exists(p) else []
    out += identity_leaks(vault)
    for name in LEAK_EXTRA:
        out += _tab_rules(os.path.join(d, name), "개인 값")
    out += [(re.escape(a), "익명화 안 된 글") for a, _ in _tab_rules(os.path.join(d, ANON_PAIRS), "") if a]
    out += auto_leaks(vault)
    seen, uniq = set(), []
    for rx, lb in out:
        if rx not in seen:
            seen.add(rx)
            uniq.append((rx, lb))
    return uniq


def has_name_patterns(vault):
    """실명·호칭 꼴 파일(leak-patterns.txt)이 있나 — 없으면 git 이름·profile 호칭만으로 잰다(publish 보고가 알린다)."""
    return os.path.exists(os.path.join(vault, LEAK_LOCAL))


def identity_leaks(vault):
    """이 볼트 주인의 이름 꼴 — git user.name·user.email(배포 익명 작성자·noreply 빼고) · profile 호칭(슬롯 그대로면 뺌).
    leak-patterns.txt 를 손으로 적지 않은 사용자(모듈을 내보내는 다른 사람)도 제 이름·메일·호칭이 배포물에 들어가면 걸리게(11-26 G104)."""
    out = []
    allow = load_allow(vault)
    for key, lb in (("user.name", "git 이름"), ("user.email", "git 메일")):
        try:
            v = subprocess.run(["git", "-C", vault, "config", key], capture_output=True, timeout=15).stdout.decode("utf-8", "replace").strip()
        except (OSError, subprocess.SubprocessError):
            v = ""
        if len(v) >= 2 and v != ANON_AUTHOR and "noreply" not in v.lower() and v.lower() not in allow:
            out.append((re.escape(v), lb))
    # 개인 저장소 이름 — origin 이 배포판 원격(dist)과 다를 때만(인터뷰가 origin 을 개인 저장소로 바꾼다) · 계정 이름은 공개 주소에도 있어 뺀다
    try:
        urls = {r: subprocess.run(["git", "-C", vault, "remote", "get-url", r], capture_output=True, timeout=15).stdout.decode("utf-8", "replace").strip()
                for r in ("origin", "dist")}
    except (OSError, subprocess.SubprocessError):
        urls = {}
    o = urls.get("origin") or ""
    if o and urls.get("dist") and o != urls["dist"]:
        v = re.sub(r"\.git$", "", o.rstrip("/").replace("\\", "/").rsplit("/", 1)[-1])
        if len(v) >= 4 and v.lower() not in allow and v.lower() != re.sub(r"\.git$", "", urls["dist"].rstrip("/").rsplit("/", 1)[-1]).lower():
            out.append((_edge(v), "개인 저장소 이름"))
    # 볼트 절대 경로 — 배포물에 박히면 그 PC 의 폴더 이름(사람 이름·별명이 든 일이 많다)이 샌다(11-26 G104 P7).
    #   드라이브 글자와 제품 이름(배포 원격 저장소 이름)뿐인 경로는 개인 값이 아니라 뺀다 · 홈 아래는 홈 경로 꼴이 잡는다
    prod = {re.sub(r"\.git$", "", (urls.get("dist") or o).rstrip("/").replace("\\", "/").rsplit("/", 1)[-1]).lower()} - {""}
    segs = [x for x in re.split(r"[\\/]+", os.path.abspath(vault)) if x][1:]
    if segs and not all(x.lower() in prod for x in segs) and os.path.abspath(vault).lower() not in allow:
        sep = r"(?:\\\\|[\\/])"
        drive = re.escape(os.path.abspath(vault)[:2])
        out.append((drive + sep + sep.join(re.escape(x) for x in segs) + r"(?![^\s\"'`)\]|»\\/])", "볼트 절대 경로"))
    try:
        with open(os.path.join(vault, "2_지식", "profile.md"), encoding="utf-8") as f:
            m = re.search(r"^\s*-\s*(?:\*\*)?호칭(?:\*\*)?\s*:\s*([^.\n{*]+)", f.read(), re.M)
        v = m.group(1).strip() if m else ""
        if len(v) >= 2 and v not in ("사용자", "<호칭>") and v.lower() not in allow:
            out.append((re.escape(v), "profile 호칭"))
    except OSError:
        pass
    return out


def author_hits(B):
    """배포판 worktree 에서 아직 안 올린 커밋 중 작성자·커미터가 익명이 아닌 것의 해시(2026-11-03 실명·메일 커밋 2개를 파일 스캔이 못 봄)."""
    out = git_out(B, "log", "--format=%h%x00%an%x00%cn", "@{u}..HEAD") or b""
    hits = []
    for line in out.decode("utf-8", "replace").splitlines():
        h, an, cn = line.split("\0")
        if an != ANON_AUTHOR or cn != ANON_AUTHOR:
            hits.append(h)
    return hits


def plan_lines(plan):
    """업데이트 계획을 사람이 읽을 줄로 — 승인하는 사람이 보는 것."""
    L = []
    w = L.append
    if plan.get("error"):
        return ["## ⛔ 업데이트 계획을 못 냈다", "", plan["error"], ""]
    by = {}
    for o in plan["ops"]:
        by.setdefault(o.get("why", ""), []).append(o["rel"])
    w("## 이 업데이트가 할 일")
    w("")
    w("- " + " · ".join("%s %d" % (k, len(v)) for k, v in by.items()) if by else "- 바꿀 파일 없음")
    w("- 못 합쳐 그대로 둠 %d · 사용자 판을 남김 %d" % (len(plan["conflicts"]), len(plan["kept"])))
    w("")
    for title, why in (("내 수정과 합침 — 내 수정과 배포판 변경을 둘 다 살렸다", WHY_MERGED),
                       ("배포판이 뺀 파일 — 안 고친 것이라 휴지통으로(30일)", WHY_REMOVED),
                       ("없던 씨앗을 넣음 — 덮어쓰지 않는다", WHY_SEED)):
        if by.get(why):
            w("### %s" % title)
            w("")
            w("\n".join("- `%s`" % r for r in by[why]))
            w("")
    if plan["conflicts"]:
        w("### ⛔ 못 합침 — 내 파일을 그대로 둔다. 하나씩 정해야 한다")
        w("")
        for c in plan["conflicts"]:
            w("- `%s` — %s · 새 판 = `%s`" % (c["rel"], c["why"], c["new"]))
        w("")
    if plan["kept"]:
        w("### 사용자 판을 남김")
        w("")
        w("\n".join("- `%s`" % k for k in plan["kept"]))
        w("")
    return L


def report(A, B, mode, plan=None, ship_path=None):
    fa, fb = walk(A), walk(B)
    if mode == "update":
        fa = {r: p for r, p in fa.items() if not r.startswith(REPO_ONLY)}   # 저장소 전용 자리는 받는 볼트로 안 옮김 — «미분류»로 묻지 않게
    ship = load_ship(A, ship_path) if mode == "publish" else None
    added = sorted(set(fa) - set(fb))       # A 에만 = B 에 새로 들어갈 것
    # ⛔ B 에만 있는 것 ≠ «배포판이 지운 것». 대상 볼트가 스스로 만든 파일이 전부 여기 섞인다.
    #   실측(2026-09-12): 공통 조상 기준 0건인데 단순 집합차로는 51건이 나왔다.
    #   update 는 판 해시 표로 가른다(update_plan). 여기 목록은 publish 방향에서만 쓴다.
    removed = sorted(set(fb) - set(fa))
    common = sorted(set(fa) & set(fb))
    changed = [r for r in common if sha(fa[r]) != sha(fb[r])]

    L = []
    w = L.append
    w("# dist-sync 진단 — %s" % datetime.date.today())
    w("")
    if mode == "update" and sha(os.path.join(A, UPDATE_SKILL)) != sha(os.path.join(B, UPDATE_SKILL)):
        # 옛 스킬도 배포판 쪽 이 대본을 돌린다 — 새 절차로 넘어오는 길은 여기다
        w("> **이 볼트의 `dist-sync:update` 스킬은 옛 판이다.** «P0 = 진단뿐»·«적용은 열려 있지 않다»는 옛 판의 말이다.")
        w("> 이 배포판은 적용 장치를 실어 왔다. 사용자에게 알리고 `%s` 를 읽어 그 절차를 따른다(미리 보기, 사람 승인, 적용)."
          % os.path.join(A, UPDATE_SKILL).replace("\\", "/"))
        w("")
    w("- 방향: **%s**  (A=%s → B=%s)" % (mode, A, B))
    w("- A 추적 %d파일 · B 추적 %d파일 (개인 층은 열지 않았다)" % (len(fa), len(fb)))
    w("")
    w("## 층별 요약")
    w("")
    w("| 층 | 새로 들어감 | 내용 다름 | %s |" % ("대상에만(지우는 것 아님)" if mode == "update" else "**지워짐**"))
    w("|---|---:|---:|---:|")
    for lay in ("코어", "씨앗", L_CLAUDE, "미분류"):
        w("| %s | %d | %d | %d |" % (
            lay,
            sum(1 for r in added if layer(r) == lay),
            sum(1 for r in changed if layer(r) == lay),
            sum(1 for r in removed if layer(r) == lay)))
    w("")

    if mode == "update" and plan:
        L += plan_lines(plan)
    if removed and mode == "publish":
        w("## ⛔ 대상 볼트에만 있는 파일 — **지울 목록이 아니다**")
        w("")
        w("여기에는 두 가지가 섞여 있다 — ⑴배포판이 제거한 것 ⑵**대상 볼트가 스스로 만든 것.**")
        w("")
        for r in removed:
            w("- `%s`  (%s 층)" % (r, layer(r)))
        w("")

    for lay, note in (("코어", "통째 교체 가능"),
                      ("씨앗", "**머리말만 갱신 · 항목 보존** — Claude 판단 구간"),
                      (L_CLAUDE, "**§0 보존 · 나머지 교체** — Claude 판단 구간"),
                      ("미분류", "⚠ 층 규칙에 없다. 분류를 정하기 전에는 옮기지 않는다")):
        if mode == "update" and lay in ("코어", L_CLAUDE):     # 위 «할 일» 이 대신한다
            continue
        items = [r for r in added if layer(r) == lay] + [r for r in changed if layer(r) == lay]
        if lay == "코어" and ship is not None:      # 목록 밖은 «통째 교체» 에 넣지 않는다 — 아래 «정할 것»으로
            items = [r for r in items if shipped(ship, r) is not None]
        if not items:
            continue
        w("## %s — %s" % (lay, note))
        w("")
        for r in sorted(set(items)):
            w("- `%s`%s" % (r, "  *(새 파일)*" if r in added else ""))
        w("")

    if mode == "publish" and ship is None:
        w("## ⚠ 배포 목록이 없다 — 옛 동작(층만 보고 싣는다)")
        w("")
        w("`%s` 가 없거나 못 읽는다. 코어 자리의 새 파일이 기본으로 실린다." % SHIP_REL)
        w("")
    if mode == "publish" and ship is not None:
        bad = ship_problems(ship)
        if bad:
            w("## ⛔ 배포 목록의 잘못 — %d줄" % len(bad))
            w("")
            w("여러 기능이 같이 쓰는 자리를 폴더째 적었다. 그 자리의 새 파일이 다시 기본으로 실린다 — 낱개 경로로 적는다.")
            w("")
            w("\n".join("- `%s`" % x for x in bad))
            w("")
        out_list = sorted(r for r in set(added) | set(changed) if layer(r) == "코어" and shipped(ship, r) is None)
        w("## 배포 목록 밖 — 옮기지 않는다(정할 것) — %d건" % len(out_list))
        w("")
        if out_list:
            w("배포판 사용자에게 이 기능이 있는가(부르는 쪽과 내주는 쪽이 배포판에 다 있는가)로 정한다. «배포판 코어가 부른다»는 싣는 까닭이 아니다.")
            w("싣는다 = `%s` 그 기능 칸에 경로를 더함 · 안 싣는다 = `dist-check.py --ack <경로> --always --why \"까닭\"` · 모르면 사용자에게." % SHIP_REL)
            w("")
            w("\n".join("- `%s`%s" % (r, "  *(새 파일)*" if r in added else "") for r in out_list))
            w("")
        drop = sorted(r for r in fb if layer(r) in ("코어", "미분류") and shipped(ship, r) is None)   # 층에서 빼도 숨지 않게
        w("## 배포판에 있는데 목록 밖 — 빼기 후보 — %d건" % len(drop))
        w("")
        if drop:
            w("한 번 잘못 실린 것은 고칠 때마다 다시 실린다 — 여기서 끊는다. 빼면 받는 쪽 업데이트에 «배포판이 뺀 것 휴지통»으로 뜬다(안 고친 판만).")
            w("")
            w("\n".join("- `%s`" % r for r in drop))
            w("")

    if mode == "publish":
        local = load_local_leaks(A)
        allow = load_allow(A)
        leaks = scan_leaks({r: fa[r] for r in (added + changed) if r in fa and (layer(r) != "코어" or shipped(ship, r) is not None)},
                           LEAK + [r for r in (local or []) if r not in LEAK], allow)
        w("## 익명화 후보 — %d건" % len(leaks))
        w("")
        if not has_name_patterns(A):
            w("⚠ `%s` 가 없어 **실명·호칭은 git 이름·메일과 profile 호칭으로만 쟀다.** 다른 이름(별명·저장소 이름)은 «정규식<TAB>이름» 을 한 줄씩 적고 다시 돌린다."
              % LEAK_LOCAL.replace(os.sep, "/"))
            w("")
        w("스크립트는 **찾기만** 한다. 실제 문구는 사람·Claude 가 쓴다 —")
        w("기계 일괄치환이 `<호칭>님이`를 `사용자이`로 만든 전례가 있다(2026-08-03).")
        w("")
        for rel, i, label, txt in leaks[:60]:
            w("- `%s:%d` — %s: `%s`" % (rel, i, label, txt))
        if len(leaks) > 60:
            w("- … 외 %d건" % (len(leaks) - 60))
        w("")
        broken = scan_broken(fb)
        w("## 대상 볼트의 치환 파손 — %d건" % len(broken))
        w("")
        for rel, i, txt in broken:
            w("- `%s:%d` — `%s`" % (rel, i, txt))
        w("")
        # 후보 목록은 볼트 쪽을 60건까지만 보여 준다 — 배포판에 실제로 남은 것은 여기서 전수로 잰다(2026-11-03 플러그인 CSS 주석의 호칭을 놓침)
        # walk 는 개인 폴더에 안 들어가 그 안의 씨앗(설계노트·사용자설명서)을 못 본다 — 실리는 것은 추적 파일 전부다(2026-11-03 개인 프로젝트 이름을 놓침)
        tracked = [p.decode("utf-8", "replace") for p in (git_out(B, "ls-files", "-z") or b"").split(b"\0") if p]
        left = scan_leaks({r: os.path.join(B, r) for r in tracked} if tracked else fb, dist_rules(A), allow)   # 내장 꼴도(세션 id·메일 · 11-22)
        w("## 배포판에 남은 개인 패턴 — %d건" % len(left))
        w("")
        for rel, i, label, txt in left:
            w("- `%s:%d` — %s" % (rel, i, label))
        w("")
        sk_missing, sk_stale = skeleton(A, B)
        w("## 폴더 뼈대 — 배포판에 없는 자리 %d · 남은 옛 자리 %d" % (len(sk_missing), len(sk_stale)))
        w("")
        if sk_missing or sk_stale:
            w("새 설치에 이 폴더가 없으면 그 기능이 첫날부터 막힌다. 맞추기 = `dist-diff.py --a . --b <배포판> --skeleton` 뒤 그 `.gitkeep` 을 커밋에 넣는다(옛 자리는 `git rm`).")
            w("")
        for rel in sk_missing:
            w("- 없음 `%s`" % rel)
        for rel in sk_stale:
            w("- 옛 자리 `%s`" % rel)
        w("")
        named = author_hits(B)
        w("## 올라갈 커밋의 작성자 — 익명이 아닌 것 %d건" % len(named))
        w("")
        if named:
            w("push 전에 작성자를 고친다. 위 익명화 후보는 파일만 보고 이 칸을 보지 않는다.")
            w("")
        for h in named:
            w("- `%s`" % h)
        w("")

    if mode == "update":
        plan, _ = plugins(A, B, dry=True)
        w("## 배포 플러그인 교체 계획 — %d건" % sum(1 for x in plan if x[0] != "·"))
        w("")
        w("승인 뒤 `--apply-plugins` 로만 실행한다. **옵시디언을 닫고** 돌린다(켜 둔 옵시디언은 플러그인 목록을 자기 기억으로 다시 쓴다).")
        w("")
        for x in plan:
            w("- %s %s" % x)
        w("")

    w("## 이 리포트가 하지 않은 것")
    w("")
    w("- 볼트 내용을 **하나도 고치지 않았다**(계획·합본은 `3_시스템/_index/dist-sync/` 에만).")
    w("- 개인 층(`1_수집/`·`notes|sessions|decisions/`·`_index/`·`_claude-memory/`)은 **열지 않았다.**")
    w("- 씨앗 파일의 «머리말과 항목의 경계»는 재지 않았다 — 사람·Claude 가 읽어야 한다.")
    return "\n".join(L) + "\n", (len(added), len(changed), len(removed))


def plugin_dir(root, name):
    return os.path.join(root, ".obsidian", "plugins", name)


def obsidian_running():
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Obsidian.exe", "/NH"],
                             capture_output=True, text=True, errors="replace").stdout
    except OSError:
        return False
    return "obsidian.exe" in out.lower()


def obsidian_has_open(vault):
    """옵시디언이 «이 볼트»를 열어 두었나 — 플러그인 교체를 막을 까닭은 그때뿐이다(다른 볼트만 연 옵시디언은 이 볼트의 플러그인 목록을 다시 쓰지 않는다).
    옵시디언 설정(obsidian.json)의 볼트 목록에서 «open» 표시를 본다. 못 읽으면 조심하는 쪽 = 켜져 있으면 열었다고 본다."""
    if not obsidian_running():
        return False
    cfg = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "obsidian", "obsidian.json")
    try:
        with open(cfg, encoding="utf-8") as f:
            vaults = (json.load(f).get("vaults") or {}).values()
    except (OSError, ValueError):
        return True
    me = os.path.normcase(os.path.normpath(os.path.abspath(vault)))
    return any(v.get("open") and os.path.normcase(os.path.normpath(v.get("path") or "")) == me for v in vaults if isinstance(v, dict))


def plugins(A, B, dry):
    """배포 플러그인 교체 — 들이기(DIST_PLUGINS 폴더를 A 와 같게) + 거두기(RETIRED_PLUGINS 지우기) + 켜짐 목록.
    data.json 은 어느 쪽도 건드리지 않는다. 돌려주는 것 = [(표시, 설명)], 실행 여부."""
    log = []
    names = [d.rstrip("/").rsplit("/", 1)[1] for d in DIST_PLUGINS]
    for n in names:
        src, dst = plugin_dir(A, n), plugin_dir(B, n)
        if not os.path.isfile(os.path.join(src, "manifest.json")):
            # 들일 것이 없는데 거두면 .sheet 를 맡을 플러그인이 하나도 안 남는다
            return log + [("✗", "배포판에 `%s` 가 없다 — 들이기·거두기 모두 멈춤" % n)], False
        want = {f for f in os.listdir(src)
                if os.path.isfile(os.path.join(src, f))
                and f not in DIST_PLUGIN_PERSONAL and not f.endswith(EXCLUDE_EXT)}
        have = {f for f in os.listdir(dst) if os.path.isfile(os.path.join(dst, f))} if os.path.isdir(dst) else set()
        if not dry:
            os.makedirs(dst, exist_ok=True)
        same = 0
        for f in sorted(want):
            s, d = os.path.join(src, f), os.path.join(dst, f)
            if f in have and filecmp.cmp(s, d, shallow=False):
                same += 1
                continue
            log.append(("+", "`%s/%s` %s" % (n, f, "바꿈" if f in have else "넣음")))
            if not dry:
                shutil.copyfile(s, d)
        for f in sorted(have - want - DIST_PLUGIN_PERSONAL):
            log.append(("-", "`%s/%s` 지움(배포판에 없음)" % (n, f)))
            if not dry:
                os.remove(os.path.join(dst, f))
        if same:
            log.append(("·", "`%s` 같은 파일 %d개 그대로" % (n, same)))
        if n in FIRST_ARRIVAL and not os.path.exists(os.path.join(dst, "data.json")):
            log.append(("+", "`%s/data.json` 처음 설정 — 지금 배치·기본 탐색기를 그대로 둔다" % n))
            if not dry:
                write_text(os.path.join(dst, "data.json"), json.dumps(FIRST_ARRIVAL[n], indent=2) + "\n")

    on_path = os.path.join(B, COMMUNITY)
    try:
        with open(on_path, encoding="utf-8") as f:
            on = json.load(f)
    except (OSError, ValueError):
        on = []
    new_on = list(on)
    for old, new in RETIRED_PLUGINS.items():
        d = plugin_dir(B, old)
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                p = os.path.join(d, f)
                if f in DIST_PLUGIN_PERSONAL:
                    log.append(("·", "`%s/%s` 남김(사용자 설정)" % (old, f)))
                elif os.path.isfile(p):
                    log.append(("-", "`%s/%s` 지움(배포판이 거둠 → `%s`)" % (old, f, new)))
                    if not dry:
                        os.remove(p)
            if not dry and not os.listdir(d):
                os.rmdir(d)
        if old in new_on:
            new_on.remove(old)
            log.append(("-", "켜짐 목록에서 `%s` 뺌" % old))
            if new not in new_on:
                new_on.append(new)
                log.append(("+", "켜짐 목록에 `%s` 넣음(`%s` 를 이어 맡음)" % (new, old)))
    if new_on != on and not dry:
        with open(on_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(new_on, indent=2, ensure_ascii=False) + "\n")
    for n in names:
        if n not in new_on:
            log.append(("·", "`%s` 는 꺼져 있다 — 옵시디언 설정 › 커뮤니티 플러그인에서 켠다" % n))
    return log, True


def merge_claude(a_path, b_path):
    """배포판 규약 파일(L_CLAUDE) 본문에 대상의 §0(사용자 칸 · 인터뷰 산출물)을 끼운다. §0 을 어느 한쪽에서 못 찾으면 None — 손으로."""
    with open(a_path, encoding="utf-8") as f:
        ta = f.read()
    if not b_path or not os.path.exists(b_path):
        return ta
    with open(b_path, encoding="utf-8") as f:
        tb = f.read()
    ma, mb = RX_S0.search(ta), RX_S0.search(tb)
    if not ma or not mb:
        return None
    return ta[:ma.start()] + mb.group(0) + ta[ma.end():]


def dist_version(A):
    try:
        return subprocess.run(["git", "-C", A, "describe", "--tags", "--always"],
                              capture_output=True, text=True, errors="replace").stdout.strip()
    except OSError:
        return ""


# ── 판 해시 표 · 합치기 ─────────────────────────────────────────────────────

def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def body(rel, data):
    """견주는 내용 — 줄바꿈 차이는 빼고, 규약 파일은 §0 도 뺀다(인터뷰가 채워 사람마다 다르다)."""
    data = data.replace(b"\r\n", b"\n")
    if rel.endswith(".md"):
        data = RX_SEMLINK.sub(b"", data)   # 찾기 색인이 노트 끝에 쓰는 «관련 노트» 칸 — 받은 사람 색인이 써넣은 것을 «내가 고친 파일»로 세지 않는다
    if rel == L_CLAUDE:
        data = RX_S0.sub(S0_MARK, data.decode("utf-8", "replace"), count=1).encode("utf-8")
    return data


def key_of(rel, data):
    return hashlib.sha256(body(rel, data)).hexdigest()[:12]


def core_zone(rel):
    """표에 오르는 자리 = 배포판이 실어 보낸 코어. 표에 없는 경로는 업데이터가 사용자가 만든 것으로 보고 손대지 않는다."""
    if any(rel.startswith(d) for d in DIST_PLUGINS) or rel == KNOWN_REL:
        return False
    if rel.startswith(KNOWLEDGE + "/") and os.path.basename(rel)[:-3] in SYSDOC_NAMES and rel.endswith(".md"):
        return True        # 시스템 문서 둘(씨앗) — 업데이트가 «안 고친 판»을 가르려고 판을 모은다
    lay = layer(rel)
    return lay in ("코어", L_CLAUDE) or (lay == "미분류" and rel.startswith((".claude/", "3_시스템/")))  # mf:allow-path


def git_out(A, *args, stdin=None):
    r = subprocess.run(["git", "-C", A, *args], capture_output=True, input=stdin)
    return r.stdout if r.returncode == 0 else None


def build_known(A):
    """배포판 이력과 설치 태그의 모든 커밋에서 코어 자리의 판을 모아 표를 쓴다 → (경로 수, 판 수).
    태그는 설치 태그 꼴만 — 배포판 worktree 는 제작자 저장소와 .git 을 나눠 쓰므로 다른 태그의 파일 이름이 새지 않게."""
    revs = (git_out(A, "rev-list", "HEAD", "--tags=v*-template") or b"").split()
    if not revs:
        raise SystemExit("git 이력이 없다: %s" % A)
    blobs = {}
    for rev in revs:
        for ent in (git_out(A, "ls-tree", "-r", "-z", rev.decode()) or b"").split(b"\0"):
            if ent:
                meta, path = ent.split(b"\t", 1)
                _, kind, blob = meta.decode().split()
                path = path.decode("utf-8", "replace")
                if kind == "blob" and core_zone(path):
                    blobs.setdefault(path, set()).add(blob)
    ids = sorted({b for s in blobs.values() for b in s})
    raw = git_out(A, "cat-file", "--batch", stdin=("\n".join(ids) + "\n").encode())
    data, i = {}, 0
    for blob in ids:
        j = raw.index(b"\n", i)
        size = int(raw[i:j].split()[2])
        data[blob] = raw[j + 1:j + 1 + size]
        i = j + 1 + size + 1
    table = {p: {key_of(p, data[b]): b[:16] for b in sorted(s)} for p, s in sorted(blobs.items())}
    # 표는 줄지 않는다 — 이력을 고쳐 써서 옛 판이 이력에서 사라져도 그 판을 받은 사용자의 파일은 «안 고친 파일»이다(2026-11-03)
    for p, vers in (load_known(A) or {}).items():
        if core_zone(p):
            table[p] = {**vers, **table.get(p, {})}
    write_text(os.path.join(A, KNOWN_REL), json.dumps({"schema": 1, "rev": revs[0].decode()[:12], "paths": table},
                                                      ensure_ascii=False, indent=0, sort_keys=True) + "\n")
    return len(table), sum(len(v) for v in table.values())


def load_known(A):
    try:
        with open(os.path.join(A, KNOWN_REL), encoding="utf-8") as f:
            return json.load(f)["paths"]
    except (OSError, ValueError, KeyError):
        return None


def closest_base(A, rel, mine, vers, new):
    """사용자 판과 가장 가까운 과거 판 = 합치기 기준 → (기준, 닮은 정도). 배포판 저장소에 없으면(얕은 복제) (None, 0).
    새 판은 기준에서 뺀다 — 기준으로 삼으면 «배포판이 안 바꿨다»가 되어 새 판의 변경을 버린다(한 줄 더한 판이 새 판과 더 닮아 보였다).
    표에 새 판 하나뿐일 때만 새 판이 기준이다(그 판에서 사용자가 고친 것)."""
    ml = mine.decode("utf-8", "replace").splitlines()

    def likeness(data):
        return difflib.SequenceMatcher(None, ml, data.decode("utf-8", "replace").splitlines(), autojunk=False).ratio()

    vers = vers or {}
    if set(vers) == {key_of(rel, new)}:
        return new, likeness(new)
    best, best_r = None, 0.0
    for blob in sorted(set(vers.values())):
        data = git_out(A, "cat-file", "blob", blob)
        if data is not None:
            data = body(rel, data)
            r = likeness(data)
            if data != new and (best is None or r > best_r):
                best, best_r = data, r
    return best, best_r


def json3(base, mine, new):
    """값 단위 3자 합치기 — 사용자가 더한 키·목록 항목을 살리고, 둘 다 바꾼 값은 사용자 것을 쓴다."""
    if mine == base:
        return new
    if new == base or mine == new:
        return mine
    if isinstance(mine, dict) and isinstance(new, dict):
        b = base if isinstance(base, dict) else {}
        out = {}
        for k in list(new) + [k for k in mine if k not in new]:
            v = json3(b.get(k, MISSING), mine.get(k, MISSING), new.get(k, MISSING))
            if v is not MISSING:
                out[k] = v
        return out
    if isinstance(mine, list) and isinstance(new, list):
        b = base if isinstance(base, list) else []
        return [x for x in new if x in mine or x not in b] + [x for x in mine if x not in b and x not in new]
    return mine


def merge_file(mine, base, new, union=False):
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for name, data in (("mine", mine), ("base", base), ("new", new)):
            paths.append(os.path.join(d, name))
            with open(paths[-1], "wb") as f:
                f.write(data)
        r = subprocess.run(["git", "merge-file", "-p"] + (["--union"] if union else []) + paths, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def added_only(mine, base):
    """사용자 변경이 줄 추가뿐이면 더한 줄들, 고치거나 지운 곳이 있으면 None."""
    ml, bl = mine.split(b"\n"), base.split(b"\n")
    lines = []
    for tag, _, _, j1, j2 in difflib.SequenceMatcher(None, bl, ml, autojunk=False).get_opcodes():
        if tag == "insert":
            lines += ml[j1:j2]
        elif tag != "equal":
            return None
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines or None


def merge3(A, rel, mine, new, vers):
    """사용자가 고친 파일 = 사용자 변경 + 배포판 변경 → (합친 내용, None) · 못 합치면 (None, 까닭). 못 합친 파일은 건드리지 않는다."""
    base, like = closest_base(A, rel, mine, vers, new)
    if rel in LINE_FILES:
        out = merge_file(mine, base if base is not None else b"", new, union=True)
        return (out, None) if out is not None else (None, "합치기 실패")
    if base is None:
        return None, "기준 판이 없다(사용자가 같은 이름으로 만든 파일이거나 얕은 복제)"
    if like < MIN_LIKENESS:
        return None, "같은 이름의 다른 파일로 보인다"
    if rel.endswith(".json"):
        try:
            merged = json3(json.loads(base), json.loads(mine), json.loads(new))
        except ValueError:
            return None, "JSON 을 못 읽는다"
        return (json.dumps(merged, ensure_ascii=False, indent=2) + "\n").encode("utf-8"), None
    out = merge_file(mine, base, new)
    if out is None and rel.endswith(".md"):
        # 규칙 글에 줄만 더한 것이 가장 흔한 수정이다 — 배포판이 근처를 고쳤어도 잃지 않게 새 판 끝에 붙인다
        lines = added_only(mine, base)
        if lines:
            return new.rstrip(b"\n") + b"\n\n" + b"\n".join(lines) + b"\n", None
    if out is None:
        return None, "같은 곳을 양쪽이 고쳤다"
    if rel.endswith(".py"):
        try:
            compile(out, rel, "exec")
        except (SyntaxError, ValueError):
            return None, "합친 결과가 파이썬 문법에 어긋난다"
    return out, None


def update_plan(A, B):
    """업데이트 계획 = fileops update 의 입력(P1 · 2026-10-29 R3 · 판 해시 표 2026-11-03).
    코어: 없으면 넣음 · 표에 있는 판(안 고침)이면 새 판 · 표에 없으면(사용자가 고침) 합치고, 못 합치면 그대로 두고 conflicts 로 알린다.
    규약 파일 L_CLAUDE: 배포판 본문 + 대상 §0 · §0 밖을 고쳤으면 같은 방식으로 합침.
    배포판이 뺀 파일: 표에 있는 판이면 휴지통 · 고쳤으면 남김 · 표에 없는 경로(사용자가 만든 것)는 손대지 않는다.
    씨앗: 없는 것만 넣는다(뿌리 칸만 — 내용 층은 fileops 가 막는다) · 배포 플러그인 = --apply-plugins 몫.
    이 함수는 계획·합본을 `_index/dist-sync/`(모듈 상태 칸)에만 쓴다 — 코어를 바꾸는 것은 코어 fileops(ADR-018) + 게이트 한 번."""
    fa, fb = walk(A), walk(B)
    fa = {r: p for r, p in fa.items() if not r.startswith(REPO_ONLY)}       # 저장소 전용 자리(이슈 틀 등)는 받는 볼트로 안 옮김
    known = load_known(A)
    head = {"source": os.path.abspath(A), "version": dist_version(A)}
    if known is None:
        return dict(head, error="배포판에 판 해시 표(`%s`)가 없다 — 고친 파일을 가릴 수 없어 계획을 내지 않는다." % KNOWN_REL)
    state = os.path.join(B, "3_시스템", "_index", "dist-sync")
    ops, notes, conflicts, kept = [], [], [], []
    # 이미 합친 결과 — 사용자 판·새 판이 그대로면 다시 합치지 않는다(다시 돌려도 계획 0건)
    done_p = os.path.join(state, "합본.json")
    try:
        with open(done_p, encoding="utf-8") as f:
            done = json.load(f)
    except (OSError, ValueError):
        done = {}

    def stash(kind, rel, data):
        p = os.path.join(state, kind, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
        return os.path.abspath(p)

    def merged_before(rel):
        return done.get(rel) == [key_of(rel, read_bytes(fb[rel])), key_of(rel, read_bytes(fa[rel]))]

    for r in sorted(fa):
        if any(r.startswith(d) for d in DIST_PLUGINS):
            continue
        lay = layer(r)
        if lay == "코어":
            if r not in fb:
                ops.append({"op": "put", "rel": r, "src": os.path.abspath(fa[r]), "why": WHY_NEW})
            elif sha(fa[r]) == sha(fb[r]):
                continue
            elif r == KNOWN_REL or sha(fb[r]) in known.get(r, {}):
                ops.append({"op": "put", "rel": r, "src": os.path.abspath(fa[r]), "why": WHY_REPLACE})
            elif r in KEEP_IF_MODIFIED:
                kept.append(r)
            elif not merged_before(r):
                mine, new = body(r, read_bytes(fb[r])), read_bytes(fa[r])
                out, why = merge3(A, r, mine, body(r, new), known.get(r))
                if out is None:
                    conflicts.append({"rel": r, "new": stash("충돌", r, new), "why": why})
                elif out != mine:
                    ops.append({"op": "put", "rel": r, "src": stash("합본", r, out), "why": WHY_MERGED})
                    done[r] = [key_of(r, out), key_of(r, new)]
        elif lay == L_CLAUDE:
            merged = merge_claude(fa[r], fb.get(r))
            if merged is None:
                notes.append("%s §0 을 한쪽에서 못 찾음 — 넣지 않음(손으로)" % L_CLAUDE)
                continue
            why = WHY_NEW
            if r in fb:
                why = WHY_REPLACE
                mine, new = body(r, read_bytes(fb[r])), body(r, read_bytes(fa[r]))
                if merged_before(r):
                    continue
                if mine != new and key_of(r, mine) not in known.get(r, {}):     # §0 밖을 사용자가 고쳤다
                    out, wh = merge3(A, r, mine, new, known.get(r))
                    if out is None:
                        conflicts.append({"rel": r, "new": stash("충돌", r, merged.encode("utf-8")), "why": wh})
                        continue
                    s0 = RX_S0.search(read_bytes(fb[r]).replace(b"\r\n", b"\n").decode("utf-8")).group(0)
                    merged, why = out.decode("utf-8").replace(S0_MARK, s0, 1), WHY_MERGED
                    done[r] = [key_of(r, out), key_of(r, new)]
            cur = None
            if r in fb:
                with open(fb[r], encoding="utf-8") as f:
                    cur = f.read()
            if cur != merged:
                out = os.path.join(state, L_CLAUDE.replace(".md", ".merged.md"))
                write_text(out, merged)
                ops.append({"op": "put", "rel": r, "src": os.path.abspath(out), "why": why})
        elif lay == "씨앗" and r not in fb and (os.path.dirname(r) in (KNOWLEDGE, "3_시스템") or r in SEED_SNIPPETS):  # mf:allow-path
            ops.append({"op": "put", "rel": r, "src": os.path.abspath(fa[r]), "why": WHY_SEED})
        elif lay in ("씨앗", "미분류") and (r not in fb or sha(fa[r]) != sha(fb[r])):
            notes.append("%s 층이라 넣지 않음: %s" % (lay, r))
    sysdocs(A, B, known, ops, kept, stash)
    for r, vers in sorted(known.items()):
        if r not in fa and r in fb:
            if sha(fb[r]) in vers:
                ops.append({"op": "remove", "rel": r, "why": WHY_REMOVED})
            else:
                kept.append(r + " (배포판이 뺐지만 사용자가 고쳤다)")
    write_text(done_p, json.dumps(done, ensure_ascii=False, indent=1) + "\n")
    return dict(head, ops=ops, notes=notes, conflicts=conflicts, kept=kept)


def find_sysdoc(name, vault):
    """시스템 문서 자리 — 역할 표(roles.json)로 찾고, 옛 판 볼트라 표가 없으면 지식 칸(2_지식)을 이름으로 훑는다(볼트 상대 · 없으면 None)."""
    try:
        return roles.find_note(name, vault=vault)
    except (OSError, ValueError, KeyError):
        pass
    root = os.path.join(vault, "2_지식")  # mf:allow-path — 역할 표가 없는 옛 판 볼트의 지식 칸
    want = name.lower() + ".md"
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if not d.startswith("."))
        for f in sorted(fns):
            if f.lower() == want:
                return os.path.relpath(os.path.join(dp, f), vault).replace("\\", "/")
    return None


def sysdocs(A, B, known, ops, kept, stash):
    """시스템 문서 둘(설계노트·사용자설명서 · 씨앗) — walk 는 개인 칸에 안 들어가 따로 본다(이름으로 찾음 · 자리는 볼트마다 다를 수 있음).
    없으면 넣음 · 견주는 내용(body = «관련 노트» 칸·줄바꿈 뺌)이 같으면 그대로 · 사용자 판이 과거 공개 판(표)과 같으면 새 판으로 ·
    다르면(사용자가 고침) 그대로 두고 kept 에 «새 판 있음 · 내가 고친 판이라 그대로 둠 · 새 판 자리» 한 줄."""
    for name in SYSDOC_NAMES:
        ra = find_sysdoc(name, A)
        if not ra:
            continue
        new = read_bytes(os.path.join(A, *ra.split("/")))
        rb = find_sysdoc(name, B)
        if not rb:
            ops.append({"op": "put", "rel": ra, "src": os.path.abspath(os.path.join(A, *ra.split("/"))), "why": WHY_SEED})
            continue
        mine = read_bytes(os.path.join(B, *rb.split("/")))
        if body(ra, mine) == body(ra, new):
            continue
        k = key_of(ra, mine)
        if k in known.get(ra, {}) or k in known.get(rb, {}):
            ops.append({"op": "put", "rel": rb, "src": os.path.abspath(os.path.join(A, *ra.split("/"))), "why": WHY_REPLACE})
        else:
            kept.append("%s (새 판 있음 · 내가 고친 판이라 그대로 둠 · 새 판 = %s)" % (rb, stash("새 판", rb, new)))


def write_text(path, text):
    # ④ 쓰기는 encoding 명시 + newline="\n" 고정
    #    (CRLF churn 방지 — incident-2026-07-04-writer-crlf-eol-churn)
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main():
    ap = argparse.ArgumentParser(description="두 볼트의 코어 괴리를 층별로 진단하고 업데이트 계획을 낸다")
    ap.add_argument("--a", help="원본 볼트 경로(가져올 쪽)")
    ap.add_argument("--b", help="대상 볼트 경로(받을 쪽)")
    ap.add_argument("--mode", choices=["update", "publish"])
    ap.add_argument("--out", help="리포트 저장 경로(생략 시 stdout)")
    ap.add_argument("--apply-plugins", action="store_true",
                    help="배포 플러그인 교체를 실행한다(update 리포트의 계획을 승인한 뒤에만)")
    ap.add_argument("--plan-out", help="(update) 업데이트 계획 JSON 저장 경로 — 실행은 배포판의 fileops.py update 가 한다")
    ap.add_argument("--build-known", metavar="배포판", help="(publish) 배포판 이력에서 판 해시 표를 만든다")
    ap.add_argument("--ship", metavar="파일", help="(publish) 배포 목록 초안으로 미리 잰다(기본 = %s)" % SHIP_REL)
    ap.add_argument("--skeleton", action="store_true", help="(publish) 배포판 작업 폴더의 폴더 뼈대(.gitkeep)를 ship.json «뼈대»에 맞춘다")
    a = ap.parse_args()
    if a.build_known:
        n_paths, n_vers = build_known(os.path.abspath(a.build_known))
        print("판 해시 표: 경로 %d · 판 %d" % (n_paths, n_vers))
        return 0
    if not (a.a and a.b):
        ap.error("--a 와 --b 가 필요하다")
    if not (a.mode or a.apply_plugins or a.skeleton):
        ap.error("--mode · --apply-plugins · --skeleton 중 하나가 필요하다")

    for p in (a.a, a.b):
        if not os.path.isdir(p):
            print("경로 없음: %s" % p, file=sys.stderr)
            return 2

    if a.skeleton:
        missing, stale = skeleton(os.path.abspath(a.a), os.path.abspath(a.b), apply=True)
        for rel in missing:
            print("만듦 %s" % rel)
        for rel in stale:
            print("지움 %s" % rel)
        print("폴더 뼈대: 만듦 %d · 지움 %d — 커밋에 넣는다(지운 것은 git rm)" % (len(missing), len(stale)))
        want_now = missing + [r for r in skeleton(os.path.abspath(a.a), os.path.abspath(a.b))[0] if r not in missing]
        blocked = [r for r in want_now if (git_out(os.path.abspath(a.b), "check-ignore", "-q", r) is not None)]
        for r in blocked:
            print("⚠ 무시 목록이 막음: %s — 배포판 무시 목록에 `!<층>/**/.gitkeep` 줄이 있어야 실린다" % r)
        return 1 if blocked else 0

    if a.apply_plugins:
        if obsidian_has_open(a.b):
            print("옵시디언이 이 볼트를 열어 두었다 — 옵시디언을 닫고 이 명령만 다시 돌린다(켜 둔 옵시디언은 플러그인 목록을 자기 기억으로 다시 쓴다). 코어·이전은 이미 끝났으면 다시 안 한다.",
                  file=sys.stderr)
            return 3
        log, ok = plugins(os.path.abspath(a.a), os.path.abspath(a.b), dry=False)
        for x in log:
            print("%s %s" % x)
        return 0 if ok else 1

    plan = update_plan(os.path.abspath(a.a), os.path.abspath(a.b)) if a.mode == "update" else None
    text, (n_add, n_chg, n_del) = report(os.path.abspath(a.a), os.path.abspath(a.b), a.mode, plan, a.ship)

    # ⑤ 실측 게이트 — "산출물 존재 ≠ 완료". 괴리 0이면 그렇다고 자백한다.
    if n_add + n_chg + n_del == 0:
        print("괴리 0 — 두 볼트의 코어가 같다.", file=sys.stderr)

    if a.out:
        write_text(a.out, text)
        print("작성: %s (새 %d · 다름 %d · 대상에만 %d)" % (a.out, n_add, n_chg, n_del))
    else:
        print(text)
    if a.plan_out:
        if a.mode != "update":
            print("--plan-out 은 --mode update 에서만", file=sys.stderr)
            return 2
        if plan.get("error"):
            print(plan["error"], file=sys.stderr)
            return 2
        write_text(a.plan_out, json.dumps(plan, ensure_ascii=False, indent=1) + "\n")
        print("계획: %s (바꾸기·넣기·빼기 %d · 못 합침 %d · 사용자 판 남김 %d · 손으로 %d · 배포판 %s)"
              % (a.plan_out, len(plan["ops"]), len(plan["conflicts"]), len(plan["kept"]), len(plan["notes"]), plan["version"] or "?"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
