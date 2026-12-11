import type { ErrorResponse, MeasuredComponent } from "@t1d/shared-contracts";
import { apiBaseUrl } from "./api";
import { validScope, type VisionScope } from "./vision";

const endpoints = {
  cgm: "cgm-readings", meal: "meals", insulin: "insulin-events", activity: "activity-events",
} as const;
type Kind = keyof typeof endpoints;
export const nutrientKeys = {
  carbohydrate_g: "Carbohydrate", protein_g: "Protein", fat_g: "Fat", energy_kcal: "Energy",
} as const;
export type Nutrient = keyof typeof nutrientKeys;
export type HistoryRow = {
  id: string; kind: Kind; measuredAt: string; recordedAt: string; revision: number;
  label: string; quality: "accepted" | "warning"; source: string;
  sourceRef?: string; sourceVersion?: string; carbohydrates?: number | null;
  glucose?: { value: number; unit: "mg/dL" | "mmol/L" };
  glucoseUnit?: "mg/dL" | "mmol/L";
  validSensor?: boolean;
  nutrition?: Partial<Record<Nutrient, number>>;
  insulin?: { kind: string; quantity?: number; unit?: string; product?: string };
  activity?: { kind: string; start?: string; end?: string; value?: number; unit?: string };
  components?: string[];
  mealIdentity?: string;
  weighing?: MeasuredComponent[];
};
export type ScopedHistory = { rows: HistoryRow[]; truncated: boolean; glucoseTruncated?: boolean; mealsTruncated?: boolean; window?: HistoryWindow };
export type HistoryWindow = { start: Date; end: Date };
const reasons = ["AUTHENTICATION_REQUIRED", "RESOURCE_UNAVAILABLE", "DATABASE_UNAVAILABLE"];

function object(value: unknown): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error("Invalid history response.");
  return value as Record<string, unknown>;
}
function time(value: unknown): string {
  if (typeof value !== "string" || !/(?:Z|[+-][0-9]{2}:[0-9]{2})$/.test(value) ||
      !Number.isFinite(Date.parse(value))) throw new Error("Invalid history response.");
  return value;
}
function label(kind: Kind, data: Record<string, unknown>): string | null {
  if (kind === "cgm") {
    const value = data.glucose_value, unit = data.glucose_unit;
    if (unit !== "mg/dL" && unit !== "mmol/L") throw new Error("Invalid history response.");
    if (value === null && data.sensor_status === "missing") return "Glucose unavailable";
    if (typeof value !== "string" || !/^[0-9]+(?:\.[0-9]+)?$/.test(value) || !Number.isFinite(Number(value)) ||
        Number(value) <= 0) throw new Error("Invalid history response.");
    return `${value} ${unit}`;
  }
  if (kind === "meal") return data.status === "confirmed" ? "Confirmed meal" : null;
  if (kind === "insulin") {
    const labels = { reported_delivery: "Reported delivery", planned: "Planned delivery", cancelled: "Cancelled plan", corrected: "Delivery correction" } as const;
    const state = data.event_kind;
    if (typeof state !== "string" || !Object.hasOwn(labels, state)) throw new Error("Invalid history response.");
    return labels[state as keyof typeof labels];
  }
  return "Activity observation";
}

export function nonnegative(value: unknown): number | undefined {
  if (typeof value !== "number" && (typeof value !== "string" || !/^[0-9]+(?:\.[0-9]+)?$/.test(value))) return;
  const number = Number(value);
  return Number.isFinite(number) && number >= 0 ? number : undefined;
}

function details(kind: Kind, data: Record<string, unknown>): Partial<HistoryRow> {
  const field = (key: string) => typeof data[key] === "string" ? data[key] as string : undefined;
  if (kind === "cgm" && (data.glucose_unit === "mg/dL" || data.glucose_unit === "mmol/L")) {
    const value = nonnegative(data.glucose_value);
    return { glucoseUnit: data.glucose_unit, validSensor: data.sensor_status === "valid",
      glucose: value === undefined ? undefined : { value, unit: data.glucose_unit } };
  }
  if (kind === "insulin") return { insulin: { kind: String(data.event_kind),
    quantity: nonnegative(data.amount_value), unit: field("amount_unit"), product: field("insulin_type_ref") } };
  if (kind === "activity") return { activity: { kind: field("activity_type") ?? "activity",
    start: field("start_at"), end: field("end_at"), value: nonnegative(data.intensity_value),
    unit: field("intensity_unit") } };
  if (kind !== "meal") return {};
  const nutrients = Array.isArray(data.nutrition_records) ? data.nutrition_records.map(object) : [];
  const totals = nutrients.filter(row => row.scope === "meal_total");
  const nutrition: NonNullable<HistoryRow["nutrition"]> = {};
  if (totals.length === 1) for (const key of Object.keys(nutrientKeys) as Nutrient[]) {
    const value = nonnegative(totals[0][key]);
    if (value !== undefined) nutrition[key] = value;
  }
  const components = Array.isArray(data.components) ? data.components.map(object) : [];
  return {
    carbohydrates: nutrition.carbohydrate_g ?? null, nutrition,
    components: components.flatMap(row => typeof row.food_label === "string" ? [row.food_label] : []),
  };
}

function weighingEvidence(value: unknown): MeasuredComponent[] | undefined {
  if (!Array.isArray(value) || value.length < 1 || value.length > 50) return;
  const rows = value.map(object).sort((a, b) => Number(a.component_index) - Number(b.component_index));
  const evidence: MeasuredComponent[] = [];
  for (const [index, row] of rows.entries()) {
    if (row.component_index !== index || typeof row.food_revision !== "string" ||
        typeof row.reference_revision !== "string" ||
        !validScope({ study: row.food_revision, patient: row.reference_revision }) ||
        typeof row.grams !== "string" || !Number.isFinite(Number(row.grams)) || Number(row.grams) <= 0 ||
        typeof row.source !== "string") return;
    evidence.push({ food_revision: row.food_revision, reference_revision: row.reference_revision,
      grams: row.grams, source: row.source, measured_at: time(row.measured_at) });
  }
  return evidence;
}

function parsePage(value: unknown, selected: Kind, cutoff: number, window?: HistoryWindow): {
  rows: HistoryRow[]; next: string | null;
} {
  const page = object(value);
  if (!Array.isArray(page.records) || page.records.length > 100 ||
      (page.next_cursor !== null && (typeof page.next_cursor !== "string" || page.next_cursor.length > 512)) ||
      Date.parse(time(page.input_cutoff)) !== cutoff) throw new Error("Invalid history response.");
  const rows: HistoryRow[] = [];
  for (const item of page.records as unknown[]) {
    const row = object(item), provenance = object(row.provenance);
    const measuredAt = time(row.event_time);
    const recordedAt = time(row.recorded_at);
    if (row.kind !== selected || typeof row.id !== "string" || !validScope({ study: row.id, patient: row.id }) ||
        typeof row.revision !== "number" || !Number.isSafeInteger(row.revision) || row.revision < 1 ||
        (row.quality_state !== "accepted" && row.quality_state !== "warning") ||
        typeof provenance.source_type !== "string" || !/^[a-z_]{1,32}$/.test(provenance.source_type) ||
        Date.parse(measuredAt) > cutoff || Date.parse(time(row.available_at)) > cutoff ||
        (window && (Date.parse(measuredAt) < window.start.getTime() ||
          Date.parse(measuredAt) > window.end.getTime()))) {
      throw new Error("Invalid history response.");
    }
    const data = object(row.data);
    const display = label(selected, data);
    if (display) rows.push({
      id: row.id, kind: selected, measuredAt, recordedAt, revision: row.revision,
      quality: row.quality_state, label: display, source: provenance.source_type,
      sourceRef: typeof provenance.source_ref === "string" ? provenance.source_ref : undefined,
      sourceVersion: typeof provenance.source_version === "string" ? provenance.source_version : undefined,
      ...details(selected, data),
      ...(selected === "meal" && typeof row.source_event_ref === "string"
        ? { mealIdentity: row.source_event_ref, weighing: weighingEvidence(provenance.weighing_evidence) } : {}),
    });
  }
  return { rows, next: page.next_cursor };
}

async function failure(response: Response): Promise<never> {
  const value: unknown = await response.json().catch(() => undefined);
  const error = value && typeof value === "object" && "error" in value ? value as Partial<ErrorResponse> : undefined;
  const code = error?.error?.code;
  if (response.status === 401) throw new Error("Authorization is required for this scope.");
  if (response.status === 404 || response.status === 403) throw new Error("The requested scope is unavailable.");
  throw new Error(code && reasons.includes(code) && code === "DATABASE_UNAVAILABLE"
    ? "Authorized history is temporarily unavailable." : "Unable to load authorized history.");
}

export async function loadScopedHistory(
  scope: VisionScope, bearer: string, cutoff: Date, signal: AbortSignal, window?: HistoryWindow,
): Promise<ScopedHistory> {
  if (!validScope(scope) || !/^[A-Za-z0-9._~+/-]{1,4096}={0,2}$/.test(bearer) ||
      !Number.isFinite(cutoff.getTime())) throw new Error("Enter valid scope and authorization.");
  const params = new URLSearchParams({ cutoff: cutoff.toISOString(), limit: "100" });
  if (window) {
    if (!Number.isFinite(window.start.getTime()) || !Number.isFinite(window.end.getTime()) ||
        window.start > window.end || window.end > cutoff) throw new Error("Choose a valid historical date range.");
    params.set("event_start", window.start.toISOString());
    params.set("event_end", window.end.toISOString());
  }
  const url = apiBaseUrl();
  const pages = await Promise.all((Object.keys(endpoints) as Kind[]).map(async kind => {
    const query = new URLSearchParams(params);
    const rows: HistoryRow[] = [];
    let next = null;
    // Keep each interaction bounded. The page cap is surfaced with the results.
    for (let i = 0; i < (window ? 3 : 1); i += 1) {
      const response = await fetch(`${url}/api/v1/patients/${scope.patient}/${endpoints[kind]}?${query}`, {
        method: "GET", headers: { "X-Study-ID": scope.study, Authorization: `Bearer ${bearer}` },
        cache: "no-store", credentials: "omit", redirect: "error",
        signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
      });
      if (!response.ok) return failure(response);
      const page = parsePage(await response.json(), kind, cutoff.getTime(), window);
      rows.push(...page.rows);
      next = page.next;
      if (!next) break;
      if (query.get("cursor") === next) throw new Error("Invalid history response.");
      query.set("cursor", next);
    }
    return { kind, rows, truncated: next !== null };
  }));
  return {
    rows: pages.flatMap(page => page.rows).sort((a, b) => Date.parse(a.measuredAt) - Date.parse(b.measuredAt)
      || a.id.localeCompare(b.id)),
    window, truncated: pages.some(page => page.truncated),
    glucoseTruncated: pages.some(page => page.kind === "cgm" && page.truncated),
    mealsTruncated: pages.some(page => page.kind === "meal" && page.truncated),
  };
}
