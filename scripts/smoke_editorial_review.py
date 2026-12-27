"""Browser test of invitation, scoped audio and genuine-attestation controls.

Seeded exclusively through isolated adapter unit-test fixtures. Calibration
WAV and mock transcript are NOT actual Sarvam or human listening evidence.
No provider calls occur. The browser server disables every provider gate.
"""
import os
import sqlite3
import sys
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
import smoke_workspace as m

sys.path.insert(0, str(m.ROOT / "backend"))
sys.path.insert(0, str(m.ROOT / "backend" / "tests"))

fixture_ids = {}


def seed(path):
    # Never load the developer's real credentials into fixture setup.
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("SHRUTI_", "SARVAM_", "GITHUB_CLIENT_", "GOOGLE_CLIENT_"))}
    env.update(SHRUTI_SKIP_DOTENV="1", SHRUTI_DATABASE=str(path), SHRUTI_ENABLE_LIVE="0", SHRUTI_FOUNDATION_ENABLE="0")
    with patch.dict(os.environ, env, clear=True):
        from test_newsroom_editions import EditionTest
        fixture = EditionTest("test_complete_edition_flow_and_stale_source")
        try:
            fixture.setUp()  # Stops the provider worker; process() uses MockTransport only.
            draft = fixture.post(fixture.base + "/translate", fixture.translation(["hi-IN"]), 202)["items"][0]
            fixture.process()
            edition = fixture.approve(fixture.post("/editions/" + draft["id"] + "/materialize", {}))
            endpoint = "/editions/" + edition["id"]
            fixture.post(endpoint + "/generate", {
                "version": edition["revision"]["version"], "checksum": edition["revision"]["checksum"],
                "model": "bulbul:v3", "voice": "shubh", **fixture.consent,
                "idempotency_key": "browser-review-generation-fixture",
            }, 202)
            fixture.process()
            g = fixture.get(endpoint)["generations"][0]
            fixture.post(endpoint + "/verify", {
                "generation_id": g["id"], **fixture.consent,
                "idempotency_key": "browser-review-transcript-fixture",
            }, 202)
            fixture.process()
            g = fixture.get(endpoint)["generations"][0]
            assert g["status"] == g["verifications"][0]["status"] == "completed"
            assert fixture.calls == ["/translate", "/text-to-speech", "/speech-to-text"]  # mocked only
            unrelated = fixture.post("/stories", {**fixture.payload, "title": "Unrelated private fixture"}, 201)
            fixture_ids.update(story=fixture.story["id"], edition=edition["id"], generation=g["id"],
                               asset=g["assembled_asset"], other=unrelated["id"],
                               checksum=g["audio_checksum"], transcript=g["verifications"][0]["transcript_checksum"])
            with sqlite3.connect(fixture.settings.database) as source, sqlite3.connect(path) as dest:
                source.backup(dest)
        finally:
            fixture.doCleanups()


def flow(args):
    base, headers = m.BASE, m.HEADERS
    sid,eid,gid,aid=(fixture_ids[x] for x in ("story","edition","generation","asset"))
    scoped="/api/v1/newsroom/editions/"+eid+"/generations/"+gid+"/review-audio"
    with sync_playwright() as pw:
        launch={"headless":True,"args":["--autoplay-policy=no-user-gesture-required"]}
        if args.chromium_executable: launch["executable_path"]=args.chromium_executable
        if args.no_sandbox: launch["args"] += ["--no-sandbox","--disable-dev-shm-usage"]
        browser=pw.chromium.launch(**launch)
        owner=browser.new_context(viewport={"width":1280,"height":900})
        reviewer=browser.new_context(viewport={"width":390,"height":844})
        for ctx,name in ((owner,"editor"),(reviewer,"outsider")):
            r=ctx.request.post(base+"/api/v1/auth/login",headers=headers,data={
                "email":name+"@example.invalid","password":"fixture-password-example",
            })
            assert r.ok,r.text()
        assert reviewer.request.get(base+scoped).status==404
        assert owner.request.get(base+scoped).status==403
        errors=[]
        page=owner.new_page(); page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(base+"/dashboard?story="+sid+"&tab=production")
        expect(page.get_by_role("heading",name="Authorized article")).to_be_visible(timeout=20000)
        page.locator("summary").filter(has_text="Independent editorial review").click()
        page.get_by_text("I am authorized to share this private story",exact=False).click()
        page.get_by_role("button",name="Create private reviewer invitation").click()
        code=page.get_by_label("Private reviewer invitation code",exact=True).input_value(timeout=15000)
        assert len(code)>=20
        # Owner cannot claim the invite, and the rejected self-claim does not consume it.
        assert owner.request.post(base+"/api/v1/newsroom/invites/claim",headers=headers,data={"code":code}).status==409
        expect(page.get_by_role("button",name="Record independent language review")).to_have_count(0)
        q=reviewer.new_page();q.on("pageerror",lambda e:errors.append(str(e)))
        q.goto(base+"/dashboard")
        q.locator("summary").filter(has_text="Join a private story review").click()
        q.get_by_label("Private story invitation code",exact=True).fill(code)
        expect(q.get_by_role("button",name="Accept private story invitation")).to_be_disabled()
        q.get_by_text("I agree to keep this story",exact=False).click()
        q.get_by_role("button",name="Accept private story invitation").click()
        expect(q.get_by_role("heading",name="Review current language narration")).to_be_visible(timeout=20000)
        expect(q.get_by_role("heading",name="Critical information to check by listening")).to_be_visible()
        expect(q.get_by_role("heading",name="Exact approved narration script")).to_be_visible()
        assert reviewer.request.get(base+"/api/v1/newsroom/stories/"+fixture_ids["other"]).status==404
        assert reviewer.request.get(base+"/api/v1/audio/"+aid+"/download").status==404
        assert reviewer.request.post(base+"/api/v1/newsroom/invites/claim",headers=headers,data={"code":code}).status==404
        media=q.get_by_label("Exact review narration",exact=True)
        assert media.get_attribute("src")==scoped
        attestation=q.get_by_text("I listened to the exact recording and reviewed pronunciation and source fidelity.",exact=True)
        button=q.get_by_role("button",name="Record independent language review")
        expect(button).to_be_disabled()
        expect(q.get_by_label("Editorial listening decision")).to_have_value("")
        # The real scoped endpoint serves actual immutable fixture bytes.
        # Playing the artificial fixture tests transport and UI only.
        media.evaluate("(audio)=>audio.play()")
        expect(q.get_by_role("checkbox",name="I listened to the exact recording and reviewed pronunciation and source fidelity.")).to_be_enabled(timeout=10000)
        attestation.click()
        q.get_by_label("Review note").fill("Disposable test fixture: no genuine spoken words or independent human evidence.")
        expect(button).to_be_disabled()
        q.get_by_label("Editorial listening decision").select_option("unresolved")
        button.click()
        expect(q.get_by_text("unresolved: Disposable test fixture",exact=False)).to_be_visible(timeout=20000)
        current=reviewer.request.get(base+"/api/v1/newsroom/editions/"+eid).json()["generations"][0]["reviews"][0]
        assert current["audio_checksum"]==fixture_ids["checksum"] and current["transcript_checksum"]==fixture_ids["transcript"]
        assert current["decision"]=="unresolved"
        assert q.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"),"reviewer mobile overflow"
        page.get_by_role("button",name="Manage private access").click()
        expect(page.get_by_text("reviewer · Claimed",exact=True)).to_be_visible(timeout=10000)
        page.on("dialog",lambda d:d.accept())
        page.get_by_role("button",name="Revoke membership").click()
        expect(page.get_by_role("button",name="Revoke membership")).to_have_count(0,timeout=10000)
        assert reviewer.request.get(base+scoped).status==404
        assert reviewer.request.get(base+"/api/v1/newsroom/stories/"+sid).status==404
        assert not errors,errors
        browser.close()
    print("PASS: owner-scoped one-time invite, self-claim denial, independent account entry, real calibration bytes, explicit unresolved fixture judgment pinned to checksums, unrelated asset/story denial, mobile, revoke. No provider calls or genuine human evidence.")


if __name__ == "__main__":
    m.browser_flow=flow
    m.main(prepare_database=seed)
