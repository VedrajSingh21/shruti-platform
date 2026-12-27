import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { ProductionExportsWorkspace } from "@/components/production-exports-workspace";
export default function ProductionExportsPage(){
  return <AppShell><div className="space-y-4"><nav aria-label="Related tools" className="flex flex-wrap gap-4 text-xs text-[#75492F]"><Link className="underline" href="/reports">Existing research reports</Link><Link className="underline" href="/dashboard">Editorial desk</Link><Link className="underline" href="/library">Audio Library</Link></nav><ProductionExportsWorkspace/></div></AppShell>;
}
