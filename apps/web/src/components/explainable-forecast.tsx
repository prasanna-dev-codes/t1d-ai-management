import type { ForecastEvidenceExport, SyntheticForecastResponse } from "@t1d/shared-contracts";
import { gapMinutes, glucoseMgDl, minute, observedAtTarget, splitTrace } from "@/lib/metabolic-view";
import type { HistoryRow } from "@/lib/research-history";
import { GlucosePlot, plot, seriesColors, Trace } from "./metabolic-chart";

const reasons: Record<string, string> = {
  NO_CGM_HISTORY: "The research input window contains no available glucose history.",
  STALE_CGM: "The latest eligible glucose observation is too old for this model.",
  INSUFFICIENT_CGM_HISTORY: "This model requires twelve eligible input observations.",
  IRREGULAR_CGM_GRID: "The input observations do not form the required five-minute grid.",
  MISSING_CGM_VALUE: "At least one eligible input sample has no glucose value.",
  CGM_QUALITY_UNRESOLVED: "One or more glucose observations have unresolved quality.",
  AMBIGUOUS_CGM_SENSORS: "More than one eligible observation shares the same measurement time.",
};

export function ForecastAbstention({ reason }: { reason: string | null }) {
  return <>
    <p role="status">Forecast unavailable · {reason}</p>
    <p className="academic-caption">{reasons[reason ?? ""] ?? "The required synthetic forecast inputs or release conditions were unavailable."}</p>
  </>;
}

export function ExplainableForecast({ result, evidence, current }: {
  result: SyntheticForecastResponse; evidence?: ForecastEvidenceExport; current: HistoryRow[];
}) {
  const first = result.points[0];
  if (!first) return null;
  const manifest = evidence?.forecast.inputs;
  const cutoff = Date.parse(manifest?.cutoff ?? first.target_time) - (manifest ? 0 : first.horizon_minutes * minute);
  const observed = manifest?.readings.flatMap(row => row.value === null ? [] : [{
    x: (Date.parse(row.event_time) - cutoff) / minute,
    y: glucoseMgDl(row.value, row.unit),
    id: row.id,
  }]).sort((a, b) => a.x - b.x) ?? [];
  const points = result.points;
  const start = Math.min(-60, observed[0]?.x ?? 0);
  return <div className="space-y-3">
    <p>Experimental prediction · {result.operation} · {result.cadence_minutes}-minute input cadence</p>
    <p className="academic-caption">This model uses only CGM observations. Intervals come from the pinned synthetic calibration method. Independent outcome assessment is pending.</p>
    <div className="flex flex-wrap gap-x-4 gap-y-1 academic-caption" aria-label="Forecast chart legend">
      <span style={{ color: seriesColors[0] }}>● Pinned observations</span>
      <span style={{ color: seriesColors[1] }}>◆ Prediction</span>
      <span style={{ color: seriesColors[1] }}>↕ Prediction interval</span>
    </div>
    <GlucosePlot label="Observed glucose, supported synthetic forecasts and prediction intervals in mg/dL"
      values={[...observed.map(point => point.y), ...points.flatMap(point => [point.lower_mg_dl, point.upper_mg_dl])]}
      domain={[start, 120]} ticks={[
        { at: start, label: `${Math.round(start)} min` }, { at: 0, label: "Input cutoff" },
        ...points.map(point => ({ at: point.horizon_minutes, label: `+${point.horizon_minutes} min` })),
      ]}>
      {(x, y) => <>
        <line x1={x(0)} x2={x(0)} y1={plot.top} y2={plot.bottom} stroke="#6c7c87" strokeDasharray="3 5"/>
        <Trace segments={splitTrace(observed, gapMinutes + 1e-8)} color={seriesColors[0]} x={x} y={y}/>
        {points.map(point => {
          const at = x(point.horizon_minutes);
          const low = y(point.lower_mg_dl), high = y(point.upper_mg_dl), middle = y(point.glucose_mg_dl);
          return <g key={point.horizon_minutes} stroke={seriesColors[1]} fill={seriesColors[1]}>
            <line x1={at} x2={at} y1={low} y2={high} strokeWidth="2"/>
            <line x1={at - 6} x2={at + 6} y1={low} y2={low}/>
            <line x1={at - 6} x2={at + 6} y1={high} y2={high}/>
            <path d={`M${at} ${middle - 5}l5 5 -5 5 -5 -5z`}/>
            <title>{point.horizon_minutes} minutes · {point.glucose_mg_dl.toFixed(1)} mg/dL · {point.lower_mg_dl.toFixed(1)} to {point.upper_mg_dl.toFixed(1)} mg/dL</title>
          </g>;
        })}
      </>}
    </GlucosePlot>
    <p>Input cutoff {new Date(cutoff).toISOString()} · {evidence ? `Issued at ${evidence.issued_at}` : "Release pinned inputs to view exact issue time and input freshness."}</p>
    {observed.length > 0 && <p>Latest input was {Math.abs(observed.at(-1)!.x).toFixed(1)} minutes old at cutoff.</p>}
    <ul className="academic-list">{points.map(point => {
      const available = observedAtTarget(current, point);
      return <li key={point.horizon_minutes}>{point.horizon_minutes} minutes · predicted {point.glucose_mg_dl.toFixed(1)} mg/dL
        {" "}· interval {point.lower_mg_dl.toFixed(1)}–{point.upper_mg_dl.toFixed(1)} mg/dL
        <p>Target {point.target_time} · {available === undefined ? "No exact eligible observation loaded"
          : `${available} mg/dL in current history · exploratory observation`}</p>
      </li>;
    })}</ul>
    <details>
      <summary>Forecast methods and provenance</summary>
      <p>Interval method: {result.uncertainty_method} · feature version {result.feature_version}</p>
      <p className="break-all">Artifact {result.artifact_sha256}</p>
      <p className="break-all">Manifest {result.manifest_id} · policy {result.retention_policy}</p>
      {manifest && <p className="break-all">Model {manifest.model_profile} · {manifest.model_version_id} · preprocessing {manifest.preprocessing_version}</p>}
    </details>
  </div>;
}
