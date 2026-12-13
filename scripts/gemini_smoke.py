"""Live Gemini check: one minimal structured call. Never prints the key.

Usage: .venv/bin/python scripts/gemini_smoke.py
Exit codes: 0 live call succeeded, 1 call failed, 2 no key configured (no call made).
"""
import os
import sys
import time

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel


class Reply(BaseModel):
    status: str


def main() -> int:
    load_dotenv()
    if not os.getenv("GEMINI_API_KEY"):
        print("GEMINI_API_KEY: not configured; no call made")
        return 2
    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
    client = genai.Client()  # keep a reference: a temporary client closes before the request is sent
    start = time.perf_counter()
    try:
        r = client.models.generate_content(
            model=model, contents='Return status "ok".',
            config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=Reply))
    except errors.APIError as e:  # code and status only: messages can echo request details
        print(f"FAILED model={model} code={e.code} status={e.status}")
        return 1
    u = r.usage_metadata
    print(f"model={model} served={r.model_version} reply={r.parsed} latency={time.perf_counter() - start:.2f}s "
          f"tokens_in={u.prompt_token_count} tokens_total={u.total_token_count}")
    return 0 if isinstance(r.parsed, Reply) else 1


if __name__ == "__main__":
    sys.exit(main())
