"""Open every frontend page against a disposable local backend and check navigation.

Run after the production build with Playwright and Chromium. No production account,
external requests, real-provider calls or performance assessments are involved.
"""
from urllib.parse import urlsplit
from playwright.sync_api import expect, sync_playwright
import smoke_workspace as smoke


def browser_flow(args):
    routes = sorted("/" + str(p.parent.relative_to(smoke.ROOT / "frontend/src/app")).replace("\\", "/").strip(".")
                    for p in (smoke.ROOT / "frontend/src/app").rglob("page.tsx"))
    routes = [r.rstrip("/") or "/" for r in routes]
    with sync_playwright() as pw:
        options = {"headless": True}
        if args.chromium_executable:
            options["executable_path"] = args.chromium_executable
        if args.no_sandbox:
            options["args"] = ["--no-sandbox", "--disable-dev-shm-usage"]
        browser = pw.chromium.launch(**options)
        context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        # Route smoke must never contact any external site.
        context.route("**/*", lambda route: route.continue_() if urlsplit(route.request.url).hostname in {"localhost", "127.0.0.1"} else route.abort())
        registration = context.request.post(smoke.BASE+"/api/v1/auth/register", headers=smoke.HEADERS, data={
            "name": "Route smoke fixture", "email": "route-smoke@example.invalid", "password": "FixtureOnlyPass2026!", "accepted": True,
        })
        assert registration.ok, registration.text()
        page = context.new_page()
        errors = []
        failed_http = []
        page.on("pageerror", lambda error: errors.append((page.url, str(error))))
        page.on("response", lambda r: failed_http.append((page.url, r.status, r.url)) if r.status >= 400 and r.url.startswith(smoke.BASE+"/api/v1/") else None)
        for path in routes:
            response = page.goto(smoke.BASE+path, wait_until="domcontentloaded")
            assert response and response.status == 200, (path, response.status if response else None)
            expect(page.get_by_role("heading").first).to_be_visible(timeout=15000)
            # Ensure mount-time same-origin API calls settle before moving away.
            page.wait_for_load_state("networkidle", timeout=15000)
            # Static navigation must point to a real route. /api links may download
            # private artifacts and are tested by their feature-specific suites.
            for href in page.locator("a[href^='/']").evaluate_all("links => links.map(a => a.getAttribute('href'))"):
                target = urlsplit(href).path.rstrip("/") or "/"
                if not target.startswith("/api/"):
                    assert target in routes, (path, href)
            body = page.locator("body").inner_text()
            assert "Application error: a client-side exception" not in body, path
            if path == "/dashboard":
                expect(page.get_by_text("Start with the source.")).to_be_visible()
                assert "Open example" not in body
            if path == "/library":
                expect(page.get_by_text("No recordings saved for this view.")).to_be_visible()
                assert page.get_by_label("Measured waveform from decoded samples").count() == 0
            if path == "/studio":
                expect(page.get_by_role("textbox", name="Paragraph 1", exact=True)).to_have_value("")
                expect(page.get_by_role("button", name="Queue generation")).to_be_disabled()
                assert "Expressive Condition" not in body
            if path == "/labs/comparison/legacy":
                expect(page.get_by_text("Select two actual recordings", exact=False)).to_be_visible()
                assert page.get_by_text("Save Listening Assessment").count() == 0
            print("PASS route", path, flush=True)
        assert not errors, errors
        assert not failed_http, failed_http
        # Small-screen key entry points. Other detailed browser suites exercise
        # saved-resource UI and byte downloads, not just empty route rendering.
        page.set_viewport_size({"width": 390, "height": 844})
        for path in ["/", "/dashboard", "/library", "/studio", "/labs/comparison", "/docs", "/labs/stress", "/hub/models", "/api-playground"]:
            page.goto(smoke.BASE+path, wait_until="domcontentloaded")
            expect(page.get_by_role("heading").first).to_be_visible()
            page.wait_for_load_state("networkidle", timeout=15000)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), path
        # Populated workspaces and long, valid names have larger intrinsic
        # select widths than the empty-state defaults. Exercise persisted data
        # through the actual authenticated API; never call a speech provider.
        def create(path, data):
            response = context.request.post(smoke.BASE + "/api/v1/" + path,
                                            headers=smoke.HEADERS, data=data)
            assert response.ok, response.text()
            return response.json()

        workspace_name = "Editorial workspace for an extended accessibility and mobile regression fixture"
        workspace = create("workspaces", {"name": workspace_name})
        collection_name = "Longer collection name for mobile review of retained audio and approved narration"
        collection = create("audio/collections", {"workspace_id": workspace["id"], "name": collection_name})
        response = context.request.post(smoke.BASE + "/api/v1/audio/upload", headers=smoke.HEADERS,
            multipart={"workspace_id": workspace["id"], "rights_confirmed": "true",
                       "declared_source": "uploaded",
                       "file": {"name": "mobile-calibration-fixture.wav", "mimeType": "audio/wav",
                                "buffer": smoke.fixture_wav()}})
        assert response.ok, response.text()
        asset = response.json()["items"][0]
        asset_title = "LongRecordingNameWithoutSpacesForCheckingIntrinsicLayoutAtSmallScreenWidthsInTheAudioLibrary"
        response = context.request.patch(smoke.BASE + "/api/v1/audio/" + asset["id"],
            headers=smoke.HEADERS, data={"display_name": asset_title, "collection": collection["id"]})
        assert response.ok, response.text()
        script_title = "Longer narration script title for testing retained editorial production drafts at small screen widths"
        create("studio/scripts", {"workspace_id": workspace["id"], "title": script_title,
            "model": "bulbul:v3", "sample_rate": 16000,
            "segments": [{"text": "नमस्ते, यह एक स्थानीय परीक्षण है।", "language": "hi-IN", "voice": "shubh"}],
            "glossary": []})
        failed_widths = []
        for path, label, option in [("/library?asset=" + asset["id"], "Audio workspace", workspace_name),
                                    ("/studio", "Saved scripts", script_title + " · v1")]:
            page.goto(smoke.BASE + path, wait_until="domcontentloaded")
            control = page.get_by_role("combobox", name=label, exact=True)
            expect(control.get_by_role("option", name=option, exact=True)).to_have_count(1)
            if path.startswith("/library"):
                expect(page.get_by_role("heading", name=asset_title, exact=True)).to_be_visible()
                expect(page.get_by_label("Library audio")).to_be_visible()
                expect(page.get_by_role("combobox", name="Collection", exact=True)).to_have_value(collection["id"])
            else:
                control.select_option(label=option)
                expect(page.get_by_role("textbox", name="Script title", exact=True)).to_have_value(script_title)
            page.wait_for_load_state("networkidle", timeout=15000)
            widths = page.evaluate("""() => ({viewport: innerWidth, document: document.documentElement.scrollWidth,
                outside: [...document.querySelectorAll("main *")].filter(el => {
                    const rect = el.getBoundingClientRect();
                    return rect.width > 0 && rect.right > innerWidth + 1;
                }).slice(0, 10).map(el => ({tag: el.tagName, label: el.getAttribute("aria-label"), width: el.getBoundingClientRect().width, right: el.getBoundingClientRect().right}))})""")
            print("Populated mobile", path, widths, flush=True)
            if widths["document"] > widths["viewport"] + 1:
                failed_widths.append((path, widths))
        assert not failed_widths, failed_widths
        # These are actual private test assets and drafts only. Generation stays disabled.
        expect(page.get_by_role("button", name="Queue generation")).to_be_disabled()
        # Long recording labels in the nested Comparison grid and the native
        # Anatomy file control must fit even at the narrowest tested width.
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            for path, label in [("/labs/anatomy", "Choose recording to inspect"),
                                ("/labs/comparison", "Library recording A")]:
                page.goto(smoke.BASE + path, wait_until="domcontentloaded")
                control = page.get_by_role("combobox", name=label, exact=True)
                expect(control.get_by_role("option", name=asset_title, exact=False)).to_have_count(1)
                control.select_option(asset["id"])
                page.get_by_role("button", name="Use recording", exact=True).first.click()
                if path.endswith("anatomy"):
                    expect(page.get_by_text("Selected: " + asset_title, exact=False)).to_be_visible()
                    expect(page.get_by_label("Upload recording", exact=True)).to_be_visible()
                else:
                    expect(page.get_by_label("Selected recording A", exact=True)).to_be_visible()
                page.wait_for_load_state("networkidle", timeout=15000)
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), (path, width)
        assert not errors, errors
        assert not failed_http, failed_http
        browser.close()
    print(f"PASS: {len(routes)} frontend routes, no failed same-origin API requests or missing route links; 9 empty mobile entry points plus populated Library, Studio, Anatomy and Comparison with long saved names; empty workspaces contain no fabricated recordings or listening scores.")


if __name__ == "__main__":
    smoke.browser_flow = browser_flow
    smoke.main()
