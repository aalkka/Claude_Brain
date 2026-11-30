# study-helper 적용 설명서

외부뇌 볼트에 모듈을 넣고, 필요한 스킬만 남기는 순서다. **1 → 2 → 3** 순서대로.

## 1. 무엇을 남길지 고른다

| 스킬 | 하는 일 | 미리 깔 것 | 같이 쓰면 좋은 것 |
|---|---|---|---|
| `illustrate` | 개념 도해 | 없음 | — |
| `ingest-lecture` | 강의 영상·오디오 → 전사 | Python 3 · `yt-dlp` · `faster-whisper` · `imageio-ffmpeg` | — |
| `grade` | 손글씨 답안 채점 | Python 3 · `pillow` · `sympy` · (PDF 답안이면) poppler | `solve` · `mock-exam` |
| `solve` | 막힌 문제 풀이 | (선택) Python 3 · `sympy` · `pillow` | `grade` |
| `mock-exam` | 모의고사 시험지·해설지 PDF | Typst · Python 3 · `sympy` · `mpmath` · poppler | `grade`·`solve` 기록 |
| `labsheet` | 실험 현장 기록시트 | Obsidian + `.sheet` 를 여는 플러그인(외부뇌 brain-source) · Python 3 | — |

- 스킬끼리는 **이름으로만** 서로를 가리킨다. 하나만 남겨도 동작하고, 짝이 없으면 그 단계를 건너뛴다.
- 각 스킬은 **자기 폴더 안의** `scripts/`·`templates/`·`examples/` 만 쓴다.

## 2. 넣는다

외부뇌 배포판에는 `.claude/skills/study-helper/` 로 들어 있다. 다른 볼트에 쓰려면 이 폴더를 그 볼트의 같은 자리에 복사한다. 그 안에 `module.json`·`skills/` 가 바로 보여야 한다.

1. 쓰지 않을 스킬은 `.claude/skills/study-helper/skills/<이름>/` 폴더를 지운다. 지운 스킬은 `module.json` 의 `surfaces.skills` 에서도 뺀다.
2. 새 세션을 연다(새 스킬 폴더는 재시작 후 활성).
3. (선택) "모듈 충돌 검사" 라고 하면 외부뇌 `module-forge:check` 가 경계 위반을 본다.

스킬 이름은 `/study-helper:<스킬>` 이다. 빼려면 폴더를 지운다.

## 3. 설정

| 항목 | 어디에 |
|---|---|
| 산출물 | `2_지식/modules/study-helper/` 고정(외부뇌 모듈 규약 — 프론트매터 필수 · MOC 등재 면제) |
| 과목 기록 | `2_지식/modules/study-helper/과목-<코드>.md` — `grade`·`solve` 가 오개념 태그를 한 줄씩 쌓고 `mock-exam` 이 출제 타깃으로 읽는다 |
| 실험 스펙(시트를 만드는 대본) | `2_지식/modules/study-helper/<과목>/스펙/` — 스킬 폴더에는 쓰지 않는다 |
| 실험 시트 머리칸 이름·학번 | `2_지식/profile.md` 에 적어 두면 `labsheet` 가 묻지 않는다 |
| 과목 정보(실험일·채점자·마감) | 과목 정보 노트를 하나 두면 `labsheet` 가 찾아 쓴다 |
| 전사 캐시 | `3_시스템/_index/study-helper/` (외부뇌가 git 에서 뺀다) |

## 4. 도구 설치

```bash
pip install pillow sympy mpmath                        # grade · solve · mock-exam
pip install yt-dlp faster-whisper imageio-ffmpeg       # ingest-lecture
```

| 도구 | Windows | macOS | Linux |
|---|---|---|---|
| poppler (`pdftoppm`) | poppler-windows 배포판을 받아 `bin` 을 PATH 에 | `brew install poppler` | `sudo apt install poppler-utils` |
| Typst | `winget install --id Typst.Typst` | `brew install typst` | 배포판 패키지 또는 github.com/typst/typst 릴리스 |
| `.sheet` 여는 플러그인 | 외부뇌 배포판의 brain-source 가 연다. 외부뇌 없이 쓰면 그 플러그인 폴더를 내 볼트 같은 자리에 복사 → 설정 → 커뮤니티 플러그인에서 켜기 | 같음 | 같음 |

- 명령의 `py -3` 은 Windows 기준 — macOS·Linux 는 `python3`.
- Whisper 는 CPU 로도 돈다(10분 영상에 수 분). CUDA 가 있으면 `--device cuda`.

## 5. 써 보기

| 이렇게 말하면 | 이 스킬 |
|---|---|
| "이 개념 그림으로 그려줘" | `illustrate` |
| (유튜브 주소) "이 강의 정리해줘" | `ingest-lecture` |
| (답안 사진) "채점해줘" | `grade` |
| (문제) "이거 어떻게 풀어?" | `solve` |
| (기출 PDF) "이 스타일로 모의고사 만들어줘" | `mock-exam` |
| (실험 매뉴얼 PDF) "실험3 기록시트 만들어줘" | `labsheet` |

- `mock-exam` 의 난이도 게이트는 **그 과목 기출로 만든 기준선**이 있어야 제대로 돈다. 처음 한 번:
  `python .claude/skills/study-helper/skills/mock-exam/scripts/check_exam.py 기출시험지.typ 기출해설지.typ --emit-baseline baseline-<과목>.json`
  기출에 서약서가 있으면 기준선 JSON 에 `"pledge_key": "<서약서 첫 구절>"` 을 넣는다. `examples/baseline-example-midterm.json` 은 형식 참고용이다.
- `labsheet` 예제 스펙(`scripts/ex_논리진리표.py`)은 `--selftest` 로 바로 돌려 볼 수 있다(임시 폴더에만 쓴다).

## 6. 문제가 생기면

- 스킬이 안 보임: 새 세션을 열었는지 · `.claude/skills/study-helper/.claude-plugin/plugin.json` 과 `.claude/skills/study-helper/skills/<이름>/SKILL.md` 가 있는지.
- 스크립트를 못 찾음: 스킬이 로드될 때 표시되는 Base directory 아래 `scripts/`.
- Obsidian 에서 수식이 날것으로 보임: `$$…$$` 블록 둘을 빈 줄 없이 붙였는지.
