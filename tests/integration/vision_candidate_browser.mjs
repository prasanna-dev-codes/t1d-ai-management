import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const config = JSON.parse(readFileSync(0, "utf8"));
const { chromium } = await import(pathToFileURL(config.driver));
const browser = await chromium.launch({ executablePath: config.chrome, headless: true });
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(8000);
  const route = `${config.origin}/vision/candidate`;
  const response = await page.goto(route);
  if (config.enabled === "0") {
    assert.equal(response.status(), 404);
  } else {
    const upload = page.getByLabel("Food image");
    const analyze = page.getByRole("button", { name: "Analyze image" });
    const confirm = page.getByRole("button", { name: "Confirm local review" });
    const study = page.getByLabel("Study UUID"), patient = page.getByLabel("Patient UUID");
    const preview = page.getByAltText("Selected local food image preview");
    await study.fill(config.study);
    await patient.fill(config.patient);
    await upload.setInputFiles(config.invalid);
    await page.getByRole("alert").filter({ hasText: "Invalid image header" }).waitFor();
    await upload.setInputFiles(config.large);
    await page.getByRole("alert").filter({ hasText: "8 MiB" }).waitFor();
    await upload.setInputFiles(config.png);
    await preview.waitFor();
    await analyze.click();
    await page.getByRole("alert").filter({ hasText: "Authorized research access" }).waitFor();

    let fixture = false;
    const endpoint = `${config.api}/api/v2/patients/*/vision-candidate/analyses`;
    await page.route(endpoint, async request => {
      const headers = { ...request.request().headers(), authorization: "Bearer browser-fixture" };
      if (!fixture) return request.continue({ headers });
      const real = await request.fetch({ headers });
      assert.equal(real.status(), 200);
      const body = await real.json();
      body.reason_codes = ["UNMAPPED_CLASS"];
      body.candidates = ["Wrong high confidence dish", "Alternative", "Third"].map((label, index) => ({
        label, output_index: index, raw_confidence: [0.94, 0.04, 0.01][index], mapping_status: "unmapped",
        proposed_canonical_id: null,
      }));
      await request.fulfill({ response: real, json: body });
    });
    await patient.fill(config.foreign);
    await upload.setInputFiles(config.png);
    await preview.waitFor();
    await analyze.click();
    await page.getByRole("alert").filter({ hasText: "Authorized research access" }).waitFor();
    await patient.fill(config.patient);
    await upload.setInputFiles(config.slow);
    await preview.waitFor();
    await analyze.click();
    await page.getByRole("alert").filter({ hasText: "Retry the request" }).waitFor();
    await upload.setInputFiles(config.photo);
    await preview.waitFor();
    await analyze.click();
    await page.getByText("Three single-dish hypotheses").waitFor();
    assert.equal(await page.getByRole("listitem").count(), 3);
    await page.getByText(/Low confidence/).waitFor();
    assert(await confirm.isDisabled());

    fixture = true;
    await upload.setInputFiles(config.png);
    await preview.waitFor();
    await analyze.click();
    await page.getByText(/Wrong high confidence dish.*No catalogue mapping/).waitFor();
    assert(await confirm.isDisabled());
    await page.getByLabel("Single dish", { exact: true }).check();
    assert.equal(await page.getByRole("combobox").inputValue(), "");
    await page.getByRole("combobox").selectOption("food.chapati");
    await confirm.click();
    await page.getByText(/Chapati.*No meal or nutrition record/).waitFor();
    await page.getByLabel("Mixed meal", { exact: true }).check();
    assert(await confirm.isDisabled());
    await page.getByLabel("Enter the foods you can identify").fill("Rice and lentils");
    await confirm.click();
    await page.getByText(/Rice and lentils.*No meal or nutrition record/).waitFor();
    await page.getByLabel("None of these", { exact: true }).check();
    assert(await confirm.isDisabled());
  }
} finally {
  await browser.close();
}
