"""Disposable zero-provider-credit browser smoke for the naturalness workflow."""
import io,math,struct,wave
from playwright.sync_api import sync_playwright,expect
import smoke_workspace as m

def raw(freq):
 f=io.BytesIO()
 with wave.open(f,"wb") as w:
  w.setparams((1,2,16000,0,"NONE","not compressed"))
  w.writeframes(b"".join(struct.pack("<h",int(7000*math.sin(i*2*math.pi*freq/16000))) for i in range(16000)))
 return f.getvalue()
def flow(args):
 with sync_playwright() as pw:
  launch={"headless":True}
  if args.chromium_executable:launch["executable_path"]=args.chromium_executable
  if args.no_sandbox:launch["args"]=["--no-sandbox","--disable-dev-shm-usage"]
  b=pw.chromium.launch(**launch)
  base=m.BASE;h=m.HEADERS
  c=b.new_context(viewport={"width":1280,"height":900})
  reviewer=b.new_context(viewport={"width":390,"height":844})
  def post(ctx,path,body):
   r=ctx.request.post(base+"/api/v1"+path,headers=h,data=body); assert r.ok,(path,r.status,r.text());return r.json()
  for ctx,name in [(c,"owner"),(reviewer,"listener")]:
   post(ctx,"/auth/register",{"email":name+"-masked-fixture@example.invalid","name":name,"password":"LocalFixturePassword2026!","accepted":True})
  wid=post(c,"/workspaces",{"name":"Masked calibration fixture"})["id"]
  assets=[]
  for name,freq in [("Original fixture.wav",170),("Edited fixture.wav",250)]:
   r=c.request.post(base+"/api/v1/audio/upload",headers=h,multipart={"workspace_id":wid,"rights_confirmed":"true","declared_source":"uploaded","file":{"name":name,"mimeType":"audio/wav","buffer":raw(freq)}})
   assert r.ok,r.text()
   assets.append(r.json()["items"][0]["id"])
  report=post(c,"/comparison/run",{"mode":"original_edited","title":"Private calibration fixture", "inputs":[{"asset_id":i} for i in assets],"same_text_confirmed":False})
  page=c.new_page();errs=[];page.on("pageerror",lambda e:errs.append(str(e)))
  page.goto(base+"/labs/comparison?report="+report["id"])
  expect(page.get_by_role("heading",name="Controlled naturalness listening · private A/B")).to_be_visible(timeout=20000)
  page.get_by_text("I have documented permission to share these exact two recordings privately",exact=False).click()
  page.get_by_role("button",name="Create one-time private invitation").click()
  code=page.get_by_label("Private listening invitation code").inner_text(timeout=20000)
  q=reviewer.new_page();q.on("pageerror",lambda e:errs.append(str(e)))
  q.goto(base+"/labs/comparison")
  q.get_by_role("button",name="Join a masked listening study").click()
  q.get_by_label("Private invitation code",exact=True).fill(code)
  q.get_by_text("I consent to assess these private recordings",exact=False).click()
  q.get_by_role("button",name="Claim private listening study").click()
  expect(q.get_by_role("heading",name="Listen and rate both anonymous recordings")).to_be_visible(timeout=20000)
  expect(q.get_by_text("Original fixture",exact=False)).to_have_count(0)
  expect(q.get_by_text("Edited fixture",exact=False)).to_have_count(0)
  for slot in ("A","B"):
   media=q.get_by_label("Anonymous clip "+slot,exact=True)
   url=media.get_attribute("src")
   r=reviewer.request.get(base+url);assert r.ok and r.body()[:4]==b"RIFF"
   group=q.get_by_role("heading",name="Clip "+slot,exact=True).locator("..")
   for label in ["clarity","pronunciation","naturalness","listening comfort","editorial suitability"]:
    group.get_by_label("Clip "+slot+" "+label,exact=True).select_option("3")
  q.get_by_label("Overall listening preference").select_option("equal")
  q.get_by_label("Observation (breath-like regions, pauses, rhythm, pronunciation, artifacts, uncertainty)").fill("Disposable fixture; no speech or actual naturalness evidence.")
  q.get_by_label("Did you see or learn the source mapping before judgment?").select_option("no")
  q.get_by_text("I listened to both actual recordings.",exact=True).click()
  q.get_by_text("These judgments are my own independent observations.",exact=True).click()
  q.on("dialog",lambda dialog:dialog.accept())
  q.get_by_role("button",name="Lock ratings and reveal sources").click()
  expect(q.get_by_role("heading",name="Submitted listening study")).to_be_visible(timeout=20000)
  expect(q.get_by_text("Original fixture",exact=False).first).to_be_visible()
  expect(q.get_by_text("Edited fixture",exact=False).first).to_be_visible()
  assert q.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "mobile overflow"
  page.get_by_role("button",name="Refresh listening reports").click()
  expect(page.get_by_text("submitted ·",exact=False)).to_be_visible(timeout=20000)
  assert not errs,errs
  b.close()
 print("PASS: actual owned fixture media masked invitation/claim, no source labels before lock, real bytes served, ratings, revealed source, owner refresh, mobile. Zero provider requests. Fixture only.")
m.browser_flow=flow
m.main()
