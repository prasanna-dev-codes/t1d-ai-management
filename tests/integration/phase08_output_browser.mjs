import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const config = JSON.parse(readFileSync(0, "utf8"));
const { chromium } = await import(pathToFileURL(config.driver));
const browser = await chromium.launch({ executablePath: config.chrome, headless: true });
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(15000);
  const fromLiveClock = result => ({ ...result, points: result.points.map(point => ({
    ...point, target_time: new Date(Date.now() + point.horizon_minutes * 60000).toISOString(),
  })) });
  const issued = fromLiveClock(config.issued);
  let next = issued;
  let status = 200;
  let pause;
  let markStarted;
  let requests = 0;
  await page.route("http://127.0.0.1:8001/api/**", async route => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("synthetic-forecasts")) {
      requests++;
      const response = next;
      const code = status;
      markStarted?.();
      if (pause) await pause;
      await route.fulfill({json: response, status: code, headers: {"Cache-Control": "no-store"}});
      return;
    }
    await route.fulfill({json: {records: [], truncated: false, next_cursor: null,
      input_cutoff: url.searchParams.get("cutoff")}, headers: {"Cache-Control": "no-store"}});
  });
  await page.goto(config.origin + "/research/milestone-d");
  async function connect(patient = config.patient) {
    await page.getByLabel("Study UUID").fill(config.study);
    await page.getByLabel("Patient UUID").fill(patient);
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
    {...issued, points: issued.points.slice(1)},
    {...issued, points: issued.points.toReversed()},
    {...issued, points: issued.points.map(p => ({...p, lower_mg_dl: -1}))},
    {...issued, points: issued.points.map(p => ({...p, upper_mg_dl: 0}))},
    {...config.withheld, points: issued.points},
    {...issued, operation: "replay"},
  ]) {
    if (await capture.count() === 0) await connect();
    next = invalid;
    await capture.click();
    await page.getByRole("alert").filter({hasText: "The authorized workflow is unavailable."}).waitFor();
    assert.equal(await page.getByText(/minutes · predicted/).count(), 0);
    assert.equal(await replay.count(), 0);
  }
  if (await capture.count() === 0) await connect();
  next = issued;
  status = 409;
  await capture.click();
  await page.getByRole("alert").filter({hasText: "Latest records loaded"}).waitFor();
  assert.equal(await page.getByText(/minutes · predicted/).count(), 0);

  status = 200;
  let release;
  pause = new Promise(resolve => { release = resolve; });
  const started = new Promise(resolve => { markStarted = resolve; });
  const before = requests;
  await capture.evaluate(button => { button.click(); button.click(); });
  await started;
  assert.equal(requests, before + 1);
  await connect("dbe41b55-b12a-4cd6-98f5-c54b3bab76c5");
  release();
  pause = undefined;
  markStarted = undefined;
  next = config.withheld;
  await capture.click();
  await page.getByText("Forecast unavailable · FORECAST_OUTSIDE_MODEL_DOMAIN").waitFor();
  assert.equal(await page.getByText(/minutes · predicted/).count(), 0);
} finally {
  await browser.close();
}
