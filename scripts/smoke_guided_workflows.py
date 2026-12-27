"""Browser regression for the two guided workflows on a disposable, offline server.

Exercises user-authored fixture text and actual local fixture WAV bytes; no provider,
real journalism, independent listening verdict, or external service is contacted.
"""
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import expect,sync_playwright
import smoke_workspace as smoke


def browser_flow(args):
    with sync_playwright() as pw:
        options={"headless":True}
        if args.chromium_executable: options["executable_path"]=args.chromium_executable
        if args.no_sandbox: options["args"]=["--no-sandbox","--disable-dev-shm-usage"]
        browser=pw.chromium.launch(**options)
        ctx=browser.new_context(viewport={"width":1280,"height":900},reduced_motion="reduce")
        ctx.route("**/*",lambda r:r.continue_() if urlsplit(r.request.url).hostname in {"localhost","127.0.0.1"} or r.request.url.startswith(("blob:","data:")) else r.abort())
        resp=ctx.request.post(smoke.BASE+"/api/v1/auth/register",headers=smoke.HEADERS,data={"name":"Guide fixture","email":"guided@example.invalid","password":"FixtureOnlyPass2026!","accepted":True})
        assert resp.ok,resp.text()
        page=ctx.new_page();errors=[]
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto(smoke.BASE+"/dashboard")
        start=page.get_by_role("region",name="Start a workflow")
        expect(start.get_by_role("button",name="Start a news story",exact=False)).to_be_visible()
        for name,target in [("Generate narration","/studio"),("Upload a recording","/library#upload"),("Verify an existing recording","/verification"),("Run a voice experiment","/labs/beta")]:
            expect(start.get_by_role("link",name=name,exact=False)).to_have_attribute("href",target)
        expect(page.get_by_role("navigation",name="Workspace dock").get_by_role("link",name="Refine",exact=True)).to_have_count(0)
        adv=page.get_by_role("button",name="Advanced",exact=True);adv.click();expect(page.get_by_role("navigation",name="Workspace dock").get_by_role("link",name="Refine",exact=True)).to_be_visible();adv.click()
        start.get_by_role("button",name="Start a news story",exact=False).click()
        page.get_by_label("Headline").fill("Fictional guide story")
        page.get_by_label("Editorial source draft").fill("The municipal office will introduce 150 buses.")
        page.get_by_text("I confirm authorized use, reviewed source text",exact=False).click()
        page.get_by_role("button",name="Create source draft").click()
        expect(page.get_by_role("heading",name="Fictional guide story")).to_be_visible()
        guide=page.get_by_role("region",name="Story workflow progress")
        expect(guide.get_by_text("Next: Review source.",exact=False)).to_be_visible()
        page.get_by_label("Critical information").fill("number | 150 | 150")
        page.get_by_role("button",name="Save source claims").click()
        page.get_by_text("I reviewed all 1 source segments",exact=False).click()
        page.get_by_role("button",name="Confirm source claims").click()
        expect(guide.get_by_text("Next: Translate.",exact=False)).to_be_visible()
        script="नगर कार्यालय 150 बसें शुरू करेगा।"
        page.get_by_label("Narration script").fill(script)
        page.get_by_label("Claim rendering",exact=False).fill("150")
        page.get_by_role("button",name="Save script for rev 2").click()
        page.get_by_text("I confirm this exact translation/script",exact=False).click()
        page.get_by_role("button",name="Approve script",exact=True).click()
        expect(guide.get_by_text("Next: Generate.",exact=False)).to_be_visible()
        link=page.get_by_role("link",name="Open approved script in Studio",exact=True)
        query=parse_qs(urlsplit(link.get_attribute("href")).query);sid=query["story"][0]
        link.click();page.on("dialog",lambda dialog:dialog.accept())
        expect(page.get_by_role("heading",name="Copy approved newsroom script")).to_be_visible()
        page.get_by_role("button",name="Copy approved text as new draft").click()
        expect(page.get_by_role("textbox",name="Paragraph 1",exact=True)).to_have_value(script)
        expect(page.get_by_text("Saved revision",exact=False).first).to_be_visible(timeout=15000)
        expect(page.get_by_role("button",name="Queue generation")).to_be_disabled()
        page.get_by_role("link",name="Return to the source story").click()
        expect(page.get_by_role("heading",name="Fictional guide story")).to_be_visible()
        page.get_by_role("link",name="Acoustic inspector",exact=False).click()
        expect(page.get_by_role("region",name="Acoustic workflow progress").get_by_text("Next: select",exact=False)).to_be_visible()
        page.get_by_text("I have permission to store and inspect",exact=False).click()
        page.get_by_label("Upload recording",exact=True).set_input_files({"name":"guide-dsp-test.wav","mimeType":"audio/wav","buffer":smoke.fixture_wav()})
        page.get_by_role("button",name="Upload to library",exact=True).click()
        expect(page.get_by_text("Next: run local acoustic analysis.",exact=True)).to_be_visible(timeout=20000)
        page.get_by_role("button",name="Analyze recording",exact=True).click()
        expect(page.get_by_role("heading",name="Measured acoustic characteristics")).to_be_visible(timeout=20000)
        page.get_by_label("Start (ms)",exact=True).fill("100");page.get_by_label("End (ms)",exact=True).fill("400")
        expect(page.get_by_role("region",name="Acoustic workflow progress").get_by_text("100–400 ms",exact=True)).to_be_visible()
        link=page.get_by_role("link",name="Send to refinement")
        query=parse_qs(urlsplit(link.get_attribute("href")).query);assert query["story"]==[sid] and query["start"]==["100"] and query["end"]==["400"]
        link.click();expect(page.get_by_label("Selection start (ms)")).to_have_value("100");expect(page.get_by_label("Selection end (ms)")).to_have_value("400")
        page.get_by_role("link",name="Return to the source story").click();expect(page.get_by_role("heading",name="Fictional guide story")).to_be_visible()
        page.set_viewport_size({"width":390,"height":844});page.get_by_role("button",name="Open dock").click();expect(page.get_by_role("dialog",name="Mobile workspace navigation")).to_be_visible();page.keyboard.press("Escape");expect(page.get_by_role("dialog",name="Mobile workspace navigation")).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        assert not errors,errors
        browser.close()
    print("PASS: five real workflow entry points, collapsed advanced navigation, source-to-script progress, explicit exact Studio draft copy, context-preserving Anatomy and refinement region, mobile keyboard drawer.")


if __name__=="__main__":
    smoke.browser_flow=browser_flow
    smoke.main()
