"use client";

import {useState} from "react";
import {api} from "@/lib/api";
import {route} from "@/lib/newsroom-api";
import styles from "./editorial.module.css";

type Invitation={id:string;code:string;role:"reviewer";expires_in_seconds:number};
type SavedInvite={id:string;role:string;expires:number;claimed_by:string|null;revoked:number};
type Member={user_id:string;role:string};
type Sharing={invitations:SavedInvite[];members:Member[]};

export function StoryReviewClaim({busy,onClaimed}:{busy:boolean;onClaimed:(id:string)=>Promise<void>}){
  const [code,setCode]=useState("");
  const [consent,setConsent]=useState(false);
  const [pending,setPending]=useState(false);
  const [error,setError]=useState("");
  async function claim(){
    if(pending||!consent||code.trim().length<20)return;
    setPending(true);setError("");
    try{
      const result=await api<{story_id:string;role:string}>("/newsroom/invites/claim",{code:code.trim()});
      setCode("");setConsent(false);
      await onClaimed(result.story_id);
    }catch(e){setError(e instanceof Error?e.message:"Unable to join story.");}
    finally{setPending(false);}
  }
  return <section className={styles.panel}>
    <details>
      <summary className="cursor-pointer font-semibold">Join a private story review</summary>
      <div className={styles.stack}>
        <p className={styles.hint}>Sign in to your own separate Shruti account first. Accept the one-time code from the story owner, then listen to the current narration and record your own decision. The code grants access to that private story, not the owner&apos;s other recordings or workspace.</p>
        <label>Private story invitation code<input type="password" autoComplete="off" value={code} maxLength={100} onChange={e=>setCode(e.target.value)}/></label>
        <label className={styles.check}><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/>I agree to keep this story, recordings and evidence confidential and record only my own review.</label>
        <button className={styles.primary} disabled={busy||pending||!consent||code.trim().length<20} onClick={()=>void claim()}>Accept private story invitation</button>
        {error&&<p role="alert" className={styles.warning}>{error}</p>}
      </div>
    </details>
  </section>;
}

export function StoryReviewSharing({storyId,archived}:{storyId:string;archived:boolean}){
  const [consent,setConsent]=useState(false),[pending,setPending]=useState(false);
  const [invitation,setInvitation]=useState<Invitation|null>(null),[sharing,setSharing]=useState<Sharing|null>(null);
  const [message,setMessage]=useState(""),[error,setError]=useState("");
  const base=route(storyId);
  async function run(action:()=>Promise<void>){
    if(pending)return;
    setPending(true);setMessage("");setError("");
    try{await action();}catch(e){setError(e instanceof Error?e.message:"Sharing request failed.");}
    finally{setPending(false);}
  }
  async function refresh(){setSharing(await api<Sharing>(base+"/members"));}
  return <section className={styles.panel}>
    <details><summary className="cursor-pointer font-semibold">Independent editorial review · private story sharing</summary>
      <div className={styles.stack}>
        <p className={styles.hint}>Invite a fluent, independent reader/listener with a distinct account. They can inspect this private story and authorized narration only. An invitation expires after 24 hours if unused; accepted membership remains until revoked. Sharing does not approve any evidence.</p>
        <label className={styles.check}><input type="checkbox" checked={consent} disabled={archived||pending} onChange={e=>setConsent(e.target.checked)}/>I am authorized to share this private story, its source evidence and current authorized narration with the intended reviewer.</label>
        <div className={styles.actions}>
          <button className={styles.primary} disabled={archived||pending||!consent} onClick={()=>void run(async()=>{setInvitation(await api<Invitation>(base+"/invites",{role:"reviewer",confirms_private_story_access:true}));setConsent(false);setSharing(null);})}>Create private reviewer invitation</button>
          <button className={styles.secondary} disabled={pending} onClick={()=>void run(refresh)}>Manage private access</button>
        </div>
        {invitation&&<div className={styles.correction}>
          <p>Share this one-time code privately with the intended reviewer only. They must open Newsroom → Join a private story review while signed in to their own account. Do not publish the code.</p>
          <label>Private reviewer invitation code<input readOnly value={invitation.code} autoComplete="off"/></label>
          <div className={styles.actions}><button className={styles.secondary} onClick={()=>void run(async()=>{await navigator.clipboard.writeText(invitation.code);setMessage("Code copied. Share it privately only.");})}>Copy code</button><button className={styles.secondary} onClick={()=>setInvitation(null)}>Hide code</button></div>
        </div>}
        {sharing&&<div className={styles.stack}>
          <h3>Invitation and membership status</h3>
          {!sharing.invitations.length&&!sharing.members.length&&<p className={styles.hint}>No invitations or members.</p>}
          {sharing.invitations.map(i=><div key={i.id} className={styles.actions}><span>{i.role} · {i.revoked?"Revoked":i.claimed_by?"Claimed":new Date(i.expires*1000).toLocaleString()+" expiry"}</span>{!i.revoked&&!i.claimed_by&&<button className={styles.secondary} disabled={pending} onClick={()=>void run(async()=>{if(!window.confirm("Revoke this unclaimed invitation?"))return;await api(base+"/invites/"+i.id+"/revoke",{confirm:true});if(invitation?.id===i.id)setInvitation(null);await refresh();})}>Revoke invitation</button>}</div>)}
          {sharing.members.map(m=><div key={m.user_id} className={styles.actions}><span>{m.role} · private account …{m.user_id.slice(-8)}</span><button className={styles.secondary} disabled={pending} onClick={()=>void run(async()=>{if(!window.confirm("Revoke this member's future access? Historical attestations remain."))return;await api(base+"/members/"+encodeURIComponent(m.user_id)+"/revoke",{confirm:true});await refresh();})}>Revoke membership</button></div>)}
        </div>}
        {message&&<p role="status" className={styles.hint}>{message}</p>}{error&&<p role="alert" className={styles.warning}>{error}</p>}
      </div>
    </details>
  </section>;
}
