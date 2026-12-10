import Link from "next/link";
import { notFound } from "next/navigation";
import { MilestoneDWorkspace } from "@/components/milestone-d-workspace";

export const dynamic = "force-dynamic";

export default function MilestoneDPage() {
  if (process.env.T1D_ENABLE_MILESTONE_D_UI !== "1") notFound();
  return <div className="academic-app">
    <header className="academic-top">
      <div className="academic-wrap flex items-center justify-between gap-3 py-5">
        <Link href="/" className="text-xl font-bold tracking-tight">T1D AI</Link>
        <small>Synthetic academic research</small>
      </div>
    </header>
    <main className="academic-wrap pb-10">
      <div className="academic-intro">
        <h1>Authorized research workspace</h1>
        <p className="academic-caption mt-2">Use an enrolled synthetic study. Experimental results require human review.</p>
      </div>
    <MilestoneDWorkspace
      enableMealVision={process.env.T1D_ENABLE_VISION_CANDIDATE_UI === "1"}
      enablePersonalization={process.env.T1D_ENABLE_PERSONALIZATION_UI === "1"}
      enableEvidenceReport={process.env.T1D_ENABLE_EVIDENCE_REPORT_UI === "1"}
      enableForecastResearch={process.env.T1D_ENABLE_FORECAST_UI === "1"}
      enableMealMemory={process.env.T1D_ENABLE_MEAL_MEMORY_UI === "1"}
    />
  </main></div>;
}
