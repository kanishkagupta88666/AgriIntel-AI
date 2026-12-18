"""Local check only: run hosted_start with a file-backed fake blob and a recording Slack transport."""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path[:0] = ["/run/hosted", "/opt/product/src", "/opt/product"]
import hosted_start  # noqa: E402

def call(self, method, body=None, **headers):
    blob = Path("/blob") / Path(self.url).name
    exists = blob.is_file()
    version = blob.with_suffix(".etag").read_text() if exists else ""

    def reply(code, **h):
        return SimpleNamespace(status_code=code, headers=h, content=blob.read_bytes() if method == "GET" and exists else b"")

    if method == "GET":
        return reply(200, ETag=version) if exists else reply(404, **{"x-ms-error-code": "BlobNotFound"})
    if headers.get("If-Match", "") != version:
        return reply(412)
    blob.write_bytes(body)
    version = str(int(version or 0) + 1)
    blob.with_suffix(".etag").write_text(version)
    return reply(201, ETag=version)


hosted_start.Ledger._call = call
from automation import alerts  # noqa: E402

alerts._post = lambda url, body: print("FAKE Slack delivery", flush=True) or 200
hosted_start.main()
