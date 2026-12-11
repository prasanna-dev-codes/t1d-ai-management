"use client";

import { useState } from "react";
import { dayWindow, dailyObservations, gapMinutes, minute, recordedIntervalMinutes, type TimelineEvent } from "@/lib/metabolic-view";
import { nutrientKeys, type HistoryWindow, type ScopedHistory } from "@/lib/research-history";

export type DailySelection = { date: string; zone: string; window: HistoryWindow; history: ScopedHistory; inProgress: boolean };
const number = (value: number) => new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 }).format(value);

export function DailyMetabolicSummary({ selection, events, extensionsTruncated, onDay }: {
  selection?: DailySelection; events: TimelineEvent[]; extensionsTruncated: boolean;
  onDay: (date: string, zone: string, window: HistoryWindow) => void;
}) {
  const [invalid, setInvalid] = useState("");
  const [deviceZone, setDeviceZone] = useState<string>();
  const loadedWindow = selection && (selection.history.window ?? selection.window);
  const summary = selection && loadedWindow &&
    dailyObservations(events, loadedWindow, Boolean(selection.history.mealsTruncated));
  const limited = selection?.history.truncated || extensionsTruncated;
  const activity = summary?.context.filter(event => event.category === "Activity");
  const sleep = summary?.context.filter(event => event.category === "Sleep");
  const hasIncompleteContext = summary?.context.some(event => event.stored?.payload.completion === "partial");
  const contexts = summary?.context.filter(event => event.category === "Other context");
  const hasGlucose = summary && summary.values.length > 0;
  const formatInterval = (items: TimelineEvent[]) => {
    const duration = loadedWindow && recordedIntervalMinutes(items, loadedWindow);
    return duration === undefined ? "Duration unavailable" : `${number(duration)} recorded minutes`;
  };
  return <section id="daily" className="academic-panel space-y-3">
    <div>
      <h2>Daily metabolic summary</h2>
      <p className="academic-caption">A descriptive overview of authorized records for one calendar day.</p>
    </div>
    <form className="flex flex-wrap items-end gap-3" onFocus={() => setDeviceZone(Intl.DateTimeFormat().resolvedOptions().timeZone)}
      onSubmit={event => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const date = String(form.get("summary-date")), zone = String(form.get("summary-zone")).trim();
        const window = dayWindow(date, zone);
        if (!window || +window.start > Date.now()) {
          setInvalid("Choose a current or past day and a valid IANA timezone, such as UTC or Asia/Kolkata.");
          return;
        }
        setInvalid("");
        onDay(date, zone, window);
      }}>
      <label>Summary date<input className="rounded border p-2" type="date" name="summary-date" required/></label>
      <label>Summary timezone<input className="rounded border p-2" name="summary-zone" list="summary-zones" defaultValue="UTC" required/></label>
      <datalist id="summary-zones">
        {["UTC", "Asia/Kolkata", "America/New_York", deviceZone].filter((value, index, all) => value && all.indexOf(value) === index)
          .map(zone => <option key={zone} value={zone}/>)}
      </datalist>
      <button className="rounded bg-teal-800 px-3 py-2 text-white">Load daily summary</button>
    </form>
    {invalid && <p role="alert">{invalid}</p>}
    {selection && summary && <div className="space-y-3">
      <p><strong>{selection.date} · {selection.zone}</strong>{selection.inProgress ? " · day in progress at capture" : ""}</p>
      {limited && <p className="academic-caption">Record limits affect this view. Counts and durations describe loaded records.</p>}
      <div className="grid gap-3 md:grid-cols-2">
        <div className="rounded-lg border p-3">
          <h3 className="font-semibold">Glucose measurements</h3>
          <p>{summary.cgm.length} sensor records · {summary.values.length} unique eligible mg/dL observations</p>
          <p>Latest loaded: {summary.newest ? `${summary.newest.label} · ${new Date(summary.newest.measuredAt).toLocaleTimeString(undefined, { timeZone: selection.zone })}` : "unavailable"}</p>
          {hasGlucose && <p>Observed low {number(Math.min(...summary.values))} · high {number(Math.max(...summary.values))} ·
            {" "}sample mean {number(summary.values.reduce((sum, value) => sum + value, 0) / summary.values.length)} mg/dL</p>}
          <p>{hasGlucose ? `${number(summary.observedMinutes)} of ${number((+selection.window.end + 1 - +selection.window.start) / minute)} day minutes between nearby observations` : "Glucose coverage unavailable"}</p>
          <p className="academic-caption">Coverage joins eligible measurements at most {gapMinutes} minutes apart. Sample mean uses unique eligible observations, with mmol/L converted to mg/dL.</p>
        </div>
        <div className="rounded-lg border p-3">
          <h3 className="font-semibold">Confirmed meal nutrition</h3>
          <p>{summary.meals.length} confirmed meals in loaded history</p>
          {summary.nutrients.map(nutrient => <p key={nutrient.key}>{nutrientKeys[nutrient.key]} ·
            {" "}{nutrient.total === undefined ? "Total unavailable" : `${number(nutrient.total)} ${nutrient.key === "energy_kcal" ? "kcal" : "g"}`}
            {" "}({nutrient.count}/{summary.meals.length} with values)</p>)}
          <p className="academic-caption">Nutrients are estimates from confirmed portions and recorded references.</p>
        </div>
        <div className="rounded-lg border p-3">
          <h3 className="font-semibold">Recorded actual insulin delivery</h3>
          {summary.delivery.length ? <ul className="academic-list">{summary.delivery.map(event => <li key={event.id}>
            {event.detail.join(" · ")}
          </li>)}</ul> : <p>Actual delivery unavailable in loaded records.</p>}
          <p className="academic-caption">Amounts are shown by recorded event, product and delivery type.</p>
        </div>
        <div className="rounded-lg border p-3">
          <h3 className="font-semibold">Reported activity, sleep and context</h3>
          <p>Activity · {formatInterval(activity ?? [])}</p>
          <p>Sleep · {formatInterval(sleep ?? [])}</p>
          <p>{contexts?.length ? contexts.map(event => event.title).join(", ") : "Other context unavailable"}</p>
          {hasIncompleteContext && <p>Some recorded intervals are incomplete.</p>}
          <p className="academic-caption">Durations use the union of loaded intervals within this day. Records that began outside the loaded history may be missing.</p>
        </div>
      </div>
      <aside aria-label="Daily data completeness" className="rounded-lg border p-3 academic-caption">
        <strong>Data completeness</strong>
        <p>{!hasGlucose ? "Glucose summary unavailable." : summary.observedMinutes < (+selection.window.end - +selection.window.start) / minute
          ? "Glucose coverage is incomplete for the selected calendar day." : "Glucose coverage spans the selected calendar day."}
          {" "}{summary.nutrients.some(item => item.total === undefined) ? "Some nutrient totals are unavailable." : "Nutrient totals cover all loaded confirmed meals."}
          {" "}{!summary.delivery.length ? "No actual delivery records were loaded." : "Reported delivery is listed separately from observed delivery."}
          {" "}{hasIncompleteContext ? "Context includes partial intervals." : "Context is limited to recorded observations."}</p>
      </aside>
    </div>}
  </section>;
}
