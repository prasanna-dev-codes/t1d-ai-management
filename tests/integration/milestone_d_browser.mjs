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
  const forecasts = config.api + `/api/v1/patients/${config.patient}/synthetic-forecasts`;
  const journal = config.api + `/api/v2/patients/${config.patient}/synthetic-personalization`;
  const post = (url, actor, data) => page.request.post(url, {
    headers: { "X-Study-ID": config.study, Authorization: `Bearer ${actor}` }, data,
  });
  const exportEvidence = (manifest, actor = "milestone-d-test") =>
    post(`${forecasts}/${manifest}/evidence`, actor);
  if (config.revoked) {
    const deniedExport = await exportEvidence(config.manifest);
    const deniedEvaluation = await post(`${journal}/${config.candidateId}/outcome-evaluation`,
      "milestone-d-evaluator", config.evaluation);
    assert.equal(deniedExport.status(), 404);
    assert.equal(deniedEvaluation.status(), 404);
    await page.getByRole("alert").filter({ hasText: "scope or feature is unavailable" }).waitFor();
    assert.equal(await page.getByRole("heading", { name: "Canonical timeline" }).count(), 0);
    assert.equal(await page.getByRole("heading", { name: "Daily metabolic summary" }).count(), 0);
    assert.equal(await page.getByRole("heading", { name: "Personal Metabolic Intelligence" }).count(), 0);
    assert.equal(await page.getByRole("heading", { name: "Synthetic forecast research" }).count(), 0);
    console.log(JSON.stringify({
      export: { status: deniedExport.status(), correlation: deniedExport.headers()["x-request-id"] },
      evaluation: { status: deniedEvaluation.status(), correlation: deniedEvaluation.headers()["x-request-id"] },
    }));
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
    await page.getByRole("img", { name: /Unified metabolic timeline/ }).waitFor();
    await page.getByLabel("Summary date").fill("2020-01-01");
    await page.getByLabel("Summary timezone").fill("UTC");
    await click("Load daily summary");
    await page.locator("#daily").getByText(/Latest loaded: 105 mg/).waitFor();
    await page.locator("#daily").getByText(/Glucose coverage is incomplete/).waitFor();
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
    await page.getByText("Carbohydrate · 50.000 g", { exact: true }).waitFor();
    await click("Confirm reviewed meal");
    await page.getByText("Measured meal revision confirmed.", { exact: true }).waitFor();
    await page.getByLabel("Grams 1", {exact: true}).fill("100");
    await click("Review correction to last meal");
    await page.getByText("Carbohydrate · 45.000 g", { exact: true }).waitFor();
    await click("Confirm reviewed meal");
    await page.getByText(/Confirmed meal · r2/).waitFor();
    await click("Refresh evidence index");
    await page.getByText("Historical meal index refreshed.", { exact: true }).waitFor();
    await click("Capture for last confirmed meal");
    await page.getByText(/Captured snapshot ·/).waitFor();
    await page.getByText(/25 measurements/).waitFor();
    await page.getByRole("img", { name: "Pinned historical glucose observations by minutes since the meal" }).waitFor();
    await page.getByText(/25 exact pinned measurement times/).waitFor();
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
    const reporting = page.waitForResponse(response => response.url().endsWith("/research-evidence"));
    await click("Generate evidence report");
    const reportResponse = await reporting;
    assert.equal(reportResponse.status(), 200);
    const researchReport = await reportResponse.json();
    const reportAudit = reportResponse.headers()["x-request-id"];
    await page.getByText("Observed glucose measurements: 12", { exact: true }).waitFor();
    await click("Export synthetic forecast evidence");
    await page.getByText(/Evidence exported · artifact reproduction verified/).waitFor();
    const forecastChart = page.getByRole("img", { name: /supported synthetic forecasts/ });
    assert.equal(await forecastChart.locator("path").count(), 4);
    assert.equal(await forecastChart.locator("circle").count(), 12);
    const paired = await post(`${forecasts}/paired`, "milestone-d-test", {
      version: "synthetic-forecast-v1", profile: "linear-v1",
    });
    assert.equal(paired.status(), 200);
    const pair = await paired.json();
    const baseline = pair.baseline_manifest;
    const candidate = pair.candidate_manifest;
    assert.notEqual(candidate, baseline);
    const proofs = [];
    const opportunity = globalThis.crypto.randomUUID();
    for (const manifest of [baseline, candidate]) {
      const exported = await exportEvidence(manifest, "milestone-d-custody");
      assert.equal(exported.status(), 200);
      const proof = await exported.json();
      assert.equal(proof.forecast.inputs.id, manifest);
      assert.equal(proof.committed_visibility, "verified-fresh-capture");
      assert.equal(proof.artifact_reproduced, true);
      const response = await post(`${forecasts}/${manifest}/receipt`, "milestone-d-custody", {
        opportunity_id: opportunity, scheduled_at: proof.forecast.inputs.cutoff,
        export_audit_id: proof.export_audit_id, observed_manifest_sha256: proof.stored_manifest_sha256,
      });
      assert.equal(response.status(), 201);
      const receipt = await response.json();
      proofs.push({
        manifest, capture: proof.capture_audit_id, release: proof.export_audit_id,
        receipt: receipt.id, receipt_audit: receipt.audit_correlation_id,
        manifest_sha256: proof.stored_manifest_sha256, result_sha256: receipt.result_sha256,
        artifact_sha256: receipt.artifact_sha256,
      });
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
    const evaluation = {
      protocol: "online-synthetic-paired-outcome-v1", expected_revision: 1,
      baseline_receipt: proofs[0].receipt, candidate_receipt: proofs[1].receipt,
    };
    const pending = await post(`${journal}/${candidateId}/outcome-evaluation`,
      "milestone-d-evaluator", evaluation);
    assert.equal(pending.status(), 409);
    assert.equal((await pending.json()).error.code, "OUTCOME_REVIEW_WINDOW_OPEN");
    const premature = await post(`${journal}/${candidateId}/transitions`,
      "milestone-d-reviewer", {expected_revision: 1, action: "activate_outcomes"});
    assert.equal(premature.status(), 409);
    console.log(JSON.stringify({proofs, candidateId, evaluation, opportunity, researchReport, reportAudit}));

  }
} finally {
  await browser.close();
}
