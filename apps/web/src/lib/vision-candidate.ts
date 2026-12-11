import { apiBaseUrl } from "./api";
import { validScope, validateFile, VisionClientError, type VisionScope } from "./vision";

const statuses = ["proposed", "ambiguous", "unmapped"] as const;
type Status = typeof statuses[number];
const reasons = ["LOW_CONFIDENCE", "AMBIGUOUS_CLASS", "MAPPING_REVIEW_REQUIRED", "UNMAPPED_CLASS"] as const;
type Reason = typeof reasons[number];

type Prediction = { output_index: number; label: string; raw_confidence: number; mapping_status: Status };
export type CandidateResult = { candidates: Prediction[]; reason_codes: Reason[]; model: { version: string; preprocessing: string; artifact_sha256: string } };

function invalid(): never { throw new VisionClientError("Unexpected research candidate response."); }
function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) invalid();
  return value as Record<string, unknown>;
}

export function parseCandidate(value: unknown): CandidateResult {
  const body = record(value), model = record(body.model);
  if (body.status !== "abstained" || body.experimental !== true || body.review_required !== true ||
      body.manual_selection_required !== true || typeof model.version !== "string" ||
      !/^[\w.-]{1,128}$/.test(model.version) || model.preprocessing !== "rgb-square224-eval-v1" ||
      typeof model.artifact_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(model.artifact_sha256) ||
      !Array.isArray(body.candidates) || body.candidates.length !== 3 ||
      !Array.isArray(body.reason_codes) || !body.reason_codes.length ||
      !body.reason_codes.every((x: unknown) => reasons.includes(x as Reason))) invalid();
  const indices = new Set<number>();
  let previous = 1;
  const candidates = body.candidates.map((item: unknown): Prediction => {
    const row = record(item);
    const { output_index, label, raw_confidence, mapping_status } = row;
    if (typeof output_index !== "number" || !Number.isInteger(output_index) || output_index < 0 ||
        output_index >= 80 || indices.has(output_index) || typeof label !== "string" || !label.trim() ||
        label.length > 128 || typeof raw_confidence !== "number" || !Number.isFinite(raw_confidence) ||
        raw_confidence < 0 || raw_confidence > previous || !statuses.includes(mapping_status as Status)) invalid();
    indices.add(output_index);
    previous = raw_confidence;
    return { output_index, label, raw_confidence, mapping_status: mapping_status as Status };
  });
  return { candidates, reason_codes: body.reason_codes, model: {
    version: model.version, preprocessing: model.preprocessing, artifact_sha256: model.artifact_sha256,
  }};
}

export async function analyzeCandidate(scope: VisionScope, file: File, signal: AbortSignal, bearer?: string): Promise<CandidateResult> {
  if (!validScope(scope)) throw new VisionClientError("Enter valid study and patient UUIDs.");
  validateFile(file);
  const reply = await fetch(`${apiBaseUrl()}/api/v2/patients/${scope.patient}/vision-candidate/analyses`, {
    method: "POST", cache: "no-store", credentials: "omit", headers: {
      "X-Study-ID": scope.study, "Content-Type": file.type,
      ...(bearer ? { Authorization: `Bearer ${bearer}` } : {}),
    },
    body: file, signal: AbortSignal.any([signal, AbortSignal.timeout(20000)]),
  });
  if (reply.status === 401 || reply.status === 403 || reply.status === 404)
    throw new VisionClientError("Authorized research access is required.");
  if (!reply.ok) throw new VisionClientError(reply.status >= 500 ? "Research worker unavailable. Retry the request." : "Image request rejected.");
  return parseCandidate(await reply.json());
}
