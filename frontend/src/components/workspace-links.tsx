import Link from "next/link";
import { Folder, Sparkles } from "lucide-react";

export function WorkspaceLinks(){
  const style="inline-flex items-center gap-2 rounded-lg border border-[#C8BCAB] bg-[#FAF7F2] px-3.5 py-2 text-xs font-medium text-[#292923] hover:bg-[#EBE4D7]";
  return <div className="flex flex-wrap gap-2"><Link className={style} href="/hub/projects"><Folder className="h-3.5 w-3.5"/> Projects & jobs</Link><Link className={style} href="/hub/agent"><Sparkles className="h-3.5 w-3.5"/> Research Agent</Link><Link className={style} href="/hub/editorial-agent"><Sparkles className="h-3.5 w-3.5"/> Editorial Agent</Link></div>;
}
