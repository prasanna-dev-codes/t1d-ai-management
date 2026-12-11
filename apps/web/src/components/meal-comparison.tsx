"use client";

import { useState } from "react";
import type { SnapshotRetrievalResult } from "@t1d/shared-contracts";
import { episodeTrace, gapMinutes, mealNutrients, responseMinutes, splitTrace, type TimelineEvent } from "@/lib/metabolic-view";
import type { HistoryRow } from "@/lib/research-history";
import { GlucosePlot, seriesColors, Trace } from "./metabolic-chart";

export const rankingExplanations = {
  "structured-v1": "100% nutrient similarity",
  "vector-v1": "50% nutrient similarity + 50% deterministic food-identity vector similarity",
  "hybrid-v1": "50% nutrient similarity + 30% deterministic food-identity vector similarity + 20% exact food graph overlap",
} as const;
const number = (value: number) => value.toFixed(1);
const score = (value: number) => value.toFixed(3);
const text = (value: string) => value.toLowerCase().replaceAll("_", " ");

export function MealComparison({ snapshot, rows, related }: {
  snapshot: SnapshotRetrievalResult; rows: HistoryRow[]; related: ReadonlyMap<string, TimelineEvent>;
}) {
  const result = snapshot.result;
  const [chosen, setChosen] = useState(result.episodes.slice(0, 2).map(episode => episode.episode_id));
  const exactMeals = new Map(rows.filter(row => row.kind === "meal").map(row => [row.id, row]));
  const anchor = exactMeals.get(snapshot.anchor_meal_revision_id);
  const areas = result.episodes.flatMap((episode, index) => chosen.includes(episode.episode_id)
    ? [{ points: episodeTrace(episode, rows), episode, rank: index + 1, color: seriesColors[index] }] : []);
  const plotted = areas.filter(area => area.points.length);
  const paired = areas.length === 2 ? areas.map(area => ({
    carbs: exactMeals.get(area.episode.anchor_meal_id)?.nutrition?.carbohydrate_g,
    change: area.episode.response.last - area.episode.response.first,
  })) : undefined;
  return <div className="space-y-3">
    <p>{snapshot.operation === "capture" ? "Captured snapshot" : "Replayed snapshot"} · {snapshot.snapshot_id}</p>
    <p className="academic-caption">Capture {snapshot.captured_at} · knowledge cutoff {result.input_cutoff} · expires {snapshot.expires_at}</p>
    <div className="rounded-lg border p-3">
      <h3 className="font-semibold">Confirmed anchor meal</h3>
      {anchor ? <>
        <p>{anchor.components?.join(", ") || anchor.label} · {new Date(anchor.measuredAt).toLocaleString()} · revision {anchor.revision}</p>
        <p>{mealNutrients(anchor).join(" · ")}</p>
      </> : <p>The exact anchor revision is unavailable in loaded history.</p>}
    </div>
    <p><strong>{result.retrieval_profile_version}</strong> · {rankingExplanations[result.retrieval_profile_version]}.</p>
    {result.embedding_version && <p className="academic-caption">Food identity uses local deterministic hashing · {result.embedding_version}.</p>}
    {result.status === "abstained" && <p role="status">No eligible historical meal evidence. {result.reason_codes.map(text).join(" · ")}</p>}
    {result.episodes.length > 0 && <section className="space-y-3" aria-label="Compare historical episodes">
      <h3 className="font-semibold">Historical response comparison</h3>
      <p className="academic-caption">Select up to three ranked episodes. Observations describe historical association.</p>
      {plotted.length > 0 && <GlucosePlot label="Pinned historical glucose observations by minutes since the meal"
        values={plotted.flatMap(area => area.points.map(point => point.y))}
        domain={[0, responseMinutes]} ticks={["Meal · 0 min", "30 min", "60 min", "90 min", "120 min"]}>
        {(x, y) => plotted.map(area => <Trace key={area.episode.episode_id}
          segments={splitTrace(area.points, gapMinutes)} x={x} y={y} color={area.color}/>)}
      </GlucosePlot>}
      {areas.length > 0 && <ul className="academic-list">{areas.map(({ rank, color, points, episode }) => <li key={episode.episode_id}>
        <strong style={{ color }}>Episode {rank}</strong> · {points.length
          ? `${points.length} exact pinned measurement times · mg/dL`
          : "Exact pinned observations unavailable in loaded history. Snapshot summary shown below."}
      </li>)}</ul>}
      {!areas.length && <p>Choose an episode to compare its observations.</p>}
      {paired && <p>Episode {areas[0].rank} changed by {number(paired[0].change)} mg/dL and episode {areas[1].rank} changed by {number(paired[1].change)} mg/dL between first and last observations.
        {paired[0].carbs !== undefined && paired[1].carbs !== undefined &&
          <> Recorded carbohydrate differed by {number(Math.abs(paired[0].carbs - paired[1].carbs))} g.</>}</p>}
      <ol className="space-y-3">{result.episodes.map((episode, index) => {
        const meal = exactMeals.get(episode.anchor_meal_id);
        const context = episode.source_revision_refs.flatMap(id => {
          const row = related.get(id);
          return row ? [row] : [];
        });
        const active = chosen.includes(episode.episode_id);
        const { response } = episode;
        return <li key={episode.episode_id} className="rounded-lg border p-3">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={active} disabled={!active && chosen.length >= 3} onChange={event => {
              setChosen(event.target.checked ? [...chosen, episode.episode_id] : chosen.filter(id => id !== episode.episode_id));
            }}/>
            <strong style={{ color: seriesColors[index] }}>Episode {index + 1} · {meal?.components?.join(", ") || "Confirmed historical meal"}</strong>
          </label>
          <p>{new Date(episode.event_time).toLocaleString()} · similarity {score(episode.score)}</p>
          <p className="academic-caption">Nutrients {score(episode.nutrient_similarity)}
            {episode.vector_similarity != null && <> · food identity {score(episode.vector_similarity)}</>}
            {episode.graph_similarity != null && <> · graph overlap {score(episode.graph_similarity)}</>}</p>
          <p>{meal ? mealNutrients(meal).join(" · ") : "Exact nutrition revision unavailable in loaded history."}</p>
          <p>Observed {number(response.first)} → {number(response.last)} mg/dL · range {number(response.minimum)}–{number(response.maximum)} mg/dL</p>
          <p className="academic-caption">{response.samples} measurements · {(100 * response.observed_span_fraction).toFixed(0)}% of the 120-minute window between first and last · largest gap {number(response.maximum_gap_minutes)} minutes</p>
          <p>{context.filter(item => item.category === "Delivery").length} pinned actual delivery records · {context.filter(item => ["Activity", "Sleep", "Other context"].includes(item.category)).length} pinned contextual records in view</p>
          <details className="mt-1">
            <summary>Evidence and source revisions</summary>
            <p>Retrieval reasons: {episode.evidence_reasons.join(", ") || "Unavailable"}</p>
            {episode.warnings.length > 0 && <p>Evidence limitations: {episode.warnings.map(text).join(" · ")}</p>}
            {context.length ? <ul className="academic-list">{context.map(item => <li key={item.id}>
              {item.title} · {new Date(item.eventTime).toLocaleString()} · {item.detail.join(" · ")} · r{item.revision} · {item.source}
            </li>)}</ul> : <p>Insulin and context details are unavailable in this view.</p>}
            <details><summary>Exact pinned revision IDs ({episode.source_revision_refs.length})</summary>
              <ul className="academic-list break-all">{episode.source_revision_refs.map(id => <li key={id}>{id}</li>)}</ul>
            </details>
          </details>
        </li>;
      })}</ol>
    </section>}
  </div>;
}
