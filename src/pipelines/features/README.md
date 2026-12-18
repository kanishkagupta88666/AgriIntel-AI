# pipelines/features: point-in-time Gold feature builders

**Purpose.** Pure functions `(tables, as_of) -> DataFrame` used by training and evaluation. All data is SYNTHETIC.
`dealer.py`: schema v2 dealer features (joined into `models/features.build_features`). `demand.py`: territory x family x target-month features and labels. `customer.py`: replacement, parts, PTx and conversion rows.
**Inputs.** Warehouse tables of one build. **Outputs.** In-memory frames; they are not yet persisted as Gold tables.
**Rules.** [docs/ml/FEATURES.md](../../../docs/ml/FEATURES.md). **Verify:** `.venv/bin/python -m pytest tests/ml -q`.
