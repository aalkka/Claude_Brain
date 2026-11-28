---
name: setup-interview
description: 신규 설치 개인최적화. 첫 실행 시 또는 "/재보정" 시. 인터뷰로 개인 레이어를 채운다.
---
목적: 일반 코어(배포)는 그대로, 개인 레이어(§0·profile·open-loops·도메인시드)만 대화로 채운다.

슬롯(순서대로 대화, 적응형으로 파고들기):
0. **네이티브 메모리 리다이렉트(옵션R) — 설치 직후 우선 실행(다른 슬롯보다 먼저).** Claude Code 자동 메모리를 볼트 안으로 돌려 인간가독·git·검색에 포함(설계노트 §6). 배포엔 이 설정이 없으므로(settings.local.json=gitignore) 반드시 여기서 세팅.
   - 볼트 절대경로 확인(예: `D:\내볼트`). `.claude/settings.local.json`에 (기존 permissions 보존하며) 병합: `"autoMemoryDirectory": "<볼트절대경로>\\3_시스템\\_claude-memory"` (Windows 경로는 `\\` 이스케이프).
   - Claude Code **재시작** → 워크스페이스 트러스트 다이얼로그 수락 → `/memory`로 경로가 볼트 `_claude-memory`인지 확인. "테스트 기억: R검증OK" 후 그 폴더에 파일 생기는지 확인.
   - **실패 시 폴백**: `"autoMemoryEnabled": false`(볼트 스킬이 메모리 전담). 기존 기본위치(`~/.claude/…`)에 이미 네이티브 메모리가 쌓였으면 그 내용을 볼트 `_claude-memory` 또는 역할 `notes` 자리(`py -3 3_시스템/roles.py path notes`)로 수동 이관.
1. 정체성: 호칭·언어·존댓말 여부 → CLAUDE.md §0 {{}} 치환(CLAUDE.md 는 코어라 승인 창이 한 번 뜬다 — 사람이 승인하면 된다. 창에 붙는 ADR-006 준수사항(롤백 커밋·ADR·격리 검증)은 코어 «기능» 수정 몫이고 슬롯 치환에는 해당하지 않는다 · 거부되면 바꿀 줄을 보이고 사람이 직접 고치게 한다) + `2_지식/profile.md` 에 `- **호칭**: <호칭>` 한 줄(대본·플러그인이 화면·장부 글에 읽는다 · 없으면 «사용자» · 값 뒤에 설명을 붙이지 않는다).
2. 커뮤니케이션: 간결/상세·톤·피할 것(맞장구·근거없는단정 등) → §0.
   **예시 캘리브레이션(필수):** 같은 질문에 대한 답변 샘플 A(간결 3줄)/B(상세 단락)를 실제로 보여주고 고르게 함 — 선언 선호("상세히 좋아요")는 부정확, 보고 고른 것이 진짜 선호.
3. 역할·도메인: 분야·현재 초점·전문성 → profile 역할·도메인.
4. 작업방식·환경: 도구·위임 성향 → profile 선호.
5. 목표·프로젝트: 활성 목표 → open-loops "활성".
6. 경계·금지: 절대 금지·프라이버시(sensitive 태그 대상) → profile 경계·금지.
7. 기존 지식: 이전할 노트/PDF 있나 → 있으면 inbox/pdf-ingest 경로 안내(일괄 마이그레이션 아님, 개별).
7b. 주제 등록(묻지 않고 · 볼트에 노트·폴더가 이미 있을 때): `dist-sync:update` 4단계 «적용 뒤 = 주제 등록» 과 같은 절차(`py -3 3_시스템/topic_register.py scan` → `add` → «주제:» 값 · `loose` → `tag`) · 결과 한 줄과 되돌리기 묶음 id 를 알린다.
8. 하드웨어: **자동감지 먼저** — `nvidia-smi --query-gpu=name,memory.total --format=csv` 실행(실패 시 `wmic path win32_VideoController get name` + RAM은 `systeminfo`). 감지 실패 시에만 질문. → 임베딩 모델 config 결정(VRAM≥8GB=bge-m3 / 4~8GB=e5-base / 그 외·CPU=e5-small). 일반 사용자는 GPU 사양 모름 — 물어보는 것보다 감지가 정확.
   **우선순위: 측정 > 티어표.** `_eval/results-*`에 측정 채택 구성이 이미 있으면(=첫 사용자·측정 수행자) 그것이 config 우선 — 티어표는 측정 안 하는 신규 배포 사용자의 기본값. config는 `3_시스템/config.json` `"embed_model"`.
   **기능 단계(옵션):** 감지 뒤 `options` 스킬 절차(재기 → 표 → 답 → 확정)를 이 자리에서 돈다. 새 볼트는 모델이 아직 없어 임베딩은 CPU 점수로 미루고, 노트가 적어 git·색인 값이 작게 나온다(까닭에 «빈 볼트 값» · 노트가 3배로 늘면 건강 줄이 «옵션 추천 다시»를 권함). **의미 찾기가 «끔»이면 임베딩 모델을 내려받지 않는다.**
   **이웃밀도(graph.neigh_k):** 벡터 채택 시 의미그래프 노트당 자동링크 이웃 수. `config.json` `"graph":{"neigh_k":3}`. **기본 3 그대로 두는 게 정답**(측정 채택값 — avg차수 4.5, 고립0, 소규모 코퍼스 최적). 물어보지 말고 기본 유지 → 사용자가 그래프 조밀/희소를 명시 요구할 때만 조정(밀=5, 희=2). 코퍼스 커지면(수백 노트) union 밀도 선형↑라 재검토. floor·dup은 안전레일이라 건드리지 않음.

9. 개인 백업 저장소: 사용자에게 **개인 비공개 repo URL** 요청. 받으면 —
   `py -3 .claude/skills/dist-sync/scripts/remotes.py set-origin <개인URL>` 한 줄 — origin 이 배포 템플릿이면 dist 로 바꾸고(README 1단계를 건너뛴 설치) dist push 를 막은 뒤 origin 을 개인 repo 로 세운다 · 템플릿 주소를 주면 거절(끝 코드 2 → 비공개 새 저장소를 만들게 안내). → 마지막에 `git push -u origin main`.
   **원격 규칙: origin = 개인 · dist = 템플릿 받기만**(pre-push 훅이 원격 이름과 상관없이 템플릿 주소 push 를 막는다).
   이후 SessionEnd 자동 push = **개인 repo(origin)로 감**(개인화 완료 후부터 활성 — session-end 가드가 미치환 슬롯 있으면 push 스킵). 배포 repo(dist)는 템플릿 발행(tag) 시에만.
   (2-repo 모델: **배포 repo** = 모두 clone하는 템플릿 / **개인 repo** = 이 사용자의 실제 진화 볼트. 섞이면 안 됨.) URL 없으면 스킵 → 로컬 git만(자동 push 계속 비활성).

10. 주간 점검 자동화(선택): `weekly-review`를 클라우드 루틴 cron으로 자동 실행할지.
   **전제**: 슬롯9서 개인 repo 연결됐어야 함(클라우드 에이전트가 볼트를 clone·push로 접근). 미연결이면 → "지금은 수동(`weekly-review` 주 1회 호출), 개인 repo 연결 후 /재보정서 자동화 가능" 안내하고 스킵.
   **물음**: 자동 주간점검 원하나? 요일·시간(기본 **일요일 밤**). 사용자 타임존 확인.
   **등록**: 클라우드 루틴 cron 등록(`schedule` 스킬 또는 scheduled-tasks 도구) —
     - cron = 선택 시각의 주간 반복(예 일요일 21:00 → `0 21 * * 0`, 사용자 TZ).
     - 대상 repo = 개인 repo(origin). 프롬프트 = "볼트에서 `weekly-review` 스킬을 실행하고 산출(통찰노트·open-loops·회귀 결과)을 커밋·push하라."
   **주의(정직히 안내)**: 클라우드 에이전트는 개인 repo를 clone해 돌리므로 **커밋된 내용만** 봄(로컬 전용 `_index`·미커밋 세션은 없음). 골든셋 재측정은 클라우드서 `sentence-transformers` 설치 필요(느림) → 무거우면 그 스텝은 스킵하고 통찰합성·open-loops 정리만 시켜도 됨. 산출은 push로 다음 세션에 반영됨.
   **해제/변경**: `/재보정` 또는 `schedule` 스킬로 cron 갱신·삭제.

10b. 모듈 처음 설정: 켜진 모듈 중 `module.json` `contributes.setup`(조리법)이 있는 것을 차례로 그 모듈의 setup 스킬로 돈다(예: `mobility:setup` — 조리법 `plan` → 묻기 → `apply`). 모듈마다 끝나면 한 줄만 남기고 다음으로. 그 스킬이 첫 재기에서 «이미 설정됨»이라 하면 건너뛴다.
11. 볼트 밖 설정 점검(마지막): `dist-sync:outside` 절차 — `py -3 .claude/skills/dist-sync/scripts/external.py check` 로 파이썬 꾸러미·Git for Windows·git 이름·훅·Claude 로그인·옵시디언 제한 모드 등을 재고, Claude 가 할 수 있는 것은 묻고 대신 하고(설치는 내려받기라 꼭 승인), 사람이 할 것은 한 번에 한 단계씩 안내한 뒤 다시 잰다. 선택 항목은 쓸지 먼저 묻는다. 남은 것은 산출 보고에 적는다.

산출: settings.local.json 옵션R(autoMemoryDirectory) + CLAUDE.md §0 슬롯 치환 + `2_지식/profile.md` 채움 + `2_지식/open-loops.md` 초기화 + search.py 모델 config 기입 + 기능 단계(`3_시스템/options.local.json`) + 개인 repo origin 설정 + (선택)weekly-review 클라우드 cron 등록 + 볼트 밖 설정 점검 결과.
원칙: 코어 규약(§1~§3)은 안 건드림. 개인 레이어만. 재실행(/재보정) 시 diff 제시 → 확인 후 적용(사용자 저작물 불가침).
(예시 캘리브레이션은 승격 — 슬롯2 필수. 나머지 강화 5수단[역질문 검증·주기 재보정 자동화 등]은 DEFERRED — 인터뷰 산출물은 사용 중 자연 교정됨[세션서 톤 지적→profile 갱신], 선불 정교화 ROI 낮음.)
