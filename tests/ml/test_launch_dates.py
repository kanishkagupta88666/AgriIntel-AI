"""A fleet unit whose product launches after the origin (data defect T-44) must not reveal that product, nor vanish."""
import pandas as pd

from models import data
from pipelines.features import customer as C
from pipelines.features import demand as F
from pipelines.features import dealer as D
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


def test_original_and_launch_safeguarded_populations_are_compared(dev_models_root):
    tables = data.load_tables(dev_models_root[0])[0]
    t, units = defective(tables)

    original_owned = C.owned_units(tables, A)
    guarded_owned = C.owned_units(t, A)
    assert len(guarded_owned) <= len(original_owned)

    original_replacement = C.replacement_rows(tables, A)
    guarded_replacement = C.replacement_rows(t, A)
    assert len(guarded_replacement) <= len(original_replacement)

    original_demand = F.build_demand_features(tables, A)
    guarded_demand = F.build_demand_features(t, A)
    assert guarded_demand.products_launched.sum() <= original_demand.products_launched.sum()

    original_opps = D.open_opportunities(tables, A)
    guarded_opps = D.open_opportunities(t, A)
    assert len(guarded_opps) <= len(original_opps)

    guarded_conversion = C.conversion_rows(t, A)
    launch = t["product"].set_index("product_id").launched_on
    if len(guarded_conversion):
        quoted = guarded_conversion.quoted_product_id.map(launch)
        assert quoted.notna().all()
        assert (pd.to_datetime(quoted) <= A).all()
