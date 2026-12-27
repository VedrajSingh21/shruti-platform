"""Generate the curated Playground contract directly from FastAPI's OpenAPI.

No application lifespan, provider calls, database writes or credential discovery.
The full private schema remains unserved. Only selected operations and referenced
schema definitions are exported, never runtime configuration or credentials.
"""
import argparse
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "frontend/src/lib/developer-schema.json"

# Ordered, intentionally narrow operation catalog. These labels describe the
# workflow, not server responses or capability assumptions.
OPERATIONS = [
    ("GET", "/health", "Health", "Public server liveness.", False, None),
    ("GET", "/ready", "Readiness", "Public database, worker and decoder readiness.", False, None),
    ("GET", "/workspaces", "Workspaces", "Find your workspace ID.", False, None),
    ("GET", "/jobs", "Job history", "List owned jobs; set shared_jobs=true to inspect provider job records.", False, "job"),
    ("GET", "/usage", "Provider usage", "Read the local provider usage ledger; this is not a provider balance.", False, None),
    ("GET", "/jobs/{jid}", "Job status", "Inspect an owned local or provider job by ID.", False, "job"),
    ("GET", "/capabilities", "Capabilities", "Discover configured model aliases and supported settings; not credit balance.", False, None),
    ("GET", "/audio", "Audio library", "Find actual uploaded or generated recordings.", False, "audio"),
    ("POST", "/audio/upload", "Upload audio", "Choose an authorized local recording; requires rights confirmation.", False, "audio"),
    ("GET", "/audio/{aid}", "Audio metadata", "Inspect a recording you own.", False, "audio"),
    ("GET", "/studio/models", "Speech models", "Discover available model aliases.", False, None),
    ("GET", "/studio/voices", "Speech voices", "Use a configured model alias to discover speakers.", False, None),
    ("GET", "/studio/scripts", "Studio scripts", "Find saved scripts and their revisions.", False, "script"),
    ("POST", "/studio/scripts", "Save script", "Create a real script using configured model and voice values.", False, "script"),
    ("POST", "/studio/plan", "Plan generation", "Review exact script revision, planned calls and request slots before submitting.", False, None),
    ("POST", "/studio/generate", "Generate speech", "Submit an explicitly authorized generation. Poll the generation ID.", True, "generation"),
    ("POST", "/studio/generate-batch", "Generate multiple voices", "Submit a planned 2–3 voice batch with explicit provider and budget authorization.", True, "generation"),
    ("GET", "/studio/generations", "Find speech generations", "List saved generation records and their statuses.", False, "generation"),
    ("GET", "/studio/generations/{gid}", "Generation status", "Retrieve actual generated audio asset references when available.", False, "generation"),
    ("GET", "/transcription/capabilities", "Transcription capabilities", "Discover supported transcription settings.", False, None),
    ("POST", "/transcription/plan", "Plan transcription", "Inspect planned requests and recording boundaries.", False, None),
    ("POST", "/transcription/jobs", "Transcribe audio", "Submit a reviewed transcription plan with provider authorizations.", True, "transcription"),
    ("GET", "/transcription/jobs", "Find transcription jobs", "List owned transcription operation states.", False, "transcription"),
    ("GET", "/transcription/jobs/{rid}", "Transcription status", "Retrieve job status and transcript reference when available.", False, "transcription"),
    ("GET", "/transcripts", "Find transcripts", "List actual stored transcript records.", False, "transcript"),
    ("GET", "/transcripts/{tid}", "Transcript", "Read actual transcript versions.", False, "transcript"),
    ("POST", "/newsroom/stories", "Create story", "Create a source-linked story draft from user input.", False, "story"),
    ("GET", "/newsroom/stories", "Newsroom stories", "List your accessible stories.", False, "story"),
    ("GET", "/newsroom/stories/{sid}", "Story detail", "Retrieve source versions and editorial status.", False, "story"),
    ("GET", "/newsroom/stories/{sid}/sources", "Source history", "Inspect immutable source versions; make or approve revisions in Newsroom.", False, None),
    ("GET", "/newsroom/stories/{sid}/lifecycle", "Story lifecycle", "Inspect actual editorial workflow state.", False, None),
    ("GET", "/newsroom/stories/{sid}/intelligence", "Editorial intelligence", "Read saved source-linked intelligence and claims.", False, None),
    ("GET", "/newsroom/stories/{sid}/attachments", "Story attachments", "Inspect actual authorized source attachments.", False, None),
    ("GET", "/newsroom/stories/{sid}/audit", "Story audit trail", "Read version and decision history.", False, None),
    ("POST", "/newsroom/stories/{sid}/production-release-plan", "Plan editorial release", "Check readiness against exact approved evidence; release approval remains separate.", False, None),
    ("GET", "/newsroom/stories/{sid}/production-releases", "Editorial release history", "Retrieve actual private release references.", False, "release"),
    ("GET", "/newsroom/edition-capabilities", "Edition capabilities", "Discover configured translation and speech capabilities.", False, None),
    ("POST", "/newsroom/stories/{sid}/translation-plan", "Plan translation", "Plan translations for an approved source.", False, None),
    ("POST", "/newsroom/stories/{sid}/translate", "Translate story", "Submit a reviewed translation plan; explicitly authorize provider processing.", True, "edition"),
    ("GET", "/newsroom/stories/{sid}/editions", "Language editions", "Retrieve edition states.", False, "edition"),
    ("GET", "/newsroom/editions/{eid}", "Edition status", "Retrieve actual translation and linked state.", False, "edition"),
    ("POST", "/newsroom/editions/{eid}/materialize", "Save completed translation draft", "Materialize completed translation chunks into an editable draft; does not approve or generate.", False, "edition"),
    ("POST", "/newsroom/editions/{eid}/generation-plan", "Plan edition narration", "Review exact approved edition revision and planned provider requests.", False, None),
    ("POST", "/newsroom/editions/{eid}/generate", "Generate edition narration", "Submit reviewed, approved edition narration with explicit provider and credit attestations.", True, "edition"),
    ("POST", "/newsroom/editions/{eid}/verification-plan", "Plan edition verification", "Review actual completed narration and planned transcription count.", False, None),
    ("POST", "/newsroom/editions/{eid}/verify", "Verify edition narration", "Submit transcription for exact narration with provider attestations; human listening remains separate.", True, "edition"),
    ("POST", "/anatomy/analyze", "Analyze recording", "Calculate actual acoustic measurements from authorized audio.", False, "analysis"),
    ("GET", "/anatomy/analyses", "Find voice analyses", "List your saved recording measurements.", False, "analysis"),
    ("GET", "/anatomy/analyses/{aid}", "Analysis result", "Retrieve stored measurement report.", False, "analysis"),
    ("POST", "/comparison/run", "Compare recordings", "Compute comparison from actual selected assets.", False, "comparison"),
    ("GET", "/comparison", "Find comparisons", "List actual saved comparison reports.", False, "comparison"),
    ("GET", "/comparison/{cid}", "Comparison report", "Read saved comparison evidence.", False, "comparison"),
    ("POST", "/verification/plan", "Plan verification", "Review source/asset/version evidence and plan checksum.", False, None),
    ("POST", "/verification/run", "Run verification", "Submit explicitly approved plan; checker results require human review.", True, "verification"),
    ("GET", "/verification", "Find verification runs", "List actual saved verification runs.", False, "verification"),
    ("GET", "/verification/{rid}/findings", "Verification findings", "Retrieve candidate findings; human review remains separate.", False, None),
    ("GET", "/verification/{rid}/report", "Verification report", "Retrieve an actual verification report.", False, "verification"),
    ("GET", "/beta-lab/configuration", "Beta lab capabilities", "Discover supported aliases and local request limits.", False, None),
    ("POST", "/beta-lab/suites", "Create custom test suite", "Save a user-authored controlled suite.", False, "suite"),
    ("GET", "/beta-lab/suites", "Find test suites", "Find existing stored suites.", False, "suite"),
    ("POST", "/beta-lab/suites/{sid}/plan", "Plan test execution", "Create immutable screening or confirmation manifest.", False, "beta"),
    ("POST", "/beta-lab/runs/{rid}/approve", "Execute reviewed test suite", "Use the reviewed manifest checksum and exact maximum request count. Independent fluent review and free credit confirmation required.", True, "beta"),
    ("GET", "/beta-lab/runs/{rid}", "Test suite status", "Inspect execution state, manifest and trial evidence.", False, "beta"),
    ("GET", "/beta-lab/runs/{rid}/report", "Test suite report", "Read actual trial and reviewer outcomes.", False, "beta"),
    ("GET", "/agent/editorial-tools", "Editorial agent tools", "Discover typed tool argument contracts and local provider readiness.", False, None),
    ("POST", "/agent/sessions", "Create editorial agent session", "Bind a private session to an owned workspace or story.", False, "agent_session"),
    ("GET", "/agent/sessions", "Find editorial agent sessions", "List owned sessions.", False, "agent_session"),
    ("GET", "/agent/sessions/{sid}", "Editorial agent session", "Read persisted messages, operations, job status and audit evidence.", False, "agent_session"),
    ("POST", "/agent/sessions/{sid}/messages", "Draft editorial agent operation", "Prepare typed operations; no provider work or tool execution occurs until exact approval in Editorial Agent.", False, "agent_plan"),
    ("GET", "/agent/sessions/{sid}/operations", "Editorial agent operation history", "Read real proposal checksums, approval state, outputs, linked job IDs and failures.", False, "agent_plan"),
    ("POST", "/agent/operations/{oid}/materialize-plan", "Import completed agent plan", "Validate stored completed planning output into separate proposals. Does not approve or execute the proposals.", False, "agent_plan"),
    ("GET", "/reports", "Workspace report", "Read actual private research, dataset and analysis evidence.", False, None),
    ("POST", "/exports", "Create private artifact", "Export an existing owned resource in a supported format; validate returned metadata and download.", False, "export"),
    ("GET", "/exports", "Find reports and exports", "Find materialized artifacts.", False, "export"),
    ("GET", "/exports/{eid}", "Export metadata", "Read metadata and download a materialized artifact.", False, "export"),
    ("GET", "/releases/{rid}", "Release manifest", "Read an existing approved release.", False, "release"),
]


def schema_bytes():
    sys.path.insert(0, str(ROOT / "backend"))
    # Import the app's route definitions with neutral settings. The lifespan
    # is never invoked, and no provider/auth credentials enter this build.
    env = {
        name: value for name, value in os.environ.items()
        if not name.startswith(("SHRUTI_", "SARVAM_", "GITHUB_CLIENT_", "GOOGLE_CLIENT_"))
    }
    env["SHRUTI_SKIP_DOTENV"] = "1"
    with patch.dict(os.environ, env, clear=True):
        from shruti_backend.main import app

        source = app.openapi()
    operations = []
    schemas = {}

    def collect(value):
        if isinstance(value, dict):
            ref = value.get("$ref", "")
            if ref.startswith("#/components/schemas/"):
                name = ref.rsplit("/", 1)[1]
                if name not in schemas:
                    schemas[name] = source["components"]["schemas"][name]
                    collect(schemas[name])
            for child in value.values():
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)

    for method, relative, title, description, provider, result in OPERATIONS:
        path = "/api/v1" + relative
        operation = source["paths"][path][method.lower()]
        contract = {
            "parameters": operation.get("parameters", []),
            "requestBody": operation.get("requestBody"),
            "responses": operation["responses"],
            "operationId": operation["operationId"],
        }
        collect(contract)
        operations.append({
            "method": method, "path": path, "title": title,
            "description": description, "provider": provider, "result": result,
            **contract,
        })
    return (json.dumps({"openapi": source["openapi"], "apiVersion": source["info"]["version"],
                       "operations": operations, "components": {"schemas": schemas}},
                       ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if generated schema has drifted.")
    args = parser.parse_args()
    expected = schema_bytes()
    if args.check:
        if not TARGET.exists() or TARGET.read_text(encoding="utf-8") != expected.decode("utf-8"):
            # Text comparison normalizes Windows checkout CRLF, not schema differences.
            raise SystemExit("Developer schema drifted. Regenerate: python scripts/export_developer_schema.py")
        print("Developer schema matches FastAPI OpenAPI.")
    else:
        TARGET.write_bytes(expected)
        print(f"Generated {len(OPERATIONS)} curated operations.")
