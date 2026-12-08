"use client";

import { useState } from "react";

const foods = [
  { id: "fixture-a", name: "Synthetic steamed bowl", carbs: 20, protein: 5, fat: 2, energy: 120 },
  { id: "fixture-b", name: "Synthetic roasted bowl", carbs: 15, protein: 8, fat: 4, energy: 130 },
] as const;
const sections = ["Dashboard", "Meals", "CGM import", "Insulin log", "Profile and context", "Timeline"] as const;
const measurements = [
  { time: "08:00", value: 104 }, { time: "08:05", value: 111 }, { time: "08:10", value: 108 },
  { time: "08:25", value: 115 }, { time: "08:30", value: 112 },
];
type Food = typeof foods[number];
type Component = { food: Food; grams: number };
type Entry = { label: string; source: string };
const button = "rounded-md border border-teal-700 px-3 py-2 text-sm font-medium text-teal-900 disabled:opacity-40";
const input = "mt-1 block rounded-md border border-slate-300 bg-white p-2";

export function ResearchWorkspace() {
  const [section, setSection] = useState<typeof sections[number]>("Dashboard");
  const [query, setQuery] = useState("");
  const [food, setFood] = useState<Food>();
  const [mass, setMass] = useState("");
  const [components, setComponents] = useState<Component[]>([]);
  const [meals, setMeals] = useState<Component[][]>([]);
  const [correction, setCorrection] = useState<number>();
  const [file, setFile] = useState(false);
  const [imported, setImported] = useState(false);
  const [events, setEvents] = useState<Entry[]>([]);
  const [injection, setInjection] = useState("Actual reported");
  const [context, setContext] = useState("Activity");
  const grams = Number(mass);
  const matches = foods.filter(item => item.name.toLowerCase().includes(query.trim().toLowerCase()));
  const addEvent = (label: string, source: string) => setEvents(previous => [...previous, { label, source }]);
  const nutrient = (field: "carbs" | "protein" | "fat" | "energy") =>
    (components.reduce((total, item) => total + item.grams * item.food[field], 0) / 100).toFixed(3);
  return <>
    <nav aria-label="Research sections" className="my-6 flex flex-wrap gap-2">
      {sections.map(item => <button key={item} className={button} aria-current={item === section ? "page" : undefined}
        onClick={() => setSection(item)}>{item}</button>)}
    </nav>
    <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
      <h2 className="text-xl font-semibold">{section}</h2>
      {section === "Dashboard" && <>
        <p>Latest synthetic measurement <strong>112 mg/dL</strong> at 08:30 UTC, 1 January 2020. Historical fixture.</p>
        <svg role="img" aria-label="Synthetic glucose measurements with a gap from 08:10 to 08:25" viewBox="0 0 380 100" className="w-full max-w-xl text-teal-700">
          <polyline points="20,63 75,42 130,51" fill="none" stroke="currentColor" strokeWidth="3" />
          <polyline points="295,30 350,39" fill="none" stroke="currentColor" strokeWidth="3" />
          {[[20,63],[75,42],[130,51],[295,30],[350,39]].map(([x,y]) => <circle key={x} cx={x} cy={y} r="4" fill="currentColor" />)}
          <text x="20" y="90" fontSize="12">08:00</text><text x="318" y="90" fontSize="12">08:30 UTC</text>
        </svg>
        <p>{meals.length} confirmed mock meals · {events.filter(event => event.source === "Mock injection").length} mock injection entries.</p>
        <p>Clinical settings unavailable. Experimental model serving is disabled by default.</p>
      </>}
      {section === "Meals" && <>
        <label>Find a synthetic food<input className={input} value={query} onChange={event => setQuery(event.target.value)} /></label>
        <ul className="flex flex-wrap gap-2">{matches.map(item => <li key={item.id}>
          <button className={button} aria-pressed={food?.id === item.id} onClick={() => setFood(item)}>{item.name}</button>
        </li>)}</ul>
        <label>Weighed portion (g)<input className={input} type="number" min="1" max="5000" step="1" value={mass} onChange={event => setMass(event.target.value)} /></label>
        <button className={button} disabled={!food || !Number.isInteger(grams) || grams < 1 || grams > 5000 || components.length >= 50}
          onClick={() => { if (food) setComponents([...components, { food, grams }]); setMass(""); }}>Add component</button>
        {components.length > 0 && <>
          <ul>{components.map((row, index) => <li key={index}>{row.food.name} · {row.grams} g · synthetic reference revision 1{" "}
            <button className="text-teal-900 underline" onClick={() => setComponents(components.filter((_, id) => id !== index))}>Remove component {index + 1}</button>
          </li>)}</ul>
          <p>Mock totals · {nutrient("carbs")} g carbohydrate · {nutrient("protein")} g protein · {nutrient("fat")} g fat · {nutrient("energy")} kcal. Sodium is unavailable.</p>
        </>}
        <button className={button} disabled={!components.length} onClick={() => {
          setMeals(correction === undefined ? [...meals, components] : meals.map((meal, index) => index === correction ? components : meal));
          addEvent(correction === undefined ? "Meal confirmed" : "Meal corrected", "Mock meal review");
          setComponents([]); setCorrection(undefined);
        }}>{correction === undefined ? "Confirm mock meal" : "Confirm mock correction"}</button>
        <ul>{meals.map((meal, index) => <li key={index}>Mock meal {index + 1} · {meal.length} components{" "}
          <button className={button} onClick={() => { setComponents(meal); setCorrection(index); }}>Review correction {index + 1}</button>
        </li>)}</ul>
      </>}
      {section === "CGM import" && <>
        <p>Select any local fixture to preview example counts. The file contents are never read or uploaded.</p>
        <label>Fixture file<input type="file" accept=".csv" className={input} onChange={event => setFile(Boolean(event.target.files?.length))} /></label>
        {file && <p role="status">Example preview · 5 permitted readings · 1 exact duplicate · 1 conflict · 1 ambiguous timestamp · 15-minute gap.</p>}
        <button className={button} disabled={!file || imported} onClick={() => { setImported(true); addEvent("Five example readings committed", "Mock CGM import"); }}>Commit mock import</button>
        {imported && <p>Import history · synthetic fixture committed this session.</p>}
      </>}
      {section === "Insulin log" && <>
        <p>Product · synthetic pen, revision 1. Delivered quantity stays unavailable.</p>
        <label>Event type<select className={input} value={injection} onChange={event => setInjection(event.target.value)}>
          <option>Actual reported</option><option>Planned</option>
        </select></label>
        <button className={button} onClick={() => addEvent(injection, "Mock injection")}>Record mock event</button>
        <ul>{events.map((event, index) => event.source === "Mock injection" && <li key={index}>
          {event.label} · product revision 1{" "}
          {event.label === "Planned" && !events.some(item => item.label === `Cancelled plan #${index + 1}`) &&
            <button className={button} onClick={() => addEvent(`Cancelled plan #${index + 1}`, "Mock injection")}>Cancel plan {index + 1}</button>}
        </li>)}</ul>
      </>}
      {section === "Profile and context" && <>
        <p>Clinical settings history · no approved revision in the synthetic fixture.</p>
        <label>Context type<select className={input} value={context} onChange={event => setContext(event.target.value)}><option>Activity</option><option>Sleep</option></select></label>
        <button className={button} onClick={() => addEvent(`${context} observation · end time unavailable`, "Mock context")}>Add mock context entry</button>
      </>}
      {section === "Timeline" && <ul className="space-y-2">
        {measurements.map(row => <li key={row.time}>1 January 2020, {row.time} UTC · {row.value} mg/dL · synthetic measured fixture</li>)}
        {events.map((event, index) => <li key={index}>{event.label} · {event.source}</li>)}
      </ul>}
    </section>
  </>;
}
