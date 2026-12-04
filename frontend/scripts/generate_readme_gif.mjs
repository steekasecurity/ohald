import { chromium } from "@playwright/test";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../..");
const BASE_URL = process.env.PROMO_BASE_URL || "http://localhost:8080";
const OUTPUT_GIF =
  process.env.README_OUTPUT_GIF || path.join(REPO_ROOT, "docs", "assets", "ohlad-readme-demo.gif");
const PYTHON_BIN = path.join(REPO_ROOT, "backend", "venv", "bin", "python");
const GIF_ENCODER = path.join(REPO_ROOT, "scripts", "demo", "frames_to_gif.py");

const WORK_DIR = fs.mkdtempSync(path.join(os.tmpdir(), "ohlad-readme-gif-"));

const STEPS = [
  "1. Ask Risk Copilot",
  "2. Slack Owner Apps",
  "3. 2-Min Onboarding",
  "4. Privileged Reviews",
  "5. Signed SOC 2 Proof",
];

async function setReadmeHud(page, { activeStepIndex, badge, title, subtitle }) {
  await page.evaluate(
    ({ steps, activeStepIndex, badge, title, subtitle }) => {
      let hudStyle = document.getElementById("ohlad-readme-hud-style");
      if (!hudStyle) {
        hudStyle = document.createElement("style");
        hudStyle.id = "ohlad-readme-hud-style";
        hudStyle.textContent = `
          ol[tabindex="-1"], [data-radix-toast-viewport] {
            top: 50px !important;
            bottom: auto !important;
            right: 14px !important;
          }
        `;
        document.head.appendChild(hudStyle);
      }

      let topBar = document.getElementById("ohlad-readme-topbar");
      if (!topBar) {
        topBar = document.createElement("div");
        topBar.id = "ohlad-readme-topbar";
        Object.assign(topBar.style, {
          position: "fixed",
          top: "0",
          left: "0",
          right: "0",
          height: "42px",
          zIndex: "999998",
          background: "#0c0f15",
          borderBottom: "1.5px solid #2e333a",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: "8px",
          padding: "0 16px",
          fontFamily: "Inter, -apple-system, BlinkMacSystemFont, sans-serif",
          pointerEvents: "none",
        });
        document.body.appendChild(topBar);
      }
      document.body.style.paddingTop = "42px";

      topBar.innerHTML = steps
        .map((label, idx) => {
          const isActive = idx === activeStepIndex;
          const isDone = idx < activeStepIndex;
          const bg = isActive ? "#fa6862" : isDone ? "#1e293b" : "transparent";
          const color = isActive ? "#ffffff" : isDone ? "#cbd5e1" : "#64748b";
          const border = isActive ? "1px solid #fa6862" : "1px solid #2e333a";
          return `<span style="padding:4px 11px;border-radius:999px;font-size:11.5px;font-weight:${
            isActive ? "800" : "600"
          };background:${bg};color:${color};border:${border};white-space:nowrap;">${label}</span>`;
        })
        .join("");

      let banner = document.getElementById("ohlad-readme-caption");
      if (!banner) {
        banner = document.createElement("div");
        banner.id = "ohlad-readme-caption";
        Object.assign(banner.style, {
          position: "fixed",
          bottom: "18px",
          left: "50%",
          transform: "translateX(-50%)",
          zIndex: "999999",
          background: "rgba(12, 15, 21, 0.96)",
          color: "#f8fafc",
          border: "1.5px solid #334155",
          borderLeft: "5px solid #fa6862",
          borderRadius: "12px",
          padding: "11px 20px",
          boxShadow: "0 16px 38px rgba(0,0,0,0.45)",
          fontFamily: "Inter, -apple-system, BlinkMacSystemFont, sans-serif",
          maxWidth: "980px",
          width: "max-content",
          pointerEvents: "none",
        });
        document.body.appendChild(banner);
      }

      banner.innerHTML = `
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:3px;">
          <span style="background:#fa6862;color:#ffffff;font-size:10.5px;font-weight:800;letter-spacing:0.06em;text-transform:uppercase;padding:2px 8px;border-radius:999px;">${badge}</span>
          <span style="font-size:16px;font-weight:700;color:#ffffff;">${title}</span>
        </div>
        <div style="font-size:13px;color:#cbd5e1;line-height:1.35;">${subtitle}</div>
      `;
    },
    { steps: STEPS, activeStepIndex, badge, title, subtitle }
  );
}

async function spotlightLocator(page, locator, calloutLabel = null) {
  await page.evaluate(() => {
    const prev = document.getElementById("ohlad-readme-spotlight");
    if (prev) prev.remove();
  });
  if (!locator) return;

  const box = await locator.boundingBox();
  if (!box) return;

  await page.evaluate(
    ({ box, calloutLabel }) => {
      const ring = document.createElement("div");
      ring.id = "ohlad-readme-spotlight";
      const pad = 6;
      Object.assign(ring.style, {
        position: "fixed",
        left: `${Math.max(4, box.x - pad)}px`,
        top: `${Math.max(46, box.y - pad)}px`,
        width: `${box.width + pad * 2}px`,
        height: `${box.height + pad * 2}px`,
        border: "3px solid #fa6862",
        borderRadius: "10px",
        boxShadow: "0 0 0 4px rgba(250, 104, 98, 0.24)",
        zIndex: "999997",
        pointerEvents: "none",
      });
      if (calloutLabel) {
        const tag = document.createElement("div");
        Object.assign(tag.style, {
          position: "absolute",
          top: "-26px",
          right: "8px",
          background: "#fa6862",
          color: "#ffffff",
          fontSize: "11px",
          fontWeight: "800",
          padding: "3px 9px",
          borderRadius: "999px",
          fontFamily: "Inter, -apple-system, BlinkMacSystemFont, sans-serif",
          boxShadow: "0 4px 12px rgba(0,0,0,0.3)",
          whiteSpace: "nowrap",
        });
        tag.textContent = calloutLabel;
        ring.appendChild(tag);
      }
      document.body.appendChild(ring);
    },
    { box, calloutLabel }
  );
}

async function renderCard(page, html) {
  await page.setContent(
    `<!doctype html><html><head><meta charset="utf-8"><style>
      * { box-sizing: border-box; margin: 0; padding: 0; }
      body {
        width: 1280px; height: 800px; overflow: hidden;
        background: radial-gradient(circle at 82% 18%, rgba(250,104,98,0.18), transparent 45%), #0c0f15;
        color: #f8fafc;
        font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        display: flex; align-items: center; justify-content: center;
      }
    </style></head><body>${html}</body></html>`,
    { waitUntil: "load" }
  );
}

async function capture(page, frames, name, durationMs) {
  const filePath = path.join(WORK_DIR, `${String(frames.length + 1).padStart(2, "0")}_${name}.png`);
  await page.screenshot({ path: filePath, fullPage: false });
  frames.push({ image: filePath, duration_ms: durationMs });
}

async function main() {
  console.log(`Capturing 1280x800@2x README walkthrough frames in ${WORK_DIR}...`);
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    viewport: { width: 1280, height: 800 },
    deviceScaleFactor: 2,
  });
  const page = await context.newPage();
  const frames = [];

  // 0. Intro Card (1.9s)
  await renderCard(
    page,
    `<div style="max-width:1040px;padding:54px 60px;border:1.5px solid #2e333a;border-top:6px solid #fa6862;border-radius:24px;background:#141923;box-shadow:0 28px 65px rgba(0,0,0,0.5);">
      <div style="display:inline-block;padding:6px 14px;border-radius:999px;background:rgba(250,104,98,0.16);color:#ff9b96;font-weight:800;font-size:13px;letter-spacing:0.08em;text-transform:uppercase;margin-bottom:20px;">
        30-Second Interactive Product Tour
      </div>
      <h1 style="font-size:50px;line-height:1.12;font-weight:800;letter-spacing:-0.02em;margin-bottom:18px;">
        Access Reviews, Onboarding &amp; Offboarding<br/><span style="color:#fa6862;">With Zero Time From Employees</span>
      </h1>
      <p style="font-size:21px;line-height:1.45;color:#cbd5e1;margin-bottom:32px;">
        Self-hosted on one Docker VM. Connects 23 Cloud, SaaS, and AI systems plus Slack-owned manual apps.
      </p>
      <div style="display:grid;grid-template-columns:repeat(5, 1fr);gap:10px;">
        ${STEPS.map(
          (s) =>
            `<div style="padding:12px 10px;border-radius:10px;background:#1c222d;border:1px solid #2e333a;font-size:13px;font-weight:700;text-align:center;color:#f8fafc;">${s}</div>`
        ).join("")}
      </div>
    </div>`
  );
  await capture(page, frames, "intro", 1900);

  // Log in quietly so the GIF jumps straight into real product value
  await page.goto(`${BASE_URL}/login`, { waitUntil: "networkidle" });
  await page.getByLabel("Email").fill("admin@steekasecurity.demo");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Password").fill("OhladDemo!2026");
  await page.getByRole("button", { name: "Sign In" }).click();
  await page.waitForURL(/\/$/);
  await page.waitForTimeout(500);

  // 1A. Command Center + Copilot Prompt
  const askInput = page.getByLabel("Ask Governance Copilot");
  await askInput.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await page.waitForTimeout(150);
  await askInput.fill("Which terminated or orphan users still have active access?");
  await setReadmeHud(page, {
    activeStepIndex: 0,
    badge: "Step 1 of 5",
    title: "Ask Plain-English Risk Questions at $0 LLM Cost",
    subtitle: "Command Center tracks live queues while the deterministic Copilot flags orphan and departed seats.",
  });
  await spotlightLocator(page, askInput, "Plain-English Query");
  await capture(page, frames, "step1_ask", 1700);

  // 1B. Copilot Answer
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  const copilotBox = page.locator(".bg-slate-900.text-slate-100");
  await copilotBox.waitFor({ state: "visible" });
  await copilotBox.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await page.waitForTimeout(250);
  await spotlightLocator(page, copilotBox, "Instant Deterministic Answer");
  await capture(page, frames, "step1_answer", 2400);

  // 2A. Disconnected App (Slack Owner) in Connector Studio
  await page.getByRole("link", { name: "System Connectors" }).click();
  await page.waitForURL(/\/connectors$/);
  await page.waitForTimeout(450);
  await page.getByRole("button", { name: "Connector Studio", exact: true }).click();
  await page.getByRole("button", { name: /Disconnected App \(Slack Owner\)/i }).click();
  await page.getByLabel("Application Name").fill("Netsuite Finance Portal");
  await page.getByLabel(/App Owner Email/i).fill("priya.nair@steekasecurity.demo");
  await page.getByLabel(/Slack Channel or Member ID/i).fill("#finance-access-reviews");
  await page
    .locator("#disc-initial-users")
    .fill(
      "email,name,role\npriya.nair@steekasecurity.demo,Priya Nair,Finance Admin\nformer.contractor@vendor.io,Former Contractor,SuperAdmin"
    );
  await setReadmeHud(page, {
    activeStepIndex: 1,
    badge: "Step 2 of 5",
    title: "Cover Legacy Apps Without APIs via Slack Owners",
    subtitle: "Assign an owner email and Slack channel. Owners reply in Slack with a CSV or screenshot.",
  });
  await spotlightLocator(
    page,
    page.getByRole("button", { name: "Create Disconnected App" }),
    "Zero-JSON Setup"
  );
  await capture(page, frames, "step2_disconnected_setup", 2300);

  // 2B. Pending Slack Verification Queue
  await page.getByRole("button", { name: "Create Disconnected App" }).click();
  const slackQueue = page.locator("#slack-queue");
  await slackQueue.waitFor({ state: "visible" });
  await slackQueue.scrollIntoViewIfNeeded();
  await page.waitForTimeout(300);
  await setReadmeHud(page, {
    activeStepIndex: 1,
    badge: "Step 2 of 5",
    title: "Verify & Import Slack-Submitted Rosters in One Click",
    subtitle: "Analysts review extracted accounts and import verified rosters straight into active reviews.",
  });
  const approveBtn = slackQueue.getByRole("button", { name: /Approve & Import/i }).first();
  await spotlightLocator(page, approveBtn, "1-Click Roster Approval");
  await capture(page, frames, "step2_slack_verify", 2200);
  await approveBtn.click();
  await page.waitForTimeout(350);

  // 3A. 2-Minute New Hire Onboarding (Salesforce Clone Discovery)
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.evaluate(() => {
    const prev = document.getElementById("ohlad-readme-spotlight");
    if (prev) prev.remove();
  });
  await page.getByRole("button", { name: /Clone Profile on Salesforce/i }).click();
  await page.getByRole("button", { name: /Discover Elements/i }).click();
  await page.getByText(/Discovered Blueprint:/i).waitFor({ state: "visible" });
  await page.waitForTimeout(250);
  await setReadmeHud(page, {
    activeStepIndex: 2,
    badge: "Step 3 of 5",
    title: "Onboard New Hires in 2 Minutes (Clone Reference Teammate)",
    subtitle: "Discovers a rep's exact Salesforce Profile, Permission Sets, Packages & Queues before cloning.",
  });
  await spotlightLocator(
    page,
    page.getByRole("button", { name: /Execute Live Clone/i }),
    "Clone Full Blueprint"
  );
  await capture(page, frames, "step3_sf_blueprint", 2300);

  // 3B. Live Clone Result
  await page.getByRole("button", { name: /Execute Live Clone/i }).click();
  const cloneResult = page.getByText(/005DEMO_newhire/i).first();
  await cloneResult.waitFor({ state: "visible" });
  await spotlightLocator(page, cloneResult, "Provisioned in Seconds");
  await capture(page, frames, "step3_sf_cloned", 1900);
  await page.getByRole("dialog").getByRole("button", { name: "Close" }).click();

  // 4A. Weekly Privileged Admin Review Launch
  await page.getByRole("link", { name: "Access Reviews" }).click();
  await page.waitForURL(/\/campaigns$/);
  await page.waitForTimeout(450);
  await page.getByLabel("Campaign Name").fill("Weekly Privileged Admin Check");
  await page.getByLabel("Review Scope").selectOption("PRIVILEGED_ONLY");
  await page.getByRole("button", { name: /Select All Systems/i }).click();
  await setReadmeHud(page, {
    activeStepIndex: 3,
    badge: "Step 4 of 5",
    title: "Run Weekly Privileged Admin Reviews or Full Quarterly Audits",
    subtitle: "PRIVILEGED_ONLY inspects Admins, Owners & Service Accounts and blocks bulk rubber-stamping.",
  });
  await spotlightLocator(
    page,
    page.getByRole("button", { name: /Run Near-Real-Time Review Now/i }),
    "Privileged Scope"
  );
  await capture(page, frames, "step4_launch_privileged", 2100);

  // 4B. Findings Workbench
  await page.getByRole("button", { name: /Run Near-Real-Time Review Now/i }).click();
  await page.waitForTimeout(700);
  await page.getByRole("button", { name: /^Findings \(/i }).click();
  await page.waitForTimeout(250);
  const workbenchCard = page.getByText(/Findings Workbench:/i).first();
  await setReadmeHud(page, {
    activeStepIndex: 3,
    badge: "Step 4 of 5",
    title: "Triage Orphan, Terminated & Standing Admin Access",
    subtitle: "Revoke, downgrade, or grant time-bound exceptions with Two-Person Strong-Gate protection.",
  });
  await spotlightLocator(page, workbenchCard, "Actionable Findings");
  await capture(page, frames, "step4_workbench", 2500);

  // 5. Cryptographic Audit Ledger & SOC 2 Evidence Pack
  await page.getByRole("link", { name: "Audit Log" }).click();
  await page.waitForURL(/\/audit$/);
  await page.waitForTimeout(450);
  await page.getByRole("button", { name: /Verify SHA-256 Chain/i }).click();
  const verifiedBanner = page.locator("div.bg-emerald-50, div[class*='emerald']").filter({ hasText: /Verified .* chained entries/i }).first();
  await verifiedBanner.waitFor({ state: "visible" });
  await setReadmeHud(page, {
    activeStepIndex: 4,
    badge: "Step 5 of 5",
    title: "Tamper-Evident SHA-256 Audit Ledger & SOC 2 Evidence Packs",
    subtitle: "Every review decision, webhook cutoff, and Jira verification is cryptographically chained.",
  });
  await spotlightLocator(page, verifiedBanner, "Cryptographic Integrity Verified");
  await capture(page, frames, "step5_audit_verified", 2500);

  // Outro Quickstart Card (2.3s)
  await renderCard(
    page,
    `<div style="max-width:980px;text-align:center;padding:52px;">
      <div style="display:inline-block;padding:6px 14px;border-radius:999px;background:rgba(250,104,98,0.16);color:#ff9b96;font-weight:800;font-size:13px;letter-spacing:0.08em;text-transform:uppercase;margin-bottom:18px;">
        100% Open Source (MIT) &bull; Self-Hosted Docker Appliance
      </div>
      <h2 style="font-size:48px;font-weight:800;line-height:1.12;margin-bottom:16px;">
        Try the Full Demo Locally in 60 Seconds
      </h2>
      <p style="font-size:20px;color:#cbd5e1;margin-bottom:30px;">
        Zero external SaaS dependencies. Runs with $0 LLM cost by default.
      </p>
      <div style="background:#141923;border:1.5px solid #2e333a;border-left:6px solid #fa6862;border-radius:16px;padding:24px 32px;text-align:left;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:20px;line-height:1.65;color:#6ee7b7;box-shadow:0 20px 50px rgba(0,0,0,0.45);">
        <div style="color:#94a3b8;font-size:14px;margin-bottom:4px;"># Clone &amp; launch the full 6-container stack with realistic demo data</div>
        <div>git clone https://github.com/steekasecurity/ohlad.git &amp;&amp; cd ohlad</div>
        <div>make demo</div>
      </div>
    </div>`
  );
  await capture(page, frames, "outro", 2300);

  await browser.close();

  const manifestPath = path.join(WORK_DIR, "manifest.json");
  fs.writeFileSync(manifestPath, JSON.stringify({ frames }, null, 2));

  execFileSync(
    PYTHON_BIN,
    [GIF_ENCODER, "--manifest", manifestPath, "--output", OUTPUT_GIF, "--width", "1120"],
    { stdio: "inherit" }
  );
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
