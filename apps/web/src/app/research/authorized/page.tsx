import { notFound } from "next/navigation";
import Link from "next/link";
import { AuthorizedHistory } from "@/components/authorized-history";

export const dynamic = "force-dynamic";

export default function AuthorizedResearchPage() {
  if (process.env.T1D_ENABLE_AUTHORIZED_RESEARCH_UI !== "1") notFound();
  return <main className="mx-auto max-w-4xl px-6 py-10">
    <Link href="/research" className="text-sm text-teal-800 underline">Synthetic preview</Link>
    <h1 className="mt-4 text-3xl font-semibold">Authorized research history</h1>
    <p className="mt-3 text-slate-600">Read-only V1 history from the configured local API. Access requires an authorized study, patient and current consent.</p>
    <AuthorizedHistory />
  </main>;
}
