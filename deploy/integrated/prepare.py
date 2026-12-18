"""Build a source-only context and an independent private, deterministic runtime bundle."""

import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from frontend import preview as p, agent_runtime as a  # noqa: E402

AGENT = ROOT
DATA = ROOT.parent / "AgriIntel-Approved-Runtime"
R = ROOT / "logs/demo"
OUT = ROOT / "logs/amd"
BGE = "models--BAAI--bge-small-en-v1.5"
REV = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def export(repo, dst, dirs, extra=()):
    for name in [
        *(git(repo, "ls-files", "--", *dirs).splitlines() if dirs else []),
        *extra,
    ]:
        if (
            name.endswith(".py")
            and not Path(name).name.startswith("test_")
            or name in extra
        ):
            src = repo / name
            if src.is_symlink() or not src.is_file():
                raise ValueError(name)
            (dst / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst / name)


def assets():
    p.validate(R, DATA)
    pkg = DATA / "data/models" / p.PACKAGE
    files = {
        "gold/active.json": R / "gold/active.json",
        f"gold/{p.BUILD}/warehouse.duckdb": R / "gold" / p.BUILD / "warehouse.duckdb",
        "index/current.json": R / "index/current.json",
    }
    if json.loads(files["index/current.json"].read_text())["index_id"] != a.INDEX:
        raise ValueError("Index pointer changed")
    for name, sha in a.INDEX_HASHES.items():
        path = R / "index" / a.INDEX / name
        if p.digest(path) != sha:
            raise ValueError("Index changed")
        files[f"index/{a.INDEX}/{name}"] = path
    for name in ["SHA256SUMS", "preview_pointer.json"]:
        files["package/" + name] = pkg / name
    for line in (pkg / "SHA256SUMS").read_text().splitlines():
        _, name = line.split("  ", 1)
        if name.startswith(("models/", "marts/")):
            files["package/" + name] = pkg / name
    cache = Path.home() / ".cache/huggingface/hub" / BGE
    if (cache / "refs/main").read_text().strip() != REV:
        raise ValueError("Changed embedding revision")
    for name in ["refs/main"] + [
        f"snapshots/{REV}/{f}"
        for f in (
            "1_Pooling/config.json",
            "config.json",
            "config_sentence_transformers.json",
            "model.safetensors",
            "modules.json",
            "sentence_bert_config.json",
            "special_tokens_map.json",
            "tokenizer.json",
            "tokenizer_config.json",
            "vocab.txt",
        )
    ]:
        src = cache / name
        if not src.resolve().is_relative_to(cache.parent.resolve()):
            raise ValueError("Unexpected cache link")
        if (
            name.endswith("model.safetensors")
            and p.digest(src)
            != "3c9f31665447c8911517620762200d2245a2518d6e7208acc78cd9db317e21ad"
        ):
            raise ValueError("Cache digest mismatch")
        files[f"home/.cache/huggingface/hub/{BGE}/{name}"] = src
    with tempfile.NamedTemporaryFile(dir=OUT, delete=False) as temp:
        with tarfile.open(fileobj=temp, mode="w") as tar:
            for name, src in sorted(files.items()):
                info = tarfile.TarInfo(name)
                info.size = src.stat().st_size
                info.mode = 0o400
                with src.open("rb") as f:
                    tar.addfile(info, f)
    path = Path(temp.name)
    sha = p.digest(path)
    path.replace(OUT / (sha + ".tar"))
    return sha


def main():
    os.umask(0o077)
    OUT.mkdir(exist_ok=True, parents=True)
    if (
        git(AGENT, "status", "--porcelain", "--", "src/agents", "src/mcp_server", "src/rag", "config/playbook.json")
        or git(DATA, "rev-parse", "HEAD") != p.RUNTIME
        or git(DATA, "status", "--porcelain", "--", "config", "validation")
    ):
        raise ValueError("Unexpected external checkouts")
    sha = assets()
    ctx = OUT / "build"
    ctx.mkdir(exist_ok=True)
    code = ctx / "code"
    if code.exists():
        shutil.rmtree(code)
    product = code / "product"
    export(
        ROOT,
        product,
        ["src/automation", "src/contracts", "src/database", "src/services", "src/ui", "src/frontend"],
        ["src/frontend/src/palette.json", "src/frontend/sealed.py", "src/pipelines/__init__.py",
         "src/pipelines/gold/__init__.py", "src/pipelines/gold/package_candidate.py", "config/candidate_integrity.json"],
    )
    shutil.copytree(ROOT / "src/frontend/dist", product / "src/frontend/dist")
    shutil.copytree(ROOT / "src/frontend/licenses", product / "src/frontend/licenses")
    shutil.copyfile(
        Path(__file__).with_name("integrated_start.py"), product / "integrated_start.py"
    )
    export(
        AGENT, code / "agent", ["src/agents", "src/mcp_server", "src/rag"], ["config/playbook.json"]
    )
    export(ROOT, code / "agent", [], ["src/frontend/preview.py", "src/frontend/sealed.py"])
    export(
        DATA,
        code / "runtime",
        ["contracts", "database", "services", "models", "pipelines", "validation"],
        ["config/models.json", "config/candidate_integrity.json"],
    )
    for name, revision in (
        ("runtime", p.RUNTIME),
        ("agent", git(ROOT, "rev-parse", "HEAD")),
        ("product", git(ROOT, "rev-parse", "HEAD")),
    ):
        d = code / name
        files = {
            str(f.relative_to(d)): p.digest(f)
            for f in sorted(d.rglob("*"))
            if f.is_file()
        }
        (code / (name + ".json")).write_text(
            json.dumps(dict(revision=revision, files=files), sort_keys=True)
        )
    (code / "bundle.json").write_text(json.dumps(dict(sha256=sha)))
    shutil.copyfile(
        Path(__file__).with_name("linux-amd64.lock"), ctx / "linux-amd64.lock"
    )
    print("Private bundle SHA256", sha)


if __name__ == "__main__":
    main()
