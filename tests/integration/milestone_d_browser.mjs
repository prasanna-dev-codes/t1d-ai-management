import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import assert from "node:assert/strict";

const config = JSON.parse(readFileSync(0, "utf8"));
const { chromium } = await import(pathToFileURL(config.driver));
const browser = await chromium.launch({ executablePath: config.chrome, headless: true });
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(10000);
  const response = await page.goto(config.origin + "/research/milestone-d");
  assert.equal(response.status(), 200);
  const click = name => page.getByRole("button", { name, exact: true }).click();
  await page.getByLabel("Study UUID").fill(config.study);
  await page.getByLabel("Patient UUID").fill(config.patient);
  await page.getByLabel("Session credential").fill("milestone-d-test");
  await click("Open authorized workspace");
  const exportEvidence = manifest => page.request.post(
    config.api + `/api/v1/patients/${config.patient}/synthetic-forecasts/${manifest}/evidence`,
    { headers: { "X-Study-ID": config.study, Authorization: "Bearer milestone-d-test" } },
  );
  if (config.revoked) {
    assert.equal((await exportEvidence(config.manifest)).status(), 404);
    await page.getByRole("alert").filter({ hasText: "scope or feature is unavailable" }).waitFor();
    assert(await page.getByRole("heading", { name: "Canonical timeline" }).count() === 0);
  } else {
    await page.getByRole("heading", { name: "Historical dashboard" }).waitFor();
    await page.getByLabel("Historical CSV").setInputFiles({
      name: "synthetic.csv", mimeType: "text/csv", buffer: Buffer.from(config.csv),
    });
    await click("Preview import");
    await page.getByText(/Row 2 · duplicate/).waitFor();
    await page.getByText(/Row 3 · quarantined/).waitFor();
    await click("Commit permitted rows");
    await page.getByText(/Latest available historical measurement: 105 mg\/dL at 2020-01-01/).waitFor();
    await page.getByRole("img", { name: "Historical glucose measurements in mg/dL" }).waitFor();
    if (config.candidatePhoto) {
      await page.getByLabel("Food image").setInputFiles(config.candidatePhoto);
      await click("Analyze image");
      await page.getByRole("heading", { name: "Three single-dish hypotheses" }).waitFor();
      await page.getByRole("radio", { name: "None of these" }).check();
      const name = config.foods[0][0].payload.name;
      await page.getByLabel("Enter food identity manually").fill(name);
      await click("Use in meal review");
      assert.equal(await page.getByLabel("Search food identities").inputValue(), name);
      assert.equal(await page.getByLabel("Food 1", { exact: true }).inputValue(), "");
      assert.equal(await page.getByRole("button", { name: "Confirm reviewed meal" }).count(), 0);
      await page.getByLabel("Search food identities").fill("");
    } else {
      assert.equal(await page.getByLabel("Food image").count(), 0);
    }
    await click("Capture synthetic forecast");
    await page.getByText(/Forecast unavailable · NO_CGM_HISTORY/).waitFor();
    await click("Add food");
    for (let index = 0; index < config.foods.length; ++index) {
      const [food, reference] = config.foods[index];
      await page.getByLabel(`Food ${index + 1}`, { exact: true }).selectOption(food.id);
      await page.getByLabel(`Reference ${index + 1}`, { exact: true }).selectOption(reference.id);
      if (index === 0) {
        await page.getByRole("button", {name: "Review fixture portion"}).first().click();
        await page.getByText(/Synthetic fixture estimate: 100 g/).waitFor();
        assert.equal(await page.getByLabel("Grams 1", {exact: true}).inputValue(), "");
        await page.getByRole("button", {name: "Discard proposal"}).click();
        assert.equal(await page.getByText(/Synthetic fixture estimate: 100 g/).count(), 0);
      }
      await page.getByLabel(`Grams ${index + 1}`, { exact: true }).fill("125");
      await page.getByLabel(`Weighing source ${index + 1}`).fill("synthetic:bench-scale");
    }
    await click("Review nutrition");
    await page.getByText("carbohydrate_g: 50.000", { exact: true }).waitFor();
    await click("Confirm reviewed meal");
    await page.getByText("Measured meal revision confirmed.", { exact: true }).waitFor();
    await page.getByLabel("Grams 1", {exact: true}).fill("100");
    await click("Review correction to last meal");
    await page.getByText("carbohydrate_g: 45.000", { exact: true }).waitFor();
    await click("Confirm reviewed meal");
    await page.getByText(/Confirmed meal · r2/).waitFor();
    await click("Refresh evidence index");
    await page.getByText("Historical meal index refreshed.", { exact: true }).waitFor();
    await click("Capture for last confirmed meal");
    await page.getByText(/Captured snapshot ·/).waitFor();
    await page.getByText(/25 measurements/).waitFor();
    await page.getByText("Evidence and source revisions", { exact: true }).click();
    await page.getByText(/Retrieval reasons:.*NUTRIENT_SIMILARITY/).waitFor();
    await page.getByText("Insulin and context details are unavailable in this view.", { exact: true }).waitFor();
    await click("Replay saved evidence");
    await page.getByText(/Replayed snapshot ·/).waitFor();
    await click("Generate evidence report");
    await page.getByText("Meals with weighing provenance: 1", { exact: true }).waitFor();
    await page.getByText("Protocol availability and provenance", { exact: true }).click();
    await page.getByText(/combined · unavailable/).waitFor();
    await page.getByLabel("Verified product").selectOption(config.product.id);
    await click("Record event");
    await page.getByText(/reported_actual · r1/).waitFor();
    await page.getByLabel("Event kind").selectOption("planned");
    await click("Record event");
    await page.getByRole("button", { name: /Cancel plan/ }).click();
    await page.getByText(/cancelled · r1/).waitFor();
    await page.getByText(/Revision 1 · pending · synthetic:note/).waitFor();
    await page.getByLabel("Started").fill("2020-01-01T12:00");
    await click("Record context");
    await page.getByText(/activity · r1/).waitFor();
    await page.getByLabel("Context kind").selectOption("sleep");
    await click("Record context");
    await page.getByText(/sleep · r1/).waitFor();
    const latest = Date.now() - 15000;
    const rows = Array.from({ length: 12 }, (_, index) => {
      const at = new Date(latest - (11 - index) * 300000).toISOString();
      return [at, at, 100 + index, "mg/dL"].join(",");
    });
    await page.getByLabel("Historical CSV").setInputFiles({
      name: "recent-synthetic.csv", mimeType: "text/csv",
      buffer: Buffer.from(["measured_at,recorded_at,value,unit", ...rows].join("\n")),
    });
    await click("Preview import");
    await page.getByText(/Row 12 · accepted/).waitFor();
    await click("Commit permitted rows");
    await page.getByText(/Latest available historical measurement: 111 mg\/dL/).waitFor();
    await click("Capture synthetic forecast");
    await page.getByText(/30 minutes · predicted 111\.0 mg\/dL/).waitFor();
    await click("Replay synthetic forecast");
    await page.getByText(/Experimental prediction · replay/).waitFor();
    await click("Generate evidence report");
    await page.getByText("Observed glucose measurements: 12", { exact: true }).waitFor();
    const baseline = (await page.getByText(/^Manifest /).innerText()).slice("Manifest ".length);
    await page.getByLabel("Forecast profile").selectOption("linear-v1");
    await click("Capture synthetic forecast");
    await page.getByText(/Experimental prediction · capture/).waitFor();
    const candidate = (await page.getByText(/^Manifest /).innerText()).slice("Manifest ".length);
    assert.notEqual(candidate, baseline);
    const proofs = [];
    for (const manifest of [baseline, candidate]) {
      const exported = await exportEvidence(manifest);
      assert.equal(exported.status(), 200);
      const proof = await exported.json();
      assert.equal(proof.forecast.inputs.id, manifest);
      assert.equal(proof.committed_visibility, "verified-fresh-capture");
      assert.equal(proof.artifact_reproduced, true);
      proofs.push({ manifest, capture: proof.capture_audit_id, release: proof.export_audit_id });
    }
    await page.getByLabel("Frozen baseline manifest").fill(baseline);
    await page.getByLabel("Candidate manifest").fill(candidate);
    await click("Register synthetic candidate");
    const row = page.getByText(/Candidate .* · revision 1 · registered/);
    await row.waitFor();
    const candidateId = (await row.innerText()).split(" ")[1];
    await page.getByLabel("Candidate identity").fill(candidateId);
    await click("Read candidate history");
    await row.waitFor();
    await page.getByText("Evaluation: independent evidence pending", { exact: true }).waitFor();
    console.log(JSON.stringify(proofs));

  }
} finally {
  await browser.close();
}
