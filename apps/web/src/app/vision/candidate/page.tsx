import { notFound } from "next/navigation";
import { VisionTester } from "@/components/vision-tester";

export const dynamic = "force-dynamic";

export default function CandidatePage() {
  if (process.env.T1D_ENABLE_VISION_CANDIDATE_UI !== "1") notFound();
  return <main className="mx-auto max-w-5xl px-6 py-10">
    <h1 className="text-3xl font-semibold">Food recognition research</h1>
    <VisionTester candidate />
  </main>;
}
