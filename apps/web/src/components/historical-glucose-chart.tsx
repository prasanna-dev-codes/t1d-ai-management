import { gapMinutes, minute } from "@/lib/metabolic-view";
import type { HistoryRow } from "@/lib/research-history";

export function HistoricalGlucoseChart({ rows }: { rows: HistoryRow[] }) {
  const data = rows.filter(row => row.kind === "cgm").map(row => {
    return { time: Date.parse(row.measuredAt), value: row.validSensor === false ? null : row.glucose?.value ?? null,
      unit: row.glucose?.unit, id: row.id };
  });
  const unit = data.slice().reverse().find(row => row.value !== null)?.unit;
  const values = data.flatMap(row => row.unit === unit && row.value !== null ? [row.value] : []);
  if (!values.length) return null;
  const min = Math.min(...values), max = Math.max(...values);
  const start = data[0].time, end = data[data.length - 1].time;
  const bounds = min === max ? [min] : [min, (min + max) / 2, max];
  const y = (value: number) => min === max ? 72 : 130 - (value - min) / (max - min) * 112;
  const captionTime = (millis: number) => new Date(millis).toLocaleString(undefined, {
    month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
  });
  const points = data.map(row => row.value !== null && row.unit === unit ? {
    ...row, x: data.length === 1 ? 276 : 46 + (row.time - start) / Math.max(1, end - start) * 456,
    y: y(row.value),
  } : null);
  return <figure className="mt-3">
    <svg viewBox="0 0 532 158" className="w-full rounded-lg border border-slate-200 bg-slate-50 text-teal-700"
      role="img" aria-label={`Historical glucose measurements in ${unit}`}>
      {bounds.map(bound => <g key={bound}>
        <line x1="46" x2="510" y1={y(bound)} y2={y(bound)} stroke="#d8e4e8" />
        <text x="36" y={y(bound) + 4} fill="#4b606c" textAnchor="end" fontSize="10">{bound.toFixed(unit === "mmol/L" ? 1 : 0)}</text>
      </g>)}
      {points.map((point, index) => {
        if (!point) return null;
        const previous = points[index - 1];
        return <g key={point.id}>
          {previous && point.time > previous.time && point.time - previous.time <= gapMinutes * minute && <line
            x1={previous.x} x2={point.x} y1={previous.y} y2={point.y}
            stroke="currentColor" strokeWidth="2" />}
          <circle cx={point.x} cy={point.y} r="2.8" fill="currentColor">
            <title>{point.value} {unit} · {new Date(point.time).toISOString()}</title>
          </circle>
        </g>;
      })}
      <text x="46" y="150" fill="#4b606c" fontSize="10">{captionTime(start)}</text>
      {end !== start && <text x="510" y="150" textAnchor="end" fill="#4b606c" fontSize="10">{captionTime(end)}</text>}
    </svg>
    <figcaption className="academic-caption mt-1">{values.length} loaded glucose values in {unit}.
      Lines stop at missing values, mixed units, or gaps over {gapMinutes} minutes.</figcaption>
  </figure>;
}
