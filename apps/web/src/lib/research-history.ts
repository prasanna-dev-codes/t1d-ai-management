import type { ErrorResponse } from "@t1d/shared-contracts";
import { apiBaseUrl } from "./api";
import { validScope, type VisionScope } from "./vision";

const endpoints = {
  cgm: "cgm-readings", meal: "meals", insulin: "insulin-events", activity: "activity-events",
} as const;
type Kind = keyof typeof endpoints;
export type HistoryRow = {
  id: string; kind: Kind; measuredAt: string; recordedAt: string; revision: number;
  label: string; quality: "accepted" | "warning"; source: string;
};
export type ScopedHistory = { rows: HistoryRow[]; truncated: boolean };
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

function parsePage(value: unknown, selected: Kind, cutoff: number): ScopedHistory {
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
        Date.parse(measuredAt) > cutoff || Date.parse(time(row.available_at)) > cutoff) {
      throw new Error("Invalid history response.");
    }
    const display = label(selected, object(row.data));
    if (display) rows.push({
      id: row.id, kind: selected, measuredAt, recordedAt, revision: row.revision,
      quality: row.quality_state, label: display, source: provenance.source_type,
    });
  }
  return { rows, truncated: page.next_cursor !== null };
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
  scope: VisionScope, bearer: string, cutoff: Date, signal: AbortSignal,
): Promise<ScopedHistory> {
  if (!validScope(scope) || !/^[A-Za-z0-9._~+/-]{1,4096}={0,2}$/.test(bearer) ||
      !Number.isFinite(cutoff.getTime())) throw new Error("Enter valid scope and authorization.");
  const url = apiBaseUrl();
  const params = new URLSearchParams({ cutoff: cutoff.toISOString(), limit: "100" });
  const pages = await Promise.all((Object.keys(endpoints) as Kind[]).map(async kind => {
    const response = await fetch(`${url}/api/v1/patients/${scope.patient}/${endpoints[kind]}?${params}`, {
      method: "GET", headers: { "X-Study-ID": scope.study, Authorization: `Bearer ${bearer}` },
      cache: "no-store", credentials: "omit", redirect: "error",
      signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
    });
    if (!response.ok) return failure(response);
    return parsePage(await response.json(), kind, cutoff.getTime());
  }));
  return {
    rows: pages.flatMap(page => page.rows).sort((a, b) => Date.parse(a.measuredAt) - Date.parse(b.measuredAt)
      || a.id.localeCompare(b.id)),
    truncated: pages.some(page => page.truncated),
  };
}
