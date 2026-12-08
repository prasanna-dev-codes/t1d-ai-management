import { afterEach, expect, it, vi } from "vitest";
import { loadScopedHistory } from "./research-history";

const scope = {
  study: "10000000-0000-4000-8000-000000000001", patient: "20000000-0000-4000-8000-000000000001",
};
const cutoff = new Date("2026-12-08T12:00:00Z");
const signal = new AbortController().signal;
afterEach(() => vi.unstubAllGlobals());

it("uses V1 scoped GETs and renders glucose by occurrence rather than arrival", async () => {
  const request = vi.fn().mockImplementation((url: string) => Promise.resolve(Response.json({
    input_cutoff: cutoff.toISOString(), next_cursor: null,
    records: url.includes("cgm-readings") ? [{
      id: "30000000-0000-4000-8000-000000000001", kind: "cgm", revision: 1,
      event_time: "2020-01-01T12:00:00Z", recorded_at: "2020-01-02T12:00:00Z",
      available_at: "2020-01-03T12:00:00Z", quality_state: "warning", provenance: { source_type: "synthetic" },
      data: { glucose_value: "105", glucose_unit: "mg/dL" },
    }] : [],
  })));
  vi.stubGlobal("fetch", request);
  const page = await loadScopedHistory(scope, "synthetic-test-token", cutoff, signal);
  expect(page.rows).toMatchObject([{ measuredAt: "2020-01-01T12:00:00Z", label: "105 mg/dL", quality: "warning" }]);
  expect(request).toHaveBeenCalledTimes(4);
  for (const [url, options] of request.mock.calls) {
    expect(url).toContain(`/api/v1/patients/${scope.patient}/`);
    expect(options).toMatchObject({ method: "GET", credentials: "omit", redirect: "error",
      headers: { "X-Study-ID": scope.study, Authorization: "Bearer synthetic-test-token" } });
  }
});

it("rejects invalid scope without fetch and exposes no server payload on denial", async () => {
  const request = vi.fn().mockResolvedValue(new Response("private text", { status: 404 }));
  vi.stubGlobal("fetch", request);
  await expect(loadScopedHistory({ ...scope, patient: "../invalid" }, "test-token", cutoff, signal)).rejects.toThrow("valid scope");
  expect(request).not.toHaveBeenCalled();
  await expect(loadScopedHistory(scope, "test-token", cutoff, signal)).rejects.toThrow("scope is unavailable");
});
