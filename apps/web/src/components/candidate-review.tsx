"use client";
import { useState } from "react";
import taxonomy from "../../../../services/vision/taxonomy/food-taxonomy.v0.1.0.proposed.json";
import type { CandidateResult } from "@/lib/vision-candidate";

const catalogue = taxonomy.classes.map(row => ({ id: row.id, label: row.label }));
type Mode = "" | "single" | "none" | "mixed";

export function CandidateReview({ result, onMealReview }: {
  result: CandidateResult | null;
  onMealReview?: (query: string) => void;
}) {
  const [mode, setMode] = useState<Mode>("");
  const [food, setFood] = useState("");
  const [manual, setManual] = useState("");
  const [confirmed, setConfirmed] = useState("");
  const description = food ? catalogue.find(row => row.id === food)?.label : manual.trim();
  return <section className="mt-6 space-y-3" aria-label="Candidate food review">
    {result && <>
      <h3 className="font-semibold">Three single-dish hypotheses</h3>
      <p>These scores rank image-based food hypotheses. Unknown foods and mixed meals need human review.
        Nutrients come from the separately confirmed food and portion records.</p>
      {result.reason_codes.includes("LOW_CONFIDENCE") && <p role="status">Low confidence. Clarify the dish or enter it manually.</p>}
      <ol className="list-decimal space-y-1 pl-6">{result.candidates.map(row => <li key={row.output_index}>
        {row.label} · {(row.raw_confidence * 100).toFixed(1)}% raw score · {row.mapping_status === "unmapped" ? "No catalogue mapping" : row.mapping_status === "ambiguous" ? "Ambiguous mapping" : "Mapping pending review"}
      </li>)}</ol>
      <p className="break-all text-xs">Model {result.model.version} · preprocessing {result.model.preprocessing} · SHA-256 {result.model.artifact_sha256}</p>
    </>}
    <fieldset className="space-y-2"><legend className="font-semibold">What is in the photo?</legend>
      {([["single", "Single dish"], ["none", "None of these"], ["mixed", "Mixed meal"]] as const).map(([value, label]) =>
        <label key={value} className="block"><input type="radio" name="candidate-mode" checked={mode === value} onChange={() => {
          setMode(value); setFood(""); setManual(""); setConfirmed("");
        }} /> {label}</label>)}
    </fieldset>
    {mode === "single" && <label className="block">Select a food from the proposed catalogue
      <select className="block border" value={food} onChange={event => { setFood(event.target.value); setConfirmed(""); }}>
        <option value="">Enter a food manually</option>
        {catalogue.map(row => <option key={row.id} value={row.id}>{row.label}</option>)}
      </select>
    </label>}
    {mode && !food && <label className="block">{mode === "mixed" ? "Enter the foods you can identify" : "Enter food identity manually"}
      <input className="block w-full border" autoComplete="off" maxLength={160} value={manual} onChange={event => { setManual(event.target.value); setConfirmed(""); }} />
    </label>}
    <button type="button" className="rounded border px-3 py-2 disabled:opacity-40" disabled={!mode || !description} onClick={() => {
      if (!description) return;
      setConfirmed(description);
      onMealReview?.(mode === "mixed" ? "" : description);
    }}>{onMealReview ? "Use in meal review" : "Confirm local review"}</button>
    {confirmed && <p role="status">Review confirmed for this session only: {confirmed}. No meal or nutrition record was saved.</p>}
  </section>;
}
