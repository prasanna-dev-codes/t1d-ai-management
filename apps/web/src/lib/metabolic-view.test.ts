import type { Evidence, ForecastPoint, StoredRevision } from "@t1d/shared-contracts";
import { describe, expect, it } from "vitest";
import { dayWindow, dailyObservations, episodeTrace, gapMinutes, glucosePoints, historyEvent, minute,
  observedAtTarget, recordedIntervalMinutes, revisionEvent, splitTrace, within } from "./metabolic-view";
import type { HistoryRow } from "./research-history";

const anchor = Date.parse("2026-01-05T00:00:00Z");
const time = (offset: number) => new Date(anchor + offset * minute).toISOString();
const glucose = (id: string, elapsed: number, value?: number): HistoryRow => ({
  id, kind: "cgm", measuredAt: time(elapsed), recordedAt: time(elapsed + 80), source: "synthetic",
  label: value === undefined ? "Glucose unavailable" : `${value} mg/dL`,
  revision: 1, quality: "accepted", validSensor: value !== undefined,
  glucose: value === undefined ? undefined : { value, unit: "mg/dL" },
});
const meal = (id: string, elapsed: number, carbs?: number): HistoryRow => ({
  ...glucose(id, elapsed), kind: "meal", label: "Confirmed meal",
  nutrition: carbs === undefined ? {} : { carbohydrate_g: carbs, energy_kcal: 80 },
});
function revision(kind: string, name: string, offset: number, end?: number): StoredRevision {
  return { kind, id: name, identity: name, revision: 1, supersedes_id: null, actor_id: "actor",
    recorded_at: time(100), payload: kind === "delivery"
      ? { event_kind: name, event_time: time(offset), product_revision: "product", quantity: "1.5", unit: "U",
        source: "synthetic:pen", source_version: "1" }
      : { context_kind: name, started_at: time(offset), ended_at: end === undefined ? null : time(end),
        source: "synthetic:reported", source_version: "2" } };
}

describe("authorized metabolic views", () => {
  it("aligns by measurement time and stops at missing records and unsampled gaps", () => {
    const rows = [glucose("a", 0, 100), glucose("b", 5, 105), glucose("missing", 10),
      glucose("c", 15, 110), glucose("d", 25, 104)];
    const { points, breaks } = glucosePoints(rows);
    expect(splitTrace(points, gapMinutes * minute, breaks).map(segment => segment.map(point => point.id)))
      .toEqual([["a", "b"], ["c"], ["d"]]);
    const converted = { ...rows[0], glucose: { value: 5.55, unit: "mmol/L" as const } };
    expect(glucosePoints([converted]).points[0].y).toBeCloseTo(100);
    expect(historyEvent(rows[0]).start).toBe(anchor);
    expect(historyEvent(rows[0]).start).not.toBe(Date.parse(rows[0].recordedAt));
  });

  it("keeps cancelled, planned and programmed insulin out of the recorded delivery category", () => {
    const products = new Map([["product", { ...revision("product", "", 0), payload: { brand: "Fixture pen" } }]]);
    const event = (kind: string) => revisionEvent(revision("delivery", kind, 1), products);
    expect(["reported_actual", "observed", "delivered_basal"].map(kind => event(kind).category))
      .toEqual(["Delivery", "Delivery", "Delivery"]);
    expect(["planned", "programmed_basal", "cancelled"].map(kind => event(kind).category))
      .toEqual(["Plans & corrections", "Plans & corrections", "Plans & corrections"]);
    expect(event("reported_actual").detail.join(" ")).toMatch(/Self-reported.*1.5 U.*Fixture pen/);
  });

  it("honors local days and DST in either direction", () => {
    const local = dayWindow("2026-01-05", "Asia/Kolkata")!;
    expect(local.start.toISOString()).toBe("2026-01-04T18:30:00.000Z");
    expect(local.end.toISOString()).toBe("2026-01-05T18:29:59.999Z");
    expect(within(historyEvent(meal("late", 18 * 60 + 30)), local)).toBe(false);
    for (const [date, hours] of [["2026-03-08", 23], ["2026-11-01", 25]] as const) {
      const { start, end } = dayWindow(date, "America/New_York")!;
      expect(+end + 1 - +start).toBe(hours * 60 * minute);
    }
    expect(dayWindow("2026-02-30", "UTC")).toBeUndefined();
    expect(dayWindow("2026-01-05", "bad-zone")).toBeUndefined();
    expect(dayWindow("2011-12-30", "Pacific/Apia")).toBeUndefined();
  });

  it("summarizes recorded coverage, discloses missing nutrients and clips overlapping intervals", () => {
    const window = dayWindow("2026-01-05", "UTC")!;
    const activity = [
      revisionEvent(revision("context", "activity", -15, 15), new Map()),
      revisionEvent(revision("context", "activity", 5, 25), new Map()),
    ];
    const rows = [glucose("a", 0, 100), glucose("b", 5, 105), glucose("c", 40, 90),
      meal("meal-one", 11, 0), meal("meal-two", 14), meal("next-day", 1440, 20)];
    const summary = dailyObservations([...rows.map(historyEvent), ...activity], window, false);
    expect(summary.observedMinutes).toBe(5);
    expect(summary.values).toEqual([100, 105, 90]);
    expect(summary.meals).toHaveLength(2);
    expect(summary.nutrients[0]).toEqual({ key: "carbohydrate_g", count: 1, total: undefined });
    expect(recordedIntervalMinutes(summary.context, window)).toBe(25);
    expect(dailyObservations([historyEvent(meal("known", 5, 0))], window, true).nutrients[0].total).toBeUndefined();
    expect(dailyObservations([historyEvent(meal("known", 5, 0))], window, false).nutrients[0].total).toBe(0);
  });

  it("aligns only exact pinned observation revisions and refuses incomplete or conflicting traces", () => {
    const episode: Evidence = {
      episode_id: "episode", anchor_meal_id: "anchor", source_revision_refs: ["anchor", "a", "b", "c", "other"],
      event_time: time(0), available_at: time(125), score: 0.75, nutrient_similarity: 0.7,
      vector_similarity: 0.8, graph_similarity: null, evidence_reasons: [], warnings: [],
      response: { unit: "mg/dL", first: 100, last: 110, minimum: 100, maximum: 110, samples: 3,
        observed_span_fraction: 1, maximum_gap_minutes: 115 },
    };
    const rows = [glucose("a", 0, 100), glucose("b", 5, 103), glucose("c", 120, 110)];
    expect(episodeTrace(episode, rows)).toEqual([{ x: 0, y: 100 }, { x: 5, y: 103 }, { x: 120, y: 110 }]);
    expect(episodeTrace(episode, [rows[0], rows[2], glucose("corrected", 5, 103)])).toEqual([]);
    expect(episodeTrace(episode, [...rows, glucose("other", 5, 106)])).toEqual([]);
  });

  it("qualifies an exact current forecast comparison target without picking among conflicts", () => {
    const point: ForecastPoint = { target_time: time(30), horizon_minutes: 30, glucose_mg_dl: 107,
      lower_mg_dl: 100, upper_mg_dl: 115 };
    expect(observedAtTarget([glucose("a", 29, 108)], point)).toBeUndefined();
    expect(observedAtTarget([glucose("a", 30, 108)], point)).toBe(108);
    expect(observedAtTarget([glucose("a", 30, 108), glucose("b", 30, 110)], point)).toBeUndefined();
  });
});
