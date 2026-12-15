"""Shared session fixtures. The dev-scale root is built from the generator in a temp folder (never the shared data root)."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def dev_models_root(tmp_path_factory):
    """A data root with the dev snapshot published and both models trained on it (small bootstrap for speed)."""
    from models import train
    from pipelines.gold import publish
    from pipelines.synthetic import generate
    cfg = json.loads((ROOT / "config/generation/dev.json").read_text())
    bronze, root = tmp_path_factory.mktemp("dev_bronze"), tmp_path_factory.mktemp("dev_root")
    generate.write(cfg, bronze)
    publish.publish(bronze / "dev", root)
    result = train.run(root, bootstrap=20, publish=True)
    return root, result
