import type { Evidence, ForecastPoint, StoredRevision } from "@t1d/shared-contracts";
import { nonnegative, nutrientKeys, type HistoryRow, type HistoryWindow, type Nutrient } from "./research-history";

export const minute = 60_000;
export const day = 1440 * minute;
export const gapMinutes = 5;
export const responseMinutes = 120;

// Same niddk-0.0555-v1 conversion used by canonical storage and both research services.
export function glucoseMgDl(value: number, unit: "mg/dL" | "mmol/L") {
  return unit === "mg/dL" ? value : value / 0.0555;
}

export type Point = { x: number; y: number; id?: string };
export type Category = "Glucose" | "Meals" | "Delivery" | "Plans & corrections" | "Activity" | "Sleep" | "Other context";
export const categories: Category[] = ["Glucose", "Meals", "Delivery", "Plans & corrections", "Activity", "Sleep", "Other context"];
export type TimelineEvent = {
  id: string; start: number; eventTime: number; end?: number; category: Category; title: string;
  detail: string[]; revision: number; source: string; row?: HistoryRow; stored?: StoredRevision;
};

export function dayWindow(value: string, zone: string): HistoryWindow | undefined {
  const nominal = Date.parse(value + "T00:00:00Z");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || !Number.isFinite(nominal) ||
      new Date(nominal).toISOString().slice(0, 10) !== value) return;
  try {
    const local = new Intl.DateTimeFormat("sv-SE", { timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit" });
    function boundary(target: number) {
      const date = new Date(target).toISOString().slice(0, 10);
      let left = target - 2 * day, right = target + 2 * day;
      while (left < right) {
        const middle = Math.floor((left + right) / 2);
        if (local.format(middle) < date) left = middle + 1;
        else right = middle;
      }
      return left;
    }
    const start = boundary(nominal);
    if (local.format(start) !== value) return;
    return { start: new Date(start), end: new Date(boundary(nominal + day) - 1) };
  } catch {
    return;
  }
}

export function splitTrace(points: Point[], maxGap: number, breaks: number[] = []): Point[][] {
  const segments: Point[][] = [];
  for (const point of points) {
    const last = segments.at(-1)?.at(-1);
    if (!last || point.x - last.x > maxGap || point.x <= last.x ||
        breaks.some(time => time >= last.x && time <= point.x)) segments.push([point]);
    else segments.at(-1)!.push(point);
  }
  return segments;
}

export function glucosePoints(rows: HistoryRow[]) {
  const cgm = rows.filter(row => row.kind === "cgm");
  const points: Point[] = [];
  const breaks: number[] = [];
  for (const row of cgm) {
    const x = Date.parse(row.measuredAt);
    if (row.glucose && row.validSensor !== false) {
      points.push({ x, y: glucoseMgDl(row.glucose.value, row.glucose.unit), id: row.id });
    }
    else breaks.push(x);
  }
  return { points: points.sort((a, b) => a.x - b.x), breaks };
}

function quantity(value: unknown, unit: unknown) {
  const number = nonnegative(value);
  return number !== undefined && typeof unit === "string" ? `${number} ${unit}` : "Quantity unavailable";
}

export function mealNutrients(row?: HistoryRow): string[] {
  return (Object.keys(nutrientKeys) as Nutrient[]).map(key => {
    const value = row?.nutrition?.[key];
    return `${nutrientKeys[key]} ${value === undefined ? "unavailable" : `${value} ${key === "energy_kcal" ? "kcal" : "g"}`}`;
  });
}

export function historyEvent(row: HistoryRow): TimelineEvent {
  const insulin = row.insulin;
  const activity = row.activity;
  const eventTime = Date.parse(row.measuredAt);
  const base = { id: row.id, start: eventTime, eventTime, revision: row.revision, row,
    title: row.label, source: [row.source, row.sourceRef, row.sourceVersion && `v${row.sourceVersion}`].filter(Boolean).join(" · ") };
  if (row.kind === "meal") return { ...base, category: "Meals", detail: [
    ...(row.components ?? []), ...mealNutrients(row), "Confirmed meal · nutrients from recorded references",
  ] };
  if (row.kind === "insulin") return { ...base,
    category: insulin?.kind === "reported_delivery" ? "Delivery" : "Plans & corrections",
    detail: [quantity(insulin?.quantity, insulin?.unit), insulin?.product ? `Legacy product reference ${insulin.product}` : "Product unavailable"],
  };
  if (row.kind === "activity") return { ...base, category: "Activity", start: activity?.start ? Date.parse(activity.start) : base.start,
    end: activity?.end ? Date.parse(activity.end) : undefined,
    detail: [activity?.kind ?? "Activity", activity?.value === undefined ? "Intensity unavailable" : `Intensity ${activity.value} ${activity.unit ?? ""}`.trim()],
  };
  return { ...base, category: "Glucose", detail: [`Original unit ${row.glucoseUnit ?? row.glucose?.unit ?? "unavailable"}`, row.quality,
    row.validSensor === false ? "Sensor observation ineligible for the chart" : "Sensor measurement"] };
}

export function revisionEvent(row: StoredRevision, products: ReadonlyMap<string, StoredRevision>): TimelineEvent {
  const p = row.payload;
  const eventTime = Date.parse(String(p.event_time ?? p.started_at));
  const title = String(p.event_kind ?? p.context_kind);
  const base = { id: row.id, start: eventTime, eventTime, revision: row.revision, stored: row, title,
    source: `${p.source ?? "unavailable"} · v${p.source_version ?? "unavailable"}` };
  if (row.kind === "delivery") {
    const product = products.get(String(p.product_revision));
    const provenance = { reported_actual: "Self-reported actual delivery", observed: "Observed delivery",
      delivered_basal: "Recorded delivered basal" };
    const actual = Object.hasOwn(provenance, title);
    return { ...base, category: actual ? "Delivery" : "Plans & corrections",
      end: p.end_at ? Date.parse(String(p.end_at)) : undefined,
      detail: [actual ? provenance[title as keyof typeof provenance] : "Plan or cancellation",
        p.quantity == null && p.missing_reason ? `Quantity ${String(p.missing_reason).replaceAll("_", " ")}` : quantity(p.quantity, p.unit),
        product ? `${product.payload.brand} · ${product.payload.formulation} · product r${product.revision}` : "Product metadata unavailable",
        ...(p.product_revision ? [`Product revision ${p.product_revision}`] : [])],
    };
  }
  return { ...base, category: title === "sleep" ? "Sleep" : title === "activity" ? "Activity" : "Other context",
    end: p.ended_at ? Date.parse(String(p.ended_at)) : undefined,
    detail: [`Recorded context · ${p.completion ?? "completeness unavailable"}`,
      p.value == null ? "Value unavailable" : `${p.value} ${p.unit_or_scale ?? ""}`.trim()] };
}

export function within(event: TimelineEvent, window: HistoryWindow): boolean {
  if (event.category === "Delivery" || event.category === "Plans & corrections") {
    return event.eventTime >= +window.start && event.eventTime <= +window.end;
  }
  return event.start <= +window.end && (event.end === undefined ? event.start >= +window.start : event.end > +window.start);
}

export function dailyObservations(events: TimelineEvent[], window: HistoryWindow, mealsTruncated: boolean) {
  const entries = events.filter(event => within(event, window));
  const meals = entries.filter(event => event.category === "Meals").flatMap(event => event.row ?? []);
  const nutrients = (Object.keys(nutrientKeys) as Nutrient[]).map(key => {
    const values = meals.flatMap(row => row.nutrition?.[key] === undefined ? [] : [row.nutrition[key]]);
    return { key, count: values.length, total: values.length > 0 && values.length === meals.length && !mealsTruncated
      ? values.reduce((sum, value) => sum + value, 0) : undefined };
  });
  const cgm = entries.filter(event => event.category === "Glucose").flatMap(event => event.row ?? []);
  const { points, breaks } = glucosePoints(cgm);
  const timeCounts = new Map<number, number>();
  for (const point of points) timeCounts.set(point.x, (timeCounts.get(point.x) ?? 0) + 1);
  const values = points.filter(point => timeCounts.get(point.x) === 1).map(point => point.y);
  const segments = splitTrace(points.filter(point => timeCounts.get(point.x) === 1), gapMinutes * minute,
    [...breaks, ...[...timeCounts].filter(([, count]) => count > 1).map(([time]) => time)]);
  const observedMinutes = segments.reduce((sum, segment) => sum + (segment.at(-1)!.x - segment[0].x) / minute, 0);
  return { entries, meals, nutrients, cgm, values, observedMinutes, newest: cgm.findLast(row => row.glucose && row.validSensor !== false),
    delivery: entries.filter(event => event.category === "Delivery"),
    context: entries.filter(event => ["Activity", "Sleep", "Other context"].includes(event.category)) };
}

export function recordedIntervalMinutes(events: TimelineEvent[], window: HistoryWindow) {
  const clips = events.flatMap(event => event.end === undefined || event.end <= event.start ? []
    : [{ start: Math.max(+window.start, event.start), end: Math.min(+window.end + 1, event.end) }])
    .filter(event => event.end > event.start).sort((a, b) => a.start - b.start);
  let previous = -Infinity;
  let total = 0;
  for (const clip of clips) {
    total += Math.max(0, clip.end - Math.max(clip.start, previous));
    previous = Math.max(previous, clip.end);
  }
  return clips.length ? total / minute : undefined;
}

export function episodeTrace(episode: Evidence, rows: HistoryRow[]): Point[] {
  const anchor = Date.parse(episode.event_time);
  const dates = new Map<number, number>();
  const pinned = new Set(episode.source_revision_refs);
  for (const row of rows) {
    if (row.kind !== "cgm" || !pinned.has(row.id) || row.validSensor !== true) continue;
    const elapsed = (Date.parse(row.measuredAt) - anchor) / minute;
    if (elapsed < 0 || elapsed > responseMinutes) continue;
    if (!row.glucose) continue;
    const value = glucoseMgDl(row.glucose.value, row.glucose.unit);
    if (dates.has(elapsed) && dates.get(elapsed) !== value) return [];
    dates.set(elapsed, value);
  }
  const points = [...dates].sort(([a], [b]) => a - b).map(([x, y]) => ({ x, y }));
  const { response } = episode;
  const values = points.map(point => point.y);
  const matches = (a: number | undefined, b: number) => a !== undefined && Math.abs(a - b) < 1e-8;
  const offsets = [0, ...points.map(point => point.x), responseMinutes];
  const largestGap = Math.max(...offsets.slice(1).map((time, index) => time - offsets[index]));
  return points.length === response.samples && matches(values[0], response.first) &&
    matches(values.at(-1), response.last) && matches(Math.min(...values), response.minimum) &&
    matches(Math.max(...values), response.maximum) && matches(largestGap, response.maximum_gap_minutes) &&
    matches(((points.at(-1)?.x ?? 0) - (points[0]?.x ?? 0)) / responseMinutes, response.observed_span_fraction) ? points : [];
}

export function observedAtTarget(rows: HistoryRow[], point: ForecastPoint) {
  const matching = rows.filter(row => row.kind === "cgm" && row.glucose &&
    row.validSensor === true && row.quality === "accepted" && Date.parse(row.measuredAt) === Date.parse(point.target_time));
  const glucose = matching.length === 1 ? matching[0].glucose : undefined;
  return glucose ? glucoseMgDl(glucose.value, glucose.unit) : undefined;
}
