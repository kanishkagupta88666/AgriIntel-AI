"""Authenticated integrated preview. Read a local mount or one immutable Azure blob."""

import hashlib
import json
import os
import re
import sys
import tarfile
from pathlib import Path

ROOT = Path("/tmp/agri")
KEYS = Path("/run/keys")


def download(target, sha):
    import requests

    url = os.environ["AGRI_BLOB_URL"]
    if not re.fullmatch(
        r"https://[a-z0-9]{3,24}\.blob\.core\.windows\.net/[a-z0-9-]{3,63}/"
        + sha
        + r"\.tar",
        url,
    ):
        raise ValueError("Expected a private content-addressed Azure blob")
    with requests.Session() as s:
        s.trust_env = False
        with s.get(
            os.environ["IDENTITY_ENDPOINT"],
            headers={"X-IDENTITY-HEADER": os.environ["IDENTITY_HEADER"]},
            params={
                "resource": "https://storage.azure.com/",
                "api-version": "2019-08-01",
                "client_id": os.environ["AGRI_BLOB_CLIENT_ID"],
            },
            timeout=10,
            allow_redirects=False,
        ) as auth:
            if auth.status_code != 200:
                raise ValueError("Managed identity unavailable")
            token = auth.json()["access_token"]
        with s.get(
            url,
            headers={"Authorization": "Bearer " + token, "x-ms-version": "2023-11-03"},
            timeout=45,
            stream=True,
            allow_redirects=False,
        ) as r:
            if (
                r.status_code != 200
                or not 0 < int(r.headers["Content-Length"]) < 500_000_000
            ):
                raise ValueError("Private artifact unavailable")
            with target.open("xb") as out:
                for block in r.iter_content(1024 * 1024):
                    out.write(block)


def restore(path, sha):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
            raise ValueError("Unrecognized runtime bundle")
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r:") as tar:
            for entry in tar:
                out = ROOT / entry.name
                if not entry.isfile() or not out.resolve().is_relative_to(ROOT):
                    raise ValueError("Unsafe runtime member")
                out.parent.mkdir(exist_ok=True, parents=True)
                with out.open("xb") as f:
                    import shutil

                    shutil.copyfileobj(tar.extractfile(entry), f)
                out.chmod(0o400)
    for name in ("models", "marts"):
        (ROOT / name).symlink_to(ROOT / "package" / name)


def main():
    os.umask(0o077)
    domain = os.environ["AGRI_HTTPS_HOST"]
    if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", domain):
        raise ValueError("Set the exact ingress hostname")
    keys = {
        name: (KEYS / name).read_text().strip()
        for name in ("viewer", "manager", "finance")
    }
    if len(set(keys.values())) != 3 or any(
        not re.fullmatch("[0-9a-f]{64}", key) for key in keys.values()
    ):
        raise ValueError("Three distinct private keys required")
    sha = json.loads(Path("/opt/bundle.json").read_text())["sha256"]
    ROOT.mkdir()
    if "AGRI_BLOB_URL" in os.environ:
        archive = ROOT / "private.tar"
        download(archive, sha)
        restore(archive, sha)
        archive.unlink()
    else:
        restore(Path("/run/private/bundle.tar"), sha)
    for name in (
        "IDENTITY_ENDPOINT",
        "IDENTITY_HEADER",
        "AGRIINTEL_ENABLE_GEMINI",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "SLACK_WEBHOOK_URL",
        "AGRIINTEL_INVESTIGATE_ENTRY",
    ):
        os.environ.pop(name, None)
    access = ROOT / "ops/access"
    access.mkdir(parents=True)
    for role, key in (("regional_manager", "manager"), ("sales_finance", "finance")):
        (access / role).write_text(keys[key])
    sys.path.insert(0, str(Path(__file__).resolve().with_name("src")))  # exported product packages
    from frontend import server

    sys.argv = [
        "integrated",
        "--root",
        str(ROOT),
        "--agent-repo",
        "/opt/agent",
        "--data-repo",
        "/opt/runtime",
        "--daily",
    ]
    server.main(integrated=(domain, keys["viewer"].encode()))


if __name__ == "__main__":
    main()
