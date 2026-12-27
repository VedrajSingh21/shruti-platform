"""Task 05 isolated source import and security tests. All external IO uses fixtures."""

import io
import socket
import tempfile
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from shruti_backend.config import Settings
from shruti_backend.db import digest
from shruti_backend.foundation import jobs
from shruti_backend.foundation.providers import SarvamAdapter
from shruti_backend.main import create_app
from shruti_backend.newsroom import ingestion_url
from shruti_backend.transcription.materialize import reconcile_one
from test_platform import tone


def make_pdf(text=None):
    out = io.BytesIO()
    writer = PdfWriter()
    page = writer.add_blank_page(300, 300)
    if text:
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        font_id = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_id})}
        )
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 30 250 Td (" + text.encode("ascii") + b") Tj ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(out)
    return out.getvalue()


def make_docx(xml=None):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr(
            "word/document.xml",
            xml
            or '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Authorized interview details.</w:t></w:r></w:p></w:body></w:document>',
        )
    return out.getvalue()


class IngestionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(temp.name) / "ingestion.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            email_auth=False,
            smtp_host="",
            smtp_user="",
            smtp_password="",
            smtp_from="",
            live_enabled=False,
            foundation_enabled=False,
            foundation_free_credits=False,
            provider_key="",
        )
        self.app = create_app(self.settings)
        self.headers = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        self.owner = self.client("owner")
        self.outsider = self.client("outsider")
        self.db = self.app.state.db

    def client(self, name):
        c = TestClient(self.app, base_url=self.settings.origin)
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        r = self.post(
            "/auth/register",
            {
                "name": name,
                "email": name + "@example.invalid",
                "password": "fixture-only-password",
                "accepted": True,
            },
            c,
        )
        self.assertEqual(r.status_code, 200, r.text)
        return c

    def post(self, path, payload, client=None):
        return (client or self.owner).post(
            "/api/v1" + path, headers=self.headers, json=payload
        )

    def get(self, path, client=None):
        return (client or self.owner).get("/api/v1" + path)

    def upload(self, name, raw, rights=True):
        return self.owner.post(
            "/api/v1/newsroom/imports/documents",
            headers=self.headers,
            data={
                "attribution": "Fixture-authorized source",
                "rights_confirmed": str(rights).lower(),
            },
            files={"file": (name, raw, "application/octet-stream")},
        )

    def save(self, name, raw):
        r = self.upload(name, raw)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def newstory(self, d, text=None):
        e = d["extractions"][0]
        r = self.post(
            "/newsroom/imports/" + d["id"] + "/story",
            {
                "extraction_id": e["id"],
                "title": "Reviewed original source",
                "source_language": "en-IN",
                "target_languages": ["hi-IN"],
                "reviewed_text": text or e["text"],
                "confirms_reviewed_extraction": True,
                "rights_confirmed": True,
            },
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def test_real_document_formats_and_original_bytes(self):
        fixtures = [
            ("article.txt", b"City bulletin.\n\nSecond paragraph", "City bulletin."),
            (
                "article.md",
                b"# Main headline\n\nReporting details.",
                "Reporting details.",
            ),
            ("article.docx", make_docx(), "Authorized interview details."),
            (
                "article.pdf",
                make_pdf("A readable PDF article."),
                "A readable PDF article.",
            ),
        ]
        for name, raw, text in fixtures:
            d = self.save(name, raw)
            e = d["extractions"][0]
            self.assertIn(e["status"], ("extracted", "partial"), e)
            self.assertIn(text, e["text"])
            self.assertEqual(d["sha256"], digest(raw))
            self.assertEqual(
                self.get("/newsroom/imports/" + d["id"] + "/download").content, raw
            )
            self.assertEqual(
                self.get("/newsroom/imports/" + d["id"], self.outsider).status_code, 404
            )
        self.assertEqual(
            self.upload("secret.txt", b"no rights", False).status_code, 422
        )

    def test_unreadable_and_active_documents_never_create_fake_article(self):
        bad = [
            ("bad.txt", b"\x00binary"),
            (
                "unsafe.docx",
                make_docx('<!DOCTYPE foo [<!ENTITY x "boom">]><foo>&x;</foo>'),
            ),
            ("scan.pdf", make_pdf()),
            ("fake.pdf", b"not a PDF"),
        ]
        for name, raw in bad:
            d = self.save(name, raw)
            e = d["extractions"][0]
            self.assertIn(e["status"], ("unreadable", "needs_ocr"), e)
            self.assertEqual(e["text"], "")
            r = self.post(
                "/newsroom/imports/" + d["id"] + "/story",
                {
                    "extraction_id": e["id"],
                    "title": "No invented source",
                    "source_language": "en-IN",
                    "target_languages": ["hi-IN"],
                    "reviewed_text": "Pretend this is extraction",
                    "confirms_reviewed_extraction": True,
                    "rights_confirmed": True,
                },
            )
            self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(self.get("/newsroom/stories").json()["total"], 0)

    def test_story_history_attachments_roles_and_archive(self):
        d = self.save("article.txt", b"One hundred buses.")
        story = self.newstory(d)
        sid = story["id"]
        path = "/newsroom/stories/" + sid
        self.assertEqual(
            self.get(path + "/lifecycle").json()["state"], "source_imported"
        )
        self.assertEqual(
            self.get(path + "/attachments", self.outsider).status_code, 404
        )
        self.assertEqual(
            self.post(path + "/review-request", {"version": 1, "confirm": True}).json()[
                "state"
            ],
            "editorial_review",
        )
        src = story["source"]
        self.assertEqual(
            self.post(
                path + "/sources/approve",
                {
                    "version": 1,
                    "checksum": src["checksum"],
                    "confirms_approved_source_and_claims": True,
                },
            ).status_code,
            200,
        )
        self.assertEqual(
            self.get(path + "/lifecycle").json()["state"], "source_approved"
        )
        d2 = self.save("new.txt", b"One hundred and ten buses.")
        e2 = d2["extractions"][0]
        r = self.post(
            path + "/sources/import",
            {
                "document_id": d2["id"],
                "extraction_id": e2["id"],
                "expected_version": 1,
                "title": "Updated",
                "reviewed_text": e2["text"],
                "reason": "Source changed",
                "rights_confirmed": True,
                "confirms_reviewed_extraction": True,
            },
        )
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(
            self.get(path + "/lifecycle").json()["state"], "stale_following_revision"
        )
        self.assertIn(
            "One hundred and ten",
            self.get(path + "/source-diff?base=1&head=2").json()["diff"],
        )
        r = self.post(
            path + "/sources/restore",
            {
                "version": 1,
                "expected_version": 2,
                "reason": "Restore as new draft",
                "confirm": True,
            },
        )
        self.assertEqual(r.status_code, 201, r.text)
        self.assertFalse(r.json()["source"]["approved"])
        self.assertEqual(r.json()["source"]["version"], 3)
        self.assertEqual(len(self.get(path + "/attachments").json()["items"]), 2)
        self.assertEqual(len(self.get(path + "/attachments").json()["source_links"]), 3)
        self.assertEqual(
            self.post(
                path + "/notes", {"version": 3, "text": "Editorial note"}
            ).status_code,
            201,
        )
        self.assertEqual(
            self.post(path + "/archive", {"archived": True, "confirm": True}).json()[
                "state"
            ],
            "archived",
        )
        self.assertEqual(
            self.post(path + "/notes", {"version": 3, "text": "Blocked"}).status_code,
            409,
        )
        self.assertEqual(self.get(path + "/attachments/" + d["id"]).status_code, 200)
        self.assertEqual(
            self.post(
                path + "/archive", {"archived": False, "confirm": True}
            ).status_code,
            200,
        )

    def test_audio_library_recording_retention_and_attachments(self):
        wid = self.post("/workspaces", {"name": "Fixture workspace"}).json()["id"]
        r = self.owner.post(
            "/api/v1/audio/upload",
            headers=self.headers,
            data={
                "workspace_id": wid,
                "rights_confirmed": "true",
                "declared_source": "uploaded",
            },
            files={"files": ("fixture.wav", tone(185), "audio/wav")},
        )
        self.assertEqual(r.status_code, 201, r.text)
        audio = r.json()["items"][0]
        r = self.post(
            "/newsroom/imports/recordings",
            {
                "asset_id": audio["id"],
                "attribution": "Authorized fixture interview",
                "rights_confirmed": True,
            },
        )
        self.assertEqual(r.status_code, 201, r.text)
        doc = r.json()
        self.assertEqual(doc["sha256"], audio["checksum"])
        self.assertFalse(doc["extractions"])
        trimmed = self.post(
            "/audio/" + audio["id"] + "/trim",
            {"start_ms": 0, "end_ms": min(500, audio["duration_ms"]), "confirm": True},
        )
        self.assertIn(trimmed.status_code, (200, 201), trimmed.text)
        derivative = trimmed.json()
        body = {
            "asset_id": derivative["id"],
            "attribution": "Edited interview fixture",
            "rights_confirmed": True,
        }
        self.assertEqual(
            self.post("/newsroom/imports/recordings", body).status_code, 422
        )
        disclosed = self.post(
            "/newsroom/imports/recordings",
            {**body, "confirms_recording_origin_disclosure": True},
        )
        self.assertEqual(disclosed.status_code, 201, disclosed.text)
        self.assertEqual(disclosed.json()["recording_source_type"], "processed")
        self.assertIn(
            "not original interview evidence", disclosed.json()["recording_disclosure"]
        )
        self.assertNotEqual(disclosed.json()["sha256"], doc["sha256"])
        story = self.newstory(self.save("story.txt", b"Authorized narrative."))
        path = "/newsroom/stories/" + story["id"]
        self.assertEqual(
            self.post(
                path + "/attachments",
                {"document_id": doc["id"], "confirms_story_members_may_read": True},
            ).status_code,
            200,
        )
        self.assertEqual(len(self.get(path + "/attachments").json()["items"]), 2)
        recording = path + "/attachments/" + doc["id"]
        self.assertEqual(
            self.get(recording + "/stream", self.outsider).status_code, 404
        )
        invite = self.post(
            path + "/invites",
            {"role": "reviewer", "confirms_private_story_access": True},
        ).json()
        claim = self.post(
            "/newsroom/invites/claim", {"code": invite["code"]}, self.outsider
        )
        self.assertEqual(claim.status_code, 200, claim.text)
        detail = self.get(recording, self.outsider).json()
        self.assertIsNone(detail["audio_asset"])
        self.assertTrue(detail["recording_available"])
        self.assertEqual(
            self.get("/audio/" + audio["id"], self.outsider).status_code, 404
        )
        response = self.outsider.get(
            "/api/v1" + recording + "/download", headers={"Range": "bytes=0-31"}
        )
        self.assertEqual(response.status_code, 206, response.text)
        self.assertEqual(response.content, tone(185)[:32])
        self.assertNotIn(audio["id"], response.headers["Content-Disposition"])
        stream = self.outsider.get(
            "/api/v1" + recording + "/stream", headers={"Range": "bytes=0-31"}
        )
        self.assertEqual(stream.status_code, 206)
        self.assertEqual(
            stream.headers["X-Shruti-Audio-Sha256"], audio["analysis_checksum"]
        )
        member = self.get(path + "/members").json()["members"][0]["user_id"]
        self.assertEqual(
            self.post(
                path + "/members/" + member + "/revoke", {"confirm": True}
            ).status_code,
            200,
        )
        self.assertEqual(
            self.get(recording + "/download", self.outsider).status_code, 404
        )
        self.assertEqual(
            self.get(recording + "/stream", self.outsider).status_code, 404
        )

    def test_interview_transcript_exact_source_and_immutable_draft(self):
        wid = self.post("/workspaces", {"name": "Interview fixture"}).json()["id"]

        def recording(hz):
            r = self.owner.post(
                "/api/v1/audio/upload",
                headers=self.headers,
                data={
                    "workspace_id": wid,
                    "rights_confirmed": "true",
                    "declared_source": "uploaded",
                },
                files={"files": ("fixture.wav", tone(hz), "audio/wav")},
            )
            self.assertEqual(r.status_code, 201, r.text)
            a = r.json()["items"][0]
            d = self.post(
                "/newsroom/imports/recordings",
                {
                    "asset_id": a["id"],
                    "attribution": "Fixture recording",
                    "rights_confirmed": True,
                },
            ).json()
            return a, d

        a, d = recording(190)
        _, different = recording(200)
        enabled = replace(
            self.settings,
            live_enabled=True,
            live_owner="local:owner@example.invalid",
            foundation_enabled=True,
            foundation_free_credits=True,
            foundation_call_cap=1,
            provider_key="fixture-not-real-key",
        )
        self.app.state.settings = enabled
        body = {
            "asset_id": a["id"],
            "idempotency_key": "interview-one",
            "language": "en-IN",
            "mode": "verbatim",
            "timestamp_granularity": "word",
            "permits_provider_processing": True,
            "confirms_free_credits_and_no_billing": True,
        }
        r = self.post("/transcription/jobs", body)
        self.assertEqual(r.status_code, 202, r.text)
        job = r.json()

        def mocked(req):
            self.assertEqual(req.url.host, "api.sarvam.ai")
            return httpx.Response(
                200,
                json={
                    "transcript": "Fixture interview",
                    "language_code": "en-IN",
                    "words": [
                        {"text": "Fixture", "start": 0.1, "end": 0.2},
                        {"text": "interview", "start": 0.3, "end": 0.5},
                    ],
                },
            )

        self.assertTrue(
            jobs.process_one(
                self.db,
                enabled,
                lambda s: SarvamAdapter(
                    s, httpx.MockTransport(mocked), sleep=lambda _: None
                ),
            )
        )
        reconcile_one(self.db, enabled)
        state = self.get("/transcription/jobs/" + job["id"]).json()
        self.assertEqual(state["status"], "completed", state)
        body = {
            "transcript_id": state["transcript_id"],
            "version": 1,
            "confirms_transcript_import": True,
        }
        self.assertEqual(
            self.post(
                "/newsroom/imports/" + different["id"] + "/transcript", body
            ).status_code,
            409,
        )
        r = self.post("/newsroom/imports/" + d["id"] + "/transcript", body)
        self.assertEqual(r.status_code, 200, r.text)
        ex = r.json()
        self.assertEqual(ex["text"], "Fixture interview")
        self.assertEqual(ex["method"], "transcript")
        self.assertEqual(
            self.post("/newsroom/imports/" + d["id"] + "/transcript", body).json()[
                "id"
            ],
            ex["id"],
        )
        imported = self.get("/newsroom/imports/" + d["id"]).json()
        self.assertFalse(self.newstory(imported)["source"]["approved"])

    def test_url_restricted_content_no_storage_and_redirect_ssrf(self):
        canonical = "https://public-news.org/story"
        with patch(
            "shruti_backend.newsroom.ingestion.fetch",
            return_value=(
                canonical,
                "text/html",
                "utf-8",
                b"<article><p>Accessible report.</p><p hidden>Hidden text.</p></article>",
            ),
        ):
            r = self.post(
                "/newsroom/imports/url",
                {
                    "url": canonical,
                    "attribution": "Publisher",
                    "rights_confirmed": True,
                },
            )
            self.assertEqual(r.status_code, 201, r.text)
            self.assertEqual(r.json()["extractions"][0]["text"], "Accessible report.")
        with patch(
            "shruti_backend.newsroom.ingestion.fetch",
            return_value=(
                canonical,
                "text/html",
                "utf-8",
                b'<article><p>Secret story</p><div class="paywall">Subscribe</div></article>',
            ),
        ):
            r = self.post(
                "/newsroom/imports/url",
                {
                    "url": canonical,
                    "attribution": "Publisher",
                    "rights_confirmed": True,
                },
            )
            self.assertEqual(r.status_code, 422, r.text)
        self.assertEqual(len(self.get("/newsroom/imports").json()["items"]), 1)
        for url in (
            "http://127.0.0.1/secret",
            "http://localhost/a",
            "http://169.254.169.254/",
            "http://example.org:8080/",
            "https://user@example.org/a",
            "https://example.org/?token=bad",
            "https://evil.internal/a",
            "https://a.org\\@evil.org",
        ):
            with self.assertRaises(HTTPException):
                ingestion_url.target(url)
        for ip in (
            "10.0.0.1",
            "::1",
            "169.254.169.254",
            "224.0.0.1",
            "::ffff:8.8.8.8",
            "64:ff9b::a00:1",
            "fd00::1",
        ):
            self.assertTrue(ingestion_url.blocked(ip), ip)
        self.assertFalse(ingestion_url.blocked("8.8.8.8"))
        with (
            patch(
                "shruti_backend.newsroom.ingestion_url.socket.getaddrinfo",
                return_value=[
                    (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
                    (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443)),
                ],
            ),
            self.assertRaises(HTTPException),
        ):
            ingestion_url.public_ips("public-news.org", 443, 3)

    def test_ocr_gate_disabled_and_fixture_success(self):
        d = self.save("scan.pdf", make_pdf())
        path = "/newsroom/imports/" + d["id"] + "/ocr"
        payload = {
            "expected_page_count": 1,
            "language": "hi-IN",
            "content_type": "printed",
            "permits_provider_processing": True,
            "confirms_free_credits_and_no_billing": True,
        }
        self.assertEqual(d["ocr_page_count"], 1)
        self.assertEqual(
            self.post(path, {**payload, "expected_page_count": 2}).status_code, 409
        )
        r = self.post(path, payload)
        self.assertEqual(r.status_code, 503, r.text)
        # Run the real adapter against a mock transport with a dummy key only.
        enabled = replace(
            self.settings,
            live_enabled=True,
            live_owner="local:owner@example.invalid",
            foundation_enabled=True,
            foundation_free_credits=True,
            foundation_call_cap=1,
            provider_key="fixture-not-real-key",
        )
        self.app.state.settings = enabled
        r = self.post(path, payload)
        self.assertEqual(r.status_code, 202, r.text)
        jid = r.json()["id"]
        self.assertEqual(self.post(path, payload).json()["id"], jid)
        called = []

        def handle(req):
            called.append((req.method, req.url.path))
            self.assertEqual(req.url.host, "api.sarvam.ai")
            if req.method == "POST":
                return httpx.Response(202, json={"job_id": "mock-job"})
            if req.url.path.endswith("/status"):
                return httpx.Response(
                    200, json={"job_id": "mock-job", "status": "completed"}
                )
            return httpx.Response(
                200,
                json={
                    "job_id": "mock-job",
                    "status": "completed",
                    "type": "digitise",
                    "documents": [
                        {
                            "status": "completed",
                            "partial": False,
                            "page_count": 1,
                            "pages": [
                                {
                                    "page_num": 1,
                                    "status": "completed",
                                    "blocks": [
                                        {
                                            "text": "OCR fixture",
                                            "layout_tag": "text",
                                            "reading_order": 0,
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                },
            )

        self.assertTrue(
            jobs.process_one(
                self.db,
                enabled,
                lambda s: SarvamAdapter(
                    s, httpx.MockTransport(handle), sleep=lambda _: None
                ),
            )
        )
        e = self.post(path + "/materialize", {}).json()
        self.assertEqual(e["text"], "OCR fixture")
        self.assertEqual(e["method"], "sarvam_document")
        self.assertEqual(e["sections"][0]["page"], 1)
        self.assertEqual(self.post(path + "/materialize", {}).json()["id"], e["id"])
        self.assertEqual(len(called), 3)


if __name__ == "__main__":
    unittest.main()
