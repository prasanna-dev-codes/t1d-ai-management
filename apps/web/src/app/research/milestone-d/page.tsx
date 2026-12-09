import Link from "next/link";
import { notFound } from "next/navigation";
import { MilestoneDWorkspace } from "@/components/milestone-d-workspace";

export const dynamic = "force-dynamic";

export default function MilestoneDPage() {
  if (process.env.T1D_ENABLE_MILESTONE_D_UI !== "1") notFound();
  return <main className="mx-auto max-w-5xl px-6 py-10">
    <Link href="/research/authorized" className="text-sm text-teal-800 underline">V1 authorized history</Link>
    <h1 className="mt-5 text-3xl font-semibold">Milestone D research workspace</h1>
    <p className="mt-3 text-slate-600">Connected synthetic research workflow. Use authorized synthetic study records only.</p>
    <MilestoneDWorkspace
      enableMealVision={process.env.T1D_ENABLE_VISION_CANDIDATE_UI === "1"}
      enablePersonalization={process.env.T1D_ENABLE_PERSONALIZATION_UI === "1"}
      enableEvidenceReport={process.env.T1D_ENABLE_EVIDENCE_REPORT_UI === "1"}
      enableForecastResearch={process.env.T1D_ENABLE_FORECAST_UI === "1"}
      enableMealMemory={process.env.T1D_ENABLE_MEAL_MEMORY_UI === "1"}
    />
  </main>;
}
