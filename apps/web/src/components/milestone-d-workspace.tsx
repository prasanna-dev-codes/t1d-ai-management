"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import type { CandidateRevision, ImportPreview, MealCalculation, MeasuredMeal, PortionReviewResult, ResearchEvidenceReport, SnapshotRetrievalResult, StoredRevision, SyntheticForecastResponse } from "@t1d/shared-contracts";
import { milestoneD, MilestoneDRequestError, type RecordKind } from "@/lib/milestone-d";
import { researchMemory } from "@/lib/research-memory";
import { VisionTester } from "./vision-tester";
import { HistoricalGlucoseChart } from "./historical-glucose-chart";
import { loadScopedHistory, type ScopedHistory } from "@/lib/research-history";

const field = "block w-full rounded border border-slate-400 p-2";
const button = "rounded bg-teal-800 px-3 py-2 text-white disabled:opacity-40";
const get = (data: FormData, name: string) => String(data.get(name) ?? "");
const when = (value: string) => value ? new Date(value).toISOString() : new Date().toISOString();

type Catalogues = Record<RecordKind, StoredRevision[]>;
type Access = Parameters<typeof milestoneD>[0] & { bearer: string };
type Line = {
  food: string; reference: string; grams: string; measurementSource: string;
  portion?: PortionReviewResult;
};
const emptyLine = (): Line => ({ food: "", reference: "", grams: "", measurementSource: "" });
const emptyCatalogues: Catalogues = { food: [], reference: [], product: [], delivery: [], profile: [], context: [] };

function latest(rows: StoredRevision[]) {
  return rows.filter(row => !rows.some(other => other.identity === row.identity && other.revision > row.revision));
}

export function MilestoneDWorkspace({ enableMealVision = false, enableMealMemory = false, enableForecastResearch = false, enableEvidenceReport = false, enablePersonalization = false }: {
  enableMealVision?: boolean;
  enableMealMemory?: boolean;
  enableForecastResearch?: boolean;
  enableEvidenceReport?: boolean;
  enablePersonalization?: boolean;
}) {
  const access = useRef<Access | null>(null);
  const operation = useRef<AbortController | null>(null);
  const [catalogue, setCatalogue] = useState<Catalogues>(emptyCatalogues);
  const [visionSession, setVisionSession] = useState<Access>();
  const [history, setHistory] = useState<ScopedHistory>();
  const [imports, setImports] = useState<StoredRevision[]>([]);
  const [importPreview, setImportPreview] = useState<ImportPreview>();
  const [importKey, setImportKey] = useState("");
  const [selected, setSelected] = useState<number[]>([]);
  const [lines, setLines] = useState<Line[]>([emptyLine()]);
  const [search, setSearch] = useState("");
  const [meal, setMeal] = useState<{ request: MeasuredMeal; totals: MealCalculation; key: string }>();
  const [recentMeal, setRecentMeal] = useState<{ request: MeasuredMeal; id: string }>();
  const [evidenceReport, setEvidenceReport] = useState<ResearchEvidenceReport>();
  const [candidateHistory, setCandidateHistory] = useState<CandidateRevision[]>([]);
  const [forecastProfile, setForecastProfile] = useState("persistence-v1");
  const [forecast, setForecast] = useState<SyntheticForecastResponse>();
  const [exportDigest, setExportDigest] = useState<string>();
  const [memory, setMemory] = useState<SnapshotRetrievalResult>();
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => () => operation.current?.abort(), []);

  useEffect(() => {
    if (forecast?.status !== "forecast" || forecast.retention_policy !== "synthetic-forecast-retention-v1") return;
    // Targets are issued at cutoff plus the declared horizon under this version.
    const first = forecast.points[0];
    if (!first) return;
    const expiry = Date.parse(first.target_time) + (24 * 60 - first.horizon_minutes) * 60_000;
    const timer = window.setTimeout(() => {
      setForecast(current => current === forecast ? undefined : current);
      setExportDigest(undefined);
    }, Math.max(0, expiry - Date.now()));
    return () => window.clearTimeout(timer);
  }, [forecast]);

  useEffect(() => {
    if (!memory) return;
    const timer = window.setTimeout(
      () => setMemory(current => current === memory ? undefined : current),
      Math.max(0, Date.parse(memory.expires_at) - Date.now()),
    );
    return () => window.clearTimeout(timer);
  }, [memory]);

  function reset() {
    operation.current?.abort();
    operation.current = null;
    access.current = null;
    setVisionSession(undefined); setMemory(undefined); setForecast(undefined); setExportDigest(undefined); setEvidenceReport(undefined); setCandidateHistory([]);
    setCatalogue(emptyCatalogues); setHistory(undefined); setImports([]); setImportPreview(undefined);
    setMeal(undefined); setRecentMeal(undefined); setLines([emptyLine()]); setSearch(""); setSelected([]);
    setStatus(""); setError(""); setBusy(false);
  }

  async function refresh(session: Access, signal: AbortSignal) {
    const api = milestoneD(session, session.bearer, signal);
    const all = await Promise.all([
      api.records("food"), api.records("reference"), api.records("product"),
      api.records("delivery"), api.records("profile"), api.records("context"),
      api.imports(), loadScopedHistory(session, session.bearer, new Date(), signal),
    ] as const);
    if (signal.aborted) return;
    const [food, reference, product, delivery, profile, context, importHistory, canonical] = all;
    setCatalogue({ food: food.records, reference: reference.records, product: product.records,
      delivery: delivery.records, profile: profile.records, context: context.records });
    setImports(importHistory.records);
    setHistory(canonical);
    if (enableMealVision) setVisionSession(session);
  }

  async function run(task: (session: Access, signal: AbortSignal) => Promise<void>) {
    const session = access.current;
    if (!session || operation.current) return;
    const active = new AbortController();
    operation.current = active;
    setBusy(true); setError(""); setStatus("");
    try {
      await task(session, active.signal);
    } catch (failure) {
      if (!active.signal.aborted && failure instanceof MilestoneDRequestError && failure.status === 409) {
        setMeal(undefined); setRecentMeal(undefined); setImportPreview(undefined); setSelected([]);
        setMemory(undefined); setForecast(undefined); setExportDigest(undefined);
        setEvidenceReport(undefined); setCandidateHistory([]);
        try {
          await refresh(session, active.signal);
          if (!active.signal.aborted) setError("Conflicting data or stale revision. Latest records loaded. Review before submitting again.");
        } catch {
          if (!active.signal.aborted) { reset(); setError("Research scope or feature is unavailable."); }
        }
        return;
      }
      if (!active.signal.aborted && failure instanceof MilestoneDRequestError && [401, 403].includes(failure.status)) {
        reset();
        setError(failure.message);
        return;
      }
      if (!active.signal.aborted) {
        setVisionSession(undefined); setMemory(undefined); setForecast(undefined); setExportDigest(undefined); setEvidenceReport(undefined); setCandidateHistory([]);
        setCatalogue(emptyCatalogues); setHistory(undefined); setImports([]);
        setImportPreview(undefined); setMeal(undefined); setRecentMeal(undefined);
        setError(failure instanceof Error && [
          "Authorization is required.", "Research scope or feature is unavailable.",
          "Historical meal evidence is unavailable.",
          "Conflicting data or stale revision. Reload and review.",
          "The submitted information is invalid or incomplete.",
          "Enter valid study, patient and authorization.", "Choose a synthetic CSV of at most 64 kB.",
        ].includes(failure.message) ? failure.message : "The authorized workflow is unavailable.");
      }
    } finally {
      if (operation.current === active) {
        operation.current = null;
        setBusy(false);
      }
    }
  }

  function connect(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    reset();
    access.current = { study: get(data, "study"), patient: get(data, "patient"), bearer: get(data, "bearer").trim() };
    event.currentTarget.reset();
    void run(refresh);
  }

  function loadFile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void run(async (session, signal) => {
      const file = data.get("file");
      if (!(file instanceof File) || !file.size || file.size > 64000) throw new Error("Choose a synthetic CSV of at most 64 kB.");
      const result = await milestoneD(session, session.bearer, signal).previewImport(
        { device: get(data, "device"), csv: await file.text(),
          format_version: get(data, "format") === "synthetic-libre-csv-v1"
            ? "synthetic-libre-csv-v1" : "synthetic-cgm-offset-v1",
          clock_zone: get(data, "clock-zone").trim() || null }, crypto.randomUUID());
      if (signal.aborted) return;
      setImportPreview(result); setImportKey(crypto.randomUUID());
      setSelected(result.rows.filter(row => row.status === "accepted").map(row => row.row));
    });
  }

  function previewMeal(form: HTMLFormElement, correction = false) {
    const data = new FormData(form);
    const previous = correction ? recentMeal : undefined;
    const now = new Date().toISOString();
    const intake = get(data, "intake");
    const body: MeasuredMeal = {
      identity: previous?.request.identity ?? crypto.randomUUID(),
      event_time: previous?.request.event_time ?? (intake ? when(intake) : now), recorded_at: now,
      revision: previous ? previous.request.revision + 1 : 1, predecessor: previous?.id ?? null,
      correction_reason: previous ? "portion-correction" : null, reviewed: false, record_measurement_provenance: true,
      components: lines.map(line => ({ food_revision: line.food, reference_revision: line.reference,
        grams: line.grams, measured_at: now, source: line.measurementSource.trim() })),
    };
    void run(async (session, signal) => {
      const result = await milestoneD(session, session.bearer, signal).previewMeal(body);
      if (!signal.aborted) setMeal({ request: body, totals: result, key: crypto.randomUUID() });
    });
  }

  const foods = latest(catalogue.food).filter(row => row.payload.review === "approved");
  const shownFoods = foods.filter(row =>
    [row.payload.name, ...(Array.isArray(row.payload.aliases) ? row.payload.aliases : [])]
      .some(label => String(label).toLowerCase().includes(search.trim().toLowerCase())));
  const references = latest(catalogue.reference).filter(row => row.payload.review === "approved");
  const products = latest(catalogue.product).filter(row => row.payload.review === "approved");
  const latestMeasured = history?.rows.filter(row => row.kind === "cgm").at(-1);
  const extensionRecords = new Map([...catalogue.delivery, ...catalogue.context].map(row => [row.id, row]));
  const combined = [
    ...history?.rows.map(row => ({ id: row.id, time: row.measuredAt, label: row.label, revision: row.revision, source: row.source })) ?? [],
    ...[...catalogue.delivery, ...catalogue.context].map(row => ({
      id: row.id, time: String(row.payload.event_time ?? row.payload.started_at), revision: row.revision,
      label: String(row.payload.event_kind ?? row.payload.context_kind), source: String(row.payload.source),
    })),
  ].sort((a, b) => Date.parse(a.time) - Date.parse(b.time) || a.id.localeCompare(b.id));

  return <div className="mt-6 space-y-6">
    <form onSubmit={connect} className="grid gap-3 sm:grid-cols-3">
      <label>Study UUID<input className={field} name="study" required /></label>
      <label>Patient UUID<input className={field} name="patient" required /></label>
      <label>Session credential<input className={field} name="bearer" type="password" autoComplete="off" required /></label>
      <button className={button}>Open authorized workspace</button>
      <button type="button" onClick={reset} className="text-left text-teal-800 underline">Disconnect and clear</button>
    </form>
    {error && <p role="alert" className="text-red-800">{error}</p>}
    {busy && <p role="status">Working with the authorized API…</p>}
    {status && <p role="status">{status}</p>}
    {history && <fieldset disabled={busy} className="grid gap-6">
      <section>
        <h2 className="text-xl font-semibold">Historical dashboard</h2>
        {latestMeasured ? <p>Latest available historical measurement: {latestMeasured.label} at {latestMeasured.measuredAt}</p> : <p>No eligible historical glucose readings.</p>}
        <HistoricalGlucoseChart rows={history.rows} />
      </section>
      <section className="space-y-3">
        <h2 className="text-xl font-semibold">Synthetic CGM import</h2>
        <form onSubmit={loadFile} className="flex flex-wrap items-end gap-3">
          <label>Device reference<input className={field} name="device" defaultValue="synthetic-meter" required /></label>
          <label>Fixture format<select name="format" className={field}>
            <option value="synthetic-cgm-offset-v1">Synthetic offset CSV</option>
            <option value="synthetic-libre-csv-v1">Synthetic Libre fixture</option>
          </select></label>
          <label>IANA timezone (optional)<input name="clock-zone" className={field} placeholder="America/New_York" /></label>
          <label>Historical CSV<input className={field} name="file" type="file" accept=".csv,text/csv" required /></label>
          <button className={button}>Preview import</button>
        </form>
        {importPreview && <>
          <ul>{importPreview.rows.map(row => <li key={row.row}>
            {row.status === "accepted" && <input type="checkbox" aria-label={`Accept row ${row.row}`}
              checked={selected.includes(row.row)} onChange={event => setSelected(event.target.checked
                ? [...selected, row.row] : selected.filter(value => value !== row.row))} />}
            Row {row.row} · {row.status} · {row.original_clock} {row.reason}
          </li>)}</ul>
          <button className={button} disabled={!selected.length} onClick={() => void run(async (session, signal) => {
            const result = await milestoneD(session, session.bearer, signal).commitImport(
              { preview_id: importPreview.id, sha256: importPreview.sha256, accepted_rows: selected }, importKey);
            await refresh(session, signal);
            if (!signal.aborted) { setStatus(`Import committed: ${result.accepted} accepted, ${result.duplicates} duplicates.`); setImportPreview(undefined); }
          })}>Commit permitted rows</button>
        </>}
        <p>{imports.length} committed imports in the current history page.</p>
      </section>
      {enablePersonalization && <section className="space-y-3">
        <h2 className="text-xl font-semibold">Synthetic personalization journal</h2>
        <p>Registration records a research candidate. Eligibility and independent review are required before fixture activation.</p>
        <form className="space-y-2" onSubmit={event => {
          event.preventDefault(); const data = new FormData(event.currentTarget);
          setCandidateHistory([]);
          void run(async (session, signal) => {
            const revision = await milestoneD(session, session.bearer, signal).registerCandidate({
              baseline_manifest: get(data, "baseline").trim(), candidate_manifest: get(data, "candidate").trim(),
            });
            if (!signal.aborted) setCandidateHistory([revision]);
          });
        }}>
          <label>Frozen baseline manifest<input className={field} name="baseline" required /></label>
          <label>Candidate manifest<input className={field} name="candidate" required /></label>
          <button className={button}>Register synthetic candidate</button>
        </form>
        <form className="space-y-2" onSubmit={event => {
          event.preventDefault(); const identity = get(new FormData(event.currentTarget), "candidate-id").trim();
          setCandidateHistory([]);
          void run(async (session, signal) => {
            const history = await milestoneD(session, session.bearer, signal).candidateHistory(identity);
            if (!signal.aborted) setCandidateHistory(history);
          });
        }}>
          <label>Candidate identity<input className={field} name="candidate-id" required /></label>
          <button className={button}>Read candidate history</button>
        </form>
        {candidateHistory.length > 0 && <ol className="space-y-2">{candidateHistory.map(entry => <li key={entry.revision}>
          <p className="break-all">Candidate {entry.candidate.identity} · revision {entry.revision} · {entry.candidate.state}</p>
          <p>Baseline {entry.candidate.baseline.profile} · candidate profile {entry.candidate.candidate.profile}</p>
          <p>Evaluation: {entry.candidate.outcome_evaluation?.status.replaceAll("_", " ")
            ?? entry.candidate.evaluation?.manifest_id ?? "independent evidence pending"}</p>
          {entry.candidate.outcome_evaluation
            ? <p>Independent receipts bound · outcomes matched: {entry.candidate.outcome_evaluation.matched}</p>
            : <p>Independent receipt and observed outcome evaluation unavailable in this revision.</p>}
          <p>Numerical clinical results and clinical qualification are unavailable.</p>
          <p>Review: {entry.candidate.reviewer ?? "pending"} · monitoring records: {entry.candidate.monitors.length}</p>
          {entry.candidate.rollback_reason && <p>Rollback: {entry.candidate.rollback_reason}</p>}
        </li>)}</ol>}
      </section>}
      {enableEvidenceReport && <section className="space-y-3">
        <h2 className="text-xl font-semibold">Synthetic evidence report</h2>
        <button type="button" className={button} onClick={() => {
          setEvidenceReport(undefined);
          void run(async (session, signal) => {
            const report = await milestoneD(session, session.bearer, signal).evidenceReport();
            if (!signal.aborted) setEvidenceReport(report);
          });
        }}>Generate evidence report</button>
        {evidenceReport && <>
          <p>Evidence window: {evidenceReport.from_time} to {evidenceReport.through_time}</p>
          <ul>
            <li>Observed glucose measurements: {evidenceReport.observed_cgm_count}</li>
            <li>Confirmed meals: {evidenceReport.confirmed_meal_count}</li>
            <li>Meals with weighing provenance: {evidenceReport.weighed_meal_count}</li>
            <li>Actual delivery records with bound sources: {evidenceReport.actual_delivery_count}</li>
            <li>Insulin intent records: {evidenceReport.insulin_intent_count}</li>
            <li>Bound context records: {evidenceReport.context_count}</li>
          </ul>
          <p>Personalization research: {evidenceReport.personalization_readiness === "criteria_pending" ? "readiness criteria pending" : "unavailable"}.</p>
          <details>
            <summary>Protocol availability and provenance</summary>
            <p>Evidence revision count: {evidenceReport.evidence_revision_ids.length}</p>
            {(evidenceReport.extension_evidence ?? []).map(ref =>
              <p key={ref.revision_id} className="break-all">
                {ref.classification} · revision {ref.revision_id} · {ref.source_ref} v{ref.source_version}
              </p>)}
            <p className="break-all">Canonical capture SHA-256: {evidenceReport.canonical_sha256}</p>
            {Object.entries(evidenceReport.protocol_unavailable).map(([protocol, reasons]) =>
              <p key={protocol}>{protocol.replaceAll("_", " ")} · unavailable · {reasons.join(", ")}</p>)}
            {evidenceReport.limitations.map(reason => <p key={reason}>{reason}</p>)}
          </details>
        </>}
      </section>}
      {enableForecastResearch && <section className="space-y-3">
        <h2 className="text-xl font-semibold">Synthetic forecast research</h2>
        <p>Experimental predictions for disposable synthetic records.</p>
        <label>Forecast profile<select value={forecastProfile} onChange={event => setForecastProfile(event.target.value)}>
          <option value="persistence-v1">Frozen persistence baseline</option>
          <option value="linear-v1">Synthetic linear fixture</option>
          <option value="ridge-v1">Synthetic ridge fixture</option>
        </select></label>
        <button type="button" className={button} onClick={() => {
          setForecast(undefined); setExportDigest(undefined);
          void run(async (session, signal) => {
            const result = await milestoneD(session, session.bearer, signal).forecast(undefined, forecastProfile);
            if (!signal.aborted) setForecast(result);
          });
        }}>Capture synthetic forecast</button>
        {forecast?.status === "abstained" && <p role="status">Forecast unavailable · {forecast.reason}</p>}
        {forecast?.status === "forecast" && <div className="space-y-2">
          <p>Experimental prediction · {forecast.operation} · {forecast.cadence_minutes}-minute input cadence</p>
          <p className="break-all">Artifact {forecast.artifact_sha256}</p>
          <p className="break-all">Manifest {forecast.manifest_id}</p>
          <p>Interval method: {forecast.uncertainty_method}</p>
          <ul>{forecast.points.map(point => <li key={point.horizon_minutes}>
            {point.horizon_minutes} minutes · predicted {point.glucose_mg_dl.toFixed(1)} mg/dL
            {" "}· interval {point.lower_mg_dl.toFixed(1)}–{point.upper_mg_dl.toFixed(1)} mg/dL
          </li>)}</ul>
          <button type="button" className={button} onClick={() => {
            const identity = forecast.manifest_id;
            if (!identity) return;
            setForecast(undefined); setExportDigest(undefined);
            void run(async (session, signal) => {
              const result = await milestoneD(session, session.bearer, signal).forecast(identity);
              if (!signal.aborted) setForecast(result);
            });
          }}>Replay synthetic forecast</button>
          <button type="button" className={button} onClick={() => {
            const identity = forecast.manifest_id;
            if (!identity) return;
            setExportDigest(undefined);
            void run(async (session, signal) => {
              const digest = await milestoneD(session, session.bearer, signal).exportForecast(identity);
              if (!signal.aborted) setExportDigest(digest);
            });
          }}>Export synthetic forecast evidence</button>
          {exportDigest && <p className="break-all">Evidence exported · artifact reproduction verified · {exportDigest}</p>}
        </div>}
      </section>}
      <section className="space-y-3">
        <h2 className="text-xl font-semibold">Measured meal</h2>
        {visionSession && <VisionTester candidate session={visionSession} onMealReview={query => {
          setSearch(query);
        }} />}
        <label>Search food identities<input className={field} value={search} onChange={event => setSearch(event.target.value)} /></label>
        <form onSubmit={event => { event.preventDefault(); previewMeal(event.currentTarget); }} className="space-y-3">
          <label>Intake time<input type="datetime-local" name="intake" className={field} /></label>
          {lines.map((line, index) => {
            const change = (update: Partial<Line>) => { setMeal(undefined); setLines(lines.map((row, id) => index === id ? { ...row, ...update } : row)); };
            return <div className="grid gap-2 sm:grid-cols-3" key={index}>
              <label>Food {index + 1}<select aria-label={`Food ${index + 1}`} className={field} required value={line.food}
                onChange={event => change({ food: event.target.value, reference: "", grams: "", measurementSource: "", portion: undefined })}><option value="">Select food</option>
                {foods.filter(row => row.id === line.food || shownFoods.some(value => value.id === row.id)).map(row => <option key={row.id} value={row.id}>{String(row.payload.name)} · r{row.revision}</option>)}
              </select></label>
              <label>Reference {index + 1}<select aria-label={`Reference ${index + 1}`} className={field} value={line.reference} required
                onChange={event => change({ reference: event.target.value })}><option value="">Select reference</option>
                {references.filter(row => row.payload.food_revision === line.food).map(row => <option key={row.id} value={row.id}>{String(row.payload.publisher)} · {String(row.payload.item)} · r{row.revision}</option>)}
              </select></label>
              <label>Grams {index + 1}<input aria-label={`Grams ${index + 1}`} className={field} required type="number" min="0.001" step="any" value={line.grams}
                onChange={event => change({ grams: event.target.value })} /></label>
              <label>Weighing source {index + 1}<input className={field} required maxLength={128}
                pattern="[A-Za-z0-9_.:\/\-]+" value={line.measurementSource}
                onChange={event => change({ measurementSource: event.target.value })} /></label>
              <div className="sm:col-span-2 space-y-1">
                <button type="button" className="underline" disabled={!line.food || busy}
                  onClick={() => void run(async (session, signal) => {
                    const portion = await milestoneD(session, session.bearer, signal).reviewPortion(line.food);
                    if (!signal.aborted && portion.food_revision === line.food) {
                      setLines(rows => rows.map((row, id) => id === index && row.food === line.food
                        ? { ...row, portion } : row));
                    }
                  })}>{line.portion?.status === "proposed" ? "Replace fixture proposal" : "Review fixture portion"}</button>
                {line.portion && <div role="status">
                  {line.portion.status === "proposed" ? <>
                    <p>Synthetic fixture estimate: {line.portion.estimated_grams} g · {line.portion.provider} {line.portion.version}</p>
                    <p>Uncertainty: {line.portion.uncertainty_grams === null ? "unavailable" : `${line.portion.uncertainty_grams} g`}. Enter weighed grams separately.</p>
                  </> : <p>{{
                    disabled: "Fixture estimation is disabled.",
                    unavailable: "Fixture estimation is unavailable for this food revision.",
                    failed: "Fixture estimation failed. Enter weighed grams to continue.",
                  }[line.portion.status]}</p>}
                  <button type="button" className="underline" onClick={() => change({ portion: undefined })}>Discard proposal</button>
                </div>}
              </div>
            </div>;
          })}
          <button type="button" className="mr-3 underline" disabled={lines.length >= 50} onClick={() => { setMeal(undefined); setLines([...lines, emptyLine()]); }}>Add food</button>
          <button className={button}>Review nutrition</button>
          {recentMeal && <button type="button" className="ml-3 underline" onClick={event => {
            const form = event.currentTarget.form;
            if (form?.reportValidity()) previewMeal(form, true);
          }}>Review correction to last meal</button>}
        </form>
        {meal && <div className="space-y-2">
          <ul>{meal.totals.totals.map(total => <li key={String(total.nutrient)}>{String(total.nutrient)}: {String(total.value ?? total.reason ?? "unavailable")}</li>)}</ul>
          <button className={button} disabled={!meal.totals.complete} onClick={() => void run(async (session, signal) => {
            const receipt = await milestoneD(session, session.bearer, signal).confirmMeal({ ...meal.request, reviewed: true }, meal.key);
            await refresh(session, signal);
            if (!signal.aborted) { setRecentMeal({ request: meal.request, id: receipt.meal_ids[0] }); setMeal(undefined); setStatus("Measured meal revision confirmed."); }
          })}>Confirm reviewed meal</button>
        </div>}
      </section>
      {enableMealMemory && <section className="space-y-3">
        <h2 className="text-xl font-semibold">Historical meal evidence</h2>
        <p>Observed responses from similar past meals are research evidence. They do not predict the response to this meal.</p>
        <button type="button" className={button} onClick={() => void run(async (session, signal) => {
          await researchMemory(session, session.bearer, signal).rebuild();
          if (!signal.aborted) setStatus("Historical meal index refreshed.");
        })}>Refresh evidence index</button>
        <button type="button" className={button} disabled={!recentMeal} onClick={() => {
          if (!recentMeal) return;
          const anchor = recentMeal.id;
          setMemory(undefined);
          void run(async (session, signal) => {
            const result = await researchMemory(session, session.bearer, signal).capture(anchor);
            if (!signal.aborted) setMemory(result);
          });
        }}>Capture for last confirmed meal</button>
        {memory && <div className="space-y-2">
          <p>{memory.operation === "capture" ? "Captured snapshot" : "Replayed snapshot"} · {memory.snapshot_id}</p>
          <p>Capture time {memory.captured_at} · expires {memory.expires_at}</p>
          {memory.result.status === "abstained" && <p>No eligible historical meal evidence.</p>}
          <ul>{memory.result.episodes.map(episode => <li key={episode.episode_id}>
            {episode.event_time} · observed {episode.response.first} to {episode.response.last} mg/dL
            {" "}· {episode.response.samples} measurements
            <details className="mt-1">
              <summary>Evidence and source revisions</summary>
              <p>Retrieval reasons: {episode.evidence_reasons.join(", ") || "Unavailable"}</p>
              {episode.warnings.length > 0 && <p>Evidence limitations: {episode.warnings.join(", ")}</p>}
              <ul>{episode.source_revision_refs.map(id => {
                const revision = extensionRecords.get(id);
                return <li key={id} className="break-all">
                  {id}
                  {revision && <> · {String(revision.payload.event_kind ?? revision.payload.context_kind)}
                    {" "}· {String(revision.payload.source)}
                    {" "}· source version {String(revision.payload.source_version ?? "unavailable")}
                    {revision.payload.missing_reason && <> · {String(revision.payload.missing_reason)}</>}
                  </>}
                </li>;
              })}</ul>
              {!episode.source_revision_refs.some(id => extensionRecords.has(id)) &&
                <p>Insulin and context details are unavailable in this view.</p>}
            </details>
          </li>)}</ul>
          <button type="button" className={button} onClick={() => {
            const id = memory.snapshot_id;
            setMemory(undefined);
            void run(async (session, signal) => {
              const result = await researchMemory(session, session.bearer, signal).replay(id);
              if (!signal.aborted) setMemory(result);
            });
          }}>Replay saved evidence</button>
        </div>}
      </section>}
      <section className="space-y-3">
        <h2 className="text-xl font-semibold">Insulin event history</h2>
        <form className="grid gap-3 sm:grid-cols-3" onSubmit={event => {
          event.preventDefault(); const data = new FormData(event.currentTarget);
          const type = get(data, "kind"), value = get(data, "quantity");
          void run(async (session, signal) => {
            const api = milestoneD(session, session.bearer, signal);
            await api.save("delivery", { identity: crypto.randomUUID(), event_kind: type,
              product_revision: get(data, "product"), event_time: when(get(data, "when")),
              quantity: value || null, unit: value ? "U" : null, missing_reason: value ? null : "not_reported",
              source: "synthetic:self-report" }, crypto.randomUUID());
            await refresh(session, signal);
          });
        }}>
          <label>Verified product<select aria-label="Verified product" required name="product" className={field}><option value="">Select product</option>
            {products.map(row => <option key={row.id} value={row.id}>{String(row.payload.brand)} · r{row.revision}</option>)}
          </select></label>
          <label>Event kind<select aria-label="Event kind" name="kind" className={field}><option value="reported_actual">Actual reported</option><option value="planned">Planned</option></select></label>
          <label>Event time<input type="datetime-local" name="when" className={field} /></label>
          <label>Quantity, U (optional)<input type="number" name="quantity" min="0" step="any" className={field} /></label>
          <button className={button}>Record event</button>
        </form>
        {latest(catalogue.delivery).filter(row => row.payload.event_kind === "planned" &&
          !catalogue.delivery.some(other => other.payload.plan_revision === row.id)).map(row =>
          <button key={row.id} className="block underline" onClick={() => void run(async (session, signal) => {
            await milestoneD(session, session.bearer, signal).save("delivery", {
              identity: crypto.randomUUID(), event_kind: "cancelled", product_revision: row.payload.product_revision,
              event_time: new Date().toISOString(), plan_revision: row.id, missing_reason: "not_reported",
              source: "synthetic:self-report",
            }, crypto.randomUUID());
            await refresh(session, signal);
          })}>Cancel plan · {String(row.payload.event_time)}</button>)}
      </section>
      <section className="space-y-3">
        <h2 className="text-xl font-semibold">Profile and context</h2>
        {catalogue.profile.length ? <ul>{catalogue.profile.map(row => <li key={row.id}>
          Revision {row.revision} · {String(row.payload.status)} · {String(row.payload.evidence)}
        </li>)}</ul> : <p>No clinical profile is available.</p>}
        <form className="grid gap-3 sm:grid-cols-3" onSubmit={event => {
          event.preventDefault(); const data = new FormData(event.currentTarget); const end = get(data, "end");
          void run(async (session, signal) => {
            await milestoneD(session, session.bearer, signal).save("context", {
              identity: crypto.randomUUID(), context_kind: get(data, "kind"), started_at: when(get(data, "start")),
              ended_at: end ? when(end) : null, completion: end ? "complete" : "partial", source: "synthetic:self-report",
            }, crypto.randomUUID());
            await refresh(session, signal);
          });
        }}>
          <label>Context kind<select aria-label="Context kind" name="kind" className={field}><option value="activity">Activity</option><option value="sleep">Sleep</option></select></label>
          <label>Started<input type="datetime-local" name="start" required className={field} /></label>
          <label>Ended (optional)<input type="datetime-local" name="end" className={field} /></label>
          <button className={button}>Record context</button>
        </form>
      </section>
      <section>
        <h2 className="text-xl font-semibold">Canonical timeline</h2>
        <ol className="divide-y">{combined.map(row => <li key={row.id} className="py-2">{row.time} · {row.label} · r{row.revision} · {row.source}</li>)}</ol>
      </section>
    </fieldset>}
  </div>;
}
