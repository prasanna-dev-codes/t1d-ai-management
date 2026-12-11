"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import type { CandidateRevision, ForecastEvidenceExport, SnapshotCaptureRequest, SyntheticForecastPair, ImportPreview, MealCalculation, MeasuredMeal, PortionReviewResult, ResearchEvidenceReport, SnapshotRetrievalResult, StoredRevision, SyntheticForecastResponse } from "@t1d/shared-contracts";
import { milestoneD, MilestoneDRequestError, type RecordKind } from "@/lib/milestone-d";
import { researchMemory } from "@/lib/research-memory";
import { VisionTester } from "./vision-tester";
import { ContextRecords, DeliveryRecords, latest } from "./academic-records";
import { JournalActions } from "./academic-journal";
import { AcademicDashboard } from "./academic-dashboard";
import { DailyMetabolicSummary, type DailySelection } from "./daily-metabolic-summary";
import { ExplainableForecast, ForecastAbstention } from "./explainable-forecast";
import { MealComparison, rankingExplanations } from "./meal-comparison";
import { MetabolicTimeline } from "./metabolic-timeline";
import { historyEvent, mealNutrients, revisionEvent } from "@/lib/metabolic-view";
import { loadScopedHistory, type HistoryWindow, type HistoryRow, type ScopedHistory } from "@/lib/research-history";

const field = "block w-full rounded border border-slate-400 p-2";
const button = "rounded bg-teal-800 px-3 py-2 text-white disabled:opacity-40";
const get = (data: FormData, name: string) => String(data.get(name) ?? "");
const when = (value: string) => value ? new Date(value).toISOString() : new Date().toISOString();

const nutrientLabels: Record<string, readonly [string, string]> = {
  carbohydrate_g: ["Carbohydrate", "g"], protein_g: ["Protein", "g"], fat_g: ["Fat", "g"],
  energy_kcal: ["Energy", "kcal"], sodium_mg: ["Sodium", "mg"],
};
function nutrientSummary(item: { nutrient?: unknown; value?: unknown; reason?: unknown }) {
  const key = String(item.nutrient);
  const [title, unit] = nutrientLabels[key] ?? [key, ""];
  return item.value == null ? `${title} · ${String(item.reason ?? "unavailable").replaceAll("_", " ")}`
    : `${title} · ${String(item.value)} ${unit}`.trim();
}

type Catalogues = Record<RecordKind, StoredRevision[]>;
type Access = Parameters<typeof milestoneD>[0] & { bearer: string };
type Line = {
  food: string; reference: string; grams: string; measurementSource: string;
  portion?: PortionReviewResult;
  measuredAt?: string;
};
const emptyLine = (): Line => ({ food: "", reference: "", grams: "", measurementSource: "" });
const emptyCatalogues: Catalogues = { food: [], reference: [], product: [], delivery: [], profile: [], context: [] };

export function MilestoneDWorkspace({ enableMealVision = false, enableMealMemory = false, enableForecastResearch = false, enableEvidenceReport = false, enablePersonalization = false }: {
  enableMealVision?: boolean;
  enableMealMemory?: boolean;
  enableForecastResearch?: boolean;
  enableEvidenceReport?: boolean;
  enablePersonalization?: boolean;
}) {
  const access = useRef<Access | null>(null);
  const operation = useRef<AbortController | null>(null);
  const historyWindow = useRef<HistoryWindow | undefined>(undefined);
  const [scopeLabel, setScopeLabel] = useState<{ study: string; patient: string; checkedAt: string }>();
  const [catalogue, setCatalogue] = useState<Catalogues>(emptyCatalogues);
  const [visionSession, setVisionSession] = useState<Access>();
  const [history, setHistory] = useState<ScopedHistory>();
  const [daily, setDaily] = useState<DailySelection>();
  const [extensionLimited, setExtensionLimited] = useState(false);
  const [memoryAnchor, setMemoryAnchor] = useState("");
  const [imports, setImports] = useState<StoredRevision[]>([]);
  const [importPreview, setImportPreview] = useState<ImportPreview>();
  const [importKey, setImportKey] = useState("");
  const [selected, setSelected] = useState<number[]>([]);
  const [lines, setLines] = useState<Line[]>([emptyLine()]);
  const [search, setSearch] = useState("");
  const [meal, setMeal] = useState<{ request: MeasuredMeal; totals: MealCalculation; key: string }>();
  const [correcting, setCorrecting] = useState<{ request: MeasuredMeal; id: string }>();
  const [recentMeal, setRecentMeal] = useState<{ request: MeasuredMeal; id: string }>();
  const [evidenceReport, setEvidenceReport] = useState<ResearchEvidenceReport>();
  const [paired, setPaired] = useState<SyntheticForecastPair>();
  const [candidateHistory, setCandidateHistory] = useState<CandidateRevision[]>([]);
  const [forecastProfile, setForecastProfile] = useState("persistence-v1");
  const [forecast, setForecast] = useState<SyntheticForecastResponse>();
  const [forecastEvidence, setForecastEvidence] = useState<ForecastEvidenceExport>();
  const [memory, setMemory] = useState<SnapshotRetrievalResult>();
  const [memoryProfile, setMemoryProfile] = useState<SnapshotCaptureRequest["retrieval_profile_version"]>("structured-v1");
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
      setForecastEvidence(undefined);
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
    historyWindow.current = undefined;
    setScopeLabel(undefined);
    setDaily(undefined); setExtensionLimited(false); setMemoryAnchor("");
    setVisionSession(undefined); setMemory(undefined); setForecast(undefined); setForecastEvidence(undefined); setEvidenceReport(undefined); setPaired(undefined); setCandidateHistory([]);
    setCatalogue(emptyCatalogues); setHistory(undefined); setImports([]); setImportPreview(undefined);
    setMeal(undefined); setRecentMeal(undefined); setCorrecting(undefined); setLines([emptyLine()]); setSearch(""); setSelected([]);
    setStatus(""); setError(""); setBusy(false);
  }

  async function refresh(session: Access, signal: AbortSignal) {
    const api = milestoneD(session, session.bearer, signal);
    const all = await Promise.all([
      api.records("food"), api.records("reference"), api.records("product"),
      api.records("delivery"), api.records("profile"), api.records("context"),
      api.imports(), loadScopedHistory(session, session.bearer, new Date(), signal, historyWindow.current),
    ] as const);
    if (signal.aborted) return;
    const [food, reference, product, delivery, profile, context, importHistory, canonical] = all;
    setCatalogue({ food: food.records, reference: reference.records, product: product.records,
      delivery: delivery.records, profile: profile.records, context: context.records });
    setImports(importHistory.records);
    setHistory(canonical);
    setDaily(undefined); setExtensionLimited(delivery.truncated || context.truncated);
    setScopeLabel({ study: session.study, patient: session.patient, checkedAt: new Date().toISOString() });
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
      if (!active.signal.aborted && failure instanceof Error && failure.message === "The committed outcome window is still open.") {
        setStatus(failure.message);
        return;
      }
      if (!active.signal.aborted && failure instanceof MilestoneDRequestError && failure.status === 409) {
        setMeal(undefined); setRecentMeal(undefined); setCorrecting(undefined); setImportPreview(undefined); setSelected([]);
        setMemory(undefined); setForecast(undefined); setForecastEvidence(undefined);
        setEvidenceReport(undefined); setPaired(undefined); setCandidateHistory([]);
        try {
          await refresh(session, active.signal);
          if (!active.signal.aborted) setError("Conflicting data or stale revision. Latest records loaded. Review before submitting again.");
        } catch {
          if (!active.signal.aborted) { reset(); setError("Research scope or feature is unavailable."); }
        }
        return;
      }
      if (!active.signal.aborted && ((failure instanceof MilestoneDRequestError && [401, 403, 404].includes(failure.status)) ||
          (failure instanceof Error && ["Authorization is required for this scope.", "The requested scope is unavailable."].includes(failure.message)))) {
        reset();
        setError(failure.message.startsWith("Authorization") ? "Authorization is required." :
          "Research scope or feature is unavailable.");
        return;
      }
      if (!active.signal.aborted) {
        setVisionSession(undefined); setMemory(undefined); setForecast(undefined); setForecastEvidence(undefined); setEvidenceReport(undefined); setPaired(undefined); setCandidateHistory([]);
        setCatalogue(emptyCatalogues); setHistory(undefined); setDaily(undefined); setExtensionLimited(false); setMemoryAnchor(""); setImports([]);
        setImportPreview(undefined); setMeal(undefined); setRecentMeal(undefined); setCorrecting(undefined);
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
    const previous = correction ? recentMeal : correcting;
    const now = new Date().toISOString();
    const intake = get(data, "intake");
    const body: MeasuredMeal = {
      identity: previous?.request.identity ?? crypto.randomUUID(),
      event_time: previous?.request.event_time ?? (intake ? when(intake) : now), recorded_at: now,
      revision: previous ? previous.request.revision + 1 : 1, predecessor: previous?.id ?? null,
      correction_reason: previous ? "portion-correction" : null, reviewed: false, record_measurement_provenance: true,
      components: lines.map(line => ({ food_revision: line.food, reference_revision: line.reference,
        grams: line.grams, measured_at: line.measuredAt ?? now, source: line.measurementSource.trim() })),
    };
    void run(async (session, signal) => {
      const result = await milestoneD(session, session.bearer, signal).previewMeal(body);
      if (!signal.aborted) setMeal({ request: body, totals: result, key: crypto.randomUUID() });
    });
  }

  function selectMealCorrection(row: HistoryRow) {
    if (!row.mealIdentity || !row.weighing) return;
    setMeal(undefined);
    setCorrecting({ id: row.id, request: {
      identity: row.mealIdentity, revision: row.revision, predecessor: null,
      event_time: row.measuredAt, recorded_at: row.recordedAt,
      correction_reason: null, reviewed: true, components: row.weighing,
    } });
    setLines(row.weighing.map(part => ({ food: part.food_revision, reference: part.reference_revision,
      grams: part.grams, measurementSource: part.source, measuredAt: part.measured_at })));
  }

  const foods = latest(catalogue.food).filter(row => row.payload.review === "approved");
  const shownFoods = foods.filter(row =>
    [row.payload.name, ...(Array.isArray(row.payload.aliases) ? row.payload.aliases : [])]
      .some(label => String(label).toLowerCase().includes(search.trim().toLowerCase())));
  const references = latest(catalogue.reference).filter(row => row.payload.review === "approved");
  const nav = [
    { href: "overview", name: "Overview" },
    { href: "daily", name: "Daily summary" },
    { href: "timeline", name: "Canonical timeline" },
    { href: "glucose", name: "Glucose & import" },
    { href: "meals", name: "Food & meals" },
    { href: "delivery", name: "Insulin history" },
    { href: "context", name: "Context & settings" },
    ...(enableMealMemory ? [{ href: "memory", name: "Personal Metabolic Intelligence" }] : []),
    ...(enableForecastResearch ? [{ href: "forecast", name: "Forecast research" }] : []),
    ...(enablePersonalization ? [{ href: "journal", name: "Personalization" }] : []),
    ...(enableEvidenceReport ? [{ href: "report", name: "Research report" }] : []),
    { href: "session", name: "Study & privacy" },
  ];

  function filterHistory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void run(async (session, signal) => {
      const cutoff = new Date();
      const start = new Date(get(form, "from") + "T00:00");
      const through = new Date(get(form, "through") + "T23:59:59.999");
      if (through.getTime() - start.getTime() > (7 * 24 + 1) * 3_600_000)
        throw new Error("Choose a valid historical date range.");
      const window = { start, end: new Date(Math.min(through.getTime(), cutoff.getTime())) };
      const loaded = await loadMetabolicHistory(session, signal, cutoff, window);
      if (!signal.aborted) {
        historyWindow.current = window;
        setHistory(loaded);
      }
    });
  }
  async function loadMetabolicHistory(session: Access, signal: AbortSignal, cutoff: Date, range?: HistoryWindow) {
    const api = milestoneD(session, session.bearer, signal);
    const [canonical, delivery, context, product] = await Promise.all([
      loadScopedHistory(session, session.bearer, cutoff, signal, range),
      api.records("delivery"), api.records("context"), api.records("product"),
    ]);
    if (!signal.aborted) {
      setCatalogue(current => ({ ...current, delivery: delivery.records, context: context.records, product: product.records }));
      setExtensionLimited(delivery.truncated || context.truncated);
    }
    return canonical;
  }

  function selectHistory(range?: HistoryWindow) {
    void run(async (session, signal) => {
      const loaded = await loadMetabolicHistory(session, signal, new Date(), range);
      if (!signal.aborted) {
        historyWindow.current = range;
        setHistory(loaded);
      }
    });
  }

  function selectDay(date: string, zone: string, range: HistoryWindow) {
    void run(async (session, signal) => {
      const cutoff = new Date();
      const window = { start: range.start, end: new Date(Math.min(+cutoff, +range.end)) };
      const loaded = await loadMetabolicHistory(session, signal, cutoff, window);
      if (!signal.aborted) setDaily({ date, zone, window: range, history: loaded, inProgress: +range.end > +cutoff });
    });
  }

  const products = new Map(catalogue.product.map(row => [row.id, row]));
  const canonical = history?.rows.map(historyEvent) ?? [];
  const extensionLog = [...catalogue.delivery, ...catalogue.context].map(row => revisionEvent(row, products));
  const extensionLatest = [...latest(catalogue.delivery), ...latest(catalogue.context)]
    .map(row => revisionEvent(row, products));
  const combined = [...canonical, ...extensionLog].sort((a, b) => a.eventTime - b.eventTime || a.id.localeCompare(b.id));
  const related = new Map([...extensionLog, ...canonical.filter(event =>
    event.row?.kind === "insulin" || event.row?.kind === "activity")].map(event => [event.id, event]));
  const selectedMemoryMeal = history?.rows.find(row => row.kind === "meal" && row.id === memoryAnchor);

  return <div className="space-y-4">
    <section id="session" className="academic-panel space-y-3">
      <div>
        <h2>Study access</h2>
        <p className="academic-caption">Use an issued local synthetic-study credential. Changing scope clears the previous records from this view.</p>
      </div>
      <form onSubmit={connect} className="academic-form grid items-end gap-3 sm:grid-cols-3">
        <label>Study UUID<input className={field} name="study" required /></label>
        <label>Patient UUID<input className={field} name="patient" required /></label>
        <label>Session credential<input className={field} name="bearer" type="password" autoComplete="off" required /></label>
        <button className={button}>Open authorized workspace</button>
        <button type="button" onClick={reset} className="text-left text-teal-800 underline">Disconnect and clear</button>
      </form>
      {history && scopeLabel && <details>
        <summary className="text-sm font-semibold">Current scope and consent</summary>
        <p className="academic-caption break-all">Study {scopeLabel.study} · patient {scopeLabel.patient}</p>
        <p className="academic-caption">Access and consent verified at {scopeLabel.checkedAt}. Each protected request rechecks access. Consent changes use the study’s provisioning process.</p>
        <button type="button" className="mt-1 text-sm underline" disabled={busy} onClick={() => void run(refresh)}>Recheck access</button>
      </details>}
    </section>
    {error && <p role="alert" className="academic-alert">{error}</p>}
    {busy && <p role="status" className="academic-status">Working with the authorized API…</p>}
    {status && <p role="status" className="academic-status">{status}</p>}
    {history && <div className="academic-grid">
      <nav className="academic-nav academic-panel" aria-label="Research sections">
        <span className="academic-nav-label">Workspace</span>
        {nav.map(section => <a href={`#${section.href}`} key={section.href}>{section.name}</a>)}
      </nav>
      <fieldset disabled={busy} className="academic-form grid min-w-0 gap-4">
      <AcademicDashboard history={history} deliveries={latest(catalogue.delivery)} context={latest(catalogue.context)}
        forecast={enableForecastResearch ? (forecast?.status === "forecast" ? "Experimental result loaded" :
          forecast?.status === "abstained" ? "Abstained" : "Awaiting capture") : "Disabled"}
        candidate={enablePersonalization ? candidateHistory.at(-1)?.candidate.state.replaceAll("_", " ") ?? "No journal selected" : "Disabled"} />
      <DailyMetabolicSummary selection={daily} events={[...(daily?.history.rows.map(historyEvent) ?? []), ...extensionLatest]}
        extensionsTruncated={extensionLimited} onDay={selectDay}/>
      <MetabolicTimeline events={[...canonical, ...extensionLatest]} auditRows={combined} window={history.window}
        truncated={history.truncated || extensionLimited} onWindow={selectHistory}/>
      <section id="glucose" className="academic-panel space-y-3">
        <h2>Glucose history and import</h2>
        <form onSubmit={filterHistory} className="flex flex-wrap items-end gap-3">
          <label>From date<input type="date" name="from" className={field} required /></label>
          <label>Through date<input type="date" name="through" className={field} required /></label>
          <button className={button}>Load date range</button>
          <button type="button" className="text-sm underline" onClick={() => {
            historyWindow.current = undefined;
            void run(refresh);
          }}>Clear date filter</button>
        </form>
        <p className="academic-caption">Date ranges use your local calendar and are limited to seven days. Each view is bounded by the page limit.</p>
        {history.truncated && <p className="academic-caption">History is incomplete at the current page limit. Choose a narrower date range.</p>}
        <details>
          <summary className="text-sm font-semibold">Measurement details</summary>
          <ul className="academic-list">{history.rows.filter(row => row.kind === "cgm").slice(-30).reverse().map(row => <li key={row.id}>
            {row.measuredAt} · {row.label} · {row.quality} · {row.sourceRef ?? row.source}{row.sourceVersion ? ` v${row.sourceVersion}` : ""} · recorded {row.recordedAt}
          </li>)}</ul>
        </details>
        <p className="academic-caption">These formats support authored synthetic files. Actual Abbott export compatibility is still being evaluated.</p>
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
          <p aria-live="polite" className="academic-caption">{(["accepted", "duplicate", "conflict", "quarantined"] as const).map(state =>
            `${importPreview.rows.filter(row => row.status === state).length} ${state}`).join(" · ")} · {selected.length} selected</p>
          <ul className="academic-list">{importPreview.rows.map(row => <li key={row.row}>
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
      {enablePersonalization && <section id="journal" className="academic-panel space-y-3">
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
          <label>Frozen baseline manifest<input className={field} name="baseline" required key={paired?.baseline_manifest} defaultValue={paired?.baseline_manifest} /></label>
          <label>Candidate manifest<input className={field} name="candidate" required key={paired?.candidate_manifest} defaultValue={paired?.candidate_manifest} /></label>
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
          <label>Candidate identity<input className={field} name="candidate-id" required key={candidateHistory.at(-1)?.candidate.identity} defaultValue={candidateHistory.at(-1)?.candidate.identity} /></label>
          <button className={button}>Read candidate history</button>
        </form>
        <JournalActions run={run} current={candidateHistory.at(-1)} onPair={setPaired}
          onRevision={revision => setCandidateHistory(rows => [...rows, revision])} />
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
        <details className="academic-caption">
          <summary className="font-semibold">Archived synthetic lifecycle</summary>
          <p>The historical demonstration recorded 24 scheduled observations and four matched outcomes. Its recorded journal reached evaluation, approval, synthetic activation, reproduction monitoring and rollback.</p>
          <p>Archived scenario <code>1078a604-826f-448f-b6a3-333a27a9ff86</code> · commit <code>3d35dfc9f4a3a128b0147640f90d2d83b50a629d</code>. The archive scored one authored synthetic scenario. Monitoring verified reproduction, and later independent outcome metrics remain unavailable.</p>
          <a className="underline" href="https://github.com/prasanna-dev-codes/t1d-ai-management/blob/d5e7d61a9e69fba62e6f0984acd9218b872ab9fe/docs/cycle2-terminal-qualification.md">Read archived qualification and limits</a>
        </details>
      </section>}
      {enableEvidenceReport && <section id="report" className="academic-panel space-y-3">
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
          <button className={button} type="button" onClick={() => void run(async (session, signal) => {
            const authorized = await milestoneD(session, session.bearer, signal).evidenceReport();
            if (signal.aborted) return;
            setEvidenceReport(authorized);
            const url = URL.createObjectURL(new Blob([JSON.stringify(authorized, null, 2)], { type: "application/json" }));
            const link = document.createElement("a");
            link.href = url; link.download = `synthetic-research-${authorized.id}.json`; link.click();
            window.setTimeout(() => URL.revokeObjectURL(url), 0);
          })}>Download current authorized report</button>
          <ul>
            <li>Observed glucose measurements: {evidenceReport.observed_cgm_count}</li>
            <li>Confirmed meals: {evidenceReport.confirmed_meal_count}</li>
            <li>Meals with weighing provenance: {evidenceReport.weighed_meal_count}</li>
            <li>Actual delivery records with bound sources: {evidenceReport.actual_delivery_count}</li>
            <li>Insulin intent records: {evidenceReport.insulin_intent_count}</li>
            <li>Bound context records: {evidenceReport.context_count}</li>
          </ul>
          <p className="academic-caption">Related research evidence
            {enableMealMemory && <> · <a className="underline" href="#memory">Memory snapshots</a></>}
            {enableForecastResearch && <> · <a className="underline" href="#forecast">Forecast manifests</a></>}
            {enablePersonalization && <> · <a className="underline" href="#journal">Journal revisions</a></>}
          </p>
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
            {evidenceReport.limitations.map(reason => <p key={reason}>{reason.replaceAll("_", " ")}</p>)}
            {evidenceReport.feature_eligibility && <ul className="academic-list">{evidenceReport.feature_eligibility.items
              .filter(item => item.status !== "eligible").map((item, index) => <li key={`${item.feature}-${index}`}>
                {item.feature.replaceAll("_", " ")} · {item.status.replaceAll("_", " ")}
                {item.reason && <> · {item.reason.replaceAll("_", " ")}</>}
              </li>)}</ul>}
          </details>
        </>}
      </section>}
      {enableForecastResearch && <section id="forecast" className="academic-panel space-y-3">
        <h2 className="text-xl font-semibold">Synthetic forecast research</h2>
        <p>Experimental predictions for disposable synthetic records.</p>
        <label>Forecast profile<select value={forecastProfile} onChange={event => setForecastProfile(event.target.value)}>
          <option value="persistence-v1">Frozen persistence baseline</option>
          <option value="linear-v1">Synthetic linear fixture</option>
          <option value="ridge-v1">Synthetic ridge fixture</option>
        </select></label>
        <button type="button" className={button} onClick={() => {
          setForecast(undefined); setForecastEvidence(undefined);
          void run(async (session, signal) => {
            const result = await milestoneD(session, session.bearer, signal).forecast(undefined, forecastProfile);
            if (!signal.aborted) setForecast(result);
          });
        }}>Capture synthetic forecast</button>
        <form className="flex flex-wrap items-end gap-2" onSubmit={event => {
          event.preventDefault();
          const id = get(new FormData(event.currentTarget), "forecast-id").trim();
          void run(async (session, signal) => {
            const result = await milestoneD(session, session.bearer, signal).forecast(id);
            if (!signal.aborted) { setForecastEvidence(undefined); setForecast(result); }
          });
        }}>
          <label>Saved forecast manifest<input name="forecast-id" className={field} required /></label>
          <button className={button}>Open saved forecast</button>
        </form>
        {forecast?.status === "abstained" && <ForecastAbstention reason={forecast.reason}/>}
        {forecast?.status === "forecast" && <div className="space-y-2">
          <ExplainableForecast result={forecast} evidence={forecastEvidence} current={history.rows}/>
          <button type="button" className={button} onClick={() => {
            const identity = forecast.manifest_id;
            if (!identity) return;
            setForecast(undefined); setForecastEvidence(undefined);
            void run(async (session, signal) => {
              const result = await milestoneD(session, session.bearer, signal).forecast(identity);
              if (!signal.aborted) setForecast(result);
            });
          }}>Replay synthetic forecast</button>
          <button type="button" className={button} onClick={() => {
            const identity = forecast.manifest_id;
            if (!identity) return;
            setForecastEvidence(undefined);
            void run(async (session, signal) => {
              const evidence = await milestoneD(session, session.bearer, signal).exportEvidence(identity);
              if (!signal.aborted) setForecastEvidence(evidence);
            });
          }}>Export synthetic forecast evidence</button>
          {forecastEvidence && <div className="academic-caption space-y-1">
            <p className="break-all">Evidence exported · artifact reproduction verified · {forecastEvidence.stored_manifest_sha256}</p>
            <p>Profile {forecastEvidence.forecast.inputs.model_profile} · input cutoff {forecastEvidence.forecast.inputs.cutoff}</p>
            <p>Latest input measured at {forecastEvidence.forecast.inputs.readings.at(-1)?.event_time ?? "unavailable"}</p>
            <p>Expires {forecastEvidence.forecast.inputs.expires_at} · independent observed outcomes pending</p>
            <details><summary>Exact input revisions</summary>
              <ul className="academic-list">{forecastEvidence.forecast.inputs.readings.map(reading => {
                const source = forecastEvidence.forecast.sources.find(item => item.revision_id === reading.id);
                return <li key={reading.id} className="break-all">
                  {reading.value ?? "Unavailable"} {reading.unit} · measured {reading.event_time} · available {reading.available_at}
                  <p>{source ? `${source.source_ref} v${source.source_version}` : "Source unavailable"} · {reading.id}</p>
                </li>;
              })}</ul>
            </details>
          </div>}
        </div>}
      </section>}
      <section id="meals" className="academic-panel space-y-3">
        <h2 className="text-xl font-semibold">Measured meal</h2>
        {!enableMealVision && <p className="academic-caption">Food recognition is unavailable in this session. Select an approved food manually.</p>}
        {visionSession && <VisionTester candidate session={visionSession} onMealReview={query => {
          setSearch(query);
        }} />}
        <details>
          <summary className="font-semibold">Confirmed meal history</summary>
          <ul className="academic-list">{history.rows.filter(row => row.kind === "meal").slice(-10).reverse().map(row => <li key={row.id}>
            {row.measuredAt} · r{row.revision} · {row.components?.join(", ") || row.label}
            {row.carbohydrates != null && <> · {row.carbohydrates} g carbohydrate</>}
            {row.weighing && row.mealIdentity && <button type="button" className="ml-2 underline" onClick={() => selectMealCorrection(row)}>Load measured correction</button>}
          </li>)}</ul>
        </details>
        {correcting && <p className="academic-caption">Correcting meal revision {correcting.request.revision}. Intake time remains {correcting.request.event_time}.
          {" "}<button type="button" className="underline" onClick={() => { setCorrecting(undefined); setMeal(undefined); setLines([emptyLine()]); }}>Discard meal correction</button></p>}
        <label>Search food identities<input className={field} value={search} onChange={event => setSearch(event.target.value)} /></label>
        <form onSubmit={event => { event.preventDefault(); previewMeal(event.currentTarget); }} className="space-y-3">
          <label>Intake time<input type="datetime-local" name="intake" className={field} disabled={!!correcting} /></label>
          {lines.map((line, index) => {
            const change = (update: Partial<Line>) => { setMeal(undefined); setLines(lines.map((row, id) => index === id ? { ...row, ...update } : row)); };
            return <div className="grid gap-2 sm:grid-cols-3" key={index}>
              <label>Food {index + 1}<select aria-label={`Food ${index + 1}`} className={field} required value={line.food}
                onChange={event => change({ food: event.target.value, reference: "", grams: "", measurementSource: "", portion: undefined, measuredAt: undefined })}><option value="">Select food</option>
                {foods.filter(row => row.id === line.food || shownFoods.some(value => value.id === row.id)).map(row => <option key={row.id} value={row.id}>{String(row.payload.name)} · r{row.revision}</option>)}
              </select></label>
              <label>Reference {index + 1}<select aria-label={`Reference ${index + 1}`} className={field} value={line.reference} required
                onChange={event => change({ reference: event.target.value })}><option value="">Select reference</option>
                {references.filter(row => row.payload.food_revision === line.food).map(row => <option key={row.id} value={row.id}>{String(row.payload.publisher)} · {String(row.payload.item)} · r{row.revision}</option>)}
              </select></label>
              <label>Grams {index + 1}<input aria-label={`Grams ${index + 1}`} className={field} required type="number" min="0.001" step="any" value={line.grams}
                onChange={event => change({ grams: event.target.value, measuredAt: undefined })} /></label>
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
          <button className={button}>{correcting ? "Review meal correction" : "Review nutrition"}</button>
          {recentMeal && <button type="button" className="ml-3 underline" onClick={event => {
            const form = event.currentTarget.form;
            if (form?.reportValidity()) previewMeal(form, true);
          }}>Review correction to last meal</button>}
        </form>
        {meal && <div className="space-y-2">
          <h3>Reviewed meal totals</h3>
          <ul className="academic-list">{meal.totals.totals.map(total => <li key={String(total.nutrient)}>
            {nutrientSummary(total)}
          </li>)}</ul>
          <details><summary>Component nutrition and source</summary>
            <ul className="academic-list">{meal.totals.components.map((part, index) => <li key={index}>
              {meal.request.components[index]?.grams} g measured · {part.map(nutrientSummary).join(" · ")}
            </li>)}</ul>
          </details>
          <button className={button} disabled={!meal.totals.complete} onClick={() => void run(async (session, signal) => {
            const receipt = await milestoneD(session, session.bearer, signal).confirmMeal({ ...meal.request, reviewed: true }, meal.key);
            await refresh(session, signal);
            if (!signal.aborted) { setRecentMeal({ request: meal.request, id: receipt.meal_ids[0] }); setMeal(undefined); setCorrecting(undefined); setStatus("Measured meal revision confirmed."); }
          })}>Confirm reviewed meal</button>
        </div>}
      </section>
      {enableMealMemory && <section id="memory" className="academic-panel space-y-3">
        <h2 className="text-xl font-semibold">Personal Metabolic Intelligence</h2>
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
            const result = await researchMemory(session, session.bearer, signal).capture(anchor, memoryProfile);
            if (!signal.aborted) setMemory(result);
          });
        }}>Capture for last confirmed meal</button>
        <label>Retrieval profile<select className={field} value={memoryProfile}
          onChange={event => setMemoryProfile(event.target.value as SnapshotCaptureRequest["retrieval_profile_version"])}>
          <option value="structured-v1">Structured</option><option value="vector-v1">Vector</option><option value="hybrid-v1">Hybrid graph and vector</option>
        </select></label>
        <p className="academic-caption">{rankingExplanations[memoryProfile]}.</p>
        <form className="flex flex-wrap items-end gap-2" onSubmit={event => {
          event.preventDefault();
          setMemory(undefined);
          const anchor = get(new FormData(event.currentTarget), "memory-anchor");
          void run(async (session, signal) => {
            const result = await researchMemory(session, session.bearer, signal).capture(anchor, memoryProfile);
            if (!signal.aborted) setMemory(result);
          });
        }}>
          <label>Confirmed meal anchor<select name="memory-anchor" className={field} required
            value={selectedMemoryMeal?.id ?? ""} onChange={event => {
              setMemoryAnchor(event.target.value); setMemory(undefined);
            }}>
            <option value="">Select from loaded meals</option>
            {history.rows.filter(row => row.kind === "meal").slice().reverse().map(row =>
              <option value={row.id} key={row.id}>{row.measuredAt} · {row.components?.join(", ") || row.label}</option>
            )}
          </select></label>
          <button className={button}>Retrieve similar meals</button>
        </form>
        {selectedMemoryMeal && <p>Confirmed nutrition · {mealNutrients(selectedMemoryMeal).join(" · ")}</p>}
        <form className="flex flex-wrap items-end gap-2" onSubmit={event => {
          event.preventDefault();
          const identity = get(new FormData(event.currentTarget), "memory-snapshot").trim();
          setMemory(undefined);
          void run(async (session, signal) => {
            const result = await researchMemory(session, session.bearer, signal).replay(identity);
            if (!signal.aborted) setMemory(result);
          });
        }}>
          <label>Saved memory snapshot<input name="memory-snapshot" className={field} required /></label>
          <button className={button}>Open saved memory evidence</button>
        </form>
        <p className="academic-caption">Results use bounded historical response windows and up to five matched episodes.</p>
        {memory && <div className="space-y-2">
          <MealComparison key={memory.snapshot_id} snapshot={memory} rows={history.rows} related={related}/>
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
      <DeliveryRecords rows={catalogue.delivery} products={catalogue.product}
        onSave={(body, done) => void run(async (session, signal) => {
          await milestoneD(session, session.bearer, signal).save("delivery", body, crypto.randomUUID());
          await refresh(session, signal);
          if (!signal.aborted) { done(); setStatus("Insulin history revision recorded."); }
        })} />
      <ContextRecords rows={catalogue.context} profiles={catalogue.profile}
        onResolve={(name, done) => void run(async (session, signal) => {
          const setting = await milestoneD(session, session.bearer, signal).resolveSetting(name, new Date().toISOString());
          if (!signal.aborted) done(setting);
        })}
        onSave={(body, done) => void run(async (session, signal) => {
          await milestoneD(session, session.bearer, signal).save("context", body, crypto.randomUUID());
          await refresh(session, signal);
          if (!signal.aborted) { done(); setStatus("Context revision recorded."); }
        })} />
    </fieldset></div>}
  </div>;
}
