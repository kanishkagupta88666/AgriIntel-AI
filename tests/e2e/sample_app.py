"""Inject the isolated sample authority only inside the Streamlit browser test process."""
import runpy
from unittest.mock import patch

from services.ops_store import OpsStore
from tests.e2e.fixture_entry import fixture_gate


class SampleStore(OpsStore):
    def __init__(self, path, *, gate=fixture_gate):
        super().__init__(path, gate=gate)


with patch("services.ops_store.OpsStore", SampleStore):
    runpy.run_path("src/app.py", run_name="__main__")
