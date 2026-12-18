"""A fleet unit whose product launches after the origin (data defect T-44) must not reveal that product, nor vanish."""
import pandas as pd

from models import data
from pipelines.features import customer as C
from validation.leakage import check_truncation_invariance

A = pd.Timestamp("2024-06-30")


def defective(tables):
    """Move the launch of one owned product to after the origin."""
    t = dict(tables)
    owned = C.owned_units(tables, A).dropna(subset=["product_id"])
    pid = owned.product_id.value_counts().index[0]
    p = t["product"].copy()
    p.loc[p.product_id == pid, "launched_on"] = pd.Timestamp("2026-01-01")
    t["product"] = p
    return t, set(owned.unit_id[owned.product_id == pid])


def test_unit_stays_in_the_fleet_but_its_product_is_hidden(dev_models_root):
    tables = data.load_tables(dev_models_root[0])[0]
    t, units = defective(tables)
    before, after = C.owned_units(tables, A), C.owned_units(t, A)
    assert len(before) == len(after)                                    # no distorted fleet history
    hit = after[after.unit_id.isin(units)]
    assert hit.product_id.isna().all() and hit.product_family.isna().all() and hit.age_years.notna().all()
    assert not set(C.ptx_rows(t, A).unit_id) & units                    # unknown product: abstain
    assert C.aftermarket_rows(t, A).units_owned.sum() == C.aftermarket_rows(tables, A).units_owned.sum()


def test_builders_stay_truncation_invariant_on_defective_records(dev_models_root):
    t, _ = defective(data.load_tables(dev_models_root[0])[0])
    for fn, keys in ((C.replacement_rows, ["customer_id", "product_family"]), (C.aftermarket_rows, ["customer_id"]),
                     (C.ptx_rows, ["unit_id", "upgrade_product_id"])):
        r = check_truncation_invariance(fn, t, [str(A.date())], keys)
        assert r.status == "pass", r
