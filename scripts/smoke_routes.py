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
        assert not errors, errors
        assert not failed_http, failed_http
        browser.close()
    print(f"PASS: {len(routes)} frontend routes, no failed same-origin API requests or missing route links; 9 mobile entry points; empty workspaces contain no fabricated recordings or listening scores.")


if __name__ == "__main__":
    smoke.browser_flow = browser_flow
    smoke.main()
