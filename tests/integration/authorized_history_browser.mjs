import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const config = JSON.parse(readFileSync(0, "utf8"));
const { chromium } = await import(pathToFileURL(config.driver));
const browser = await chromium.launch({ executablePath: config.chrome, headless: true });
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(8000);
  const response = await page.goto(`${config.origin}/research/authorized`);
  if (config.enabled === "0") {
    assert.equal(response.status(), 404);
  } else {
    const study = page.getByLabel("Study UUID"), patient = page.getByLabel("Patient UUID");
    const credential = page.getByLabel("Session bearer credential");
    const load = page.getByRole("button", { name: "Load authorized history" });
    await study.fill(config.study);
    await patient.fill(config.patient);
    await credential.fill((config.revoked || config.auditFailure) ? "browser-fixture" : "incorrect-fixture");
    await load.click();
    if (config.auditFailure) {
      await page.getByRole("alert").filter({ hasText: "history is temporarily unavailable" }).waitFor();
      assert.equal(await page.getByText("105 mg/dL", { exact: true }).count(), 0);
    } else if (config.revoked) {
      await page.getByRole("alert").filter({ hasText: "scope is unavailable" }).waitFor();
      assert.equal(await page.getByText("105 mg/dL", { exact: true }).count(), 0);
    } else {
      await page.getByRole("alert").filter({ hasText: "Authorization is required" }).waitFor();
      await credential.fill("browser-fixture");
      await load.click();
      await page.getByText("105 mg/dL", { exact: true }).waitFor();
      await page.getByText("2020-01-01T12:00:00Z", { exact: true }).waitFor();
      assert.equal(await credential.inputValue(), "");
      await patient.fill(config.foreign);
      assert.equal(await page.getByText("105 mg/dL", { exact: true }).count(), 0);
      await credential.fill("browser-fixture");
      await load.click();
      await page.getByRole("alert").filter({ hasText: "scope is unavailable" }).waitFor();
    }
  }
} finally {
  await browser.close();
}
