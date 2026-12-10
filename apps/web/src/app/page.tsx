import Link from "next/link";
import { BackendStatus } from "@/components/backend-status";

export const dynamic = "force-dynamic";

export default function Home() {
  const connected = process.env.T1D_ENABLE_MILESTONE_D_UI === "1";
  const history = process.env.T1D_ENABLE_AUTHORIZED_RESEARCH_UI === "1";
  const vision = process.env.T1D_ENABLE_VISION_CANDIDATE_UI === "1";
  return <div className="academic-app min-h-screen">
    <a href="#main" className="sr-only focus:not-sr-only">Skip to content</a>
    <header className="academic-top">
      <div className="academic-wrap flex items-center justify-between gap-3 py-5">
        <span className="text-xl font-bold tracking-tight">T1D AI</span>
        <small>Academic research prototype</small>
      </div>
    </header>
    <main id="main" className="academic-wrap space-y-7 py-10">
      <div className="academic-intro max-w-2xl">
        <h1>Diabetes research workspace</h1>
        <p className="academic-caption mt-3">Review glucose history, confirm meal nutrition, and inspect experimental evidence in an authorized synthetic study.</p>
        {connected && <Link href="/research/milestone-d" className="mt-6 inline-block rounded-lg bg-teal-800 px-5 py-3 text-sm font-semibold text-white">Open authorized workspace</Link>}
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <section className="academic-panel space-y-3">
          <h2>Research tools</h2>
          <ul className="academic-list">
            {history && <li><Link href="/research/authorized" className="underline">Authorized read-only history</Link></li>}
            {vision && <li><Link href="/vision/candidate" className="underline">Authorized food recognition</Link></li>}
            <li><Link href="/vision" className="underline">Vision service status</Link></li>
            <li><Link href="/research" className="underline">Offline synthetic interface preview</Link></li>
          </ul>
          {!connected && <p className="academic-caption">The connected workspace is available when the local academic demonstration is running.</p>}
        </section>
        <BackendStatus />
      </div>
      <p className="academic-caption">Research use only. Experimental evidence is not medical advice or a treatment instruction.</p>
    </main>
  </div>;
}
