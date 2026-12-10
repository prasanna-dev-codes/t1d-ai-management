import { useState, type FormEvent } from "react";
import type { CandidateRevision, CandidateTransition, ForecastReceipt, SyntheticForecastPair } from "@t1d/shared-contracts";
import { milestoneD } from "@/lib/milestone-d";

type Scope = Parameters<typeof milestoneD>[0] & { bearer: string };
type Runner = (task: (scope: Scope, signal: AbortSignal) => Promise<void>) => Promise<void>;
const field = "block w-full rounded border border-slate-400 p-2";
const button = "rounded bg-teal-800 px-3 py-2 text-white disabled:opacity-40";

export function JournalActions({ run, current, onRevision, onPair }: {
  run: Runner; current?: CandidateRevision; onRevision: (revision: CandidateRevision) => void;
  onPair: (pair: SyntheticForecastPair) => void;
}) {
  const [pair, setPair] = useState<(SyntheticForecastPair & { opportunity: string })>();
  const [receipts, setReceipts] = useState<{ baseline?: ForecastReceipt; candidate?: ForecastReceipt }>({});
  const latest = current?.candidate;
  const eligibleActions: { value: CandidateTransition["action"]; label: string }[] =
    latest?.state === "evaluated" ? [{ value: "approve", label: "Approve evidence" }, { value: "reject", label: "Reject evidence" }]
      : latest?.state === "approved" && latest.outcome_evaluation?.status === "criteria_satisfied"
        ? [{ value: "activate_outcomes", label: "Activate synthetic journal outcome" }, { value: "retire", label: "Retire candidate" }]
        : latest?.state === "active" ? [{ value: "monitor", label: "Record reproduction monitoring" }, { value: "rollback", label: "Roll back synthetic activation" }]
        : latest?.state === "rejected" || latest?.state === "rolled_back" ? [{ value: "retire", label: "Retire candidate" }] : [];
  function capture(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const profile = new FormData(event.currentTarget).get("profile") === "ridge-v1" ? "ridge-v1" : "linear-v1";
    void run(async (session, signal) => {
      const value = await milestoneD(session, session.bearer, signal).pair(profile);
      if (signal.aborted) return;
      setPair({ ...value, opportunity: crypto.randomUUID() });
      setReceipts({});
      onPair(value);
    });
  }
  function custody(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!pair) return;
    const credential = String(new FormData(event.currentTarget).get("role-credential") ?? "").trim();
    event.currentTarget.reset();
    void run(async (scope, signal) => {
      const api = milestoneD(scope, credential, signal);
      const baseline = receipts.baseline ?? await api.acknowledge(pair.baseline_manifest, pair.opportunity);
      if (signal.aborted) return;
      setReceipts(value => ({ ...value, baseline }));
      const candidate = receipts.candidate ?? await api.acknowledge(pair.candidate_manifest, pair.opportunity);
      if (!signal.aborted) setReceipts({ baseline, candidate });
    });
  }
  function action(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!current) return;
    const form = new FormData(event.currentTarget);
    const credential = String(form.get("role-credential") ?? "").trim();
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const task = submitter instanceof HTMLButtonElement ? submitter.value || "evaluate" : "evaluate";
    const identity = current.candidate.identity, expected = current.revision;
    event.currentTarget.reset();
    void run(async (scope, signal) => {
      const api = milestoneD(scope, credential, signal);
      const revision = task === "evaluate" ? await api.evaluate(identity, {
        protocol: "online-synthetic-paired-outcome-v1", expected_revision: expected,
        baseline_receipt: String(form.get("baseline-receipt") ?? "").trim(),
        candidate_receipt: String(form.get("candidate-receipt") ?? "").trim(),
      }) : await api.transition(identity, {
        expected_revision: expected, action: task as CandidateTransition["action"],
        manifest_id: task === "monitor" ? String(form.get("monitor-manifest") ?? "").trim() : null,
        rollback_reason: task === "rollback" ? "monitoring_concern" : null,
      });
      if (!signal.aborted) onRevision(revision);
    });
  }

  return <div className="space-y-4">
    <form onSubmit={capture} className="flex flex-wrap items-end gap-2">
      <label>Paired candidate profile<select name="profile" className={field}>
        <option value="linear-v1">Synthetic linear fixture</option><option value="ridge-v1">Synthetic ridge fixture</option>
      </select></label>
      <button className={button}>Capture forecast pair</button>
    </form>
    {pair && <form onSubmit={custody} className="space-y-2">
      <p className="academic-caption">Have the independent custodian acknowledge the committed pair before the target window.</p>
      <label>Custodian credential<input name="role-credential" type="password" autoComplete="off" required className={field} /></label>
      <button className={button} disabled={!!receipts.candidate}>Acknowledge paired forecast custody</button>
      {receipts.baseline && <p className="academic-caption break-all">Baseline receipt {receipts.baseline.id}</p>}
      {receipts.candidate && <p className="academic-caption break-all">Candidate receipt {receipts.candidate.id}</p>}
    </form>}
    {latest?.state === "registered" && <form key={current?.revision} onSubmit={action} className="space-y-2">
      <p className="academic-caption">The evaluator needs both receipts. Outcomes can be scored only after the final matching window closes.</p>
      <label>Evaluator credential<input name="role-credential" type="password" autoComplete="off" required className={field} /></label>
      <label>Baseline receipt<input name="baseline-receipt" className={field} required key={receipts.baseline?.id} defaultValue={receipts.baseline?.id} /></label>
      <label>Candidate receipt<input name="candidate-receipt" className={field} required key={receipts.candidate?.id} defaultValue={receipts.candidate?.id} /></label>
      <button className={button}>Evaluate committed outcomes</button>
    </form>}
    {eligibleActions.length > 0 && <form key={current?.revision} onSubmit={action} className="space-y-2">
      <label>Authorized reviewer or monitor credential<input name="role-credential" type="password" autoComplete="off" required className={field} /></label>
      {latest?.state === "active" && <label>Reproduction manifest for monitoring<input name="monitor-manifest" className={field} /></label>}
      {eligibleActions.map(option => <button className={`${button} mr-2`} key={option.value} value={option.value}>
        {option.label}
      </button>)}
    </form>}
  </div>;
}
