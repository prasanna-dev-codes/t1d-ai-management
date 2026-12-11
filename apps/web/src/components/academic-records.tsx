import { useState, type FormEvent } from "react";
import type { ContextInput, DeliveryInput, SettingResolution, StoredRevision } from "@t1d/shared-contracts";

const field = "block w-full rounded border border-slate-400 p-2";
const button = "rounded bg-teal-800 px-3 py-2 text-white disabled:opacity-40";
const get = (form: FormData, name: string) => String(form.get(name) ?? "").trim();
const travel = (value: string) => value ? new Date(value).toISOString() : new Date().toISOString();
const val = (row: StoredRevision | undefined, key: string) => String(row?.payload[key] ?? "");
function local(value: string) {
  const date = new Date(value);
  return Number.isFinite(date.getTime())
    ? new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16) : "";
}

function selectedTime(value: string, original: string) {
  return original && value === local(original) ? original : travel(value);
}

export function latest(rows: StoredRevision[]) {
  return rows.filter(row => !rows.some(other => other.identity === row.identity && other.revision > row.revision));
}

export function DeliveryRecords({ rows, products, onSave }: {
  rows: StoredRevision[]; products: StoredRevision[];
  onSave: (body: DeliveryInput, done: () => void) => void;
}) {
  const [editing, setEditing] = useState<StoredRevision>();
  const current = latest(rows).reverse();
  const cancelled = new Set(rows.filter(row => row.payload.event_kind === "cancelled").map(row => row.payload.plan_revision));
  const approved = latest(products).filter(row => row.payload.review === "approved");
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const quantity = get(data, "quantity");
    const kind = (editing ? val(editing, "event_kind") : get(data, "kind")) as DeliveryInput["event_kind"];
    onSave({
      identity: editing?.identity ?? crypto.randomUUID(), predecessor: editing?.id ?? null,
      event_kind: kind, product_revision: get(data, "product"), event_time: selectedTime(get(data, "when"), val(editing, "event_time")),
      end_at: null, quantity: quantity || null, unit: quantity ? "U" : null,
      missing_reason: quantity ? null : get(data, "missing") === "unknown" ? "unknown" : "not_reported",
      plan_revision: null, source: val(editing, "source") || "synthetic:self-report",
      source_version: val(editing, "source_version") || null,
    }, () => setEditing(undefined));
  }
  return <section id="delivery" className="academic-panel space-y-3">
    <h2>Insulin event history</h2>
    <p className="academic-caption">Record a historical self-report or plan. Recorded amounts are not treatment suggestions.</p>
    <form key={editing?.id ?? "new"} onSubmit={save} className="grid gap-3 sm:grid-cols-3">
      <label>Verified product<select aria-label="Verified product" required name="product" className={field} defaultValue={val(editing, "product_revision")}>
        <option value="">Select product</option>
        {approved.map(row => <option key={row.id} value={row.id}>{String(row.payload.brand)} · r{row.revision}</option>)}
      </select></label>
      <label>Event kind<select aria-label="Event kind" name="kind" className={field} disabled={!!editing} defaultValue={val(editing, "event_kind") || "reported_actual"}>
        <option value="reported_actual">Reported actual</option><option value="planned">Planned</option>
      </select></label>
      <label>Event time<input type="datetime-local" name="when" className={field} defaultValue={local(val(editing, "event_time"))} /></label>
      <label>Quantity, U (optional)<input type="number" name="quantity" min="0" step="any" className={field} defaultValue={val(editing, "quantity")} /></label>
      <label>If quantity is blank<select name="missing" className={field} defaultValue={val(editing, "missing_reason") || "not_reported"}>
        <option value="not_reported">Not reported</option><option value="unknown">Unknown</option>
      </select></label>
      <button className={button}>{editing ? "Save delivery correction" : "Record event"}</button>
      {editing && <button type="button" className="text-left underline" onClick={() => setEditing(undefined)}>Discard correction</button>}
    </form>
    {current.length === 0 && <p className="academic-caption">No insulin history has been recorded.</p>}
    <ul className="academic-list">{current.map(row => {
      const kind = val(row, "event_kind"), isPlan = kind === "planned", cancelledPlan = cancelled.has(row.id);
      const product = products.find(item => item.id === row.payload.product_revision);
      return <li key={row.id}>
        <p><strong>{kind.replaceAll("_", " ")}</strong> · revision {row.revision}{cancelledPlan ? " · cancelled" : ""} · {val(row, "event_time")}</p>
        <p>{product ? `${product.payload.brand} · ${product.payload.formulation} · ${product.payload.presentation}` : "Product metadata unavailable"} ·
          {" "}{row.payload.quantity == null ? `Quantity ${val(row, "missing_reason").replaceAll("_", " ") || "unavailable"}` : `${row.payload.quantity} ${row.payload.unit}`}
          {" "}· {val(row, "source")}{row.payload.source_version ? ` v${row.payload.source_version}` : ""}</p>
        {(kind === "reported_actual" || (isPlan && !cancelledPlan)) && <button type="button" className="mr-3 underline" onClick={() => setEditing(row)}>Correct delivery record</button>}
        {isPlan && !cancelledPlan && <button type="button" className="underline" onClick={() => onSave({
          identity: crypto.randomUUID(), predecessor: null, event_kind: "cancelled",
          product_revision: val(row, "product_revision"), event_time: travel(""), end_at: null,
          quantity: null, unit: null, missing_reason: "not_reported", source: "synthetic:self-report",
          plan_revision: row.id,
        }, () => setEditing(undefined))}>Cancel plan · {val(row, "event_time")}</button>}
      </li>;
    })}</ul>
  </section>;
}

const contextKinds = ["activity", "sleep", "stress", "routine", "weight", "illness"] as const;

export function ContextRecords({ rows, profiles, onSave, onResolve }: {
  rows: StoredRevision[]; profiles: StoredRevision[];
  onSave: (body: ContextInput, done: () => void) => void;
  onResolve: (name: string, done: (resolution: SettingResolution) => void) => void;
}) {
  const [resolved, setResolved] = useState<{ name: string; value: SettingResolution }>();
  const [editing, setEditing] = useState<StoredRevision>();
  const [kind, setKind] = useState<ContextInput["context_kind"]>("activity");
  const current = latest(rows).reverse();
  const interval = kind === "activity" || kind === "sleep";
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const end = get(data, "end"), value = get(data, "value");
    onSave({
      identity: editing?.identity ?? crypto.randomUUID(), predecessor: editing?.id ?? null,
      context_kind: kind, started_at: selectedTime(get(data, "start"), val(editing, "started_at")),
      ended_at: end ? selectedTime(end, val(editing, "ended_at")) : null,
      completion: end ? "complete" : interval ? "partial" : "instant",
      value: value || null, unit_or_scale: value ? kind === "weight" ? "kg" : get(data, "scale") : null,
      source: val(editing, "source") || "synthetic:self-report",
      source_version: val(editing, "source_version") || null,
      source_recorded_at: null, missing_reason: value ? null : "not_reported",
    }, () => setEditing(undefined));
  }
  return <section id="context" className="academic-panel space-y-3">
    <h2>Profile and context</h2>
    <details open>
      <summary className="font-semibold">Versioned clinical profiles</summary>
      {profiles.length ? <ul className="academic-list">{profiles.map(row => <li key={row.id}>
        Revision {row.revision} · {String(row.payload.status)} · {String(row.payload.evidence)}
        {row.payload.unavailable_reason ? ` · ${String(row.payload.unavailable_reason).replaceAll("_", " ")}` : ""}
      </li>)}</ul> : <p>No clinical profile is available.</p>}
    </details>
    <form className="flex flex-wrap items-end gap-2" onSubmit={event => {
      event.preventDefault();
      const name = get(new FormData(event.currentTarget), "setting");
      if (!name) return;
      onResolve(name, value => setResolved({ name, value }));
    }}>
      <label>Reviewed setting key<input name="setting" required maxLength={128} className={field} /></label>
      <button className={button}>Check setting availability</button>
    </form>
    {resolved && <p className="academic-status">{resolved.name} · {resolved.value.status === "available"
      ? `${resolved.value.value} ${resolved.value.unit} · approved revision ${resolved.value.revision_id}`
      : `Unavailable · ${resolved.value.reason?.replaceAll("_", " ") ?? "no evidence"}`}</p>}
    <form key={editing?.id ?? "new"} onSubmit={save} className="grid gap-3 sm:grid-cols-3">
      <label>Context kind<select aria-label="Context kind" name="kind" className={field} value={kind} disabled={!!editing}
        onChange={event => setKind(event.target.value as ContextInput["context_kind"])}>
        {contextKinds.map(item => <option value={item} key={item}>{item[0].toUpperCase() + item.slice(1)}</option>)}
      </select></label>
      <label>Started<input type="datetime-local" name="start" required className={field} defaultValue={local(val(editing, "started_at"))} /></label>
      {(interval || val(editing, "ended_at")) && <label>Ended (optional)<input type="datetime-local" name="end" className={field} defaultValue={local(val(editing, "ended_at"))} /></label>}
      <label>{kind === "weight" ? "Weight (kg)" : "Reported value (optional)"}<input type="number" name="value" min={kind === "weight" ? "0.001" : "0"} step="any" required={kind === "weight"} className={field} defaultValue={val(editing, "value")} /></label>
      {kind !== "weight" && <label>Unit or named scale for a value<input name="scale" className={field} defaultValue={val(editing, "unit_or_scale")} placeholder="e.g. study-scale-v1" /></label>}
      <button className={button}>{editing ? "Save context correction" : "Record context"}</button>
      {editing && <button type="button" className="text-left underline" onClick={() => setEditing(undefined)}>Discard correction</button>}
    </form>
    {current.length === 0 && <p className="academic-caption">No contextual observations have been recorded.</p>}
    <ul className="academic-list">{current.map(row => {
      const start = val(row, "started_at"), end = val(row, "ended_at");
      const duration = (Date.parse(end) - Date.parse(start)) / 60_000;
      return <li key={row.id}>
        <p><strong>{val(row, "context_kind")}</strong> · revision {row.revision} · {start} · {val(row, "completion")}
          {Number.isFinite(duration) && duration > 0 ? ` · ${duration.toFixed(0)} min` : ""}</p>
        <p>{row.payload.value == null ? "Value unavailable" : `${row.payload.value} ${val(row, "unit_or_scale")}`} · {val(row, "source")}</p>
        <button type="button" className="underline" onClick={() => {
          setKind(val(row, "context_kind") as ContextInput["context_kind"]);
          setEditing(row);
        }}>Correct context record</button>
      </li>;
    })}</ul>
  </section>;
}
