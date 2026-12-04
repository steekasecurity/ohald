import { chromium } from "@playwright/test";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../..");
const BASE_URL = process.env.PROMO_BASE_URL || "http://localhost:8080";
const OUTPUT_MP4 =
  process.env.PROMO_OUTPUT_MP4 || path.join(REPO_ROOT, "docs", "Ohlad_Product_Demo_Promo.mp4");
const PYTHON_BIN = path.join(REPO_ROOT, "backend", "venv", "bin", "python");
const AUDIO_PRODUCER = path.join(REPO_ROOT, "scripts", "demo", "produce_lofi_audio_mix.py");
const SWIFT_MUXER = path.join(REPO_ROOT, "scripts", "demo", "mux_frames_and_audio.swift");

const WORK_DIR = fs.mkdtempSync(path.join(os.tmpdir(), "ohlad-promo-"));

async function setBanner(page, stepBadge, title, subtitle) {
  await page.evaluate(
    ({ stepBadge, title, subtitle }) => {
      let el = document.getElementById("ohlad-promo-banner");
      if (!el) {
        el = document.createElement("div");
        el.id = "ohlad-promo-banner";
        Object.assign(el.style, {
          position: "fixed",
          bottom: "28px",
          left: "50%",
          transform: "translateX(-50%)",
          zIndex: "999999",
          background: "rgba(12, 15, 21, 0.94)",
          color: "#f8fafc",
          border: "1.5px solid #2e333a",
          borderLeft: "5px solid #fa6862",
          borderRadius: "14px",
          padding: "14px 24px",
          boxShadow: "0 20px 45px rgba(0,0,0,0.38)",
          fontFamily: "Inter, -apple-system, BlinkMacSystemFont, sans-serif",
          maxWidth: "1120px",
          width: "max-content",
          pointerEvents: "none",
        });
        document.body.appendChild(el);
      }
      el.innerHTML = `
        <div style="display:flex;align-items:center;gap:12px;margin-bottom:4px;">
          <span style="background:#fa6862;color:#ffffff;font-size:11px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;padding:3px 9px;border-radius:999px;">${stepBadge}</span>
          <span style="font-size:18px;font-weight:700;color:#ffffff;">${title}</span>
        </div>
        <div style="font-size:14px;color:#cbd5e1;line-height:1.4;">${subtitle}</div>
      `;
    },
    { stepBadge, title, subtitle }
  );
}

async function renderFullCard(page, html) {
  await page.setContent(
    `<!doctype html><html><head><meta charset="utf-8"><style>
      * { box-sizing: border-box; margin: 0; padding: 0; }
      body {
        width: 1920px; height: 1080px; overflow: hidden;
        background: radial-gradient(circle at 82% 18%, rgba(250,104,98,0.18), transparent 42%), #0c0f15;
        color: #f8fafc;
        font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        display: flex; align-items: center; justify-content: center;
      }
    </style></head><body>${html}</body></html>`,
    { waitUntil: "load" }
  );
}

async function snap(page, name) {
  const filePath = path.join(WORK_DIR, `${name}.png`);
  await page.screenshot({ path: filePath, fullPage: false });
  return filePath;
}

async function main() {
  console.log(`Capturing live 1080p Ohlad product scenes in ${WORK_DIR}...`);
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    viewport: { width: 1920, height: 1080 },
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();

  const scenes = [];

  // SCENE 1: Opening Title Card
  await renderFullCard(
    page,
    `<div style="max-width:1360px;padding:72px;border:1px solid #2e333a;border-top:6px solid #fa6862;border-radius:28px;background:rgba(20,25,35,0.92);box-shadow:0 32px 80px rgba(0,0,0,0.55);">
      <div style="display:inline-flex;align-items:center;gap:12px;padding:8px 18px;border-radius:999px;background:rgba(250,104,98,0.16);color:#ff9b96;font-weight:700;font-size:15px;letter-spacing:0.08em;text-transform:uppercase;margin-bottom:28px;">
        Steeka Security Open-Source Governance
      </div>
      <h1 style="font-size:74px;line-height:1.08;font-weight:800;letter-spacing:-0.02em;margin-bottom:24px;">
        Ohlad: Access Reviews &amp; JML<br/><span style="color:#fa6862;">With Zero Time From Employees</span>
      </h1>
      <p style="font-size:28px;line-height:1.45;color:#cbd5e1;max-width:1120px;margin-bottom:44px;">
        Automate Day-One onboarding, instant offboarding cutoffs, privileged admin reviews, and Slack-owned disconnected apps on a single Docker VM.
      </p>
      <div style="display:flex;gap:18px;flex-wrap:wrap;">
        <div style="padding:16px 24px;border-radius:14px;background:#1c222d;border:1px solid #2e333a;font-size:18px;font-weight:600;">21 Cloud &amp; SaaS Connectors</div>
        <div style="padding:16px 24px;border-radius:14px;background:#1c222d;border:1px solid #2e333a;font-size:18px;font-weight:600;">Slack Disconnected App Workflows</div>
        <div style="padding:16px 24px;border-radius:14px;background:#1c222d;border:1px solid #2e333a;font-size:18px;font-weight:600;">SHA-256 SOC2 Evidence Packs</div>
        <div style="padding:16px 24px;border-radius:14px;background:#1c222d;border:1px solid #f5a623;color:#fbd38d;font-size:18px;font-weight:600;">100% Self-Hosted MIT License</div>
      </div>
    </div>`
  );
  const s1f1 = await snap(page, "s1_intro");
  scenes.push({
    id: "s1",
    text: "Meet Oh-lahd. Self-hosted access governance, onboarding, and offboarding... designed so your security team never has to chase employees with spreadsheets again.",
    frames: [{ image: s1f1, weight: 1.0 }],
    padSeconds: 0.85,
  });

  // SCENE 2: Live Login -> Command Center -> Governance Copilot
  await page.goto(`${BASE_URL}/login`, { waitUntil: "networkidle" });
  await page.getByLabel("Email").fill("admin@steekasecurity.demo");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Password").fill("OhladDemo!2026");
  await setBanner(
    page,
    "Step 1",
    "Sign In With Local TOTP MFA or Enterprise OIDC SSO",
    "Zero external SaaS dependencies: runs entirely inside your VPC or Linux VM."
  );
  const s2f1 = await snap(page, "s2_login");

  await page.getByRole("button", { name: "Sign In" }).click();
  await page.waitForURL(/\/$/);
  await page.waitForTimeout(600);
  await setBanner(
    page,
    "Command Center",
    "Real-Time Governance Telemetry & Plain-English Copilot",
    "Every live risk queue is one click away: reviews, Strong-Gate revocations, JML actions, and Slack app rosters."
  );
  const s2f2 = await snap(page, "s2_dashboard");

  await page
    .getByLabel("Ask Governance Copilot")
    .fill("Which terminated or orphan users still have active access?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await page.locator(".bg-slate-900.text-slate-100").waitFor({ state: "visible" });
  await page.waitForTimeout(300);
  const s2f3 = await snap(page, "s2_copilot");

  scenes.push({
    id: "s2",
    text: "Step inside the command center. Every live risk queue is right at your fingertips, and the built-in Copilot answers plain-English questions about orphaned or terminated accounts in an instant.",
    frames: [
      { image: s2f1, weight: 0.22 },
      { image: s2f2, weight: 0.36 },
      { image: s2f3, weight: 0.42 },
    ],
    padSeconds: 0.8,
  });

  // SCENE 3: Disconnected App with Slack Owner in Connector Studio + Roster Approval
  await page.getByRole("link", { name: "System Connectors" }).click();
  await page.waitForURL(/\/connectors$/);
  await page.waitForTimeout(500);
  await setBanner(
    page,
    "Connectors & Studio",
    "21 Built-In Connectors, OpenAPI Studio & Slack-Owned Disconnected Apps",
    "Connect Google Workspace, Entra ID, AWS, GitHub, GitLab, Salesforce, Zoom, or apps with no API at all."
  );
  const s3f1 = await snap(page, "s3_connectors");

  await page.getByRole("button", { name: "Connector Studio", exact: true }).click();
  await page.getByRole("button", { name: /Disconnected App \(Slack Owner\)/i }).click();
  const promoAppName = "Netsuite ERP (Finance)";
  await page.getByLabel("Application Name").fill(promoAppName);
  await page.getByLabel(/App Owner Email/i).fill("priya.nair@steekasecurity.demo");
  await page.getByLabel(/Slack Channel or Member ID/i).fill("#finance-access-reviews");
  await page
    .locator("#disc-initial-users")
    .fill(
      "email,name,role\npriya.nair@steekasecurity.demo,Priya Nair,Finance Admin\nstale.vendor@billing-partner.io,External Billing Contractor,SuperAdmin"
    );
  await setBanner(
    page,
    "No API? No Problem",
    "Onboard Any Disconnected App With a Slack Owner or CSV Roster",
    "Assign an owner email or Slack channel with zero JSON configuration, and stage or import user rosters right away."
  );
  const s3f2 = await snap(page, "s3_studio_disconnected");

  await page.getByRole("button", { name: "Create Disconnected App" }).click();
  await page.locator("#slack-queue").waitFor({ state: "visible" });
  await page.locator("#slack-queue").scrollIntoViewIfNeeded();
  await setBanner(
    page,
    "Evidence Verification",
    "Verify & Import Extracted Disconnected App Rosters in One Click",
    "Flag stale screenshots automatically and commit verified rosters directly into active access reviews."
  );
  const s3f3 = await snap(page, "s3_slack_queue");
  await page.locator("#slack-queue").getByRole("button", { name: /Approve & Import/i }).first().click();
  await page.waitForTimeout(400);

  scenes.push({
    id: "s3",
    text: "Got a legacy app with no API? No problem. In Connector Studio, just assign a Slack owner by email or channel. Owners drop a CSV or screenshot in Slack, or you can upload a roster directly and approve it in one click.",
    frames: [
      { image: s3f1, weight: 0.25 },
      { image: s3f2, weight: 0.45 },
      { image: s3f3, weight: 0.3 },
    ],
    padSeconds: 0.8,
  });

  // SCENE 4: Day-1 Onboarding Automation (Salesforce Entitlement Discovery & Clone)
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.getByRole("button", { name: /Clone Profile on Salesforce/i }).click();
  await page.getByRole("button", { name: /Discover Elements/i }).click();
  await page.getByText(/Discovered Blueprint:/i).waitFor({ state: "visible" });
  await setBanner(
    page,
    "Day-1 Onboarding",
    "Salesforce Reference User Discovery & 1-Click Entitlement Cloning",
    "Dynamically clones Profile, Role, Permission Set Groups, Managed Packages, Queues, and Territories."
  );
  const s4f1 = await snap(page, "s4_sf_discover");

  await page.getByRole("button", { name: /Execute Live Clone/i }).click();
  await page.getByText(/005DEMO_newhire/i).first().waitFor({ state: "visible" });
  const s4f2 = await snap(page, "s4_sf_cloned");
  await page.getByRole("dialog").getByRole("button", { name: "Close" }).click();

  scenes.push({
    id: "s4",
    text: "Day-One onboarding becomes effortless. Oh-lahd maps a teammate's exact Salesforce profile, permission sets, and queues, cloning them for a new hire in seconds... right alongside Zoom Phone numbers and Google Workspace aliases.",
    frames: [
      { image: s4f1, weight: 0.55 },
      { image: s4f2, weight: 0.45 },
    ],
    padSeconds: 0.8,
  });

  // SCENE 5: Privileged Access Reviews, Strong-Gate & Audit SHA-256 Chain
  await page.getByRole("link", { name: "Access Reviews" }).click();
  await page.waitForURL(/\/campaigns$/);
  await page.waitForTimeout(500);
  await page.getByLabel("Campaign Name").fill("Weekly Privileged Admin Review");
  await page.getByLabel("Review Scope").selectOption("PRIVILEGED_ONLY");
  await page.getByRole("button", { name: /Select All Systems/i }).click();
  await setBanner(
    page,
    "Access Reviews",
    "Run Weekly Privileged Admin Audits or Full Quarterly Certifications",
    "Privileged findings cannot be silently rubber-stamped, and Strong-Gate revocations enforce Separation of Duties."
  );
  const s5f1 = await snap(page, "s5_launch_review");

  await page.getByRole("button", { name: /Run Near-Real-Time Review Now/i }).click();
  await page.waitForTimeout(700);
  await page.getByText("Findings Workbench", { exact: false }).scrollIntoViewIfNeeded();
  const s5f2 = await snap(page, "s5_findings_workbench");

  await page.getByRole("link", { name: "Audit Log" }).click();
  await page.waitForURL(/\/audit$/);
  await page.waitForTimeout(500);
  await page.getByRole("button", { name: /Verify SHA-256 Chain/i }).click();
  await page.getByText(/Verified .* chained entries/i).first().waitFor({ state: "visible" });
  await setBanner(
    page,
    "Cryptographic Proof",
    "Tamper-Evident SHA-256 Audit Ledger & Signed SOC2 Evidence Packs",
    "Verify ledger hash-chain integrity on demand and export signed PDF and CSV certification bundles."
  );
  const s5f3 = await snap(page, "s5_audit_verified");

  scenes.push({
    id: "s5",
    text: "Run weekly privileged admin audits or full quarterly reviews on autopilot. Two-person gates protect every revocation, while a tamper-evident SHA-256 ledger exports signed SOC 2 evidence packs.",
    frames: [
      { image: s5f1, weight: 0.3 },
      { image: s5f2, weight: 0.38 },
      { image: s5f3, weight: 0.32 },
    ],
    padSeconds: 0.8,
  });

  // SCENE 6: Self-Service Admin Team & Policy Management
  await page.getByRole("link", { name: "Policies & Alerts" }).click();
  await page.waitForURL(/\/settings$/);
  await page.waitForTimeout(500);
  await setBanner(
    page,
    "Policies & Webhooks",
    "Automated Birthright Grants, Leaver Cutoffs & Outbound SIEM Alerts",
    "Shadow Dry-Run mode and a 10% blast-radius circuit breaker keep automation safe."
  );
  const s6f1 = await snap(page, "s6_policies");

  await page.getByRole("link", { name: "Team & Users" }).click();
  await page.waitForURL(/\/users$/);
  await page.waitForTimeout(500);
  await setBanner(
    page,
    "Team Self-Service",
    "Role-Based Console Access, Analyst Invites & 1-Click MFA Recovery",
    "Clean Separation of Duties between Company Administrators and Security Analysts."
  );
  const s6f2 = await snap(page, "s6_team_users");

  scenes.push({
    id: "s6",
    text: "And for administrators, Day-One birthright rules, instant offboarding cutoffs, webhooks, and analyst role controls all live in one clean, self-service console.",
    frames: [
      { image: s6f1, weight: 0.5 },
      { image: s6f2, weight: 0.5 },
    ],
    padSeconds: 0.8,
  });

  // SCENE 7: Closing CTA Card
  await renderFullCard(
    page,
    `<div style="max-width:1280px;text-align:center;padding:64px;">
      <div style="display:inline-block;padding:8px 18px;border-radius:999px;background:rgba(250,104,98,0.16);color:#ff9b96;font-weight:700;font-size:15px;letter-spacing:0.08em;text-transform:uppercase;margin-bottom:24px;">
        Ready in 60 Seconds
      </div>
      <h2 style="font-size:66px;font-weight:800;line-height:1.1;margin-bottom:20px;">
        Launch Your Self-Hosted Demo Today
      </h2>
      <p style="font-size:26px;color:#cbd5e1;margin-bottom:42px;">
        Open Source (MIT) &bull; Air-Gapped Friendly &bull; Built by Steeka Security
      </p>
      <div style="background:#141923;border:1.5px solid #2e333a;border-left:6px solid #fa6862;border-radius:18px;padding:30px 40px;text-align:left;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:24px;line-height:1.65;color:#6ee7b7;box-shadow:0 24px 60px rgba(0,0,0,0.45);">
        <div style="color:#94a3b8;font-size:16px;margin-bottom:6px;"># Clone &amp; start the full appliance with realistic demo data</div>
        <div>git clone https://github.com/steekasecurity/ohlad.git</div>
        <div>cd ohlad &amp;&amp; make demo</div>
      </div>
      <div style="margin-top:34px;font-size:20px;color:#94a3b8;">
        github.com/steekasecurity/ohlad &nbsp;&bull;&nbsp; steekasecurity.com
      </div>
    </div>`
  );
  const s7f1 = await snap(page, "s7_outro");
  scenes.push({
    id: "s7",
    text: "Spin up Oh-lahd on any Linux box in under two minutes with make demo. Open source, by Steeka Security.",
    frames: [{ image: s7f1, weight: 1.0 }],
    padSeconds: 2.1,
  });

  await browser.close();

  // Synthesize suave neural voiceover + 84 BPM jazzy lo-fi chillhop bed with ducking
  const masterM4a = path.join(WORK_DIR, "master_audio.m4a");
  const timelineJson = path.join(WORK_DIR, "timeline.json");
  const audioSpecPath = path.join(WORK_DIR, "audio_spec.json");
  fs.writeFileSync(
    audioSpecPath,
    JSON.stringify(
      {
        repoRoot: REPO_ROOT,
        workDir: WORK_DIR,
        voice: process.env.PROMO_VOICE || "en-US-AndrewNeural",
        outputM4a: masterM4a,
        outputTimeline: timelineJson,
        scenes: scenes.map((s) => ({
          id: s.id,
          text: s.text,
          padSeconds: s.padSeconds,
        })),
      },
      null,
      2
    )
  );

  execFileSync(PYTHON_BIN, [AUDIO_PRODUCER, audioSpecPath], {
    stdio: "inherit",
    env: {
      ...process.env,
      EDGE_TTS_BIN:
        process.env.EDGE_TTS_BIN ||
        "/Users/pauls/.gemini/antigravity-cli/brain/e63480f0-6f34-4860-a3c0-0cadd2b9e4aa/scratch/tts_venv/bin/edge-tts",
    },
  });

  const timeline = JSON.parse(fs.readFileSync(timelineJson, "utf-8"));

  fs.mkdirSync(path.dirname(OUTPUT_MP4), { recursive: true });
  const manifestPath = path.join(WORK_DIR, "manifest.json");
  fs.writeFileSync(
    manifestPath,
    JSON.stringify(
      {
        width: 1920,
        height: 1080,
        fps: 30,
        masterAudio: masterM4a,
        outputVideoOnly: path.join(WORK_DIR, "video_only.mp4"),
        outputFinalMp4: OUTPUT_MP4,
        scenes: scenes.map((s, idx) => ({
          durationSeconds: timeline.sceneDurations[idx],
          frames: s.frames,
        })),
      },
      null,
      2
    )
  );

  console.log("Encoding 1080p H.264 + Stereo Lo-Fi Master MP4 via macOS AVFoundation...");
  execFileSync("swift", [SWIFT_MUXER, manifestPath], { stdio: "inherit" });
  fs.rmSync(WORK_DIR, { recursive: true, force: true });
  console.log(`Done: ${OUTPUT_MP4}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
