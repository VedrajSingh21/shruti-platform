"use client";
import Link from "next/link";
import { useState } from "react";
import { useWorkspace } from "@/lib/api";
import { AppShell } from "@/components/app-shell";
import DatasetTools from "@/components/dataset-tools";
import { Card,SectionHeader,StatusNotice } from "@/components/ui/primitives";
export default function LegacyDatasets(){
  const {data,error,refresh}=useWorkspace();
  const [query,setQuery]=useState("");
  const items=data.datasets.filter(d=>d.name.toLocaleLowerCase().includes(query.toLocaleLowerCase()));
  return <AppShell><div className="space-y-5">
  <SectionHeader eyebrow="Private legacy research" title="Existing research datasets" description="Manage actual saved research datasets and their original manifests; create new library-backed collections in Speech Atlas." actions={<Link href="/hub/datasets" className="underline text-sm">Open Speech Atlas</Link>}/>
  <StatusNotice title="Preserved research workflow">Existing dataset IDs, recordings and immutable snapshots remain accessible. No sample or illustrative resource is presented as saved data.</StatusNotice>
  <input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search saved datasets" aria-label="Search legacy datasets" className="rounded border px-3 py-2"/>
  {error&&<p role="alert">{error}</p>}
  {!items.length&&<Card className="p-5 text-sm">No matching saved legacy datasets.</Card>}
  {items.map(d=><Card key={d.id} className="p-4 space-y-2"><h2 className="font-semibold">{d.name}</h2><p className="text-xs">{d.samples} actual recordings · {d.language} · {d.license}</p><DatasetTools dataset={d} samples={data.samples} onChange={refresh}/></Card>)}
  </div></AppShell>;
}
