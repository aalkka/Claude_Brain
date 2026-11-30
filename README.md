# 외부뇌 (External Brain)

Obsidian 볼트 + Claude Code 개인 지식 시스템. 토큰 최적화·맥락 복원·답변 질을 위한 1인 지식관리.

## 필수 요건
- **Windows** (훅이 PowerShell — 현재 Windows 전용. 타 OS는 훅 스크립트 포팅 필요)
- **Git for Windows**(Git Bash 포함 — 훅 하나가 Bash 문법) · Claude Code v2.1.59+(구독 로그인 · 받기 = PowerShell 에 `irm https://claude.ai/install.ps1 | iex` · 끝에 «not in your PATH» 가 나오면 설치 6단계의 PATH 한 줄을 친다) · Obsidian
  - 사용량 한도: 가장 낮은 등급 계정의 진짜 한도로는 재지 않았고, 가짜 한도로 멈춤·안내를 쟀다(배경 대본이 «멈춤(사용량 한도)»과 다시 쓸 수 있는 때를 말하고 멈춤 · 옵시디언 대화창 화면은 안 잼).
- 선택: Node.js(웹페이지 읽기 도구 `defuddle` · 삼성노트 `.sdocx` 색인) · MS Word(docx 를 PDF 로) · 크롬(수집 창이 글을 여는 브라우저)
- **Microsoft Visual C++ 재배포 패키지(x64)** — 없으면 검색 모델(torch)이 «c10.dll … WinError 126»으로 안 뜬다. 다른 프로그램이 이미 깔아 둔 PC 가 많다 · 없으면 `aka.ms/vs/17/release/vc_redist.x64.exe` 를 받아 실행(«볼트 밖 설정 점검»이 잰다).
- **Python 3.10~3.14 — python.org 설치판**(3.15 이상은 아직 문서 색인 꾸러미 `markitdown` 이 옛 0.0.2 로만 깔려 docx·pptx·xlsx 색인이 안 된다 — 노란 «Download Python» 단추 대신 «Looking for a specific release?» 에서 3.14 · `py` 실행기가 함께 깔린다 · 훅·대본이 `py -3` 으로 부른다 · Microsoft Store 판은 `py` 가 없어 훅 절반이 안 돈다 — `brain.py doctor` 의 «파이썬» 줄로 확인) + `sentence-transformers`(하이브리드 검색) + `markitdown`·`pypdfium2`·`pillow`·`olefile`(원본 색인 — PDF·Office·한글·그림).
  첫 검색 시 임베딩 모델(기본 `intfloat/multilingual-e5-small`, ~470MB)을 자동 내려받아 로컬 인덱스를 만든다. 첫 색인은 PC 에 따라 몇 분에서 십여 분(코어 2개 PC 에서 12분 넘게 잼) — 도는 동안 «색인 만드는 중 · k/N 조각» 줄이 나온다.

## 설치
1. 이 저장소를 받는다(주소 = 이 페이지 초록 «Code» 단추 › HTTPS · 태그를 붙이지 않는다 — 옛 태그는 옛 판이다):
   ```
   git clone <이 저장소 주소> <내볼트경로>
   cd <내볼트경로>
   git remote rename origin dist
   git remote set-url --push dist no-push://dist-is-fetch-only
   git branch --show-current
   ```
   마지막 줄이 `main` 을 내면 됐다. 아무것도 안 내면(태그로 받은 경우) `git switch -c main` 을 한 번 친다 — 가지가 없으면 세션 커밋이 고아가 된다.
   가운데 두 줄 = 이 저장소(배포판 템플릿)는 **받기만** 한다. 받은 곳의 이름을 `dist` 로 바꾸고 그쪽 push 를 막는다 — 그대로 두면 내 노트가 공개 템플릿으로 올라갈 수 있다. 업데이트(받기)는 그대로 된다. `origin` 은 7단계에서 내 비공개 개인 저장소로 세운다. `git remote -v` 가 `dist … (fetch)` 와 `dist no-push://… (push)` 두 줄만 내면 됐다.
   `<내볼트경로>` 는 짧게 둔다(영문 140자 · 한글이 많으면 80자 이하). 더 길면 윈도의 260자 경로 제한에 걸려 받기가 `failed to create directory`·`failed to unlink` 로 멈춘다 — 그때는 먼저 `git config --global core.longpaths true` 를 치고 다시 받는다. 한글이 많은 경로가 90자쯤 넘으면 longpaths 를 켜도 `'$GIT_DIR' too big` 으로 멈춘다(git 이 경로를 바이트로 셈 · 한글 한 자 = 3바이트) — 그때는 위 첫 두 줄(`git clone`·`cd`) 대신 아래 세 줄로 받고 그 뒤 줄(`git remote rename …` 부터)은 그대로 친다:
   ```
   git init -b main <내볼트경로>; cd <내볼트경로>
   git remote add origin <이 저장소 주소>
   git pull origin main
   ```
2. **git 훅 활성**(secret 차단 게이트) **+ 이름·메일**(자동 커밋에 필요 · 이 볼트에만):
   ```
   git config core.hooksPath 3_시스템/hooks
   git config user.name "<이름>"
   git config user.email "<메일>"
   ```
   (훅을 안 켜면 secret-scan 이 조용히 안 돈다 — 건강 줄이 «볼트 밖 설정 안 됨»으로 알린다.)
3. **Python 의존성**:
   ```
   py -3 -m pip install sentence-transformers "markitdown[docx,pptx,xlsx]" "lxml<6.2" pypdfium2 pdfplumber pillow olefile psutil
   ```
   (`sentence-transformers`=하이브리드 검색 · `"lxml<6.2"` = lxml 6.2.0 에서는 docx 가 모두 «추출 실패»(markitdown 의 docx 앞처리가 `w:` 이름공간을 잃음) — 이미 6.2.0 이 깔렸으면 이 줄을 다시 치면 내려간다 · `psutil` = 자동 재시작·되찾기가 프로세스를 읽음 · 나머지 = `3_시스템/ingest.py` 원본 색인(PDF 글자·쪽 그림 · docx·pptx·xlsx · hwp). 그림 쪽 글자는 윈도우 내장 OCR 로 읽는다(한국어 윈도우면 설치 없음 · 아니면 설정 › 시간 및 언어 › 언어 추가 › 한국어 · «광학 문자 인식» 체크). 강GPU가 bge-m3 티어로 올릴 때만 CUDA torch 별도:
   `py -3 -m pip install torch --index-url https://download.pytorch.org/whl/cu121`)
4. **첫 인덱스 빌드**(최초 1회 수동 — 모델 ~470MB 다운로드 + 임베딩이 세션 훅 타임아웃을 넘길 수 있어 수동 권장):
   ```
   py -3 3_시스템/search.py --rebuild
   ```
5. Obsidian에서 이 폴더를 볼트로 열기. 신뢰 창에서 «작성자를 신뢰하고 플러그인 사용하기»(영문 화면 «Trust author and enable plugins»)를 고르면 동봉 플러그인 **Brain Source**가 켜진다 — 원본(PDF·docx·pptx·xlsx·hwp·csv·html)을 옵시디언 안에서 보고 고치고, 엑셀식 `.sheet` 를 편집하고, 같은 이름 md 를 원본 아래 메모 칸으로 붙인다. 원본은 기본으로 보호(읽기 전용) 상태로 열린다.
   (선택) 옵시디언 설정 › 일반 › «명령줄 인터페이스» 켜기 — 파일을 옮길 때 옵시디언이 링크를 함께 고친다.
   옵시디언 안 대화창(볼트의 Claude)은 6단계에서 볼트 폴더 신뢰를 수락한 뒤 쓴다 — 대화창은 신뢰 창을 띄우지 못해, 그 전에는 허용 규칙과 플러그인 스킬(수집 창·배포판 받기·모듈 점검·자체 절전)이 빠진 채 돈다(바깥 설정 점검의 «볼트 폴더 신뢰» 줄이 알린다).
6. 폴더에서 `claude` 실행(윈도 11 기본 «터미널» = Windows Terminal 에서 — 영어 윈도의 옛 «Windows PowerShell» 창은 한글을 빈칸으로 그린다 · 윈도 10 이면 Microsoft Store 에서 «Windows Terminal») → 트러스트 수락(«Yes, proceed») → `/login` 으로 Claude 구독 계정 로그인(API 키 환경 변수는 두지 않는다).
   `claude` 를 «찾을 수 없다»고 하면: Claude Code 설치 명령이 실행 파일을 `%USERPROFILE%\.local\bin` 에 두고 PATH 에는 안 넣은 것이다. 터미널에 아래 한 줄을 붙여 넣고 터미널을 다시 연다.
   ```
   [Environment]::SetEnvironmentVariable('Path', ([Environment]::GetEnvironmentVariable('Path', 'User') + ';' + $env:USERPROFILE + '\.local\bin'), 'User')
   ```
7. 첫 세션에 "⚠ 개인화 미완료" → `setup-interview` 실행(~10분). **네이티브 메모리 볼트 리다이렉트(옵션R)**·호칭·언어·톤·하드웨어(임베딩 모델 자동)·**개인 백업 repo 연결**.
   → **개인 repo를 연결하기 전까지 자동 push는 비활성**(개인정보 보호). 인터뷰가 `origin`을 개인 repo로 설정한다.
8. **볼트 밖 설정 점검** — Claude 에게 «바깥 설정 점검». 빠진 설치·설정을 재서 Claude 가 할 수 있는 것은 묻고 대신 하고, 사람이 할 것(앱 화면·로그인·관리자 권한)은 한 단계씩 안내한다. 목록 = `.claude/skills/dist-sync/external.json`.
   받는 문(탐색기 우클릭 «외부뇌 받은함으로»·`Ctrl+Alt+B`·왼쪽 «받은함» 즐겨찾기)도 이 점검에서 켠다 — «받는 문 켜 줘». 안 켜도 옵시디언 `1_수집/받은함` 폴더로 끌어 넣으면 같다.
   이 판에 없는 것: 학교 LMS 수집 · 웹 공지 정기 받기(수집 창 «지금 받기»로 받는다).
9. 끝. 옵시디언에서 **홈 › 관리 › 튜토리얼**로 실제 화면에서 한 단계씩 익힌다. 재보정은 언제든 `/재보정`.

## 업데이트 — 새 배포판이 나왔을 때

> **2026-11 판은 폴더 체계가 바뀌었다** — `notes` → `분야` · `sessions` → `기록` · `decisions` → `일/외부뇌/결정` · `1_수집/학교` → `배움`. 업데이터가 이전 파일(`3_시스템/migrations/`)로 옮기고, 링크와 옵시디언 설정(책갈피·그래프·열린 탭)을 고치고, 되돌릴 수 있다.

> **먼저 읽을 것.** 업데이트는 «내 볼트에 배포판의 코어를 들이고, 내가 쓰고 고친 것은 지키는 일»이다. `git pull`로 하면 안 된다 — 배포판이 추적하는 파일 중 `recent.md`·`open-loops.md`·`MOC.md`·`profile.md`·`CLAUDE.md`·`3_시스템/config.json` 여섯은 **설치 후 내가 매일 쓰는 파일**이라 충돌이 나고 업데이트가 멈춘다. `git checkout dist/main -- <경로>` 로 골라 받는 것도 안 된다 — 코어 대본끼리 서로 기대고 있어 빠진 파일이 있으면 찾기·기록이 멈춘다.

### 파일은 네 층이다 (이 표가 전부다)

| 층 | 무엇 | 업데이트 때 |
|---|---|---|
| **코어** | `.claude/skills/**` · `.claude/settings.json` · `.claude/output-styles/**` · `3_시스템/hooks/**` · `3_시스템/search.py` · `session-stub.py` · `tokens.py` · `conventions.md` · 코어 대본(`fileops`·`brain`·`roles`·`follow` 등) · `ingest.py` · `ingest_vision.py` · `3_시스템/_ref/**` · `3_시스템/_eval/**` · `.gitignore` · `.gitattributes` · 동봉 플러그인(설정 `data.json` 제외) | **안 고친 파일은 새 판으로.** 내가 고친 파일은 내 수정과 합치고, 못 합치면 그대로 두고 묻는다. 옛 판은 휴지통(30일). 배포판이 뺀 파일은 안 고친 것만 휴지통으로. 내가 만든 파일은 손대지 않는다 |
| **씨앗** | `2_지식/recent.md` · `open-loops.md` · `MOC.md` · `profile.md` · `3_시스템/config.json` · `2_지식/주제.md` · `보존.md` · `2_지식/일/외부뇌/설계노트.md` · `사용자설명서.md` | **덮어쓰지 않는다.** 뿌리 칸에 없는 것만 넣는다. 머리말(사용법 안내)을 새로 하고 싶으면 손으로 |
| **`CLAUDE.md`** | — | **§0(내 호칭·말투)은 그대로, 나머지는 새것으로.** §0 밖에 내가 더한 줄이 있으면 합치고, 못 합치면 그대로 두고 묻는다 |
| **개인** | `1_수집/**` · `2_지식` 의 나머지 · `3_시스템/_index/**` · `3_시스템/_claude-memory/**` · `.claude/settings.local.json` · `.obsidian/plugins/*/data.json` | **내용을 바꾸지 않는다.** 폴더 체계가 바뀔 때만 이전 파일대로 옮기고 경로 링크를 고친다 |

내가 고쳤는지는 배포판에 실린 판 해시 표(`.claude/skills/dist-sync/known-hashes.json`)로 가른다. 과거 공개 판과 같으면 안 고친 파일이다. 줄바꿈 차이는 고친 것으로 치지 않는다.

---

### 순서 (어느 판에서 올라오든 같다)

**1단계 — 지금 상태를 저장한다**

```
cd <내볼트경로>
git add -A
git commit -m "update 전 상태 저장"
```

`nothing to commit` 이 나오면 저장할 변경이 없는 것이다 — 그대로 다음 단계로. (한 줄씩 치면 윈도 PowerShell·Git Bash 어디서나 된다.)

**2단계 — 배포판을 내 볼트 옆 폴더에 펼친다 (내 파일은 안 바뀐다)**

```bash
git remote add dist <설치할 때 clone 한 그 URL>
git remote set-url --push dist no-push://dist-is-fetch-only
git fetch dist
git worktree add ../brain-dist dist/main
```

- 이미 있다는 오류(`remote dist already exists`)가 나면 정상이다. 나머지 줄만 실행한다.
- `origin`은 내 개인 백업 repo다. **건드리지 않는다.** 단 `git remote -v` 의 `origin` 이 배포판 주소(설치할 때 clone 한 그 URL)면 첫 줄 대신 `git remote rename origin dist` 를 친다 — 그대로 두면 자동 push 가 공개 템플릿으로 간다.
- 둘째 줄 = dist 는 받기만 한다(push 막음 · 받기는 그대로).

**3단계 — Claude 에게 맡긴다**

> *"`../brain-dist/.claude/skills/dist-sync/skills/update/SKILL.md` 절차대로 이 볼트를 업데이트해줘."*

내 볼트의 업데이트 스킬이 «P0 = 진단뿐»이라고 말하면 옛 판이다. 위 파일이 맞다. 절차는 미리 보기 → 내 승인 1번 → 적용이고, 승인 전에는 아무것도 바뀌지 않는다.

**4단계 — 미리 보기에서 이 넷을 먼저 본다**

- **못 합친 파일** — 내 수정과 배포판 변경이 같은 곳에 있다. 파일마다 그대로 둘지, 새 판으로 할지, Claude 가 합친 안을 볼지 고른다.
- **내 수정과 합친 파일** — 내가 고친 기억이 맞는지.
- **배포판이 뺀 파일** — 휴지통으로 간다(30일).
- **이전** — 무엇이 어디로 가는지와, 고치지 않고 알리기만 하는 옛 경로(기억·플러그인 설정·내 대본).

**5단계 — Obsidian 을 닫고 승인한다**

Claude 가 적용 명령을 치면 Claude 창에 승인 창이 **한 번** 뜬다(«업데이트·이전 적용» · 파일마다 묻지 않는다). 4단계의 넷을 본 뒤에 승인한다. 승인 창이 떠 있는 동안에는 아무것도 바뀌지 않는다.

켜 둔 Obsidian 은 플러그인 목록과 열린 탭을 자기 기억으로 다시 쓴다. 처음 들어오는 플러그인은 켜지 않으며, 켜도 지금 배치와 기본 탐색기를 바꾸지 않는다(새 탐색기는 Brain Base 설정 «기본 탐색기 대신 쓰기»).

**6단계 — 뒷정리**

```bash
git worktree remove ../brain-dist
```

**7단계 — 새 세션으로 다시 연다.** 스킬·훅 변경은 **세션을 다시 시작해야 적용된다.** Claude 에게 찾기 색인 다시 만들기를 맡긴다(옮긴 자리를 찾기가 알게 · 몇 분 걸림).

손으로 하려면 3~5단계 대신 이렇게 한다.

```bash
py -3 ../brain-dist/.claude/skills/dist-sync/scripts/dist-diff.py --a ../brain-dist --b . --mode update --out "3_시스템/_index/dist-sync/update.md" --plan-out "3_시스템/_index/dist-sync/update-plan.json"
py -3 ../brain-dist/3_시스템/fileops.py --vault . update "3_시스템/_index/dist-sync/update-plan.json"
py -3 ../brain-dist/3_시스템/fileops.py --vault . migrate --from ../brain-dist/3_시스템/migrations
```

여기까지는 미리 보기다. `3_시스템/_index/dist-sync/update.md` 를 읽은 뒤 Obsidian 을 닫고 적용한다.

```bash
py -3 ../brain-dist/3_시스템/fileops.py --vault . update "3_시스템/_index/dist-sync/update-plan.json" --apply
py -3 ../brain-dist/.claude/skills/dist-sync/scripts/dist-diff.py --a ../brain-dist --b . --apply-plugins
py -3 3_시스템/fileops.py migrate --apply
```

---

### 업데이트가 잘못됐을 때

이전을 먼저, 그다음 업데이트를 되돌린다. 묶음 id 는 적용할 때 출력에 나온다.

```bash
py -3 3_시스템/fileops.py migrate --undo 0001-목적별-다섯-영역
py -3 ../brain-dist/3_시스템/fileops.py --vault . undo <묶음 id>
```

⛔ **`git reset --hard` 로 되돌리지 않는다.** md 아닌 원본(PDF 등)은 git 밖이라 돌아오지 않고 노트만 돌아가서, 노트가 두 자리에 겹치고 원본 링크가 깨진다. 이전 뒤 `git status` 에 `2_지식`·`1_수집` 경로가 보이는 것은 **정상**이다. 플러그인 교체는 되돌리기 밖이다(설정은 그대로이고, 판만 새것).

업데이트는 선택이다. 안 해도 기존 볼트는 그대로 돌아간다.

## 모듈

모듈 = 본체에 더해 골라 받는 기능 꾸러미다. 저장소가 따로 있고, 볼트의 `.claude/skills/<모듈 이름>/` 에 넣으면 붙는다.
- **받기** — 그 모듈 저장소의 `INSTALL.md` 순서대로 넣고 새 세션을 연다. 처음 설정이 있는 모듈은 설명서가 부르는 말(예: «모바일 연결 설정»)로 시작한다.
- **켜고 끄기** — 홈 «모듈»의 스위치. 끄면 화면·행위·튜토리얼·설명서가 함께 빠지고 자료는 남는다.
- **업데이트** — 본체 업데이트(«업데이트 있어?»)가 깔린 모듈도 함께 보고, 승인 뒤 같이 받는다.
- **문제 보고** — «문제 보고»가 그 모듈 저장소에 이슈로 낸다.

### 공개된 모듈

<!-- modules:start · dist-sync readme_modules.py 가 report.json «갈래»·«설명»에서 채운다 · 손으로 고치지 않는다 -->
| 모듈 | 하는 일 | 저장소 |
|---|---|---|
| mobility | 폰·태블릿에서 PC 볼트를 보고 찾고 적는다 — 볼트 서버 · 폰 앱(알림·공유·위젯 · Android) · 폰 옵시디언 연결 | [aalkka/Mobility-Brain_Module](https://github.com/aalkka/Mobility-Brain_Module) |
<!-- modules:end -->

## 더 읽기
- **[사용자설명서](2_지식/일/외부뇌/사용자설명서.md)** — 설치 후 어떻게 쓰나. 읽는 문서가 아니라 튜토리얼 시작점.
- **[찾아보기](3_시스템/tutorial/찾아보기.md)** — 하고 싶은 일에서 방법 찾기. 대화창의 Claude 도 이것을 읽고 답한다.
- **[설계노트](2_지식/일/외부뇌/설계노트.md)** — 왜 이렇게 만들었나(상세). 아키텍처·검색·설계 원칙·재구축 명세(§12).

## 구조 (알 필요 있는 것만)
- `1_수집/` = 받은 원본 (내용은 시스템이 고치지 않음 · 옮기고 지우면 시스템이 따라감)
- `0_작업/` = 진행 중인 작업 · `2_지식/` = 뇌가 쌓는 지식 (목적별 영역 배움·일·생활·분야 · 기록 · 일정)
- `3_시스템/` = 기계 (건드릴 필요 없음)
- 민감 노트는 frontmatter `sensitive: true` → push 제외.

## 라이선스·차용
이 저장소 = MIT — [LICENSE](LICENSE).
동봉 플러그인 Brain Source(`.obsidian/plugins/brain-source/`) = Apache-2.0 — 같은 폴더 `LICENSE`. 번들에 묶인 오픈소스 127개(Univer·ExcelJS·docx-preview·pdf-lib·rhwp·React 등 — MIT·Apache-2.0·ISC·0BSD · 이중 라이선스는 MIT 쪽)의 고지 = 같은 폴더 `THIRD_PARTY_NOTICES.md`.
차용 스킬(`defuddle`) = kepano/obsidian-skills (MIT).
