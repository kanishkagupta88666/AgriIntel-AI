"""Build an isolated, git-ignored data root for the sealed v2 pairing:

    python -m mcp_server.v2_root <reviewed runtime checkout> <candidate warehouse.duckdb> [root]

The warehouse is linked read-only; models, marts and the pointer are private copies. Nothing shared is changed.
"""
import shutil
import sys
from pathlib import Path

from frontend.preview import BUILD, PACKAGE, validate

DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "logs" / "p04-v2-root"


def build(runtime: Path, warehouse: Path, root: Path = DEFAULT_ROOT) -> Path:
    package = runtime / "data" / "models" / PACKAGE
    target = root / "gold" / BUILD / "warehouse.duckdb"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.symlink_to(warehouse.resolve())
    for part in ("models", "marts"):
        if not (root / part).exists():
            shutil.copytree(package / part, root / part)
    shutil.copyfile(package / "preview_pointer.json", root / "gold" / "active.json")
    validate(root, runtime)
    return root


if __name__ == "__main__":
    args = [Path(a).resolve() for a in sys.argv[1:]]
    if len(args) not in (2, 3):
        sys.exit(__doc__)
    print(build(*args))
