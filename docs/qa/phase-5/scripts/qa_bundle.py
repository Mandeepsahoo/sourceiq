"""Build the current frontend in a temporary directory and scan its public artifacts."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

from qa_common import ROOT, Recorder
from app.config import Settings

root = ROOT / "frontend"
rec = Recorder("bundle-cases.jsonl", "Fresh production bundle and read-only frontend source inspection")
with TemporaryDirectory(prefix="sourceiq-bundle-audit-") as temp:
    for config in ("tsconfig.app.json", "tsconfig.node.json"):
        run(["node", "node_modules/typescript/bin/tsc", "--noEmit", "-p", config], cwd=root, check=True)
    run(["node", "node_modules/vite/bin/vite.js", "build", "--outDir", temp],
        cwd=root, check=True, capture_output=True, text=True)
    paths = [p for p in Path(temp).rglob("*") if p.is_file()]
    key = Settings().openai_api_key
    assert key and key.get_secret_value()
    credential = key.get_secret_value().encode("utf-8")
    provider_string = b"api.openai.com"
    offending_count = sum(credential in p.read_bytes() for p in paths)
    direct_provider_count = sum(provider_string in p.read_bytes() for p in paths)
    rec.check([], len(paths) > 0 and offending_count == 0 and direct_provider_count == 0,
              "The freshly built public artifacts contain neither the configured credential nor the direct OpenAI API hostname",
              data={"assets": len(paths), "credential_matches":offending_count, "direct_openai_host_matches":direct_provider_count})
