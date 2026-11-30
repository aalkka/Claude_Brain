// ─────────────────────────────────────────────────────────────────────
// mock-exam 시험지 템플릿 — 기출 스타일 고정용 스켈레톤
// 이 preamble을 그대로 쓰면 "렌더 후에야 드러나던" 이탈 3종이 원천 차단된다:
//   ① 소문항이 1. 2. 3. 으로 렌더  ② Eq. (Equation 3) 표기  ③ 수식 번호 없음
// check_exam.py 가 이 3줄의 존재를 검사한다.
// ─────────────────────────────────────────────────────────────────────
#set page(paper: "us-letter", numbering: "1", margin: (x: 2.2cm, y: 2.3cm))
#set text(font: ("New Computer Modern", "Malgun Gothic", "Batang"), size: 11pt, lang: "en")
#set par(justify: true, leading: 0.62em)
#show heading: set block(above: 1.1em, below: 0.7em)
#set math.equation(numbering: "(1)")                          // ③
#set enum(numbering: "(a)", indent: 0.4em, body-indent: 0.7em, spacing: 1.05em)  // ①
#set ref(supplement: none)                                     // ②

// 도해는 CeTZ — 절대좌표 #place(dx:) 쓰지 마라(선 틀어짐·라벨 겹침).
#import "@preview/cetz:0.4.2"

#align(center)[
  #text(17pt, weight: "bold")[[과목코드] 시험명]
  #v(0.4em)
  #text(11.5pt)[Instructor: Prof. 교수명]
  #v(0.3em)
  #text(11.5pt)[Practice set · NNN minutes · Total 100 pt]
]

#v(0.8em)
// 서약서는 기출 전문을 verbatim으로. 한 글자도 바꾸지 마라(check_exam.py 검사).
#block(width: 100%, stroke: 0.7pt, inset: 11pt, radius: 4pt, fill: luma(247))[
  #align(center)[
    #text(weight: "bold", size: 12pt)[Honor Pledge]
    #v(0.15em)
    #text(weight: "bold")[(Handwrite and sign on the first page of the answer sheet)]
  ]
  #v(0.5em)
  On my honor as a student of ... (기출 전문 verbatim)
  #v(0.5em)
  #align(right)[Date, Name and Signature]
]

#v(1.2em)

// ── 문항 ────────────────────────────────────────────────────────────
// 배점 배열은 기출 그대로. 제목 형식을 지켜야 check_exam.py 가 파싱한다:
//   == Problem N: 제목 #h(0.3em) [XXpt]
== Problem 1: 제목 #h(0.3em) [20pt]

+ 서술형 소문항. #emph[at most three sentences] 같은 기출 문구를 살려라.

+ 유도형 소문항. 라벨을 붙여 뒤에서 참조한다.
  $ f(x) = g(x) $ <p1b>   // ⚠ 수식 안에 한글을 그대로 쓰면 "unknown variable" — "따옴표" 나 #text[] 로 감싸라

+ 앞 결과를 쓰는 소문항 — Eq. (@p1b) 를 사용하여 ... (다단계 사슬)

#v(0.8em)

== Problem 2: 제목 #h(0.3em) [25pt]

// ── 도해 예시 (CeTZ · 앵커와 상대좌표만) ────────────────────────────
#v(0.4em)
#align(center)[
#box(width: 62%)[
#figure(caption: [그림 설명. 좌: ... 우: ...])[
#cetz.canvas({
  import cetz.draw: *
  line((-0.3, 0), (5, 0))                                    // 가로축
  line((0.4, -1.3), (0.4, 2.3))                              // 세로축
  content((0.4, 2.55), $z$)
  circle((3, 0), radius: 0.9, name: "gen")                   // ← name 필수
  line((0.4, 0), "gen.center", stroke: (dash: "dashed"))     // ← 앵커로 연결
  content((rel: (0, 0.28), to: (1.7, 0)), $R$)               // ← 상대 배치
  content((rel: (0.35, 0.3), to: "gen.east"), $a$)
})
]
]
]

+ 소문항 ...

#v(0.8em)

== Problem 3: 제목 #h(0.3em) [25pt]

+ 소문항 ...

#v(0.8em)

== Problem 4: 제목 #h(0.3em) [30pt]

+ 소문항 ...

#pagebreak()

// 기출에 부록이 있으면 반드시 동봉(응시 조건이 같아진다).
= Appendix: CheatSheet

// ─────────────────────────────────────────────────────────────────────
// 산출 후:
//   typst compile 시험지.typ
//   pdftoppm -r 110 -png 시험지.pdf out      ← 렌더를 눈으로 볼 것
//   python scripts/check_exam.py 시험지.typ 해설지.typ --baseline baseline-<과목>.json
// ─────────────────────────────────────────────────────────────────────
