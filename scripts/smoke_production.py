"""Optional browser smoke for the private production tools, using only a disposable database.

Requires a built frontend, Playwright/Chromium and FFmpeg. No external provider or real
speech-quality evidence is used. Run from the repository root.
"""
from hashlib import sha256

from playwright.sync_api import expect, sync_playwright

import smoke_workspace as smoke


def browser_flow(args):
    with sync_playwright() as pw:
        launch = {"headless": True}
        if args.chromium_executable:
            launch["executable_path"] = args.chromium_executable
        if args.no_sandbox:
            launch["args"] = ["--no-sandbox", "--disable-dev-shm-usage"]
        browser = pw.chromium.launch(**launch)
        context = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        base = smoke.BASE
        headers = smoke.HEADERS

        def post(path, body, expected=None):
            r = context.request.post(base + "/api/v1" + path, headers=headers, data=body)
            if expected:
                assert r.status == expected, (path, r.status, r.text())
            else:
                assert r.ok, (path, r.status, r.text())
            return r.json()

        def get(path):
            r = context.request.get(base + "/api/v1" + path)
            assert r.ok, (path, r.status, r.text())
            return r.json()

        def select(value):
            page.locator("select").filter(
                has=page.locator(f'option[value="{value}"]')
            ).first.select_option(value)

        post("/auth/register", {"name": "Production fixture", "email": "production-test@example.invalid", "accepted": True, "password": "FixtureOnlyPassword2026!"})
        wid = post("/workspaces", {"name": "Production browser fixture"})["id"]
        raw = smoke.fixture_wav()
        upload = context.request.post(base + "/api/v1/audio/upload", headers=headers, multipart={
            "workspace_id": wid, "rights_confirmed": "true", "declared_source": "uploaded",
            "file": {"name": "calibration.wav", "mimeType": "audio/wav", "buffer": raw},
        })
        assert upload.ok, upload.text()
        aid = upload.json()["items"][0]["id"]

        # User-designed test, not an organizer-provided dataset or speech result.
        suite = post("/beta-lab/suites", {
            "workspace_id": wid, "title": "Browser calibration suite", "model": "bulbul:v3",
            "language": "en-IN", "voices": ["shubh"], "cases": [{
                "key": "count", "expected": [{"key": "count", "kind": "number", "value": "10"}],
                "baseline": {"text": "The count is 10 today.", "bindings": {"count": "10"}},
                "variants": [{"label": "Number wording", "category": "number_format",
                              "text": "The count is ten today.", "bindings": {"count": "ten"}}],
            }],
        })
        plan = post("/beta-lab/suites/" + suite["id"] + "/plan", {"concurrency": 1, "supervised": True})
        assert plan["max_requests"] == 4 and plan["status"] == "draft"
        assert plan["manifest"]["supervised"] and plan["manifest"]["asr_timestamp_granularity"] == "word"
        assert plan["next_supervised_step"] is None
        assert get("/hub/search?resource_type=beta_run&q=Browser%20calibration")["total"] == 1
        # Explicitly verify live-gated execution cannot be triggered.
        post("/beta-lab/runs/" + plan["id"] + "/approve", {
            "manifest_checksum": plan["manifest_checksum"], "max_requests": plan["max_requests"],
            "confirms_same_meaning": True, "confirms_independent_fluent_text_review": True,
            "permits_provider_processing": True, "confirms_free_credits_and_no_billing": True,
        }, 503)
        page.goto(base + "/labs/beta?run=" + plan["id"])
        expect(page.get_by_role("heading", name="Browser calibration suite", exact=True)).to_be_visible(timeout=20000)
        expect(page.get_by_text("Maximum 4 requests", exact=False)).to_be_visible()
        expect(page.get_by_role("checkbox", name="Supervised execution:", exact=False)).to_be_checked()
        expect(page.get_by_role("button", name="Approve reviewed plan (no provider call)")).to_be_disabled()
        assert page.get_by_role("button", name="Approve one next request").count() == 0
        assert get("/beta-lab/runs/" + plan["id"])["status"] == "draft"

        # Create a local agent session and perform an actual workspace-scoped search.
        page.goto(base + "/hub/editorial-agent")
        expect(page.get_by_role("heading", name="Editorial & research agent")).to_be_visible()
        page.get_by_label("Session title").fill("Browser agent")
        select(wid)
        page.get_by_role("button", name="Create private session").click()
        expect(page.get_by_role("heading", name="Browser agent")).to_be_visible()
        page.get_by_label("Instruction").fill("Find audio recordings")
        page.get_by_role("button", name="Prepare execution plan").click()
        expect(page.get_by_text("I approve this exact operation and its selected resources.")).to_be_visible()
        page.get_by_text("I approve this exact operation and its selected resources.").click()
        page.get_by_role("button", name="Approve exact operation").click()
        expect(page.get_by_text("Stored tool output")).to_be_visible()
        sid = get("/agent/sessions")["items"][0]["id"]
        op = get("/agent/sessions/" + sid + "/operations")["items"][0]
        assert op["status"] == "completed" and aid in str(op["output"])

        # The UI produces an actual retained byte-identical original file.
        page.goto(base + "/reports/production")
        expect(page.get_by_role("heading", name="Production exports & editorial releases")).to_be_visible()
        page.get_by_label("Select audio to export", exact=True).select_option(aid)
        page.get_by_role("button", name="Use recording", exact=True).click()
        page.get_by_role("button", name="Create private export").click()
        expect(page.get_by_role("link", name="Download actual file")).to_be_visible()
        href = page.get_by_role("link", name="Download actual file").get_attribute("href")
        downloaded = context.request.get(base + href)
        assert downloaded.ok and sha256(downloaded.body()).digest() == sha256(raw).digest()
        assert get("/hub/search?resource_type=production_export")["total"] == 1
        page.reload()
        expect(page.get_by_role("link", name="Download actual file")).to_be_visible()
        story = post("/newsroom/stories", {
            "title": "Unapproved browser story", "source_language": "en-IN", "target_languages": ["en-IN"],
            "segments": [{"key": "count", "text": "A fictional story.", "claims": []}], "rights_confirmed": True,
        })
        blocked = post("/newsroom/stories/" + story["id"] + "/production-release-plan", {"languages": ["en-IN"]})
        assert not blocked["ready"]
        for url in ("/labs/beta", "/hub/editorial-agent", "/reports/production"):
            page.set_viewport_size({"width": 390, "height": 844})
            page.goto(base + url)
            page.wait_for_timeout(600)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), url
        assert not errors, errors
        browser.close()
    print("PASS: supervised custom beta plan with zero dispatch, actual approved local agent search, private audio export and reload, unapproved release blocked, mobile workspace.")


if __name__ == "__main__":
    smoke.browser_flow = browser_flow
    smoke.main()
