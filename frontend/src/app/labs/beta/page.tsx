import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { BetaLabWorkspace } from "@/components/beta-lab-workspace";
export default function BetaTestingPage(){
  return <AppShell><div className="space-y-4"><nav aria-label="Related tools" className="flex flex-wrap gap-4 text-xs text-[#75492F]"><Link className="underline" href="/labs/stress">Existing pilot and stress tests</Link><Link className="underline" href="/hub/datasets">Speech Atlas</Link><Link className="underline" href="/hub/editorial-agent">Editorial agent</Link></nav><BetaLabWorkspace/></div></AppShell>;
}
