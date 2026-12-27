"""Real local encoding and release packaging with isolated test fixtures only."""

import io
import json
import unittest
import wave
import zipfile
from unittest.mock import patch

from pypdf import PdfReader

from shruti_backend.db import digest, dumps
from shruti_backend.production_exports import pdf_report
import test_newsroom as legacy
import test_newsroom_editions as generated


class ProductionExportTest(unittest.TestCase):
    def newsroom(self):
        f=legacy.NewsroomTest()
        self.addCleanup(f.doCleanups)
        f.setUp()
        return f

    def test_approved_selected_language_zip_history_integrity_and_access(self):
        f=self.newsroom()
        initial=f.create()
        f.grant("reviewer","reviewer")
        plan=f.assert_ok(f.post("owner",f.base+"/production-release-plan",{"languages":["en-IN"]}))
        self.assertFalse(plan["ready"])
        f.approve_source(initial["source"])
        for key in ("transport","budget"):
            v=f.prepare_script(key,"en-IN")
            a,_=f.attach(v)
            if key=="transport":
                f.assert_ok(f.review(v,a,who="owner",note="Isolated owner fixture review"),201)
                blocked=f.assert_ok(f.post("owner",f.base+"/production-release-plan",{"languages":["en-IN"]}))
                self.assertFalse(blocked["ready"])
                self.assertIn("needs_independent_review",[x["state"] for x in blocked["blockers"]])
            f.assert_ok(f.review(v,a,note="Artificial fixture only"),201)
        plan=f.assert_ok(f.post("owner",f.base+"/production-release-plan",{"languages":["en-IN"]}))
        self.assertTrue(plan["ready"],plan["blockers"])
        body={"languages":["en-IN"],"approval_checksum":plan["approval_checksum"],"confirm":True}
        self.assertEqual(f.post("owner",f.base+"/production-releases",{**body,"approval_checksum":"0"*64}).status_code,409)
        result=f.assert_ok(f.post("owner",f.base+"/production-releases",body),201)
        rid=result["id"]
        self.assertEqual(f.assert_ok(f.post("owner",f.base+"/production-releases",body),201)["id"],rid)
        path="/releases/"+rid+"/download"
        raw=f.get("owner",path)
        self.assertEqual(raw.status_code,200,raw.text if raw.status_code!=200 else "")
        self.assertEqual(digest(raw.content),result["artifact"]["checksum"])
        for who in ("outsider","reviewer"):
            self.assertEqual(f.get(who,path).status_code,404)
            self.assertEqual(f.get(who,"/exports/"+result["artifact"]["id"]+"/download").status_code,404)
        with zipfile.ZipFile(io.BytesIO(raw.content)) as z:
            m=json.loads(z.read("manifest.json"))
            self.assertTrue(m["manifest"]["synthetic_audio_present"])
            self.assertEqual(m["approval_checksum"],plan["approval_checksum"])
            self.assertIn("editions/01-en-IN/transcript.txt",z.namelist())
            for item in m["files"]:
                self.assertEqual(digest(z.read(item["path"])),item["sha256"])
            with wave.open(io.BytesIO(z.read("editions/01-en-IN/narration.wav")),"rb") as a:
                self.assertGreater(a.getnframes(),0)
        pdf=f.assert_ok(f.post("owner","/exports",{"kind":"release_report","resource_id":rid,"format":"pdf"}),201)
        pdf_bytes=f.get("owner",pdf["download_url"].removeprefix("/api/v1"))
        parsed=PdfReader(io.BytesIO(pdf_bytes.content),strict=True)
        release_evidence=json.loads(parsed.attachments["evidence.json"][0])
        self.assertEqual(release_evidence["manifest"],result["manifest"])
        self.assertEqual(release_evidence["artifact"]["checksum"],result["artifact"]["checksum"])
        self.assertIn("approved"," ".join(page.extract_text() for page in parsed.pages))
        self.assertEqual(f.post("outsider","/exports",{"kind":"release_report","resource_id":rid,"format":"pdf"}).status_code,404)
        changed={ "title":"Revised fixture", "segments":legacy.source_segments(175), "rights_confirmed":True,"expected_version":1,"reason":"Software fixture correction" }
        updated=f.assert_ok(f.post("owner",f.base+"/sources",changed),201)
        self.assertTrue(f.assert_ok(f.get("owner","/releases/"+rid))["stale"])
        self.assertEqual(f.post("owner",f.base+"/production-releases",body).status_code,409)
        self.assertEqual(f.get("owner",path).content,raw.content)  # historical immutable package
        f.approve_source(updated["source"])
        for key in ("transport","budget"):
            v=f.prepare_script(key,"en-IN",version=2,buses=175,previous=1)
            a,_=f.attach(v);f.assert_ok(f.review(v,a,note="Artificial corrected fixture"),201)
        p2=f.assert_ok(f.post("owner",f.base+"/production-release-plan",{"languages":["en-IN"]}))
        self.assertTrue(p2["ready"],p2["blockers"])
        second=f.assert_ok(f.post("owner",f.base+"/production-releases",{**body,"approval_checksum":p2["approval_checksum"]}),201)
        self.assertEqual(second["supersedes"],rid)
        self.assertEqual(f.assert_ok(f.get("owner","/releases/"+rid))["superseded_by"],second["id"])
        self.assertEqual(len(f.assert_ok(f.get("owner",f.base+"/production-releases"))["items"]),2)
        # Exact immutable artifact bytes are checked again at download time.
        with f.app.state.db.connect(write=True) as c:
            c.execute("UPDATE production_export_files SET bytes=zeroblob(size) WHERE id=(SELECT file_id FROM production_exports WHERE id=?)",(second["artifact"]["id"],))
        self.assertEqual(f.get("owner","/releases/"+second["id"]+"/download").status_code,409)

    def test_actual_format_and_region_and_document_export(self):
        f=self.newsroom()
        story=f.create()
        f.approve_source(story["source"])
        wid=f.assert_ok(f.post("owner","/workspaces",{"name":"Export fixtures"}),201)["id"]
        source=legacy.tone(220)
        a=f.assert_ok(f.clients["owner"].post("/api/v1/audio/upload",headers=f.headers,data={"workspace_id":wid,"rights_confirmed":"true","declared_source":"uploaded"},files={"files":("fixture.wav",source,"audio/wav")}),201)["items"][0]
        original=f.assert_ok(f.post("owner","/exports",{"kind":"audio","resource_id":a["id"],"format":"original"}),201)
        self.assertEqual(f.get("owner",original["download_url"].removeprefix("/api/v1")).content,source)
        for fmt in ("wav","mp3","flac","ogg","m4a"):
            item=f.assert_ok(f.post("owner","/exports",{"kind":"audio","resource_id":a["id"],"format":fmt,"start_ms":10,"end_ms":100}),201)
            out=f.get("owner",item["download_url"].removeprefix("/api/v1"))
            self.assertEqual(digest(out.content),item["checksum"])
            self.assertTrue(item["filename"].endswith("."+fmt))
            if fmt=="wav":
                with wave.open(io.BytesIO(out.content),"rb") as w:
                    self.assertAlmostEqual(w.getnframes()/w.getframerate(),.09,places=2)
            if fmt=="mp3":
                self.assertTrue(out.content.startswith(b"ID3") or out.content[0]==255)
        self.assertEqual(f.post("outsider","/exports",{"kind":"audio","resource_id":a["id"],"format":"wav"}).status_code,404)
        for fmt in ("txt","json","md","csv"):
            item=f.assert_ok(f.post("owner","/exports",{"kind":"story","resource_id":story["id"],"format":fmt}),201)
            result=f.get("owner",item["download_url"].removeprefix("/api/v1"))
            self.assertIn(b"electric buses",result.content)
        self.assertEqual(f.post("owner","/exports",{"kind":"audio","resource_id":a["id"],"format":"wav","start_ms":1,"end_ms":999999}).status_code,422)

    def test_generated_edition_real_pipeline_and_package(self):
        f=generated.EditionTest()
        self.addCleanup(f.doCleanups)
        f.setUp()
        item=f.post(f.base+"/translate",f.translation(["hi-IN"]),202)["items"][0]
        f.process()
        item=f.approve(f.post("/editions/"+item["id"]+"/materialize",{}))
        eid=item["id"]
        body={"version":item["revision"]["version"],"checksum":item["revision"]["checksum"],"model":"bulbul:v3","voice":"shubh",**f.consent,"idempotency_key":"generation-fixture"}
        g=f.post("/editions/"+eid+"/generate",body,202)["generations"][0]
        f.process()
        f.post("/editions/"+eid+"/verify",{"generation_id":g["id"],**f.consent,"idempotency_key":"verify-fixture"},202)
        f.process()
        g=f.get("/editions/"+eid)["generations"][0]
        ver=g["verifications"][0]
        plan=f.post(f.base+"/production-release-plan",{"languages":["hi-IN"]})
        self.assertFalse(plan["ready"],plan)
        f.independent_review(eid, g, ver)
        plan=f.post(f.base+"/production-release-plan",{"languages":["hi-IN"]})
        self.assertTrue(plan["ready"],plan["blockers"])
        release=f.post(f.base+"/production-releases",{"languages":["hi-IN"],"approval_checksum":plan["approval_checksum"],"confirm":True},201)
        response=f.a.get(release["download_url"])
        self.assertEqual(response.status_code,200,response.text if response.status_code!=200 else "")
        with zipfile.ZipFile(io.BytesIO(response.content)) as z:
            base="editions/01-hi-IN/"
            self.assertEqual(digest(z.read(base+"narration.wav")),g["audio_checksum"])
            self.assertIn("150",z.read(base+"transcript.txt").decode())
            self.assertTrue(json.loads(z.read(base+"verification.json"))["review"]["decision"]=="approved")
        self.assertEqual(f.calls,["/translate","/text-to-speech","/speech-to-text"])


    def test_pdf_actual_evidence_integrity_and_owner_boundary(self):
        f=self.newsroom()
        story=f.create()
        request={"kind":"story","resource_id":story["id"],"format":"pdf"}
        self.assertEqual(f.post("owner","/exports",request).status_code,409)
        f.approve_source(story["source"])
        self.assertEqual(f.post("outsider","/exports",request).status_code,404)
        item=f.assert_ok(f.post("owner","/exports",request),201)
        download=item["download_url"].removeprefix("/api/v1")
        raw=f.get("owner",download)
        self.assertEqual(raw.status_code,200)
        self.assertEqual(raw.headers["content-type"],"application/pdf")
        self.assertTrue(raw.content.startswith(b"%PDF-"))
        self.assertTrue(item["filename"].endswith(".pdf"))
        self.assertEqual(digest(raw.content),item["checksum"])
        reader=PdfReader(io.BytesIO(raw.content),strict=True)
        text=" ".join(p.extract_text() for p in reader.pages)
        self.assertIn("electric buses"," ".join(text.split()))
        self.assertIn(story["id"],text)
        evidence=reader.attachments["evidence.json"][0]
        stored=json.loads(evidence)
        self.assertEqual(stored["source"]["payload"],story["source"]["payload"])
        self.assertEqual(stored["source"]["checksum"],story["source"]["checksum"])
        self.assertEqual(item["manifest"]["content"]["source_document_sha256"],digest(dumps(stored)))
        self.assertIn(digest(evidence),reader.attachments["evidence.sha256"][0].decode())
        self.assertEqual(f.get("outsider",download).status_code,404)
        with f.app.state.db.connect(write=True) as c:
            c.execute("UPDATE production_export_files SET bytes=zeroblob(size) WHERE id=(SELECT file_id FROM production_exports WHERE id=?)",(item["id"],))
        self.assertEqual(f.get("owner",download).status_code,409)

    def test_pdf_bounds_preserve_exact_multilingual_input(self):
        value={"transcript":"भारत बोलता है", "review": "actual (*PDF) Tj /JS (untrusted)", "uncertainty":None, "measurements":list(range(300))}
        with patch.object(pdf_report,"MAX_PAGES",1):
            data=pdf_report.render(value,"Private evidence only.")
        reader=PdfReader(io.BytesIO(data),strict=True)
        self.assertEqual(len(reader.pages),1)
        self.assertIn("VISIBLE FIELD LIMIT REACHED",reader.pages[0].extract_text())
        self.assertEqual(json.loads(reader.attachments["evidence.json"][0]),value)
        self.assertNotIn("/OpenAction",reader.trailer["/Root"])
        self.assertIn(digest(reader.attachments["evidence.json"][0]),reader.attachments["evidence.sha256"][0].decode())
