import type { RebuildRequest, SnapshotCaptureRequest, SnapshotRetrievalResult } from "@t1d/shared-contracts";
import { apiBaseUrl } from "./api";
import { validScope, type VisionScope } from "./vision";

export function researchMemory(scope: VisionScope, bearer: string, signal: AbortSignal) {
  if (!validScope(scope) || !/^[A-Za-z0-9._~+/-]{1,4096}={0,2}$/.test(bearer)) {
    throw new Error("Enter valid study, patient and authorization.");
  }
  async function post(path: string, body?: RebuildRequest | SnapshotCaptureRequest) {
    const reply = await fetch(`${apiBaseUrl()}/api/v1/patients/${scope.patient}/memory${path}`, {
      method: "POST", cache: "no-store", credentials: "omit", redirect: "error",
      headers: { Authorization: `Bearer ${bearer}`, "X-Study-ID": scope.study,
        ...(body ? { "Content-Type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
    });
    if (reply.status === 401) throw new Error("Authorization is required.");
    if ([403, 404].includes(reply.status)) throw new Error("Research scope or feature is unavailable.");
    if (!reply.ok) throw new Error("Historical meal evidence is unavailable.");
    return reply;
  }
  async function snapshot(path: string, operation: SnapshotRetrievalResult["operation"], body?: SnapshotCaptureRequest) {
    const value = await (await post(path, body)).json() as SnapshotRetrievalResult | null;
    if (!value || value.operation !== operation || value.schema_version !== "2.0" ||
        !validScope({ study: value.snapshot_id, patient: value.anchor_meal_revision_id }) ||
        !/^[a-f0-9]{64}$/.test(value.snapshot_sha256) || !Number.isFinite(Date.parse(value.captured_at)) ||
        !Number.isFinite(Date.parse(value.expires_at)) || value.result?.experimental !== true ||
        value.result.review_required !== true || !["evidence", "abstained"].includes(value.result.status) ||
        !Array.isArray(value.result.episodes) || !Array.isArray(value.result.reason_codes) ||
        !value.result.episodes.every(episode => episode?.response?.unit === "mg/dL" &&
          Number.isFinite(episode.response.first) && Number.isFinite(episode.response.last) &&
          Array.isArray(episode.source_revision_refs) &&
          episode.source_revision_refs.every(id => typeof id === "string") &&
          Array.isArray(episode.evidence_reasons) &&
          episode.evidence_reasons.every(reason => typeof reason === "string") &&
          Array.isArray(episode.warnings) && episode.warnings.every(warning => typeof warning === "string"))) {
      throw new Error("Historical meal evidence is unavailable.");
    }
    return value;
  }
  return {
    rebuild: () => post("/rebuild", { definition_version: "research-response120-context120-v1" }),
    capture: (anchor: string, profile: SnapshotCaptureRequest["retrieval_profile_version"] = "structured-v1") => snapshot("/snapshots", "capture", {
      anchor_meal_id: anchor, limit: 5, retrieval_profile_version: profile,
    }),
    replay: (id: string) => {
      if (!validScope({ study: id, patient: id })) throw new Error("Historical meal evidence is unavailable.");
      return snapshot(`/snapshots/${id}/replay`, "replay");
    },
  };
}
