"""Optional real-browser smoke test with a disposable database and no provider access.

Run after building the frontend. Requires Python Playwright and its Chromium runtime.
Refuses to use existing port listeners; credentials never leave synthetic fixture state.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://localhost:3000"
HEADERS = {"Origin": BASE, "X-Shruti-Request": "1"}


def check_port(port):
    address = ("127.0.0.1", port)
    # A completed smoke leaves TCP connections in TIME_WAIT. A reusable
    # POSIX bind, like Uvicorn/Next use, must distinguish those from a real
    # active listener. Never reuse an existing application or its database.
    with socket.socket() as probe:
        probe.settimeout(0.5)
        if probe.connect_ex(address) == 0:
            raise SystemExit(f"Port {port} is in use. Stop the existing server first.")
    with socket.socket() as sock:
        if os.name == "posix":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        elif hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind(address)
        except OSError:
            raise SystemExit(f"Port {port} is in use. Stop the existing server first.") from None


def fixture_wav():
    output = io.BytesIO()
    with wave.open(output, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(8000)
        writer.writeframes(b"".join(struct.pack("<h", int(1200 * math.sin(2 * math.pi * 220 * i / 8000))) for i in range(8000)))
    return output.getvalue()


def browser_flow(args):
    with sync_playwright() as playwright:
        options = {"headless": True}
        if args.chromium_executable:
            options["executable_path"] = args.chromium_executable
        options["args"] = ["--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream"]
        if args.no_sandbox:
            options["args"] += ["--no-sandbox", "--disable-dev-shm-usage"]
        browser = playwright.chromium.launch(**options)
        context = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        # Register interactively only against this disposable loopback fixture server.
        page.goto(BASE + "/signup")
        expect(page.get_by_role("button", name="Sign up with GitHub")).to_be_disabled()
        expect(page.get_by_role("button", name="Sign up with Google")).to_be_disabled()
        page.locator("#signup-name").fill("Synthetic UI Tester")
        page.locator("#signup-email").fill("ui-test@example.invalid")
        page.locator("#signup-password").fill("ExampleOnlyPass2026!")
        page.locator("input[type=checkbox]").check()
        page.get_by_role("button", name="Create account", exact=True).click()
        page.wait_for_url("**/dashboard")
        # Actual browser MediaRecorder captures the synthetic browser test device only;
        # no production fallback, seeded sample, or external provider is used.
        page.goto(BASE + "/library")
        expect(page.get_by_role("heading", name="Audio Library", exact=True)).to_be_visible()
        expect(page.get_by_text("No recordings saved for this view.", exact=False)).to_be_visible()
        page.locator("summary").filter(has_text="Provider job history & usage").click()
        expect(page.get_by_text("There are no saved shared provider jobs.",exact=True)).to_be_visible()
        expect(page.get_by_text("Live execution is paused.",exact=False)).to_be_visible()

        page.get_by_text("I have permission and consent", exact=False).click()
        page.get_by_label("Upload audio files").set_input_files({"name":"browser-fixture.wav","mimeType":"audio/wav","buffer":fixture_wav()})
        expect(page.get_by_role("heading",name="browser-fixture",exact=True)).to_be_visible(timeout=20000)
        expect(page.get_by_label("Measured waveform from decoded samples")).to_be_visible()
        page.get_by_label("Display name").fill("Library browser fixture")
        page.get_by_label("Tags (comma-separated)").fill("browser,fixture")
        page.get_by_role("button",name="Save metadata").click()
        expect(page.get_by_role("heading",name="Library browser fixture",exact=True)).to_be_visible()
        original=page.get_by_role("link",name="Download original").get_attribute("href")
        result=context.request.get(BASE+original,headers={"Range":"bytes=0-15"})
        assert result.status==206 and result.body()==fixture_wav()[:16],result.status
        page.reload()
        page.get_by_role("button",name="Library browser fixture",exact=False).click()
        expect(page.get_by_label("Library audio")).to_be_visible()
        with page.expect_download() as info:
            page.get_by_role("link",name="Download original").click()
        assert info.value.path().read_bytes()==fixture_wav()
        # MediaRecorder test device; permission granted only in the disposable browser context.
        context.grant_permissions(["microphone"],origin=BASE)
        page.get_by_text("I have permission and consent",exact=False).click()
        page.get_by_role("button",name="Record microphone",exact=True).click()
        expect(page.get_by_text("Recording actual microphone audio",exact=True)).to_be_visible(timeout=10000)
        page.wait_for_timeout(1100)
        page.get_by_role("button",name="Stop recording",exact=True).click()
        expect(page.get_by_label("Microphone preview")).to_be_visible()
        page.get_by_role("button",name="Cancel recording",exact=True).click()
        expect(page.get_by_label("Microphone preview")).to_have_count(0)
        page.get_by_role("button",name="Record microphone",exact=True).click()
        expect(page.get_by_text("Recording actual microphone audio",exact=True)).to_be_visible()
        page.wait_for_timeout(1100)
        page.get_by_role("button",name="Stop recording",exact=True).click()
        expect(page.get_by_role("button",name="Retry recording",exact=True)).to_be_visible()
        page.get_by_role("button",name="Save actual recording",exact=True).click()
        expect(page.get_by_role("heading",name="microphone-",exact=False)).to_be_visible(timeout=20000)
        expect(page.get_by_label("Library audio")).to_be_visible()
        page.goto(BASE+"/labs/anatomy")
        page.get_by_label("Choose recording to inspect",exact=True).select_option(label="Library browser fixture · 0:01 · v1")
        page.get_by_role("button",name="Use recording",exact=True).click()
        page.get_by_role("button", name="Analyze recording", exact=True).click()
        expect(page.get_by_role("heading", name="Measured acoustic characteristics")).to_be_visible(timeout=20000)
        page.goto(BASE+"/dashboard")
        expect(page.get_by_role("heading", name="Newsroom.")).to_be_visible()
        # Import an actual TXT document generated solely for this isolated QA run.
        # No production sample or external journalism content is required.
        document = "Jaipur will introduce 150 electric buses.\n\nThe project budget is 75 crore rupees.\n\nThe first phase begins in March."
        page.get_by_role("button", name="Import story", exact=True).click()
        page.get_by_label("Source method").select_option("import")
        page.get_by_label("Source attribution").fill("Original disposable QA document")
        page.get_by_text("I am authorized to import", exact=False).click()
        page.get_by_label("Upload source document").set_input_files({"name":"authored-qa-story.txt","mimeType":"text/plain","buffer":document.encode()})
        page.get_by_role("button", name="Upload and extract locally").click()
        expect(page.get_by_role("heading", name="authored-qa-story.txt", exact=False)).to_be_visible(timeout=15000)
        page.locator("summary").filter(has_text="extracted").first.click()
        page.get_by_role("button", name="Use this reviewed extraction").click()
        expect(page.get_by_label("Editorial source draft")).to_have_value(document)
        page.get_by_label("Headline").fill("QA newsroom transport story")
        page.get_by_text("I confirm authorized use, reviewed source text", exact=False).click()
        page.get_by_role("button", name="Create source draft").click()
        expect(page.get_by_role("heading", name="QA newsroom transport story")).to_be_visible()
        page.get_by_role("button", name="Find numeric candidates").click()
        expect(page.get_by_text("Possible numeric excerpts", exact=False)).to_contain_text("150")
        page.get_by_label("Critical information").fill("number | 150 | 150")
        page.get_by_role("button", name="Save source claims").click()
        expect(page.get_by_text("SOURCE · SEGMENT-1 / REV 2", exact=False)).to_be_visible()
        page.get_by_text("I reviewed all 3 source segments", exact=False).click()
        page.get_by_role("button", name="Confirm source claims", exact=True).click()
        expect(page.get_by_text("Source confirmed", exact=True)).to_be_visible()
        page.get_by_label("Narration script").fill("जयपुर में 150 इलेक्ट्रिक बसें शुरू की जाएँगी।")
        page.get_by_label("Claim rendering", exact=False).fill("150")
        page.get_by_role("button", name="Save script for rev 2").click()
        page.get_by_text("I confirm this exact translation/script", exact=False).click()
        page.get_by_role("button", name="Approve script", exact=True).click()
        expect(page.get_by_role("button", name="Prepare narration draft")).to_be_enabled()
        page.get_by_role("button", name="Prepare narration draft").click()
        expect(page.get_by_role("button", name="Generation draft saved", exact=False)).to_be_visible()
        page.get_by_text("I have rights to store this recording", exact=False).click()
        page.get_by_label("Attach narration recording").set_input_files({
            "name": "artificial-calibration.wav", "mimeType": "audio/wav", "buffer": fixture_wav()
        })
        expect(page.get_by_text("Stored narration", exact=False)).to_be_visible(timeout=15000)
        page.get_by_label("Transcript (screening context)").fill("जयपुर में 150 इलेक्ट्रिक बसें शुरू की जाएँगी।")
        page.get_by_role("button", name="Screen transcript").click()
        expect(page.get_by_text("Screen: literal screen pass", exact=False)).to_be_visible()
        # Calibration WAV and synthetic attestation test the controls, not actual speech.
        audio_url = page.get_by_label("Stored narration").get_attribute("src")
        assert context.request.get(BASE + audio_url).ok
        page.get_by_text("I listened to the actual recording", exact=False).click()
        page.get_by_text("I confirm AI-generated narration", exact=False).click()
        page.get_by_role("button", name="Approve audio", exact=True).click()
        expect(page.get_by_text("Recorded decision: approved", exact=False)).to_be_visible()
        page.reload()
        page.get_by_role("button", name="QA newsroom transport story").click()
        expect(page.get_by_text("Recorded decision: approved", exact=False)).to_be_visible()
        page.get_by_role("button", name="Edit source / correction").click()
        page.get_by_label("Correct source text").fill("Jaipur will introduce 175 electric buses.")
        page.get_by_label("Critical information").fill("number | 175 | 175")
        page.get_by_role("button", name="Apply source correction").click()
        expect(page.get_by_text("Jaipur will introduce 175 electric buses.", exact=True).first).to_be_visible()
        expect(page.get_by_text("Source changed.", exact=False)).to_be_visible()
        page.get_by_text("I reviewed all 3 source segments", exact=False).click()
        page.get_by_role("button", name="Confirm source claims", exact=True).click()
        expect(page.get_by_text("Source confirmed", exact=True)).to_be_visible()
        page.get_by_role("button", name="Corrections", exact=False).click()
        page.get_by_role("button", name="Inspect correction drafts").click()
        expect(page.get_by_text("Hindi · draft proposal", exact=False)).to_be_visible()
        page.get_by_role("button", name="Save exact correction draft", exact=False).click()
        expect(page.get_by_label("Narration script")).to_have_value("जयपुर में 175 इलेक्ट्रिक बसें शुरू की जाएँगी।")
        page.get_by_role("button", name="Evidence", exact=True).click()
        page.get_by_role("button", name="Check private release readiness").click()
        expect(page.get_by_role("button", name="Save private release")).to_have_count(0)
        with page.expect_download() as info:
            page.get_by_role("button", name="Export JSON").click()
        evidence = json.loads(info.value.path().read_text(encoding="utf8"))
        assert evidence["detail"]["source"]["version"] == 3 and evidence["corrections"]["items"]
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("button", name="Story & audio").click()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        page.set_viewport_size({"width": 1280, "height": 900})
        response = context.request.post(BASE + "/api/v1/datasets", headers=HEADERS, data={
            "name": "Synthetic calibration workspace", "language": "hi-IN", "license": "Original synthetic fixture",
        })
        assert response.ok, response.text()
        dataset_id = response.json()[0]["id"]
        response = context.request.post(BASE + "/api/v1/anatomy/inspect", headers=HEADERS, multipart={
            "file": {"name": "synthetic-fixture.wav", "mimeType": "audio/wav", "buffer": fixture_wav()},
            "rights_confirmed": "true", "source_type": "uploaded", "language": "hi-IN", "dataset_id": dataset_id,
        })
        assert response.ok, response.text()
        page.goto(BASE + "/hub/projects")
        expect(page.get_by_role("heading", name="Projects & validation")).to_be_visible()
        page.get_by_label("Project name").fill("Pilot reliability")
        page.get_by_label("Description").fill("Fictional local calibration only")
        page.get_by_role("button", name="Create private project").click()
        expect(page.get_by_text("Private project saved.")).to_be_visible()
        page.get_by_label("Owned resource").select_option(dataset_id)
        page.get_by_role("button", name="Attach", exact=True).click()
        expect(page.get_by_text("Owned resource linked.")).to_be_visible()
        page.get_by_label("Project name").fill("Pilot reliability revised")
        page.get_by_role("button", name="Save project changes").click()
        expect(page.get_by_text("Private project saved.")).to_be_visible()
        page.get_by_label("Dataset for validation").select_option(dataset_id)
        page.get_by_role("button", name="Queue validation").click()
        expect(page.get_by_text("Validation queued for that exact dataset version.")).to_be_visible()
        expect(page.get_by_text("succeeded", exact=True)).to_be_visible(timeout=15000)
        page.get_by_role("button", name="View result").click()
        expect(page.get_by_text("Byte-level integrity checks passed.", exact=False)).to_be_visible()
        with page.expect_download() as info:
            page.get_by_role("button", name="Export result").click()
        result = json.loads(info.value.path().read_text(encoding="utf8"))
        assert result["state"] == "succeeded" and result["result"]["valid_integrity"] and result["result"]["manifest_sha256"]
        page.goto(BASE + "/hub/agent")
        expect(page.get_by_role("button", name="Run research agent")).to_be_enabled(timeout=10000)
        page.get_by_label("Goal", exact=True).select_option("prepare_pair")
        expect(page.get_by_label("Fictional benchmark case")).to_have_value("P01")
        page.get_by_role("button", name="Run research agent").click()
        expect(page.get_by_role("heading", name="Exact controlled draft")).to_be_visible(timeout=15000)
        expect(page.get_by_role("button", name="Save approved draft")).to_be_disabled()
        page.get_by_text("I approve saving this exact private draft only.", exact=False).click()
        page.get_by_role("button", name="Save approved draft").click()
        expect(page.get_by_text("Draft saved:", exact=False)).to_be_visible(timeout=10000)
        with page.expect_download() as info:
            page.get_by_role("button", name="Export private audit").click()
        audit = json.loads(info.value.path().read_text(encoding="utf8"))
        assert audit["provider_calls"] == 0 and audit["applied_experiment"]
        experiment_id = audit["applied_experiment"]
        page.get_by_role("link", name="Open Experiment Repository").click()
        expect(page.get_by_text("Agent-prepared controlled speech pair draft", exact=True).first).to_be_visible()
        page.get_by_role("button", name="Inspect private evidence").first.click()
        expect(page.get_by_text("Exact saved evidence")).to_be_visible()
        with page.expect_download() as info:
            page.get_by_role("button", name="Export evidence JSON").first.click()
        exported = json.loads(info.value.path().read_text(encoding="utf8"))
        assert exported["payload"]["id"] == experiment_id and exported["payload_sha256"]
        anonymous = browser.new_context()
        assert anonymous.request.get(BASE + f"/api/v1/experiments/{experiment_id}/export").status == 401
        anonymous.close()
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(BASE + "/hub/agent")
        expect(page.get_by_role("heading", name="Research Agent")).to_be_visible()
        expect(page.get_by_role("button", name="Run research agent")).to_be_enabled(timeout=10000)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        page.goto(BASE + "/hub/projects")
        expect(page.get_by_role("heading", name="Projects & validation")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        page.locator("summary").filter(has_text="Account").click()
        page.get_by_role("button", name="Sign out", exact=True).click()
        page.wait_for_url("**/signin")
        assert context.request.get(BASE + "/api/v1/workspace").status == 401
        page.locator("#signin-email").fill("ui-test@example.invalid")
        page.locator("#signin-password").fill("ExampleOnlyPass2026!")
        page.get_by_role("button", name="Sign in", exact=True).click()
        page.wait_for_url("**/dashboard")
        assert context.request.get(BASE + "/api/v1/workspace").status == 200
        assert not errors, errors
        browser.close()
    print("PASS: actual audio library upload, range download, microphone preview/cancel/save, reload and Anatomy selection; durable newsroom, exact source/script/audio controls, correction proposals, private evidence, project lifecycle, PCM validation, agent approval, zero provider calls, private evidence export, anonymous denial, and mobile workspace")


def main(prepare_database=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium-executable", help="Optional path to a local Chromium runtime")
    parser.add_argument("--no-sandbox", action="store_true", help="Only for isolated test environments that require it")
    args = parser.parse_args()
    node = shutil.which("node")
    frontend = ROOT / "frontend"
    next_cli = frontend / "node_modules/next/dist/bin/next"
    if not node or not next_cli.is_file() or not (frontend / ".next/BUILD_ID").is_file():
        raise SystemExit("Install and build frontend first: npm --prefix frontend ci --legacy-peer-deps; npm --prefix frontend run build")
    check_port(3000)
    check_port(8000)
    # Inherit no actual application/provider/OAuth configuration from the shell.
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SHRUTI_", "SARVAM_", "GITHUB_CLIENT_", "GOOGLE_CLIENT_"))}
    with tempfile.TemporaryDirectory(prefix="shruti-workspace-smoke-") as directory:
        env.update(SHRUTI_DATABASE=str(Path(directory) / "synthetic.sqlite3"), SHRUTI_SKIP_DOTENV="1", SHRUTI_LOCAL_AUTH="1", SHRUTI_ENABLE_LIVE="0", SHRUTI_FOUNDATION_ENABLE="0", SHRUTI_APP_ORIGIN=BASE)
        if prepare_database is not None:
            prepare_database(Path(env["SHRUTI_DATABASE"]))
        processes = []
        try:
            processes.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "shruti_backend.main:app", "--host", "127.0.0.1", "--port", "8000", "--no-access-log"], cwd=ROOT / "backend", env=env))
            processes.append(subprocess.Popen([node, str(next_cli), "start", "--hostname", "127.0.0.1", "--port", "3000"], cwd=frontend, env=env))
            with httpx.Client(trust_env=False, timeout=1) as client:
                for _ in range(80):
                    if any(p.poll() is not None for p in processes):
                        raise RuntimeError("Test servers exited unexpectedly")
                    try:
                        if client.get(BASE + "/api/v1/ready").json().get("status") == "ready":
                            break
                    except (httpx.HTTPError, ValueError):
                        pass
                    time.sleep(0.25)
                else:
                    raise RuntimeError("Disposable test servers did not become ready")
            browser_flow(args)
        finally:
            for process in processes:
                if process.poll() is None:
                    process.terminate()
            for process in processes:
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    main()
