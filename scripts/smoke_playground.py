"""Browser and generated client smoke using only disposable local fixture state."""
import json
import os
import subprocess
import sys
import tempfile
from http.cookiejar import MozillaCookieJar
from pathlib import Path

import httpx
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
        email = "playground-test@example.invalid"
        password = "FixtureOnlyPassword2026!"
        response = context.request.post(base + "/api/v1/auth/register", headers=smoke.HEADERS, data={
            "name": "Playground fixture", "email": email, "password": password, "accepted": True,
        })
        assert response.ok
        workspace = context.request.post(base + "/api/v1/workspaces", headers=smoke.HEADERS, data={"name":"Playground fixture"})
        assert workspace.status == 201
        wid = workspace.json()["id"]
        page.goto(base + "/api-playground")
        expect(page.get_by_role("heading", name="API Playground")).to_be_visible()
        page.get_by_role("button", name="Send request").click()
        expect(page.get_by_text("HTTP 200", exact=False)).to_be_visible()
        assert json.loads(page.get_by_test_id("playground-response").inner_text())["status"] == "ok"
        # Upload test-only PCM bytes through actual browser multipart handling.
        page.get_by_role("button", name="POST Upload audio", exact=False).click()
        page.get_by_label("Workspace ID").fill(wid)
        raw=smoke.fixture_wav()
        page.get_by_label("Audio file").set_input_files({"name":"playground-fixture.wav","mimeType":"audio/wav","buffer":raw})
        expect(page.get_by_role("button",name="Send request")).to_be_disabled()
        page.get_by_text("I have the rights and required consent", exact=False).click()
        page.get_by_role("button",name="Send request").click()
        expect(page.get_by_text("HTTP 201", exact=False)).to_be_visible()
        data=json.loads(page.get_by_test_id("playground-response").inner_text())
        aid=data["items"][0]["id"]
        download=page.get_by_role("link",name="Download audio · "+aid)
        expect(download).to_be_visible()
        downloaded=context.request.get(base+download.get_attribute("href"))
        assert downloaded.ok and downloaded.body()==raw
        # Generated Python and Bash snippets execute the same authenticated GET.
        page.get_by_role("button",name="GET Audio metadata",exact=False).click()
        page.get_by_label("aid · path · required").fill(aid)
        page.get_by_role("button",name="Send request").click()
        expect(page.get_by_text("HTTP 200",exact=False)).to_be_visible()
        assert json.loads(page.get_by_test_id("playground-response").inner_text())["id"]==aid
        with tempfile.TemporaryDirectory() as folder:
            jar=MozillaCookieJar(str(Path(folder)/"fixture-cookies.txt"))
            with httpx.Client(cookies=jar, timeout=15, trust_env=False) as client:
                r=client.post(base+"/api/v1/auth/login",headers=smoke.HEADERS,json={"email":email,"password":password})
                assert r.status_code==200
                # Match the documented bootstrap's host-only localhost jar.
                for cookie in list(jar):
                    if cookie.domain == "localhost.local" and not cookie.domain_specified:
                        jar.clear(cookie.domain, cookie.path, cookie.name)
                        cookie.domain = "localhost"
                        jar.set_cookie(cookie)
                jar.save(ignore_discard=True)
            env={k:v for k,v in os.environ.items() if not k.startswith(("SARVAM_","SHRUTI_")) and not k.lower().endswith("_proxy")}
            env.update(SHRUTI_ORIGIN=base,SHRUTI_COOKIE_JAR=jar.filename)
            snippet=page.locator("pre").filter(has_text="import os, json, httpx").inner_text()
            proc=subprocess.run([sys.executable,"-c",snippet],env=env,capture_output=True,text=True,timeout=30)
            assert proc.returncode == 0, proc.stderr
            assert proc.stdout.startswith("200 ") and aid in proc.stdout
            # Bash/curl are optional on Windows; the generated Bash command
            # is tested when both binaries are installed.
            import shutil
            if shutil.which("bash") and shutil.which("curl"):
                page.get_by_role("button",name="cURL",exact=True).click()
                snippet=page.locator("pre").filter(has_text="curl --include").inner_text()
                proc=subprocess.run(["bash","-c",snippet],env=env,capture_output=True,text=True,timeout=30)
                assert proc.returncode == 0, proc.stderr
                assert "HTTP/1.1 200" in proc.stdout and aid in proc.stdout, proc.stdout[:250]
        # Honest validation and resource errors; no fake completed state.
        page.get_by_label("aid · path · required").fill("0"*32)
        page.get_by_role("button",name="Send request").click()
        expect(page.get_by_text("HTTP 404",exact=False)).to_be_visible()
        assert json.loads(page.get_by_test_id("playground-response").inner_text())["error"]["code"]=="not_found"
        # The agent catalog opens scoped drafts only. Verify persisted history
        # and the dedicated approval link, without approving or dispatching.
        page.get_by_role("button",name="POST Create editorial agent session",exact=False).click()
        page.get_by_label("JSON request body",exact=False).fill(json.dumps({"workspace_id":wid,"title":"Playground draft fixture"}))
        page.get_by_role("button",name="Send request").click()
        expect(page.get_by_text("HTTP 201",exact=False)).to_be_visible()
        sid=json.loads(page.get_by_test_id("playground-response").inner_text())["id"]
        page.get_by_role("button",name="POST Draft editorial agent operation",exact=False).click()
        page.get_by_label("sid · path · required").fill(sid)
        page.get_by_label("JSON request body",exact=False).fill(json.dumps({"instruction":"Find recordings in my workspace","calls":[{"tool":"find_audio_assets","arguments":{}}]}))
        page.get_by_role("button",name="Send request").click()
        expect(page.get_by_text("HTTP 201",exact=False)).to_be_visible()
        ops=json.loads(page.get_by_test_id("playground-response").inner_text())["operations"]
        assert ops and ops[0]["status"]=="awaiting_approval" and ops[0]["output"] is None
        expect(page.get_by_role("link",name="Open Editorial Agent to review and approve exact proposals")).to_be_visible()
        page.get_by_role("button",name="GET Editorial agent operation history",exact=False).click()
        page.get_by_label("sid · path · required").fill(sid)
        page.get_by_role("button",name="Send request").click()
        expect(page.get_by_text("HTTP 200",exact=False)).to_be_visible()
        assert json.loads(page.get_by_test_id("playground-response").inner_text())["items"][0]["id"]==ops[0]["id"]
        # Real private export from the exact audio source; no speech provider.
        page.get_by_role("button",name="POST Create private artifact",exact=False).click()
        page.get_by_label("JSON request body",exact=False).fill(json.dumps({"kind":"audio","resource_id":aid,"format":"original"}))
        page.get_by_role("button",name="Send request").click()
        expect(page.get_by_text("HTTP 201",exact=False)).to_be_visible()
        eid=json.loads(page.get_by_test_id("playground-response").inner_text())["id"]
        href=page.get_by_role("link",name="Download artifact · "+eid).get_attribute("href")
        r=context.request.get(base+href)
        assert r.ok and r.body()==raw
        page.get_by_role("button",name="POST Generate speech",exact=False).click()
        expect(page.get_by_role("button",name="Send request")).to_be_disabled()
        page.set_viewport_size({"width":390,"height":844})
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        assert not errors, errors
        browser.close()
    print("PASS: real Playground HTTP status, actual fixture upload/checksum download, generated Python/cURL, 404, scoped agent draft/history, private export, provider approval gate, mobile layout.")


if __name__ == "__main__":
    smoke.browser_flow=browser_flow
    smoke.main()
