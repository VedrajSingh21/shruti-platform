"""Read-only resource discovery; only the owning account's persisted records."""
import json

from ..db import digest

from ..catalog import BENCHMARKS, models
from ..foundation.capabilities import registry


def index(c, uid, settings):
    project_map={}
    for p in c.execute("SELECT kind,resource,project FROM project_resources WHERE owner=?",(uid,)):
        project_map.setdefault((p["kind"],p["resource"]),[]).append(p["project"])
    def make(kind, rid, name, *, language="", speech_type="", license="", tags=None, created="", href="", workspace_id=None, project_ids=None, state=None, description=""):
        return {"type":kind,"id":rid,"name":name,"language":language or "","speech_type":speech_type or "","license":license or "","tags":tags or [],"created":created or "", "href":href,"workspace_id":workspace_id,"project_ids":project_ids or [],"state":state,"description":description,"visibility":"private" if state!="configuration" else "catalog definition"}
    for r in c.execute("SELECT * FROM atlas_datasets WHERE owner=?",(uid,)):
        m=json.loads(r["metadata"])
        yield make("dataset",r["id"],m["name"],language=m["language"],speech_type=m["speech_type"],license=m["license"],tags=m["tags"],created=r["created"],href="/hub/datasets?dataset="+r["id"],workspace_id=r["workspace"],project_ids=[r["project_id"]] if r["project_id"] else [])
    for r in c.execute("SELECT * FROM datasets WHERE owner=?",(uid,)):
        yield make("legacy_dataset",r["id"],r["name"],language=r["language"],speech_type=r["category"],license=r["license"],created=r["created"],href="/hub/datasets/legacy",project_ids=project_map.get(("dataset",r["id"])))
    for r in c.execute("SELECT id,workspace,display_name,declared_source,tags,created FROM library_audio WHERE owner=?",(uid,)):
        projects=set(); languages=set(); licenses=set(); speech_types={r["declared_source"]}; tags=set(json.loads(r["tags"]))
        for attached in c.execute("SELECT f.payload,d.metadata,d.project_id FROM atlas_dataset_files f JOIN atlas_datasets d ON d.id=f.dataset_id WHERE f.asset_id=? AND f.owner=?",(r["id"],uid)):
            p=json.loads(attached["payload"]);m=json.loads(attached["metadata"])
            if attached["project_id"]:
                projects.add(attached["project_id"])
            for collection,key in ((languages,"language"),(licenses,"license"),(speech_types,"speech_type")):
                value=p[key] or m[key]
                if value:
                    collection.add(value)
            tags.update(p["tags"]);tags.update(m["tags"])
        for tr in c.execute("SELECT v.language FROM transcription_requests r JOIN transcripts t ON t.request=r.id JOIN transcript_versions v ON v.transcript=t.id AND v.version=t.current_version WHERE r.source_asset=? AND r.owner=?",(r["id"],uid)):
            if tr["language"]:
                languages.add(tr["language"])
        yield make("audio",r["id"],r["display_name"],language=", ".join(sorted(languages)),speech_type=", ".join(sorted(speech_types)),license=", ".join(sorted(licenses)),tags=sorted(tags),created=r["created"],href="/labs/anatomy?asset="+r["id"],workspace_id=r["workspace"],project_ids=sorted(projects))
    for r in c.execute("SELECT s.id,s.source_language,s.created,n.payload, EXISTS (SELECT 1 FROM news_ingestion_archive x WHERE x.story=s.id) archived FROM news_stories s JOIN news_sources n ON n.story=s.id AND n.version=s.current_version JOIN news_source_reviews a ON a.story=s.id AND a.version=s.current_version AND a.checksum=n.checksum WHERE s.owner=?",(uid,)):
        yield make("approved_story",r["id"],json.loads(r["payload"])["title"],language=r["source_language"],created=r["created"],href="/dashboard?story="+r["id"],state="archived_source_approved" if r["archived"] else "source_approved")
    for r in c.execute("SELECT v.id,v.story,v.language,v.segment_key,v.created FROM news_variants v JOIN news_stories s ON s.id=v.story JOIN news_script_reviews a ON a.variant=v.id AND a.checksum=v.checksum WHERE s.owner=? AND v.source_version=s.current_version AND NOT EXISTS (SELECT 1 FROM news_variants newer WHERE newer.story=v.story AND newer.segment_key=v.segment_key AND newer.language=v.language AND newer.version>v.version)",(uid,)):
        yield make("narration_script",r["id"],"Approved narration · "+r["segment_key"],language=r["language"],created=r["created"],href="/dashboard?story="+r["story"]+"&tab=production",state="approved_script")
    for r in c.execute("SELECT s.id,s.workspace,v.title,v.glossary,v.version,v.created FROM studio_scripts s JOIN studio_versions v ON v.script=s.id AND v.version=s.current_version WHERE s.owner=?",(uid,)):
        yield make("narration_script",r["id"],r["title"],created=r["created"],workspace_id=r["workspace"],href="/studio?script="+r["id"],state="saved_script")
        if json.loads(r["glossary"]):
            yield make("pronunciation_dictionary",r["id"]+":"+str(r["version"]),r["title"]+" — pronunciation glossary",created=r["created"],workspace_id=r["workspace"],href="/studio?script="+r["id"],state="versioned_script_glossary")
    for r in c.execute("SELECT e.id,e.story,e.workspace,e.language,e.created,COALESCE(MAX(v.version),0) version FROM news_editions e LEFT JOIN news_edition_revisions v ON v.edition=e.id WHERE e.owner=? GROUP BY e.id",(uid,)):
        if r["version"]:
            yield make("language_edition",r["id"],"Language edition "+r["language"],language=r["language"],created=r["created"],workspace_id=r["workspace"],href="/dashboard?story="+r["story"]+"&tab=production",state="saved_edition")
    for r in c.execute("SELECT id,report,created FROM profiles WHERE owner=?",(uid,)):
        m=json.loads(r["report"])
        yield make("voice_profile",r["id"],m.get("name",m.get("title","Saved reference profile")),language=m.get("language",""),created=r["created"],href="/hub/profiles/legacy",project_ids=project_map.get(("profile",r["id"])))
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='voice_reference_profiles'").fetchone():
        for r in c.execute("SELECT id,name,language,created_at,version FROM voice_reference_profiles WHERE owner=? AND archived=0",(uid,)):
            yield make("voice_profile",r["id"],r["name"],language=r["language"],created=r["created_at"],href="/hub/profiles?profile="+r["id"])
    for r in c.execute("SELECT id,kind,report,created FROM experiments WHERE owner=?",(uid,)):
        m=json.loads(r["report"])
        yield make("experiment",r["id"],m.get("title",m.get("name",r["kind"])),created=r["created"],href="/hub/experiments",project_ids=project_map.get(("experiment",r["id"])))
    for r in c.execute("SELECT id,workspace,created,result_checksum FROM speech_verification_runs WHERE owner=?",(uid,)):
        yield make("verification_report",r["id"],"Speech verification "+r["id"][:8],created=r["created"],workspace_id=r["workspace"],href="/verification?run="+r["id"],state="screening_saved" if r["result_checksum"] else "pending")
    for r in c.execute("SELECT id,title,workspace,created,payload,checksum FROM beta_suites WHERE owner=?",(uid,)):
        if digest(r["payload"])!=r["checksum"]:
            continue
        data=json.loads(r["payload"])
        yield make("beta_suite",r["id"],r["title"],language=data["language"],created=r["created"],workspace_id=r["workspace"],href="/labs/beta?suite="+r["id"],state="saved_suite")
    for r in c.execute("SELECT r.id,r.workspace,r.phase,r.status,r.created,s.title FROM beta_runs r JOIN beta_suites s ON s.id=r.suite_id AND s.owner=r.owner WHERE r.owner=?",(uid,)):
        yield make("beta_run",r["id"],r["title"]+" · "+r["phase"],created=r["created"],workspace_id=r["workspace"],href="/labs/beta?run="+r["id"],state=r["status"])
    for r in c.execute("SELECT id,filename,kind,created FROM production_exports WHERE owner=?",(uid,)):
        yield make("production_export",r["id"],r["filename"],created=r["created"],href="/api/v1/exports/"+r["id"]+"/download",state="private_artifact",description=r["kind"])
    for r in c.execute("SELECT id,story,ordinal,created,languages FROM production_releases WHERE owner=?",(uid,)):
        yield make("production_release",r["id"],"Private editorial release v"+str(r["ordinal"]),language=", ".join(json.loads(r["languages"])),created=r["created"],href="/reports/production?story="+r["story"],state="private_release")
    for m in BENCHMARKS:
        yield make("benchmark",m["id"],m["name"],href="/hub/benchmarks",state="configuration",description=m["description"])
    for m in models():
        yield make("model_configuration",m["id"],m["name"],language=", ".join(m["languages"]),href="/hub/models",state="configuration",description=m["limitations"])
    for capability, group in registry(settings).items():
        if not isinstance(group,dict):
            continue
        for model, spec in group.get("models",{}).items():
            # Only registry's safe public alias; no credentials or provider config.
            yield make("model_configuration",capability+":"+model,model,language=", ".join(spec.get("languages",[])),href="/hub/models",state="configuration",description=capability)


def search(c,uid,settings,*,q="",resource_type="",language="",speech_type="",license="",tag="",project_id="",workspace_id="",start_date="",end_date="",limit=25,offset=0):
    def matches(r):
        contains=lambda value, sought: sought.casefold() in value.casefold()
        return ((not q or contains(r["name"],q)) and
                (not resource_type or r["type"]==resource_type) and
                (not language or contains(r["language"],language)) and
                (not speech_type or contains(r["speech_type"],speech_type)) and
                (not license or contains(r["license"],license)) and
                (not tag or any(contains(t,tag) for t in r["tags"])) and
                (not project_id or project_id in r["project_ids"]) and
                (not workspace_id or r["workspace_id"]==workspace_id) and
                (not start_date or r["created"][:10]>=start_date) and
                (not end_date or (r["created"] and r["created"][:10]<=end_date)))
    found=sorted((r for r in index(c,uid,settings) if matches(r)),key=lambda r:(r["created"],r["type"],r["id"]),reverse=True)
    return {"items":found[offset:offset+limit],"total":len(found),"limit":limit,"offset":offset}
