import type { HistoryRow } from "@/lib/research-history";

export function HistoricalGlucoseChart({ rows }: { rows: HistoryRow[] }) {
  const data = rows.filter(row => row.kind === "cgm").map(row => {
    const match = /^([0-9.]+) (mg\/dL|mmol\/L)$/.exec(row.label);
    return { time: Date.parse(row.measuredAt), value: match ? Number(match[1]) : null, unit: match?.[2] };
  });
  const unit = data.slice().reverse().find(row => row.value !== null)?.unit;
  const values = data.flatMap(row => row.unit === unit && row.value !== null ? [row.value] : []);
  if (!values.length) return null;
  const min = Math.min(...values), max = Math.max(...values);
  const start = data[0].time, end = data[data.length - 1].time;
  const points = data.map(row => row.value !== null && row.unit === unit ? {
    time: row.time, x: 16 + (row.time - start) / Math.max(1, end - start) * 448,
    y: 104 - (row.value - min) / Math.max(1, max - min) * 88,
  } : null);
  return <figure className="mt-3 max-w-2xl">
    <svg viewBox="0 0 480 120" className="w-full rounded border border-slate-200 text-teal-700"
      role="img" aria-label={`Historical glucose measurements in ${unit}`}>
      {points.map((point, index) => {
        if (!point) return null;
        const previous = points[index - 1];
        return <g key={index}>
          {previous && point.time - previous.time <= 15 * 60 * 1000 && <line
            x1={previous.x} x2={point.x} y1={previous.y} y2={point.y}
            stroke="currentColor" strokeWidth="2" />}
          <circle cx={point.x} cy={point.y} r="3" fill="currentColor" />
        </g>;
      })}
    </svg>
    <figcaption className="text-sm text-slate-600">{values.length} historical values in {unit}.
      Lines stop at missing values, mixed units, or intervals over 15 minutes. The timeline lists individual measurements.</figcaption>
  </figure>;
}
