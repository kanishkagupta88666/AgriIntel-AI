"""Pytest collection policy for the owner's freeze. No changes to application or test bodies."""

from pathlib import Path


def pytest_collection_modifyitems(config, items):
    blocked, allowed = [], []
    for item in items:
        path = item.nodeid
        fixtures = set(item.fixturenames)
        generates = (
            "dev_models_root" in fixtures
            or ("tests/gold/" in path and "bronze" in fixtures)
            or ("tests/services/test_metrics.py" in path and "tiny" in fixtures)
            or (
                "tests/synthetic/" in path
                and item.name
                not in {
                    "test_generator_version_moved_past_1a1",
                    "test_hand_calculated_stock_ledger",
                }
            )
        )
        (blocked if generates else allowed).append(item)
    items[:] = allowed
    config.hook.pytest_deselected(items=blocked)
    folder = Path("logs/regression-captures").resolve()
    folder.mkdir(parents=True, exist_ok=True)
    (folder.parent / "excluded.txt").write_text(
        "".join(i.nodeid + "\n" for i in blocked)
    )
    from tests.e2e import conftest, test_workflow

    conftest.SHOTS = test_workflow.SHOTS = folder
