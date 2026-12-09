import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const config = JSON.parse(readFileSync(0, "utf8"));
const { chromium } = await import(pathToFileURL(config.driver));
const browser = await chromium.launch({ executablePath: config.chrome, headless: true });
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(15000);
  let next = config.issued;
  await page.route("http://127.0.0.1:8001/api/**", async route => {
    const url = new URL(route.request().url());
    const data = url.pathname.endsWith("synthetic-forecasts") ? next :
      {records: [], truncated: false, next_cursor: null, input_cutoff: url.searchParams.get("cutoff")};
    await route.fulfill({json: data, headers: {"Cache-Control": "no-store"}});
  });
  await page.goto(config.origin + "/research/milestone-d");
  async function connect() {
    await page.getByLabel("Study UUID").fill(config.study);
    await page.getByLabel("Patient UUID").fill(config.patient);
    await page.getByLabel("Session credential").fill("synthetic-browser-fixture");
    await page.getByRole("button", {name: "Open authorized workspace"}).click();
    await page.getByRole("heading", {name: "Historical dashboard"}).waitFor();
  }
  await connect();
  const capture = page.getByRole("button", {name: "Capture synthetic forecast"});
  const replay = page.getByRole("button", {name: "Replay synthetic forecast"});
  await capture.click();
  await replay.waitFor();
  assert.equal(await page.getByText(/minutes · predicted/).count(), 4);
  next = config.withheld;
  await capture.click();
  await page.getByText("Forecast unavailable · FORECAST_OUTSIDE_MODEL_DOMAIN").waitFor();
  assert.equal(await page.getByText(/minutes · predicted/).count(), 0);
  assert.equal(await replay.count(), 0);
  for (const invalid of [
    {...config.issued, points: config.issued.points.slice(1)},
    {...config.issued, points: config.issued.points.toReversed()},
    {...config.issued, points: config.issued.points.map(p => ({...p, lower_mg_dl: -1}))},
    {...config.issued, points: config.issued.points.map(p => ({...p, upper_mg_dl: 0}))},
    {...config.withheld, points: config.issued.points},
    {...config.issued, operation: "replay"},
  ]) {
    if (await capture.count() === 0) await connect();
    next = invalid;
    await capture.click();
    await page.getByRole("alert").filter({hasText: "The authorized workflow is unavailable."}).waitFor();
    assert.equal(await page.getByText(/minutes · predicted/).count(), 0);
    assert.equal(await replay.count(), 0);
  }
} finally {
  await browser.close();
}
