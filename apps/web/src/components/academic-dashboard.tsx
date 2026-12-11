import type { StoredRevision } from "@t1d/shared-contracts";
import type { ScopedHistory } from "@/lib/research-history";
import { HistoricalGlucoseChart } from "./historical-glucose-chart";

const actualKinds = new Set(["reported_actual", "observed", "delivered_basal"]);
const shortTime = (value: string) => new Date(value).toLocaleString(undefined, {
  month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
});
const localDay = (value: string) => new Date(value).toDateString();

export function AcademicDashboard({ history, deliveries, context, forecast, candidate }: {
  history: ScopedHistory; deliveries: StoredRevision[]; context: StoredRevision[];
  forecast: string; candidate: string;
}) {
  const glucose = history.rows.filter(row => row.kind === "cgm");
  const latest = glucose.at(-1);
  const previous = glucose.at(-2);
  const minutes = latest && previous
    ? (Date.parse(latest.measuredAt) - Date.parse(previous.measuredAt)) / 60_000 : 0;
  const difference = latest?.glucose && previous?.glucose && latest.glucose.unit === previous.glucose.unit &&
    minutes > 0 && minutes <= 15 ? latest.glucose.value - previous.glucose.value : null;
  const meals = history.rows.filter(row => row.kind === "meal");
  const mealDay = meals.at(-1)?.measuredAt;
  const mealsToday = mealDay ? meals.filter(row => localDay(row.measuredAt) === localDay(mealDay)) : [];
  // Sum one meal-total revision per confirmed meal. Missing totals remain unavailable.
  const completeNutrition = mealsToday.length > 0 && !history.mealsTruncated &&
    mealsToday.every(row => row.carbohydrates !== null && row.carbohydrates !== undefined);
  const carbs = completeNutrition ? mealsToday.reduce((total, row) => total + (row.carbohydrates as number), 0) : null;
  const actual = deliveries.filter(row => actualKinds.has(String(row.payload.event_kind)))
    .sort((a, b) => Date.parse(String(b.payload.event_time)) - Date.parse(String(a.payload.event_time)));
  const actualLatest = actual[0];
  const actualQuantity = actualLatest?.payload.quantity;
  return <section id="overview" className="academic-panel space-y-5" aria-labelledby="dashboard-heading">
    <div>
      <h2 id="dashboard-heading">Historical dashboard</h2>
      <p className="academic-caption">Measurements, confirmed nutrition and reported history from the authorized synthetic scope.</p>
    </div>
    {latest ? <p className="academic-caption">
      {history.glucoseTruncated ? "Last loaded historical measurement" : "Latest available historical measurement"}: {latest.label} at {latest.measuredAt}
    </p> : <p>No eligible historical glucose readings.</p>}
    <dl className="academic-metrics">
      <div><dt>Latest loaded glucose</dt><dd>{latest?.label ?? "Unavailable"}</dd>
        <p>{difference === null ? "No comparable adjacent measurements" :
          `${difference > 0 ? "+" : ""}${difference.toFixed(1)} ${latest?.glucose?.unit} over ${minutes.toFixed(1)} min`}</p></div>
      <div><dt>Confirmed meal records</dt><dd>{meals.length}</dd>
        <p>{carbs === null ? "Daily confirmed carbohydrates unavailable" :
          `${carbs.toLocaleString(undefined, { maximumFractionDigits: 1 })} g logged on ${shortTime(mealDay!).split(",")[0]}`}</p></div>
      <div><dt>Actual delivery records</dt><dd>{actual.length}</dd>
        <p>{actualLatest ? typeof actualQuantity === "string" || typeof actualQuantity === "number"
          ? `Latest recorded amount: ${actualQuantity} ${String(actualLatest.payload.unit)}`
          : "Latest recorded amount unavailable" : "No reported or observed delivery loaded"}</p></div>
      <div><dt>Context records</dt><dd>{context.length}</dd>
        <p>{[...new Set(context.map(row => String(row.payload.context_kind)))].join(" · ") || "No observations loaded"}</p></div>
    </dl>
    <HistoricalGlucoseChart rows={history.rows} />
    <div className="grid gap-4 lg:grid-cols-2">
      <div><h3>Recent confirmed meals</h3>
        {meals.length === 0 ? <p className="academic-caption">No confirmed meals in this history.</p> : <ul className="academic-list">
          {meals.slice(-3).reverse().map(meal => <li key={meal.id}>{shortTime(meal.measuredAt)} · {meal.components?.join(", ") || "Confirmed meal"} · {meal.carbohydrates == null ? "Carbohydrates unavailable" : `${meal.carbohydrates} g carbohydrate`}</li>)}
        </ul>}
      </div>
      <div><h3>Research status</h3>
        <dl className="academic-list">
          <div><dt>Forecast</dt><dd>{forecast}</dd></div>
          <div><dt>Personalization</dt><dd>{candidate}</dd></div>
          <div><dt>Glucose observations</dt><dd>{glucose.length} loaded · {glucose.filter(row => !row.glucose).length} explicitly missing{history.truncated ? " · history limit reached" : ""}</dd></div>
        </dl>
      </div>
    </div>
  </section>;
}
