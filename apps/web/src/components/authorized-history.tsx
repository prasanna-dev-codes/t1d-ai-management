"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { loadScopedHistory, type ScopedHistory } from "@/lib/research-history";

const field = "mt-1 block w-full max-w-md rounded-md border border-slate-400 px-3 py-2";

export function AuthorizedHistory() {
  const request = useRef<AbortController | null>(null);
  const token = useRef<HTMLInputElement>(null);
  const [history, setHistory] = useState<ScopedHistory>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  useEffect(() => () => request.current?.abort(), []);

  function clear() {
    request.current?.abort();
    setHistory(undefined);
    setError("");
    setLoading(false);
  }
  async function load(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const bearer = token.current?.value.trim() ?? "";
    if (token.current) token.current.value = "";
    clear();
    const active = new AbortController();
    request.current = active;
    setLoading(true);
    try {
      const page = await loadScopedHistory({
        study: String(fields.get("study") ?? ""), patient: String(fields.get("patient") ?? ""),
      }, bearer, new Date(), active.signal);
      if (!active.signal.aborted) setHistory(page);
    } catch (failure) {
      if (!active.signal.aborted) {
        const known = [
          "Authorization is required for this scope.", "The requested scope is unavailable.",
          "Authorized history is temporarily unavailable.", "Enter valid scope and authorization.",
        ];
        const message = failure instanceof Error ? failure.message : "";
        setError(known.includes(message) ? message : "Unable to load authorized history.");
      }
    } finally {
      if (!active.signal.aborted) setLoading(false);
    }
  }

  return <section className="mt-6">
    <form className="space-y-3" onSubmit={load}>
      <label className="block">Study UUID<input className={field} name="study" autoComplete="off" required onChange={clear} /></label>
      <label className="block">Patient UUID<input className={field} name="patient" autoComplete="off" required onChange={clear} /></label>
      <label className="block">Session bearer credential<input className={field} type="password" ref={token} autoComplete="off" required /></label>
      <button type="submit" className="rounded-md bg-teal-800 px-4 py-2 text-white">Load authorized history</button>
      <button type="button" className="ml-4 text-teal-900 underline" onClick={() => { if (token.current) token.current.value = ""; clear(); }}>Clear history</button>
    </form>
    {loading && <p role="status" className="mt-4">Loading authorized history…</p>}
    {error && <p role="alert" className="mt-4 text-red-800">{error}</p>}
    {history && <section className="mt-6 space-y-3" aria-label="Canonical history">
      <h2 className="text-xl font-semibold">Recorded history</h2>
      {history.truncated && <p>Some streams have more records. This view shows the first page of each stream.</p>}
      {history.rows.length === 0 && <p>No eligible history in this view.</p>}
      <ol className="divide-y divide-slate-200">{history.rows.map(row => <li key={row.id} className="py-3">
        <p className="font-medium">{row.label}</p>
        <p className="text-sm text-slate-600">Occurred <time dateTime={row.measuredAt}>{row.measuredAt}</time> · Recorded {row.recordedAt} · Revision {row.revision} · {row.source}{row.quality === "warning" && " · Quality warning"}</p>
      </li>)}</ol>
    </section>}
  </section>;
}
