import Link from "next/link";
import { ResearchWorkspace } from "@/components/research-workspace";

export default function ResearchPage() {
  return <main className="mx-auto min-h-screen max-w-6xl px-6 py-10">
    <Link href="/" className="text-sm text-teal-800 underline">T1D AI home</Link>
    <h1 className="mt-5 text-3xl font-semibold">Research workspace</h1>
    <p className="mt-3 max-w-2xl text-slate-600">Synthetic preview. Use fictional inputs only. This screen stores changes in the current session and sends no data to the backend.</p>
    <ResearchWorkspace />
  </main>;
}
