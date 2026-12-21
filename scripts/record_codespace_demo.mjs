// Records how to open the State Housing Policy Lab in GitHub Codespaces, with
// account details blurred, as an MP4-ready frame sequence.
//
// Usage (needs Google Chrome and Playwright, run as a local tool, not a project dependency):
//   npm i --prefix <dir> playwright@1.64.1 && cp scripts/record_codespace_demo.mjs <dir>/
//   node <dir>/record_codespace_demo.mjs <dir>/out <dir>/profile
//   ffmpeg -f concat -safe 0 -i <dir>/out/frames/list.txt -vf "scale=1280:-2,fps=30,format=yuv420p" docs/demo/codespace-setup.mp4
//
// A visible Chrome window opens. Sign in to GitHub in it; nothing is filmed
// until you are signed in. The profile folder keeps that sign-in only for
// this run: delete it afterwards. The script then opens the direct
// Codespaces link, creates a codespace, waits for the
// first build (sped up in the video) and films the app once it is served.
// The video starts from the direct link, then the creation page it opens.
// Creating a codespace counts against your GitHub Codespaces allowance; stop
// or delete it afterwards at github.com/codespaces.
//
// Privacy: every page gets a style that blurs avatars, the account menu,
// e-mail addresses, the Codespaces secret field and VS Code's account
// controls before anything is captured. Captions never show addresses (the
// codespace URL contains the user name). Check the frames before publishing.
import { chromium } from "playwright";
import { mkdirSync, writeFileSync } from "node:fs";

const DIRECT_LINK = "https://codespaces.new/theycallmelj/housingturnoutchallenge?quickstart=1";
const out = process.argv[2] || "codespace-video";
const profile = process.argv[3] || `${out}-profile`;
const TARGET_WAIT_SECONDS = 14; // how long the build wait lasts in the video
const marks = {};
const mark = (label) => { marks[label] = Date.now() / 1000; console.log(`MARK ${label}`); };
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

// Blur anything that identifies the account. Applied to every page and frame
// (github.com, the codespace's VS Code, and the forwarded app).
const BLUR_CSS = `
  img.avatar, img.avatar-user, img[src*="avatars.githubusercontent.com"], [data-testid="github-avatar"],
  .AppHeader-user, .AppHeader-context-item[data-hovercard-type="user"], a[data-hovercard-type="user"],
  [data-login], .user-profile-link, .js-feature-preview-indicator-container,
  input[type="password"], input[name*="secret" i], [id*="secret" i], [class*="secret" i],
  [aria-label*="Account" i], .codicon-accounts-view-bar-icon, .codicon-account,
  .monaco-workbench .part.titlebar .window-title,
  .monaco-workbench .part.statusbar .statusbar-item.remote-kind,
  .__blur { filter: blur(9px) !important; }
`;
const BLUR_EMAILS = () => {
  const re = /[\w.+-]+@[\w-]+\.[\w.-]+/;
  const walk = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (re.test(n.textContent) && n.parentElement) n.parentElement.classList.add("__blur");
  }
};

const context = await chromium.launchPersistentContext(profile, {
  channel: "chrome", headless: false, viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1,
  args: ["--window-size=1280,900"],
});
await context.addInitScript(({ css, emails }) => {
  const add = () => {
    if (document.getElementById("__privacy_blur")) return;
    const s = document.createElement("style");
    s.id = "__privacy_blur";
    s.textContent = css;
    (document.head || document.documentElement).appendChild(s);
  };
  add();
  document.addEventListener("DOMContentLoaded", add);
  const blurEmails = new Function(`return (${emails})`)();
  setInterval(() => { add(); if (document.body) blurEmails(); }, 400);
}, { css: BLUR_CSS, emails: BLUR_EMAILS.toString() });

const page = context.pages()[0] || await context.newPage();

// 1. Sign in (not filmed).
await page.goto("https://github.com/login");
const signedIn = async () => !!(await page.locator('meta[name="user-login"]').getAttribute("content").catch(() => ""));
if (!(await signedIn())) {
  console.log("Sign in to GitHub in the Chrome window. Waiting up to 10 minutes...");
  const t0 = Date.now();
  while (!(await signedIn())) {
    if (Date.now() - t0 > 600_000) throw new Error("not signed in after 10 minutes");
    await pause(2000);
  }
}
console.log("Signed in; recording starts.");

// Frames from Chrome's screencast, with timestamps.
mkdirSync(`${out}/frames`, { recursive: true });
const frames = [];
let cdp;
async function film(p) {
  if (cdp) await cdp.send("Page.stopScreencast").catch(() => {});
  cdp = await context.newCDPSession(p);
  const session = cdp;
  session.on("Page.screencastFrame", async ({ data, metadata, sessionId }) => {
    if (session !== cdp) return;
    const file = `${out}/frames/${String(frames.length).padStart(5, "0")}.jpg`;
    writeFileSync(file, Buffer.from(data, "base64"));
    frames.push({ file, t: metadata.timestamp });
    await session.send("Page.screencastFrameAck", { sessionId }).catch(() => {});
  });
  await session.send("Page.startScreencast", { format: "jpeg", quality: 90, maxWidth: 1280, maxHeight: 800, everyNthFrame: 1 });
}

const caption = (p, text) => p.evaluate((text) => {
  let el = document.getElementById("__demo_caption");
  if (!el) {
    el = document.createElement("div");
    el.id = "__demo_caption";
    el.style.cssText = "position:fixed;left:50%;bottom:22px;transform:translateX(-50%);max-width:1100px;z-index:2147483647;" +
      "background:rgba(20,24,34,.92);color:#fff;font:600 17px/1.4 -apple-system,Segoe UI,sans-serif;padding:10px 18px;border-radius:10px;" +
      "box-shadow:0 6px 24px rgba(0,0,0,.25);text-align:center;pointer-events:none";
    document.body.appendChild(el);
  }
  el.innerHTML = text;
  el.style.display = text ? "block" : "none";
}, text).catch(() => {});

// 2. Start from the direct link: the quickest way in, and it works even if
// the Codespaces tab is hard to find. (The README badge points to the same page.)
await page.goto("about:blank");
await film(page);
mark("start");
await page.setContent(`<body style="margin:0;height:100vh;display:flex;flex-direction:column;justify-content:center;
  align-items:center;font-family:-apple-system,Segoe UI,sans-serif;background:#f6f8fa;color:#1f2328">
  <div style="font-size:20px;color:#59636e;margin-bottom:14px">Open this link in a desktop browser, signed in to GitHub:</div>
  <div style="font:600 26px ui-monospace,Menlo,monospace;background:#fff;border:1px solid #d1d9e0;border-radius:10px;
    padding:18px 26px">${DIRECT_LINK.replace("https://", "")}</div>
  <div style="font-size:17px;color:#59636e;margin-top:16px">Also in the README: the "Open in GitHub Codespaces" badge</div></body>`);
await caption(page, "1. Start from the direct link (a free personal GitHub account works)");
await pause(5000);
await page.goto(DIRECT_LINK, { waitUntil: "domcontentloaded" });
await page.waitForLoadState("networkidle", { timeout: 20000 }).catch(() => {});
await pause(1500);

// 3. The creation page.
await caption(page, "2. Create the codespace. The OpenRouter key is optional: leave it blank for the offline models");
await pause(4500);
const create = page.getByRole("button", { name: /create (new )?codespace/i }).first();
await create.hover().catch(() => {});
await pause(1200);
await create.click();
mark("created");

// 4. The build: VS Code opens in the browser and compiles the tool.
await page.waitForURL(/github\.dev|app\.github\.dev|codespaces/, { timeout: 120000 }).catch(() => {});
await pause(4000);
await caption(page, "3. The first build compiles the tool (5-10 minutes, sped up here). Later starts take seconds");
mark("build_start");

// The app opens in a new tab when port 8787 is forwarded. If the browser
// blocks that tab, open the forwarded address ourselves.
let app = null;
const t0 = Date.now();
context.on("page", (p) => { if (/-8787\./.test(p.url()) || !app) app = app || p; });
while (Date.now() - t0 < 25 * 60_000) {
  if (app && /-8787\./.test(app.url())) break;
  const host = new URL(page.url()).host; // <name>.github.dev
  const m = host.match(/^(.+)\.github\.dev$/);
  if (m && Date.now() - t0 > 60_000) {
    const url = `https://${m[1]}-8787.app.github.dev/`;
    const ok = await page.request.get(url, { timeout: 10000 }).then((r) => r.ok()).catch(() => false);
    if (ok) { app = await context.newPage(); await app.goto(url); break; }
  }
  await pause(5000);
}
if (!app) throw new Error("the app did not start within 25 minutes");
mark("app_ready");
await app.waitForLoadState("networkidle", { timeout: 30000 }).catch(() => {});
await pause(2000);

// 5. The running app.
await film(app);
await caption(app, "4. The app opens in a new tab: pick a state to see its baseline and all five reforms");
await pause(4500);
await app.evaluate(() => window.scrollTo({ top: 700, behavior: "smooth" }));
await pause(3500);
await caption(app, "Everything runs in the codespace: nothing is installed on your computer");
await pause(3500);
mark("end");
await cdp.send("Page.stopScreencast").catch(() => {});

// Frame list for ffmpeg: the build wait is compressed to TARGET_WAIT_SECONDS.
const span = (marks.app_ready - marks.build_start) || 1;
const factor = Math.max(1, span / TARGET_WAIT_SECONDS);
const lines = [];
for (let i = 0; i < frames.length; i++) {
  const f = frames[i];
  let d = (frames[i + 1]?.t ?? f.t + 0.04) - f.t;
  if (f.t >= marks.build_start + 2 && f.t < marks.app_ready) d /= factor;
  lines.push(`file '${f.file.split("/").pop()}'`, `duration ${Math.max(d, 0.001).toFixed(3)}`);
}
writeFileSync(`${out}/frames/list.txt`, lines.join("\n") + "\n");
writeFileSync(`${out}/marks.json`, JSON.stringify({ marks, factor, frames: frames.length }, null, 2));
console.log(`frames: ${frames.length}; build wait ${span.toFixed(0)} s shown at ${factor.toFixed(1)}x`);
await context.close();
