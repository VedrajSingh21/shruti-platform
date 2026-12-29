"""One bounded real public speech trial per isolated hosted guest.

No legacy/shared provider gate is relaxed. Reserve a conservative credit upper
bound before a single synchronous dispatch. Never automatically retry or refund
an unknown outcome; surviving background jobs are not required.
"""
from __future__ import annotations

import hashlib
import io
import os
import time
from dataclasses import replace
from datetime import datetime, timezone
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .auth import require_user
from .audio_library import store
from .db import digest, dumps, ident
from .foundation.contracts import ASR, TTS, validate_operation
from .foundation.providers import SarvamAdapter, valid_wav
from .provider import ProviderError

router = APIRouter(prefix="/api/v1/hosted-voice", tags=["hosted-voice-trial"])
User = Depends(require_user)
GLOBAL_CREDIT_CAP = 20
TTS_CREDITS, ASR_CREDITS = 2, 1
MAX_TEXT = 120
MAX_AUDIO_SECONDS = 20
EXPIRES = int(datetime(2027, 1, 8, tzinfo=timezone.utc).timestamp())
KEY_ENV = "SHRUTI_HOSTED_DEMO_SARVAM_KEY"

class Generate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=MAX_TEXT)
    language: Literal["hi-IN", "en-IN"]
    permits_provider_processing: Literal[True]

class Transcribe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    permits_provider_processing: Literal[True]


def key_for(settings):
    return os.environ.get(KEY_ENV, "").strip() if settings.hosted_preview_enabled and time.time()<EXPIRES else ""


def guest(c, owner):
    if not c.execute("SELECT 1 FROM hosted_guest_accounts WHERE owner=?",(owner,)).fetchone():
        raise HTTPException(403,"The hosted trial requires an isolated preview workspace.")
    row=c.execute("SELECT id FROM shared_workspaces WHERE owner=? ORDER BY created,id LIMIT 1",(owner,)).fetchone()
    if not row:
        raise HTTPException(409,"Create a private workspace first.")
    return row["id"]


def own(c, owner, op):
    row=c.execute("SELECT * FROM hosted_voice_trials WHERE owner=? AND operation=?",(owner,op)).fetchone()
    return dict(row) if row else None


def view(row):
    if not row:return None
    state=row["state"]
    if state=="reserved" and row["created"]+90<int(time.time()):state="unknown"
    return {"id":row["id"],"state":state,"language":row["language"],"asset_id":row["asset_id"],"transcript":row["transcript"],"receipt_digest":row["receipt_digest"],"failure_code":row["failure_code"],"reserved_credits":row["reserved_credits"]}


def reserve(db, owner, operation, fingerprint, language, credits):
    # PostgresDatabase serializes every write using pg_advisory_xact_lock.
    # The unique PK additionally prevents duplicate dispatch for one account.
    with db.connect(write=True) as c:
        wid=guest(c,owner)
        existing=own(c,owner,operation)
        if existing:
            if existing["fingerprint"]!=fingerprint:
                raise HTTPException(409,"This account has already used its one trial for this operation.")
            return existing,False
        if int(time.time())>=EXPIRES:
            raise HTTPException(403,"The hosted voice trial has expired.")
        total=c.execute("SELECT coalesce(sum(reserved_credits),0) FROM hosted_voice_trials").fetchone()[0]
        if total+credits>GLOBAL_CREDIT_CAP:
            raise HTTPException(429,"The shared hosted trial credit budget has been reserved. No provider call was made.")
        active=c.execute("SELECT count(*) FROM hosted_voice_trials WHERE state='reserved' AND created>?",(int(time.time())-90,)).fetchone()[0]
        if active>=2:
            raise HTTPException(429,"The hosted voice trial is busy. No provider call was made.")
        jid=ident()
        c.execute("INSERT INTO hosted_voice_trials(owner,operation,id,workspace,fingerprint,language,reserved_credits,state,created) VALUES(?,?,?,?,?,?,?,'reserved',?)",(owner,operation,jid,wid,fingerprint,language,credits,int(time.time())))
        return own(c,owner,operation),True


def finish(db,row,state,*,asset_id=None,transcript=None,receipt=None,error=None):
    with db.connect(write=True) as c:
        c.execute("UPDATE hosted_voice_trials SET state=?,finished=?,asset_id=?,transcript=?,receipt_digest=?,failure_code=? WHERE id=? AND owner=? AND state='reserved'",(state,int(time.time()),asset_id,transcript,receipt,error,row["id"],row["owner"]))
        return own(c,row["owner"],row["operation"])


def adapter(request,key):
    factory=getattr(request.app.state,"hosted_voice_provider_factory",SarvamAdapter)
    p=factory(replace(request.app.state.settings,provider_key=key))
    # The normal transport validates successful provider responses. Limit the
    # interactive request separately; no automatic transport retries.
    if isinstance(p,SarvamAdapter):p.http.client.timeout=httpx.Timeout(15,connect=5)
    return p


def require_key(request):
    key=key_for(request.app.state.settings)
    if not key:raise HTTPException(403,"Hosted voice trial unavailable; no provider call was made.")
    return key


def receipt_digest(result):
    rid=result.receipt.request_id
    return hashlib.sha256(rid.encode()).hexdigest() if rid else None


def error_state(db,row,exc):
    unknown=not isinstance(exc,ProviderError) or exc.outcome_unknown
    code=exc.kind if isinstance(exc,ProviderError) else "result_storage_or_processing_failed"
    # Never return provider payloads, URLs, credentials or exception strings.
    result=view(finish(db,row,"unknown" if unknown else "failed",error=code))
    return JSONResponse(status_code=504 if unknown else 502, content={**result,"detail":"Provider outcome unavailable; reservation retained." if unknown else "Provider request failed; reservation retained."})


@router.get("")
def status(request:Request,user=User):
    s=request.app.state.settings
    if not s.hosted_preview_enabled:return {"hosted":False,"enabled":False}
    # Missing/expired key remains safely disabled; existing owned evidence may
    # still be accessed when the migration is present.
    enabled=bool(key_for(s))
    db=request.app.state.db
    with db.connect() as c:
        guest(c,user["id"])
        tts=own(c,user["id"],"tts");asr=own(c,user["id"],"asr")
        total=c.execute("SELECT coalesce(sum(reserved_credits),0) FROM hosted_voice_trials").fetchone()[0]
    return {"hosted":True,"enabled":enabled,"tts":view(tts),"asr":view(asr),"remaining_reserved_credits":max(0,GLOBAL_CREDIT_CAP-total),"expires_at":EXPIRES}


@router.post("/generate")
def generate(body:Generate,request:Request,user=User):
    key=require_key(request)
    if key in body.text or any(ord(ch)<32 and ch not in '\n\t' for ch in body.text):
        raise HTTPException(422,"Use short permitted non-sensitive narration text.")
    db=request.app.state.db;uid=user["id"]
    op=TTS(operation="speech_generation",model="bulbul:v3",voice="shubh",text=body.text,language=body.language,sample_rate=16000)
    validate_operation(request.app.state.settings,op)
    row,new=reserve(db,uid,"tts",digest(dumps(op.model_dump())),body.language,TTS_CREDITS)
    if not new:return view(row)
    provider=None
    try:
        provider=adapter(request,key)
        result=provider.execute(op,None,row["id"],on_remote=lambda *_:None,check_cancel=lambda:None)
        if result.kind!="generated_audio" or not isinstance(result.data,bytes) or valid_wav(result.data,16000)>MAX_AUDIO_SECONDS or len(result.data)>2*1024*1024:
            raise ProviderError("tts",kind="invalid_or_overlong_trial_audio",outcome_unknown=True)
        asset=store.ingest(db,request.app.state.settings,uid,row["workspace"],io.BytesIO(result.data),"Sarvam trial narration.wav",source_type="provider_generated",declared_source="ai_generated",consent="User explicitly permitted provider processing and private storage for this short synthetic narration.",source_ref=row["id"])
        return view(finish(db,row,"completed",asset_id=asset["id"],receipt=receipt_digest(result)))
    except Exception as exc:return error_state(db,row,exc)
    finally:
        if provider is not None:provider.close()


@router.post("/transcribe")
def transcribe(body:Transcribe,request:Request,user=User):
    key=require_key(request);db=request.app.state.db;uid=user["id"]
    with db.connect() as c:
        guest(c,uid);tts=own(c,uid,"tts")
        if not tts or tts["state"]!="completed" or not tts["asset_id"]:
            raise HTTPException(409,"Generate a successful trial recording first.")
        asset=store.owned(c,uid,tts["asset_id"],tts["workspace"])
        store.verify_version(c,asset)
        if asset["analysis_size"]>2*1024*1024 or asset["duration_ms"]>MAX_AUDIO_SECONDS*1000:
            raise HTTPException(422,"The trial recording exceeds its recognition limit.")
        with c.blobopen("library_media","bytes",asset["analysis"],readonly=True) as blob:raw=blob.read()
    if valid_wav(raw)>MAX_AUDIO_SECONDS:raise HTTPException(422,"The recording exceeds the trial duration limit.")
    op=ASR(operation="speech_recognition",asset_id=asset["id"],language=tts["language"],mode="verbatim")
    validate_operation(request.app.state.settings,op)
    row,new=reserve(db,uid,"asr",digest(dumps({"op":op.model_dump(),"sha":asset["analysis_checksum"]})),tts["language"],ASR_CREDITS)
    if not new:return view(row)
    provider=None
    try:
        provider=adapter(request,key)
        result=provider.execute(op,raw,row["id"],on_remote=lambda *_:None,check_cancel=lambda:None)
        text=result.data.get("transcript") if isinstance(result.data,dict) else None
        if result.kind!="transcript" or not isinstance(text,str) or not text.strip() or len(text)>2000 or key in text:
            raise ProviderError("asr",kind="invalid_trial_transcript",outcome_unknown=True)
        return view(finish(db,row,"completed",asset_id=asset["id"],transcript=text,receipt=receipt_digest(result)))
    except Exception as exc:return error_state(db,row,exc)
    finally:
        if provider is not None:provider.close()
