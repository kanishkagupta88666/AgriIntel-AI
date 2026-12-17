"""Exercise private bootstrap without contacting Azure or opening a real artifact."""

import hashlib
import io
import tarfile
from contextlib import nullcontext
from unittest.mock import Mock

import pytest
import requests

from deploy.integrated import integrated_start as start


def test_download_uses_scoped_identity_and_no_redirects(tmp_path, monkeypatch):
    sha = "a" * 64
    url = f"https://example.blob.core.windows.net/demo/{sha}.tar"
    monkeypatch.setenv("AGRI_BLOB_URL", url)
    monkeypatch.setenv("AGRI_BLOB_CLIENT_ID", "selected")
    monkeypatch.setenv("IDENTITY_HEADER", "test")
    monkeypatch.setenv("IDENTITY_ENDPOINT", "http://localhost/test")
    auth = Mock(status_code=200)
    auth.json.return_value = {"access_token": "example"}
    blob = Mock(status_code=200, headers={"Content-Length": "3"})
    blob.iter_content.return_value = [b"abc"]
    session = Mock()
    session.get.side_effect = [nullcontext(auth), nullcontext(blob)]
    monkeypatch.setattr(requests, "Session", lambda: nullcontext(session))
    path = tmp_path / "download"
    start.download(path, sha)
    first, second = session.get.call_args_list
    assert not session.trust_env
    assert first.args == ("http://localhost/test",)
    assert first.kwargs["headers"] == {"X-IDENTITY-HEADER": "test"}
    assert first.kwargs["params"]["client_id"] == "selected"
    assert first.kwargs["params"]["resource"] == "https://storage.azure.com/"
    assert second.args == (url,)
    assert second.kwargs["headers"]["Authorization"] == "Bearer example"
    assert not any(c.kwargs["allow_redirects"] for c in (first, second))
    assert path.read_bytes() == b"abc"


@pytest.mark.parametrize(
    "url",
    [
        "https://example.blob.core.windows.net/demo/id.tar?sig=excluded",
        "http://example.blob.core.windows.net/demo/id.tar",
        "https://example.blob.core.windows.net/demo/other.tar",
        "https://example.blob.core.windows.net.invalid/demo/id.tar",
    ],
)
def test_rejects_unapproved_location(url, tmp_path, monkeypatch):
    monkeypatch.setenv("AGRI_BLOB_URL", url)
    with pytest.raises(ValueError, match="content-addressed"):
        start.download(tmp_path / "download", "id")


def test_pin_and_safe_extraction(tmp_path, monkeypatch):
    root = tmp_path / "runtime"
    root.mkdir()
    monkeypatch.setattr(start, "ROOT", root)
    path = tmp_path / "bundle"
    with tarfile.open(path, "w") as tar:
        info = tarfile.TarInfo("../escaped")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(ValueError, match="Unrecognized"):
        start.restore(path, "0" * 64)
    with pytest.raises(ValueError, match="Unsafe"):
        start.restore(path, hashlib.sha256(path.read_bytes()).hexdigest())
    assert not (tmp_path / "escaped").exists()


def test_distinct_secret_files_required(tmp_path, monkeypatch):
    monkeypatch.setattr(start, "KEYS", tmp_path)
    monkeypatch.setattr(start.os, "umask", lambda _: None)
    monkeypatch.setenv("AGRI_HTTPS_HOST", "check.invalid")
    with pytest.raises(FileNotFoundError):
        start.main()
    for name in ("viewer", "manager", "finance"):
        (tmp_path / name).write_text("e" * 64)
    with pytest.raises(ValueError, match="distinct"):
        start.main()
