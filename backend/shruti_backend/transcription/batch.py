"""Narrow Azure_V1 signed-link batch adapter, disabled without explicit free-credit setup.

Never forwards Sarvam credentials to storage, accepts only an operator verified
exact Azure public hostname and never follows redirects or arbitrary links.
"""

import json
import re
import time
from urllib.parse import unquote, urlsplit

import httpx

from ..provider import ProviderError
from .provider_result import bad

HOST_PATTERN = r"[a-z0-9]{3,24}\.blob\.core\.windows\.net"


def batch_configured(settings):
    return bool(
        settings.asr_batch_free_credits
        and settings.asr_batch_storage_host != "example.blob.core.windows.net"
        and re.fullmatch(HOST_PATTERN, settings.asr_batch_storage_host)
    )


def signed_url(settings, value, filename):
    if not isinstance(value, str) or len(value) > 8192:
        raise bad("invalid_storage_link")
    try:
        p = urlsplit(value)
        path = unquote(p.path)
        if (
            p.scheme != "https"
            or p.hostname != settings.asr_batch_storage_host
            or not re.fullmatch(HOST_PATTERN, p.hostname or "")
            or p.port not in (None, 443)
            or p.username
            or p.password
            or p.fragment
            or not p.query
            or not path.startswith("/")
            or path.split("/")[-1] != filename
            or any(x in (".", "..") for x in path.split("/"))
            or "\\" in path
        ):
            raise ValueError()
    except ValueError:
        raise bad("invalid_storage_link") from None
    return value


def transfer(settings, method, url, filename, raw=None, transport=None):
    link = signed_url(settings, url, filename)
    try:
        with httpx.Client(
            transport=transport,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(60, connect=10),
        ) as client:
            headers = (
                {"x-ms-blob-type": "BlockBlob", "Content-Type": "audio/wav"}
                if method == "PUT"
                else {}
            )
            with client.stream(method, link, headers=headers, content=raw) as r:
                if r.status_code not in ((200, 201) if method == "PUT" else (200,)):
                    raise ProviderError(
                        "asr",
                        kind="batch_storage_failed",
                        status=r.status_code,
                        outcome_unknown=True,
                    )
                if method == "PUT":
                    return None
                chunks = bytearray()
                deadline = time.monotonic() + 60
                for b in r.iter_bytes(chunk_size=65536):
                    if (
                        len(chunks) + len(b) > 8 * 1024 * 1024
                        or time.monotonic() > deadline
                    ):
                        raise bad("batch_output_limit")
                    chunks.extend(b)
        return json.loads(chunks)
    except (httpx.HTTPError, ValueError, UnicodeError):
        raise bad("batch_storage_response_failed") from None


def check_job(body, remote):
    if body.get("job_id") != remote or body.get("storage_container_type") != "Azure_V1":
        raise bad("invalid_batch_job")


def run_batch(adapter, op, raw, job_id, on_remote, check_cancel):
    settings = adapter.settings
    if not batch_configured(settings):
        raise ProviderError("asr", kind="batch_configuration_unavailable")
    params = {
        "model": op.model,
        "mode": op.mode,
        "language_code": op.language,
        "with_diarization": op.diarization,
    }
    if op.timestamp_granularity:
        params["timestamp_granularity"] = op.timestamp_granularity
    if op.num_speakers is not None:
        params["num_speakers"] = op.num_speakers
    root = "/speech-to-text/job/v1"
    body, _receipt = adapter.http._call(
        "asr", root, expected=(202,), json={"job_parameters": params}
    )
    remote = body.get("job_id")
    if not isinstance(remote, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{6,128}", remote):
        raise bad("invalid_batch_job")
    check_job(body, remote)
    if body.get("job_state") != "Accepted":
        raise bad("invalid_batch_job")
    on_remote(remote)
    check_cancel()
    filename = "audio_" + job_id + ".wav"
    body, _ = adapter.http._call(
        "asr", root + "/upload-files", json={"job_id": remote, "files": [filename]}
    )
    check_job(body, remote)
    try:
        link = body["upload_urls"][filename]["file_url"]
    except (TypeError, KeyError):
        raise bad("invalid_storage_link") from None
    transfer(settings, "PUT", link, filename, raw, adapter.storage_transport)
    check_cancel()
    body, _ = adapter.http._call("asr", root + "/" + remote + "/start")
    check_job(body, remote)
    deadline = adapter.clock() + 540
    for _ in range(100):
        check_cancel()
        status, meta = adapter.http._call(
            "asr", root + "/" + remote + "/status", method="GET"
        )
        check_job(status, remote)
        state = status.get("job_state")
        if state == "Completed":
            break
        if state in ("Failed", "PartiallyCompleted"):
            raise ProviderError("asr", kind="batch_failed", outcome_unknown=True)
        if state not in ("Accepted", "Pending", "Running"):
            raise bad("invalid_batch_state")
        delay = max(5, meta.retry_after or 5)
        if adapter.clock() + delay >= deadline:
            raise bad("batch_poll_timeout")
        for _ in range(delay):
            check_cancel()
            adapter.sleep(1)
    else:
        raise bad("batch_poll_timeout")
    try:
        details = status["job_details"]
        if (
            status["total_files"] != 1
            or status["successful_files_count"] != 1
            or status["failed_files_count"] != 0
            or len(details) != 1
        ):
            raise ValueError()
        detail = details[0]
        if (
            detail["state"] != "Success"
            or len(detail["inputs"]) != 1
            or detail["inputs"][0]["file_name"] != filename
            or len(detail["outputs"]) != 1
        ):
            raise ValueError()
        name = detail["outputs"][0]["file_name"]
        if not isinstance(name, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{1,100}\.json", name
        ):
            raise ValueError()
    except (KeyError, TypeError, ValueError):
        raise bad("invalid_batch_output") from None
    check_cancel()
    body, meta = adapter.http._call(
        "asr", root + "/download-files", json={"job_id": remote, "files": [name]}
    )
    check_job(body, remote)
    if body.get("job_state") != "Completed":
        raise bad("invalid_batch_output")
    try:
        link = body["download_urls"][name]["file_url"]
    except (KeyError, TypeError):
        raise bad("invalid_storage_link") from None
    data = transfer(settings, "GET", link, name, transport=adapter.storage_transport)
    check_cancel()
    return data, meta
