import type { ReactNode } from "react";
import type { Point } from "@/lib/metabolic-view";

export const plot = { left: 50, right: 682, top: 22, bottom: 177 };
export const seriesColors = ["#08776e", "#5b48a6", "#a33b18", "#225480", "#84710a", "#9b336c", "#4e6272"];

export function GlucosePlot({ label, values, domain, ticks, height = 214, children }: {
  label: string; values: number[]; domain: [number, number]; ticks: (string | { at: number; label: string })[]; height?: number;
  children: (x: (value: number) => number, y: (value: number) => number) => ReactNode;
}) {
  const low = Math.floor((Math.min(...values) - 3) / 5) * 5;
  const high = Math.ceil((Math.max(...values) + 3) / 5) * 5;
  const min = Number.isFinite(low) ? low : 0;
  const max = Number.isFinite(high) ? high : 1;
  const x = (value: number) => plot.left + (value - domain[0]) * (plot.right - plot.left) / Math.max(1, domain[1] - domain[0]);
  const y = (value: number) => plot.bottom - (value - min) * (plot.bottom - plot.top) / (max - min);
  return <svg viewBox={`0 0 712 ${height}`} className="w-full rounded-lg border border-slate-200 bg-slate-50"
    role="img" aria-label={label}>
    {values.length > 0 && [min, (min + max) / 2, max].map(value => <g key={value}>
      <line x1={plot.left} x2={plot.right} y1={y(value)} y2={y(value)} stroke="#d8e4e8"/>
      <text x={plot.left - 8} y={y(value) + 4} textAnchor="end" fill="#405766" fontSize="12">{value}</text>
    </g>)}
    {ticks.map((tick, index) => {
      const position = x(typeof tick === "string"
        ? domain[0] + index * (domain[1] - domain[0]) / Math.max(1, ticks.length - 1) : tick.at);
      return <text key={index} x={position} y={height - 9} fill="#405766"
        textAnchor={index === 0 ? "start" : index === ticks.length - 1 ? "end" : "middle"} fontSize="11">{typeof tick === "string" ? tick : tick.label}</text>;
    })}
    {children(x, y)}
  </svg>;
}

export function Trace({ segments, x, y, color, onSelect }: {
  segments: Point[][]; x: (value: number) => number; y: (value: number) => number; color: string;
  onSelect?: (id: string) => void;
}) {
  return segments.map((segment, index) => <g key={index}>
    {segment.length > 1 && <polyline points={segment.map(point => `${x(point.x)},${y(point.y)}`).join(" ")}
      fill="none" stroke={color} strokeWidth="2"/>}
    {segment.map((point, pointIndex) => <circle key={point.id ?? pointIndex}
      cx={x(point.x)} cy={y(point.y)} r={onSelect ? 4 : 3} fill={color}
      onClick={onSelect && point.id ? () => onSelect(point.id!) : undefined}
      className={onSelect ? "cursor-pointer" : undefined}>
      <title>{point.y.toFixed(1)} mg/dL</title>
    </circle>)}
  </g>);
}
