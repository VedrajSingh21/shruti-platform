"""Test authentic access UI against an isolated offline Shruti server.

Only GET session-discovery failures/preview capabilities are simulated; the
successful local account capability response comes from the actual backend.
No provider is contacted, and no hosted workspace is created.
"""
from playwright.sync_api import expect, sync_playwright
import smoke_workspace as smoke

def browser_flow(args):
    with sync_playwright() as pw:
        options = {"headless": True, "args": ["--no-sandbox"] if args.no_sandbox else []}
        if args.chromium_executable:
            options["executable_path"] = args.chromium_executable
        browser = pw.chromium.launch(**options)
        page = browser.new_page(viewport={"width": 390, "height": 844})
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        for path in ("/signin", "/signup"):
            held = []
            def hold(route):
                held.append(route)
            page.route("**/api/v1/auth/session", hold)
            page.goto(smoke.BASE + path)
            expect(page.get_by_role("status")).to_have_text("Checking available workspace access…")
            expect(page.locator("input[type=password]")).to_have_count(0)
            expect(page.locator("input[type=email]")).to_have_count(0)
            # The test runner must see the request before responding.
            for _ in range(250):
                if held:
                    break
                page.wait_for_timeout(20)
            assert held, "No access-discovery request reached the browser fixture"
            held[0].fulfill(status=503, content_type="application/json", body='{"detail":"Fixture unavailable"}')
            expect(page.get_by_role("alert").filter(has_text="Workspace access is temporarily unavailable.")).to_be_visible()
            expect(page.locator("input[type=password]")).to_have_count(0)
            page.unroute("**/api/v1/auth/session", hold)
            page.get_by_role("button", name="Try again").click()
            expect(page.locator("input[type=password]")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        # Simulate only the hosted session capability to test the correct UI
        # without creating real hosted workspaces or using private data.
        session = {"emailConfigured": False, "googleConfigured": False, "githubConfigured": False,
                   "emailVerificationRequired": False, "hostedPublicPreview": True, "user": None}
        page.route("**/api/v1/auth/session", lambda route: route.fulfill(json=session))
        page.goto(smoke.BASE + "/signup")
        page.wait_for_url("**/signin")
        expect(page.get_by_role("heading", name="Explore Shruti")).to_be_visible()
        expect(page.get_by_text("Clearing browser cookies", exact=False)).to_be_visible()
        expect(page.get_by_role("button", name="Open workspace")).to_be_disabled()
        expect(page.locator("input[type=password]")).to_have_count(0)
        expect(page.get_by_role("link", name="Sign up", exact=False)).to_have_count(0)
        assert not errors, errors
        browser.close()
    print("PASS: both mobile access pages hide credentials during discovery/outage, retry actual local discovery, and hosted signup routes to clearly temporary browser workspace.")

if __name__ == "__main__":
    smoke.browser_flow = browser_flow
    smoke.main()
