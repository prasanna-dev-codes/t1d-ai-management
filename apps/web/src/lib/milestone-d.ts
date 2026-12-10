import type { CandidateRegistration, CandidateRevision, CandidateTransition, CGMReceipt, ForecastEvidenceExport, ForecastReceipt, ImportCommit, ImportInput, ImportPreview, MealCalculation, MealReceipt,
  MeasuredMeal, OutcomeEvaluationRequest, PortionReviewResult, ResearchEvidenceReport, RevisionPage, SettingResolution, StoredRevision, SyntheticForecastPair, SyntheticForecastResponse } from "@t1d/shared-contracts";
import { apiBaseUrl } from "./api";
import { validScope, type VisionScope } from "./vision";

export const recordKinds = ["food", "reference", "product", "delivery", "profile", "context"] as const;
export type RecordKind = typeof recordKinds[number];

export class MilestoneDRequestError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

export function milestoneD(scope: VisionScope, bearer: string, signal: AbortSignal) {
  if (!validScope(scope) || !/^[A-Za-z0-9._~+/-]{1,4096}={0,2}$/.test(bearer)) {
    throw new Error("Enter valid study, patient and authorization.");
  }
  const base = `${apiBaseUrl()}/api/v2/patients/${scope.patient}/milestone-d`;
  async function request<T>(path: string, body?: object, key?: string, post = false): Promise<T> {
    const response = await fetch(path.startsWith("/api/") ? apiBaseUrl() + path : base + path, {
      method: body || post ? "POST" : "GET", cache: "no-store", credentials: "omit", redirect: "error",
      headers: { Authorization: `Bearer ${bearer}`, "X-Study-ID": scope.study,
        ...(body && { "Content-Type": "application/json" }), ...(key && { "Idempotency-Key": key }) },
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
    });
    if (response.status === 401) throw new MilestoneDRequestError(response.status, "Authorization is required.");
    if ([403, 404].includes(response.status)) throw new MilestoneDRequestError(response.status, "Research scope or feature is unavailable.");
    if (response.status === 409) {
      const failure = await response.json().catch(() => undefined) as { error?: { code?: string } } | undefined;
      if (failure?.error?.code === "OUTCOME_REVIEW_WINDOW_OPEN") throw new Error("The committed outcome window is still open.");
      throw new MilestoneDRequestError(response.status, "Conflicting data or stale revision. Reload and review.");
    }
    if (response.status === 422) throw new Error("The submitted information is invalid or incomplete.");
    if (!response.ok) throw new Error("The authorized service is unavailable.");
    const data: unknown = await response.json();
    if (!data || typeof data !== "object" || Array.isArray(data)) throw new Error("Invalid API response.");
    return data as T;
  }
  async function forecast(manifestId?: string, profile = "persistence-v1"): Promise<SyntheticForecastResponse> {
    if (manifestId !== undefined && !validScope({study: manifestId, patient: manifestId}))
      throw new Error("Invalid forecast manifest reference.");
    const route = `/api/v1/patients/${scope.patient}/synthetic-forecasts`;
    const result = await request<SyntheticForecastResponse>(
      manifestId ? `${route}/${manifestId}/replay` : route,
      manifestId ? undefined : { version: "synthetic-forecast-v1", profile }, undefined, true,
    );
    if (result.version !== "synthetic-forecast-v1" || result.scope !== "disposable-synthetic-research" ||
        !Array.isArray(result.points) || !/^[a-f0-9]{64}$/.test(result.artifact_sha256) ||
        !["forecast", "abstained"].includes(result.status) ||
        result.operation !== (manifestId ? "replay" : "capture") ||
        (manifestId !== undefined && result.manifest_id !== manifestId) ||
        (result.status === "abstained" && (result.points.length !== 0 ||
          result.manifest_id !== null || typeof result.reason !== "string" || !result.reason)) ||
        (result.status === "forecast" && (result.reason !== null ||
          !result.manifest_id || !validScope({study: result.manifest_id, patient: result.manifest_id}) ||
          result.points.length !== 4 ||
          result.points.some((point, i) => !point || point.horizon_minutes !== [30, 60, 90, 120][i] ||
            !Number.isFinite(point.glucose_mg_dl) || !Number.isFinite(point.lower_mg_dl) ||
            !Number.isFinite(point.upper_mg_dl) || point.lower_mg_dl <= 0 ||
            point.lower_mg_dl > point.glucose_mg_dl || point.glucose_mg_dl > point.upper_mg_dl)))) {
      throw new Error("Invalid synthetic forecast response.");
    }
    return result;
  }
  const forecasts = `/api/v1/patients/${scope.patient}/synthetic-forecasts`;
  const journal = `/api/v2/patients/${scope.patient}/synthetic-personalization`;
  function id(value: string) {
    if (!validScope({ study: value, patient: value })) throw new Error("Enter a valid evidence identity.");
    return value;
  }
  async function exportEvidence(manifest: string) {
    const evidence = await request<ForecastEvidenceExport>(`${forecasts}/${id(manifest)}/evidence`, undefined, undefined, true);
    if (evidence.version !== "synthetic-forecast-evidence-export-v1" ||
        evidence.forecast?.inputs?.id !== manifest ||
        evidence.forecast.inputs.study_id !== scope.study || evidence.forecast.inputs.patient_id !== scope.patient ||
        evidence.artifact_reproduced !== true || !/^[a-f0-9]{64}$/.test(evidence.stored_manifest_sha256)) {
      throw new Error("Invalid synthetic export response.");
    }
    return evidence;
  }
  return {
    forecast,
    pair: (profile: "linear-v1" | "ridge-v1") => request<SyntheticForecastPair>(
      `${forecasts}/paired`, { version: "synthetic-forecast-v1", profile },
    ),
    exportForecast: async (manifest: string) => (await exportEvidence(manifest)).stored_manifest_sha256,
    exportEvidence,
    acknowledge: async (manifest: string, opportunity: string) => {
      const proof = await exportEvidence(manifest);
      if (proof.committed_visibility !== "verified-fresh-capture") throw new Error("Verified fresh capture is required.");
      const receipt = await request<ForecastReceipt>(`${forecasts}/${id(manifest)}/receipt`, {
        opportunity_id: id(opportunity), scheduled_at: proof.forecast.inputs.cutoff,
        export_audit_id: proof.export_audit_id, observed_manifest_sha256: proof.stored_manifest_sha256,
      });
      if (receipt.study_id !== scope.study || receipt.patient_id !== scope.patient ||
          receipt.manifest_id !== manifest || receipt.opportunity_id !== opportunity) {
        throw new Error("Invalid forecast receipt response.");
      }
      return receipt;
    },
    evaluate: (candidate: string, body: OutcomeEvaluationRequest) =>
      request<CandidateRevision>(`${journal}/${id(candidate)}/outcome-evaluation`, body),
    transition: (candidate: string, body: CandidateTransition) =>
      request<CandidateRevision>(`${journal}/${id(candidate)}/transitions`, body),
    resolveSetting: (name: string, effectiveAt: string) => request<SettingResolution>(
      "/settings/resolution?" + new URLSearchParams({ name, effective_at: effectiveAt }),
    ),
    registerCandidate: (body: CandidateRegistration) =>
      request<CandidateRevision>(`/api/v2/patients/${scope.patient}/synthetic-personalization`, body),
    candidateHistory: async (id: string) => {
      if (!validScope({ study: id, patient: id })) throw new Error("Invalid candidate identity.");
      const value = await request<{ revisions: CandidateRevision[] }>(
        `/api/v2/patients/${scope.patient}/synthetic-personalization/${id}`,
      );
      if (!Array.isArray(value.revisions)) throw new Error("Invalid candidate history.");
      return value.revisions;
    },
    evidenceReport: () => request<ResearchEvidenceReport>("/research-evidence"),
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
