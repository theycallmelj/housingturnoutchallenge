// Records the challenge demo video: the State Housing Policy Lab web app in
// use, with captions, as an MP4-ready frame sequence (under five minutes).
//
// Usage (Google Chrome and Playwright as a local tool, not a project dependency):
//   npm i --prefix <dir> playwright@1.64.1 && cp scripts/record_tool_demo.mjs <dir>/
//   HOUSING_WEB_PORT=8792 agents/target/release/housing-web &    # no API key: offline panel, no cost
//   node <dir>/record_tool_demo.mjs <dir>/out http://127.0.0.1:8792
//   ffmpeg -f concat -safe 0 -i <dir>/out/frames/list.txt -vf "scale=1280:-2,fps=30,format=yuv420p" docs/demo/tool-demo.mp4
import { chromium } from "playwright";
import { mkdirSync, writeFileSync } from "node:fs";

const out = process.argv[2] || "tool-demo";
const base = process.argv[3] || "http://127.0.0.1:8792";
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await chromium.launch({ channel: "chrome", headless: true });
const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
const page = await context.newPage();
await page.goto(base, { waitUntil: "networkidle" });
await page.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
await page.reload({ waitUntil: "networkidle" });

mkdirSync(`${out}/frames`, { recursive: true });
const frames = [];
const cdp = await context.newCDPSession(page);
cdp.on("Page.screencastFrame", async ({ data, metadata, sessionId }) => {
  const file = `${out}/frames/${String(frames.length).padStart(5, "0")}.jpg`;
  writeFileSync(file, Buffer.from(data, "base64"));
  frames.push({ file, t: metadata.timestamp });
  await cdp.send("Page.screencastFrameAck", { sessionId }).catch(() => {});
});
await cdp.send("Page.startScreencast", { format: "jpeg", quality: 90, maxWidth: 1280, maxHeight: 800, everyNthFrame: 1 });

const caption = (text) => page.evaluate((text) => {
  let el = document.getElementById("__demo_caption");
  if (!el) {
    el = document.createElement("div");
    el.id = "__demo_caption";
    el.style.cssText = "position:fixed;left:50%;bottom:22px;transform:translateX(-50%);max-width:1100px;z-index:2147483647;" +
      "background:rgba(20,24,34,.92);color:#fff;font:600 17px/1.4 -apple-system,Segoe UI,sans-serif;padding:10px 18px;border-radius:10px;" +
      "box-shadow:0 6px 24px rgba(0,0,0,.25);text-align:center;pointer-events:none";
    document.body.appendChild(el);
  }
  el.textContent = text;
  el.style.display = text ? "block" : "none";
}, text).catch(() => {});
const scroll = (y) => page.evaluate((y) => window.scrollTo({ top: y, behavior: "smooth" }), y);
const scrollTo = async (sel, offset = 110) => {
  const y = await page.evaluate(([s, o]) => { const e = document.querySelector(s); return e ? e.getBoundingClientRect().top + window.scrollY - o : 0; }, [sel, offset]);
  await scroll(y);
};

// 1. Landing
await caption("State Housing Policy Lab: how many more homes would four housing reforms add in five years?");
await pause(4500);
await page.selectOption("#landing-state", "Massachusetts");
await caption("Pick one of four states with zoning and transit data: Massachusetts, New Hampshire, Vermont, Washington");
await pause(4000);

// 2. Simulator with the example package
await page.getByRole("button", { name: /try example scenario/i }).first().click();
await page.waitForTimeout(1500);
await caption("The example turns on ADUs, missing middle and parking. Results come from the live county model.");
await pause(5000);
await scrollTo(".metrics");
await caption("Baseline permits under today's rules, the added permits, and the homes finished by 2030");
await pause(5000);
await scrollTo(".range-card");
await caption("Every result is a range: every low assumption at once, then every high one");
await pause(4000);
await scrollTo(".explanation");
await caption("Why it changed: today's zoning already allows some ADUs and duplexes, and reforms overlap");
await pause(6000);

// 3. Switch reforms and states
await scroll(0);
await pause(800);
await page.getByRole("switch", { name: /transit-oriented density/i }).click();
await caption("Turn on transit-oriented density: in Massachusetts, 18% of people live near rail or ferry");
await pause(4500);
await page.selectOption("#workspace-state", "Washington");
await page.waitForTimeout(1200);
await caption("Switch to Washington: ADUs add less there, because its zoning already allows them on most land");
await pause(5500);
await page.selectOption("#workspace-state", "Vermont");
await page.waitForTimeout(1200);
await caption("Vermont: no rail or ferry stops in the transit map, so transit-oriented density adds nothing");
await pause(5000);

// 4. Compare and Start from the end
await page.selectOption("#workspace-state", "Massachusetts");
await page.getByRole("tab", { name: /^compare$/i }).click();
await page.getByRole("button", { name: /load 3 example benchmarks/i }).click().catch(() => {});
await page.waitForTimeout(800);
await caption("Compare: single-reform benchmarks side by side, from the same model");
await pause(5000);
await page.getByRole("tab", { name: /start from the end/i }).click();
await page.fill("#target", "3000");
await page.getByRole("button", { name: /search/i }).first().click();
await page.waitForTimeout(800);
await caption("Start from the end: which packages reach 3,000 more permits in Massachusetts?");
await pause(5500);

// 5. Expert panel
await page.getByRole("tab", { name: /^results$/i }).click();
await scroll(0);
await caption("Ask the expert panel. It answers from the model and published studies, and cites them.");
await page.fill("#chat-input", "Why does Washington get a smaller ADU estimate once zoning is counted?");
await pause(2500);
await page.keyboard.press("Enter");
await page.waitForFunction(() => ![...document.querySelectorAll(".message.assistant p")].some((p) => p.textContent === "Consulting the experts…"), null, { timeout: 120000 });
await page.evaluate(() => { const c = document.querySelector(".chat-messages"); if (c) c.scrollTop = c.scrollHeight; });
await caption("Visitors choose under AI access: free offline models, their own OpenRouter key, or the team password");
await pause(7000);
await caption("Open source (Apache-2.0): github.com/theycallmelj/housingturnoutchallenge");
await pause(4000);
await cdp.send("Page.stopScreencast");

const lines = [];
for (let i = 0; i < frames.length; i++) {
  const f = frames[i];
  const d = Math.max((frames[i + 1]?.t ?? f.t + 0.04) - f.t, 0.001);
  lines.push(`file '${f.file.split("/").pop()}'`, `duration ${d.toFixed(3)}`);
}
writeFileSync(`${out}/frames/list.txt`, lines.join("\n") + "\n");
console.log(`frames: ${frames.length}, seconds: ${(frames.at(-1).t - frames[0].t).toFixed(0)}`);
await browser.close();
