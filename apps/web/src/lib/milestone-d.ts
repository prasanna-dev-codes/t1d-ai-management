import type { CGMReceipt, ImportCommit, ImportInput, ImportPreview, MealCalculation, MealReceipt,
  MeasuredMeal, PortionReviewResult, RevisionPage, StoredRevision } from "@t1d/shared-contracts";
import { apiBaseUrl } from "./api";
import { validScope, type VisionScope } from "./vision";

export const recordKinds = ["food", "reference", "product", "delivery", "profile", "context"] as const;
export type RecordKind = typeof recordKinds[number];

export function milestoneD(scope: VisionScope, bearer: string, signal: AbortSignal) {
  if (!validScope(scope) || !/^[A-Za-z0-9._~+/-]{1,4096}={0,2}$/.test(bearer)) {
    throw new Error("Enter valid study, patient and authorization.");
  }
  const base = `${apiBaseUrl()}/api/v2/patients/${scope.patient}/milestone-d`;
  async function request<T>(path: string, body?: object, key?: string): Promise<T> {
    const response = await fetch(base + path, {
      method: body ? "POST" : "GET", cache: "no-store", credentials: "omit", redirect: "error",
      headers: { Authorization: `Bearer ${bearer}`, "X-Study-ID": scope.study,
        ...(body && { "Content-Type": "application/json" }), ...(key && { "Idempotency-Key": key }) },
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
    });
    if (response.status === 401) throw new Error("Authorization is required.");
    if ([403, 404].includes(response.status)) throw new Error("Research scope or feature is unavailable.");
    if (response.status === 409) throw new Error("Conflicting data or stale revision. Reload and review.");
    if (response.status === 422) throw new Error("The submitted information is invalid or incomplete.");
    if (!response.ok) throw new Error("The authorized service is unavailable.");
    const data: unknown = await response.json();
    if (!data || typeof data !== "object" || Array.isArray(data)) throw new Error("Invalid API response.");
    return data as T;
  }
  return {
    records: (kind: RecordKind) => request<RevisionPage>(`/records/${kind}`),
    save: (kind: RecordKind, body: object, key: string) => request<StoredRevision>(`/records/${kind}`, body, key),
    imports: () => request<RevisionPage>("/imports"),
    previewImport: (body: ImportInput, key: string) => request<ImportPreview>("/imports/preview", body, key),
    commitImport: (body: ImportCommit, key: string) => request<CGMReceipt>("/imports/commit", body, key),
    reviewPortion: (food_revision: string) => request<PortionReviewResult>("/portions/review", { food_revision }),
    previewMeal: (body: MeasuredMeal) => request<MealCalculation>("/meals/preview", body),
    confirmMeal: (body: MeasuredMeal, key: string) => request<MealReceipt>("/meals/confirm", body, key),
  };
}
