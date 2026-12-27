import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { EditorialAgentWorkspace } from "@/components/editorial-agent-workspace";
export default function EditorialAgentPage(){
  return <AppShell><div className="space-y-4"><nav aria-label="Related tools" className="flex flex-wrap gap-4 text-xs text-[#75492F]"><Link className="underline" href="/hub/agent">Local research agent</Link><Link className="underline" href="/hub/projects">Projects & jobs</Link><Link className="underline" href="/labs/beta">Beta Lab</Link></nav><EditorialAgentWorkspace/></div></AppShell>;
}
