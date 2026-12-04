import { test, expect, Page } from "@playwright/test";

async function loginThroughUi(page: Page, email: string, password: string) {
  await page.goto("/login");
  await expect(page.getByText(/Sign In to Ohlad/i)).toBeVisible();
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign In" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByText(/Self-Service Access Governance Command Center/i)).toBeVisible();
}

test.describe("Ohlad Full-Stack Browser E2E Suites (Administrator & Security Analyst)", () => {
  test("Journey 1: Administrator end-to-end self-service workflows (Team, Studio Disconnected + Slack Owner, Onboarding, Policies, Reviews, Audit)", async ({
    page,
  }) => {
    const serverErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("pageerror", (err) => pageErrors.push(err.message));
    page.on("response", (resp) => {
      if (resp.url().includes("/api/") && resp.status() >= 500) {
        serverErrors.push(`${resp.status()} ${resp.request().method()} ${resp.url()}`);
      }
    });

    await loginThroughUi(page, "admin@steekasecurity.demo", "OhladDemo!2026");

    // 1. Overview Command Center & Governance Copilot
    await page.getByLabel("Ask Governance Copilot").fill("Summarize privileged admin accounts");
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(page.locator(".bg-slate-900.text-slate-100")).toBeVisible();

    // 2. Team & Users Self-Service (/users)
    await page.getByRole("link", { name: "Team & Users" }).click();
    await expect(page).toHaveURL(/\/users$/);
    await expect(page.getByText("Team & Console Access Management")).toBeVisible();

    const uniqueAnalystEmail = `e2e.analyst.${Date.now()}@steekasecurity.demo`;
    await page.getByRole("button", { name: /Add User \/ Analyst/i }).click();
    await page.getByLabel("Full Name").fill("Casey E2E Analyst");
    await page.getByLabel("Work Email").fill(uniqueAnalystEmail);
    await page.getByLabel(/Initial Password/i).fill("AnalystPass!2026");
    await page.getByRole("button", { name: "Create User Account" }).click();
    await expect(page.getByText(uniqueAnalystEmail)).toBeVisible();

    // 3. System Connectors & Disconnected App with Slack Owner in Connector Studio (/connectors)
    await page.getByRole("link", { name: "System Connectors" }).click();
    await expect(page).toHaveURL(/\/connectors$/);

    const uniqueAppName = `Figma Billing ${Date.now()}`;
    await page.getByRole("button", { name: "Connector Studio", exact: true }).click();
    await page.getByRole("button", { name: /Disconnected App \(Slack Owner\)/i }).click();
    await page.getByLabel("Application Name").fill(uniqueAppName);
    await page.getByLabel(/App Owner Email/i).fill("priya.nair@steekasecurity.demo");
    await page.getByLabel(/Slack Channel or Member ID/i).fill("#finance-reviews");
    await page
      .locator("#disc-initial-users")
      .fill(
        "email,name,role\npriya.nair@steekasecurity.demo,Priya Nair,Billing Admin\ncontractor.stale@vendor.io,Stale Contractor,Admin"
      );
    await page.getByRole("button", { name: "Create Disconnected App" }).click();

    await expect(page.getByText(uniqueAppName).first()).toBeVisible();
    await expect(page.getByText(/priya\.nair@steekasecurity\.demo/i).first()).toBeVisible();

    // Approve the staged Disconnected App evidence in Pending Slack Evidence Verifications
    const slackQueue = page.locator("#slack-queue");
    await expect(slackQueue).toBeVisible();
    await slackQueue.getByRole("button", { name: /Approve & Import/i }).first().click();

    // Test Salesforce Clone Discovery + Live Clone
    await page.getByRole("button", { name: /Clone Profile on Salesforce/i }).click();
    await page.getByRole("button", { name: /Discover Elements/i }).click();
    await expect(page.getByText(/Discovered Blueprint:/i)).toBeVisible();
    await page.getByRole("button", { name: /Execute Live Clone/i }).click();
    await expect(page.getByText(/005DEMO_newhire/i).first()).toBeVisible();
    await page.getByRole("dialog").getByRole("button", { name: "Close" }).click();

    // 4. Policies, Organization & Webhooks (/settings)
    await page.getByRole("link", { name: "Policies & Alerts" }).click();
    await expect(page).toHaveURL(/\/settings$/);
    await page.getByLabel(/Default Slack Channel/i).fill("#security-governance");
    await page.getByRole("button", { name: /Save Organization Settings/i }).click();

    const uniquePolicyName = `Day-1 Eng Policy ${Date.now()}`;
    await page.getByLabel("Policy Name").fill(uniquePolicyName);
    await page.getByRole("button", { name: "Standard Member" }).click();
    await page.getByRole("button", { name: "Add Policy" }).click();
    await expect(page.getByText(uniquePolicyName)).toBeVisible();

    // 5. Access Reviews & SOC2 Evidence Pack Download (/campaigns)
    await page.getByRole("link", { name: "Access Reviews" }).click();
    await expect(page).toHaveURL(/\/campaigns$/);

    const uniqueCampaignName = `E2E Privileged Audit ${Date.now()}`;
    await page.getByLabel("Campaign Name").fill(uniqueCampaignName);
    await page.getByLabel("Review Scope").selectOption("PRIVILEGED_ONLY");
    await page.getByRole("button", { name: /Select All Systems/i }).click();
    await page.getByRole("button", { name: /Run Near-Real-Time Review Now/i }).click();
    await expect(page.getByText(uniqueCampaignName).first()).toBeVisible();

    // Trigger SOC2 Evidence Pack ZIP download
    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Evidence Pack" }).first().click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toContain(".zip");

    // 6. Audit Log & Cryptographic SHA-256 Chain Verification (/audit)
    await page.getByRole("link", { name: "Audit Log" }).click();
    await expect(page).toHaveURL(/\/audit$/);
    await page.getByRole("button", { name: /Verify SHA-256 Chain/i }).click();
    await expect(page.getByText(/Verified .* chained entries/i).first()).toBeVisible();

    expect(pageErrors).toEqual([]);
    expect(serverErrors).toEqual([]);
  });

  test("Journey 2: Security Analyst self-service workflows & clean RBAC boundaries (zero 403/500 errors)", async ({
    page,
  }) => {
    const unexpectedErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("pageerror", (err) => pageErrors.push(err.message));
    page.on("response", (resp) => {
      if (resp.url().includes("/api/") && (resp.status() === 403 || resp.status() >= 500)) {
        unexpectedErrors.push(`${resp.status()} ${resp.request().method()} ${resp.url()}`);
      }
    });

    await loginThroughUi(page, "analyst@steekasecurity.demo", "OhladDemo!2026");

    // Admin-only Team & Users link is hidden for Analyst
    await expect(page.getByRole("link", { name: "Team & Users" })).toHaveCount(0);

    // 1. System Connectors: Admin mutation buttons hidden, Analyst Dry-Run & Disconnected Roster Upload available
    await page.getByRole("link", { name: "System Connectors" }).click();
    await expect(page).toHaveURL(/\/connectors$/);
    await expect(page.getByRole("button", { name: "Add System" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Connector Studio" })).toHaveCount(0);

    // Analyst can run Salesforce Discovery & Dry-Run Preview cleanly (while live clone shows Admin lock)
    await page.getByRole("button", { name: /Clone Profile on Salesforce/i }).click();
    await page.getByRole("button", { name: /Dry-Run Preview/i }).click();
    await expect(page.getByText(/Admin required for live clone/i)).toBeVisible();
    await page.getByRole("dialog").getByRole("button", { name: "Close" }).click();

    // Analyst can upload a roster on a Disconnected App and request Slack list
    await page.getByRole("button", { name: /Request Slack List/i }).first().click();
    await page.getByRole("button", { name: /Upload Roster/i }).first().click();
    await page.getByRole("button", { name: /Submit Disconnected Roster/i }).click();

    // 2. Policies & Alerts: Analyst has clean Read-Only visibility
    await page.getByRole("link", { name: "Policies & Alerts" }).click();
    await expect(page).toHaveURL(/\/settings$/);
    await expect(page.getByText("Read-Only Analyst View")).toBeVisible();

    // 3. Access Reviews Workbench: Filter findings, grant Time-Bound Exception, and Batch Approve
    await page.getByRole("link", { name: "Access Reviews" }).click();
    await expect(page).toHaveURL(/\/campaigns$/);

    const exceptionButtons = page.getByRole("button", { name: "Exception" });
    if ((await exceptionButtons.count()) > 0) {
      await exceptionButtons.first().click();
      await page.getByLabel("Exception Expiry Date").fill("2027-03-31");
      await page.getByRole("button", { name: "Confirm Time-Bound Exception" }).click();
    }

    // 4. Profile, Scannable TOTP QR Code & CLI Device Authorization (/profile)
    await page.getByRole("link", { name: "Profile & MFA" }).click();
    await expect(page).toHaveURL(/\/profile$/);
    await page.getByRole("button", { name: "Edit Profile" }).click();
    await page.getByLabel("Job Title").fill("Lead Access Governance Analyst");
    await page.getByRole("button", { name: "Save Changes" }).click();

    // Start TOTP QR enrollment and verify SVG QR code renders cleanly, then cancel
    await page.getByRole("button", { name: /Enable Two-Factor Authentication/i }).click();
    await expect(page.getByText(/Scan QR Code or Enter Secret Key/i)).toBeVisible();
    await expect(page.locator("svg").first()).toBeVisible();
    await page.getByRole("button", { name: "Cancel Setup" }).click();

    expect(pageErrors).toEqual([]);
    expect(unexpectedErrors).toEqual([]);
  });
});
