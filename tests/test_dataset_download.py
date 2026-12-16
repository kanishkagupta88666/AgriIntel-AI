import subprocess
from unittest.mock import patch

from scripts.download_dataset_release import main


def test_download_release_invokes_gh_and_verifier(tmp_path):
    calls = []
    def fake_run(cmd, check=False):
        calls.append((cmd, check))
        return subprocess.CompletedProcess(cmd, 0)

    with patch("scripts.download_dataset_release.subprocess.run", side_effect=fake_run):
        assert main(["--tag", "dataset-v2-test", "--destination", str(tmp_path),
                     "--pattern", "SHA256SUMS", "--pattern", "*.json"]) == 0
    assert calls[0][0][:4] == ["gh", "release", "download", "dataset-v2-test"]
    assert calls[1][0][:3] == ["python", "scripts/verify_dataset_release.py",
                               "--release-dir"]
