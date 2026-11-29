// 수집 창 — 출처 0(새 사용자)에도 «수집 추가» 단추가 보이고 누르면 입구 add 로 간다(11-30 G40). 진짜 화면 파일 + 가짜 바탕(출처 0 자료).
// 머리 없는 크롬(창 0 · 포트 BB_PORT 기본 9312 · 임시 프로필) · 볼트·예약 안 건드림. 입구 add → 입력 상자 «/collect_desk:add» 는 collect_add_view_check A 가 잰다.
//   node 3_시스템/_eval/collect_desk_empty_view_check.mjs
import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const VAULT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..").split(path.sep).join("/");
const VIEW = `${VAULT}/.claude/skills/collect_desk/view/index.html`;
const PORT = +(process.env.BB_PORT ?? 9312);
let exe = null;
try { exe = execFileSync("reg", ["query", "HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\chrome.exe", "/ve"], { encoding: "utf8" }).match(/REG_SZ\s+(.+)/)[1].trim(); } catch {}
if (!exe || !fs.existsSync(VIEW)) { console.log("건너뜀: 크롬 또는 수집 창 화면 없음"); process.exit(0); }
const D = { now: "", me: "", hist: {}, allOff: false, autoJudge: false, wakePc: false, alarmNote: "", alarmBad: false, sources: [], candidates: [] };
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "collect-empty-"));
const HARNESS = `<!doctype html><meta charset="utf-8"><iframe id="f" style="border:0;width:1000px;height:600px" src="file:///${VIEW}"></iframe><script>
window.D=${JSON.stringify(D)};window.ACTS=[];
addEventListener('message',e=>{const m=e.data||{};if(m.t==='ready')f.contentWindow.postMessage({t:'data',data:D},'*');else ACTS.push(m)});
</script>`;
fs.writeFileSync(path.join(tmp, "h.html"), HARNESS);
const chrome = spawn(exe, ["--headless=new", `--user-data-dir=${tmp}/prof`, `--remote-debugging-port=${PORT}`, "--allow-file-access-from-files", "--no-first-run", "file:///" + path.join(tmp, "h.html").split(path.sep).join("/")], { stdio: "ignore", windowsHide: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let ws, seq = 0, fails = 0;
const pend = new Map();
try {
  for (let i = 0; i < 120 && !ws; i++) {
    try {
      const p = (await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json()).find((t) => t.type === "page" && t.url.startsWith("file:"));
      if (p) { ws = new WebSocket(p.webSocketDebuggerUrl); await new Promise((r) => (ws.onopen = r)); }
    } catch {}
    if (!ws) await sleep(250);
  }
  if (!ws) throw new Error("크롬에 못 붙음");
  ws.onmessage = (e) => { const m = JSON.parse(e.data); if (pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } };
  const run = (body) => new Promise((r) => { const id = ++seq; pend.set(id, (m) => r(m.result?.result?.value)); ws.send(JSON.stringify({ id, method: "Runtime.evaluate", params: { expression: `(async()=>{const d=f.contentDocument;try{${body}}catch(e){return 'ERR '+e.message}})()`, awaitPromise: true, returnByValue: true } })); });
  const ok = (name, c, got) => { console.log((c ? "통과 " : "실패 ") + name + (c ? "" : " — " + JSON.stringify(got))); if (!c) fails++; };
  let r = null;
  for (let i = 0; i < 60; i++) { r = await run(`return d && d.querySelector('.none') ? [d.querySelector('.none').textContent, !!d.querySelector('[data-add]')] : 'wait'`); if (Array.isArray(r)) break; await sleep(250); }
  if (!Array.isArray(r)) r = await run(`return d ? (d.body ? d.body.innerHTML.slice(0, 200) : 'no body') : 'no doc'`);
  ok("출처 0 = «출처 없음» + «수집 추가» 단추", Array.isArray(r) && /출처 없음/.test(r[0]) && r[1], r);
  r = await run(`d.querySelector('[data-add]').click();await new Promise(x=>setTimeout(x,200));return ACTS.map(a=>JSON.stringify(a))`);
  ok("누르면 입구 add(바탕이 입력 상자에 /collect_desk:add)", Array.isArray(r) && r.some((a) => /"t":"chat"/.test(a) && /"entry":"add"/.test(a)), r);
} catch (e) {
  fails++;
  console.log("실패 예외: " + (e.stack || e.message));
} finally {
  chrome.kill();
}
console.log(fails ? `실패 ${fails}` : "전부 통과");
process.exit(fails ? 1 : 0);
