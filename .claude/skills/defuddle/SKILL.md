---
name: defuddle
description: 웹 주소(http·https)를 읽는 요청이면 WebFetch·Agent 보다 먼저 이 스킬을 부른다 — «이 페이지 읽어·요약해·봐 줘»·URL 을 붙인 질문·문서·블로그·뉴스. 광고·메뉴를 뺀 마크다운(`defuddle parse <url> --md`)이라 토큰이 적다. ⛔ `.md` 로 끝나는 URL 만 WebFetch.
---

# Defuddle

Use Defuddle CLI to extract clean readable content from web pages. Prefer over WebFetch for standard web pages — it removes navigation, ads, and clutter, reducing token usage.

If not installed: `npm install -g defuddle`

## Usage

Always use `--md` for markdown output:

```bash
defuddle parse <url> --md
```

Save to file:

```bash
defuddle parse <url> --md -o content.md
```

Extract specific metadata:

```bash
defuddle parse <url> -p title
defuddle parse <url> -p description
defuddle parse <url> -p domain
```

## Output formats

| Flag | Format |
|------|--------|
| `--md` | Markdown (default choice) |
| `--json` | JSON with both HTML and markdown |
| (none) | HTML |
| `-p <name>` | Specific metadata property |
