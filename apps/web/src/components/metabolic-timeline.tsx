"use client";

import { useState } from "react";
import { categories, day, gapMinutes, glucosePoints, minute, splitTrace, within, type Category, type TimelineEvent } from "@/lib/metabolic-view";
import type { HistoryWindow } from "@/lib/research-history";
import { GlucosePlot, plot, seriesColors, Trace } from "./metabolic-chart";

const field = "w-full rounded border border-slate-400 p-2";
const button = "rounded border border-teal-700 px-3 py-2 text-teal-900";
const when = (time: number) => new Date(time).toLocaleString();
const laneLabels: Record<Category, string> = {
  Glucose: "Glucose", Meals: "Meal", Delivery: "Insulin", "Plans & corrections": "Plans",
  Activity: "Activity", Sleep: "Sleep", "Other context": "Context",
};

export function MetabolicTimeline({ events, auditRows, window, truncated, onWindow }: {
  events: TimelineEvent[]; auditRows: TimelineEvent[]; window?: HistoryWindow; truncated: boolean;
  onWindow: (range?: HistoryWindow) => void;
}) {
  const [shown, setShown] = useState<Category[]>(categories);
  const [pinned, setPinned] = useState<string>();
  const [visibleCount, setVisibleCount] = useState(24);
  const [validation, setValidation] = useState("");
  const visible = events.filter(event => shown.includes(event.category) && (!window || within(event, window)));
  const sorted = [...visible].sort((a, b) => a.start - b.start || a.id.localeCompare(b.id));
  const selected = sorted.find(event => event.id === pinned);
  const { points, breaks } = glucosePoints(sorted.flatMap(event => event.row ?? []));
  const segments = splitTrace(points, gapMinutes * minute, breaks);
  const start = window ? +window.start : (sorted[0]?.start ?? 0);
  const end = window ? +window.end : Math.max(...sorted.map(event => event.end ?? event.start), start);
  const lanes = categories.filter(category => category !== "Glucose" && shown.includes(category));
  const markers = sorted.filter(event => event.category !== "Glucose");
  const gapCount = Math.max(segments.length - 1, 0);
  function load(range?: HistoryWindow) {
    setValidation("");
    setPinned(undefined);
    setVisibleCount(24);
    onWindow(range);
  }
  return <section id="timeline" className="academic-panel space-y-3">
    <div>
      <h2>Canonical timeline</h2>
      <p className="academic-caption">Glucose and recorded events on the same local-time axis. Select an observation for its details and provenance.</p>
    </div>
    <div className="flex flex-wrap gap-2" aria-label="Timeline presets">
      {[["Recent six hours", day / 4], ["Last 24 hours", day], ["Last seven days", 7 * day]].map(([label, duration]) =>
        <button type="button" key={label} className={button} onClick={() => {
          const end = new Date();
          load({ start: new Date(+end - Number(duration)), end });
        }}>{label}</button>)}
      <button type="button" className={button} onClick={() => load()}>Latest authorized page</button>
    </div>
    <form className="flex flex-wrap items-end gap-2" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      const start = new Date(String(data.get("timeline-start"))), end = new Date(String(data.get("timeline-end")));
      if (!Number.isFinite(+start) || !Number.isFinite(+end) || +end <= +start || +end - +start > 7 * day || +end > Date.now()) {
        setValidation("Choose two local times in the past, at most seven days apart.");
        return;
      }
      load({ start, end });
    }}>
      <label>Start date and time<input type="datetime-local" required name="timeline-start" className={field}/></label>
      <label>End date and time<input type="datetime-local" required name="timeline-end" className={field}/></label>
      <button className={button}>Load custom range</button>
    </form>
    {validation && <p role="alert">{validation}</p>}
    <div className="flex flex-wrap gap-x-4 gap-y-2" aria-label="Timeline categories">
      {categories.map((category, index) => <label className="flex items-center gap-1.5" key={category}>
        <input type="checkbox" checked={shown.includes(category)} onChange={event => {
          setShown(event.target.checked ? [...shown, category] : shown.filter(value => value !== category));
        }}/><span style={{ color: seriesColors[index] }}>{category}</span>
      </label>)}
    </div>
    {truncated && <p className="academic-caption">The authorized record limit was reached. Narrow the range to inspect more detail.</p>}
    {sorted.length ? <>
      <GlucosePlot label="Unified metabolic timeline in local time, glucose in mg/dL" values={points.map(point => point.y)}
        domain={[start, end]} ticks={[when(start), when(start + (end - start) / 2), when(end)]}
        height={plot.bottom + 24 + 15 * lanes.length}>
        {(x, y) => <>
          <Trace segments={segments} x={x} y={y} color={seriesColors[0]} onSelect={setPinned}/>
          {lanes.map((category, index) => {
            const lane = plot.bottom + 10 + index * 15;
            const color = seriesColors[categories.indexOf(category)];
            return <g key={category}>
              <line x1={plot.left} x2={plot.right} y1={lane} y2={lane} stroke="#d8e4e8"/>
              <text x={plot.left - 7} y={lane + 3} fill={color} textAnchor="end" fontSize="9">{laneLabels[category]}</text>
              {markers.filter(event => event.category === category).map(event => <g key={event.id}
                className="cursor-pointer" onClick={() => setPinned(event.id)}>
                {event.end !== undefined && event.end > event.start && <line x1={x(Math.max(start, event.start))}
                  x2={x(Math.min(end, event.end))} y1={lane} y2={lane} stroke={color} strokeWidth="5" strokeOpacity="0.55"/>}
                <circle cx={x(Math.max(start, event.start))} cy={lane} r={selected?.id === event.id ? 6 : 4} fill={color}/>
                <title>{event.title} · {when(event.eventTime)}</title>
              </g>)}
            </g>;
          })}
        </>}
      </GlucosePlot>
      <p className="academic-caption">{points.length} plotted mg/dL observations · {gapCount} breaks between plotted segments.
        Lines stop at gaps over {gapMinutes} minutes and ineligible samples. {breaks.length} ineligible records remain in the observation list. Original units are shown in the event details.</p>
      {selected && <aside aria-label="Selected timeline observation" className="rounded-lg border p-3">
        <strong>{selected.title}</strong>
        <p>{when(selected.eventTime)}{selected.end !== undefined && <> · interval ends {when(selected.end)}</>}</p>
        <p>{selected.detail.join(" · ")}</p>
        <p className="academic-caption break-all">Revision {selected.revision} · {selected.source} · {selected.id}</p>
        <p className="academic-caption">Recorded {selected.row?.recordedAt ?? selected.stored?.recorded_at}</p>
      </aside>}
      <details>
        <summary>Inspect observations ({sorted.length})</summary>
        <ul className="academic-list">
          {[...sorted].reverse().slice(0, visibleCount).map(event => <li key={event.id}>
            <button type="button" className="text-left underline" onClick={() => setPinned(event.id)}
              aria-pressed={selected?.id === event.id}>{event.title} · {when(event.eventTime)}</button>
          </li>)}
        </ul>
        {sorted.length > visibleCount && <button type="button" className={button}
          onClick={() => setVisibleCount(visibleCount + 24)}>Show more observations</button>}
      </details>
    </> : <p>No matching authorized observations in this range.</p>}
    <details open>
      <summary>Canonical revision log</summary>
      <ol className="max-h-36 overflow-auto divide-y text-sm">
        {auditRows.filter(event => !window || within(event, window)).map(event =>
          <li key={event.id} className="py-1">{new Date(event.eventTime).toISOString()} · {event.title} · r{event.revision} · {event.source}</li>)}
      </ol>
    </details>
  </section>;
}
