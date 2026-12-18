"""Which Gemini models can this account actually call? python -m evaluation.model_probe

Lists models from the authenticated API, then makes one tiny structured call per candidate with bounded
retries (3 attempts, 2 s then 4 s back-off, 30 s timeout). Results go to evaluation/results/model_probe.json.
Only code and status of failures are recorded, never message text.
"""
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

OUT = Path(__file__).parent / "results" / "model_probe.json"
ATTEMPTS, TIMEOUT_MS = 3, 30_000


class Reply(BaseModel):
    status: str


def discover(client) -> list[str]:
    names = [m.name.removeprefix("models/") for m in client.models.list()
             if "generateContent" in (m.supported_actions or []) and m.name.startswith("models/gemini")]
    return sorted(n for n in names if "image" not in n and "nano" not in n and "omni" not in n)


async def probe(client, model: str) -> dict:
    rec = {"model": model, "attempts": []}
    for i in range(ATTEMPTS):
        t = time.perf_counter()
        try:
            r = await client.aio.models.generate_content(
                model=model, contents='Return status "ok".',
                config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=Reply,
                                                   http_options=types.HttpOptions(timeout=TIMEOUT_MS)))
            ok = isinstance(r.parsed, Reply)
            rec["attempts"].append({"ok": ok, "ms": round((time.perf_counter() - t) * 1000)})
            if ok:
                break
        except errors.APIError as e:
            rec["attempts"].append({"ok": False, "ms": round((time.perf_counter() - t) * 1000), "code": e.code,
                                    "status": e.status})
        except Exception as e:  # client-side timeout and similar: record the type only
            rec["attempts"].append({"ok": False, "ms": round((time.perf_counter() - t) * 1000),
                                    "error": type(e).__name__})
        await asyncio.sleep(2 * (i + 1))
    rec["available"] = any(a["ok"] for a in rec["attempts"])
    return rec


async def main(models: list[str] | None = None):
    load_dotenv(Path(__file__).parents[1] / ".env")
    client = genai.Client()
    names = models or discover(client)
    results = await asyncio.gather(*(probe(client, m) for m in names))
    out = {"probed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "results": results}
    OUT.write_text(json.dumps(out, indent=2))
    for r in results:
        print(r["model"], "AVAILABLE" if r["available"] else "UNAVAILABLE",
              [a.get("code") or a.get("error") or a["ms"] for a in r["attempts"]])


if __name__ == "__main__":
    asyncio.run(main())
