"""Download a private approved GitHub Release dataset and verify its bundle.

Requires the GitHub CLI (`gh`) and an authorized private-repository/release session.
No release tag or artifact is created or activated by this script.
"""
import argparse
import subprocess
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default="kanishkagupta88666/AgriIntel-AI")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--destination", required=True, type=Path)
    ap.add_argument("--pattern", action="append", default=[],
                    help="optional release asset pattern; may be repeated")
    ap.add_argument("--skip-verification", action="store_true")
    args = ap.parse_args(argv)
    args.destination.mkdir(parents=True, exist_ok=True)

    cmd = ["gh", "release", "download", args.tag, "--repo", args.repo,
           "--dir", str(args.destination)]
    for pattern in args.pattern:
        cmd += ["--pattern", pattern]
    subprocess.run(cmd, check=True)

    if not args.skip_verification:
        verify = ["python", "scripts/verify_dataset_release.py",
                  "--release-dir", str(args.destination)]
        subprocess.run(verify, check=True)
    print(f"downloaded and verified release {args.tag} in {args.destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
