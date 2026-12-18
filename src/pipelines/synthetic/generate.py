"""Seeded synthetic agricultural equipment commercial dataset generator (Phase 1A).

Every record produced here is SYNTHETIC. Names, IDs, prices, brands and county
codes are illustrative; county_fips use real state prefixes with synthetic
county suffixes and are not validated against the Census county list. The
macro series is a synthetic scenario, not a public observation.

Usage: python -m pipelines.synthetic.generate --config config/generation/dev.json
"""
import argparse
import hashlib
import json
import os
import platform
import resource
import shutil
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.synthetic import extensions, inventory, validation

GENERATOR_VERSION = "2.0"
# default synthetic macro path (knots: months from history start). Overridable in configuration (G-14).
MACRO_RATE_KNOTS = {"t": [-3, 0, 18, 31, 48, 72], "v": [0.1, 0.1, 5.3, 5.3, 3.6, 3.4]}
MACRO_CROP_KNOTS = {"t": [-3, 6, 24, 36, 72], "v": [1.05, 1.35, 1.0, 0.92, 0.95]}


def day(s: str) -> int:
    return int(np.datetime64(s, "D").astype(np.int64))


def months_of(days):
    """Month ordinal (months since 1970-01) and calendar month index 0..11."""
    mo = np.asarray(days, dtype=np.int64).astype("datetime64[D]").astype("datetime64[M]").astype(np.int64)
    return mo, mo % 12


def years_of(days):
    return np.asarray(days, dtype=np.int64).astype("datetime64[D]").astype("datetime64[Y]").astype(np.int64) + 1970


# ---------------------------------------------------------------- reference --
TERRITORIES = [  # id, name, states, dealer weight, crop mix (CROPS order)
    ("T01", "Corn Belt", ["IA", "IL", "IN", "OH"], 0.30, [0.75, 0.05, 0.15, 0.00, 0.05]),
    ("T02", "Great Plains", ["KS", "NE", "ND", "SD", "OK"], 0.22, [0.35, 0.45, 0.18, 0.00, 0.02]),
    ("T03", "Upper Midwest", ["MN", "WI", "MI"], 0.18, [0.45, 0.10, 0.40, 0.00, 0.05]),
    ("T04", "South", ["TX", "AR", "MS", "GA"], 0.16, [0.20, 0.10, 0.30, 0.35, 0.05]),
    ("T05", "West", ["CA", "WA", "ID", "MT", "CO"], 0.14, [0.10, 0.30, 0.25, 0.05, 0.30]),
]
STATE_FIPS = {"IA": "19", "IL": "17", "IN": "18", "OH": "39", "KS": "20", "NE": "31", "ND": "38",
              "SD": "46", "OK": "40", "MN": "27", "WI": "55", "MI": "26", "TX": "48", "AR": "05",
              "MS": "28", "GA": "13", "CA": "06", "WA": "53", "ID": "16", "MT": "30", "CO": "08"}
CROPS = ["corn_soy", "wheat_small_grains", "livestock_hay", "cotton_rice", "specialty_fruit_veg"]
CROP_ACRES_MEDIAN = [900, 1400, 450, 1100, 250]
BRANDS = ["Fieldstar", "Harvex", "Terrafarm", "Prairieline"]  # fictional

_TRACTOR = [0.9, 1.0, 1.3, 1.3, 1.1, 0.9, 0.8, 0.8, 0.9, 1.0, 1.0, 1.4]
FAMILIES = {  # hp range, base list price range USD, demand share, floorplan days, engine h/yr, seasonality
    "high_hp_4wd_tractor": ((300, 620), (380_000, 780_000), 0.06, 365, 450, _TRACTOR),
    "row_crop_tractor": ((140, 299), (170_000, 390_000), 0.16, 365, 500, _TRACTOR),
    "utility_compact_tractor": ((22, 139), (22_000, 165_000), 0.42, 270, 250,
                                [0.7, 0.9, 1.4, 1.6, 1.4, 1.1, 0.9, 0.8, 0.8, 0.8, 0.8, 1.0]),
    "combine": ((300, 650), (420_000, 950_000), 0.05, 365, 300,
                [0.6, 0.6, 0.7, 0.8, 1.0, 1.4, 1.5, 1.4, 1.1, 0.9, 0.9, 1.4]),
    "hay_forage": (None, (25_000, 260_000), 0.14, 270, None,
                   [0.6, 0.8, 1.2, 1.5, 1.6, 1.3, 1.0, 0.8, 0.7, 0.7, 0.7, 0.9]),
    "planter": (None, (60_000, 480_000), 0.09, 300, None,
                [1.2, 1.5, 1.7, 1.3, 0.8, 0.6, 0.6, 0.7, 0.8, 0.9, 1.0, 1.4]),
    "sprayer": ((200, 400), (330_000, 650_000), 0.08, 365, 350,
                [1.0, 1.2, 1.5, 1.5, 1.2, 1.0, 0.8, 0.7, 0.7, 0.8, 0.9, 1.3]),
}
FAM = list(FAMILIES)
F = len(FAM)
CROP_AFFINITY = np.array([  # crops x families (FAM order)
    [1.3, 1.4, 0.7, 1.4, 0.5, 1.6, 1.3],
    [1.6, 1.0, 0.7, 1.5, 0.6, 0.6, 1.2],
    [0.5, 0.9, 1.4, 0.4, 2.0, 0.5, 0.6],
    [0.9, 1.2, 0.8, 1.0, 0.6, 1.1, 1.5],
    [0.3, 0.7, 1.6, 0.3, 0.7, 0.6, 0.9],
])
SEASON = np.array([FAMILIES[f][5] for f in FAM]).T  # 12 x F
SHARE = np.array([FAMILIES[f][2] for f in FAM])
UPGRADES = [  # name, price USD, compatible families
    ("guidance_autosteer", 18_000, {"high_hp_4wd_tractor", "row_crop_tractor", "combine", "sprayer"}),
    ("section_control", 9_500, {"sprayer", "planter"}),
    ("yield_monitor", 12_000, {"combine"}),
    ("variable_rate_kit", 7_500, {"planter", "sprayer"}),
    ("telematics_modem", 3_200, {"high_hp_4wd_tractor", "row_crop_tractor", "utility_compact_tractor", "combine", "sprayer"}),
    ("planter_row_control", 22_000, {"planter"}),
    ("display_terminal", 8_800, {"high_hp_4wd_tractor", "row_crop_tractor", "combine", "sprayer", "hay_forage"}),
    ("baler_moisture_sensor", 4_100, {"hay_forage"}),
]
SERVICE_TYPES = ["scheduled_maintenance", "repair", "inspection", "warranty"]
SERVICE_LABOR = {"scheduled_maintenance": 650, "repair": 1800, "inspection": 300, "warranty": 1200}
SERVICE_SEASON = np.array([1.3, 1.4, 1.3, 1.0, 0.9, 0.9, 0.9, 0.9, 0.9, 1.0, 1.1, 1.2])
PARTS = {"filters_fluids": 120, "wear_parts": 380, "hydraulics": 650, "electrical": 420, "engine": 1500, "tires_tracks": 2200}


def hp_band(hp):
    if hp is None:
        return "na"
    return "<40" if hp < 40 else "40-99" if hp < 100 else "100-139" if hp < 140 else "140-299" if hp < 300 else "300+"


def config_hash(cfg: dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------- generator --
def build(cfg: dict) -> dict:
    """Return {table_name: DataFrame}; dates as int days, money as int cents."""
    START, END = day(cfg["start_date"]), day(cfg["end_date"])
    streams = ["geo", "product", "customer", "fleet", "macro", "demand", "supply", "sales",
               "crm", "service", "parts", "upgrade", "target", "transfer", "behavior"]
    R = dict(zip(streams, (np.random.default_rng(s) for s in np.random.SeedSequence(cfg["seed"]).spawn(len(streams)))))
    esc = lambda d: (1 + cfg["annual_price_escalation"]) ** (years_of(d) - 2022)  # noqa: E731

    # --- territories and dealers
    territory = pd.DataFrame({"territory_id": [t[0] for t in TERRITORIES], "name": [t[1] for t in TERRITORIES]})
    g = R["geo"]
    D = cfg["n_dealers"]
    tw = np.array([t[3] for t in TERRITORIES])
    d_terr = g.choice(len(TERRITORIES), D, p=tw / tw.sum())
    d_state = np.array([g.choice(TERRITORIES[t][2]) for t in d_terr])
    d_county = np.array([STATE_FIPS[s] + f"{2 * g.integers(0, 95) + 1:03d}" for s in d_state])
    d_size = g.choice(["small", "medium", "large"], D, p=[0.45, 0.40, 0.15])
    size_mult = pd.Series(d_size).map({"small": 0.6, "medium": 1.0, "large": 1.8}).to_numpy()
    d_opened = g.integers(day("1972-01-01"), day("2015-12-31"), D)
    d_cover = g.uniform(*cfg["stock_cover_range"], D)
    d_optimism = g.uniform(-0.1, 0.3, D)
    carried = np.ones((D, F), bool)
    for d in range(D):
        drop = g.random(F) < 0.1
        if d_size[d] == "small":
            drop[[FAM.index("combine"), FAM.index("high_hp_4wd_tractor")]] |= g.random(2) < 0.6
        drop[FAM.index("utility_compact_tractor")] = False
        carried[d] = ~drop
    if cfg.get("sparse_small_dealer_share", 0) > 0:   # scenario S4: some small dealers carry only a few families (own rng: defaults untouched)
        rs4 = np.random.default_rng([cfg["seed"], 4])
        small = np.flatnonzero(d_size == "small")
        for d in rs4.choice(small, int(round(len(small) * cfg["sparse_small_dealer_share"])), replace=False):
            keep = set(rs4.choice(F, cfg["sparse_families_carried"], replace=False).tolist()) | {FAM.index("utility_compact_tractor")}
            carried[d] = [f in keep for f in range(F)]
    d_brands = []
    for d in range(D):
        k = g.choice([1, 2, 3], p=[0.5, 0.35, 0.15])
        d_brands.append(list(g.choice(len(BRANDS), k, replace=False)))  # first = primary
    dealer_brand = pd.DataFrame([(d, BRANDS[b]) for d in range(D) for b in d_brands[d]], columns=["dealer_id", "brand"])

    # --- products (whole goods + non-serialised precision upgrades)
    g = R["product"]
    combos = [(b, f) for b in range(len(BRANDS)) for f in range(F)]
    per = np.full(len(combos), cfg["n_products"] // len(combos))
    per[g.choice(len(combos), cfg["n_products"] - per.sum(), replace=False)] += 1
    prows = []
    for (b, f), k in zip(combos, per):
        hp_rng, (plo, phi) = FAMILIES[FAM[f]][0], FAMILIES[FAM[f]][1]
        for _ in range(k):
            if hp_rng:
                hp = int(g.integers(hp_rng[0], hp_rng[1] + 1))
                frac = (hp - hp_rng[0]) / (hp_rng[1] - hp_rng[0])
            else:
                hp, frac = None, g.random()
            price = (plo + (phi - plo) * frac) * g.uniform(0.92, 1.08)
            prows.append((BRANDS[b], FAM[f], f, hp_band(hp), hp, int(round(price, -2)) * 100, True))
    for name, price, _ in UPGRADES:
        prows.append(("Synthetic Precision", "precision_upgrade", -1, "na", None, price * 100, False))
    product = pd.DataFrame(prows, columns=["brand", "product_family", "fam_idx", "hp_band", "horsepower",
                                           "simulated_list_price_usd", "is_serialized_whole_good"])
    product["horsepower"] = product["horsepower"].astype("Int64")
    product["upgrade_name"] = [None] * cfg["n_products"] + [u[0] for u in UPGRADES]
    P = cfg["n_products"]
    list_cents = product["simulated_list_price_usd"].to_numpy()
    # products available per (dealer, family): weights favour the dealer's primary brand
    brand_idx = product["brand"].map({b: i for i, b in enumerate(BRANDS)}).to_numpy()
    fam_idx = product["fam_idx"].to_numpy()
    # G-15: launch dates (synthetic). Pre-history products carry an earlier launch date; a few products launch inside history
    # and cannot be shipped or quoted before launch. Drawn from the extension stream so core streams are unchanged.
    ext = extensions.streams(cfg["seed"])
    launch_p = np.full(len(product), day("2015-01-01"), np.int64) + ext[0].integers(0, 365 * 6, len(product))
    n_new = cfg.get("new_product_launches", 0)
    if n_new:
        cnt = pd.Series(product.index[:P]).groupby([brand_idx[:P], fam_idx[:P]]).apply(list)
        multi = [v for v in cnt if len(v) >= 2]
        for v in [multi[i] for i in ext[0].choice(len(multi), min(n_new, len(multi)), replace=False)]:
            launch_p[int(ext[0].choice(v))] = int(ext[0].integers(START + 120, END - 120))
    launch_p[P:] = day("2018-01-01")
    product["launched_on"] = launch_p
    dprod = {}
    for d in range(D):
        for f in range(F):
            ids = np.flatnonzero((fam_idx == f) & np.isin(brand_idx, d_brands[d]))
            w = np.where(brand_idx[ids] == d_brands[d][0], 3.0, 1.0)
            dprod[d, f] = (ids, w / w.sum())

    def prods(d, f, t):
        """Products of (dealer, family) that are launched by day t; unchanged from dprod when nothing is pending."""
        ids, w = dprod[d, f]
        m = launch_p[ids] <= t
        if m.all():
            return ids, w
        return ids[m], w[m] / w[m].sum()

    comp = []
    for p in range(P):
        for u, (uname, _, fams) in enumerate(UPGRADES):
            status = "compatible" if FAM[fam_idx[p]] in fams else "incompatible"
            if g.random() < 0.05:
                status = "unknown"  # deliberately unknown so consumers must abstain
            comp.append((p, P + u, status))
    product_compatibility = pd.DataFrame(comp, columns=["base_product_id", "upgrade_product_id", "status"])
    product_compatibility["evidence_id"] = [f"SYN-COMPAT-{i + 1:05d}" for i in range(len(comp))]
    product_compatibility["source_kind"] = "synthetic_rule"

    # --- customers
    g = R["customer"]
    C = cfg["n_customers"]
    c_dealer = g.choice(D, C, p=size_mult / size_mult.sum())
    c_terr = d_terr[c_dealer]
    c_crop = np.array([g.choice(len(CROPS), p=TERRITORIES[t][4]) for t in c_terr])
    c_acres = np.clip(np.round(np.array(CROP_ACRES_MEDIAN)[c_crop] * g.lognormal(0, 0.9, C)), 20, 25_000).astype(int)
    c_state = d_state[c_dealer].copy()
    c_county = np.where(g.random(C) < 0.7, d_county[c_dealer],
                        [STATE_FIPS[s] + f"{2 * g.integers(0, 95) + 1:03d}" for s in c_state])
    is_new = g.random(C) < cfg["new_customer_fraction"]
    c_reg = np.where(is_new, g.integers(START, END - 180, C), g.integers(day("1985-01-01"), day("2015-12-31"), C))
    BIG = END + 10_000
    _m = (np.median(c_acres) / c_acres) ** cfg["churn_acres_exponent"]
    churn = g.random(C) < np.clip(cfg["churn_fraction"] * _m / _m.mean(), 0, 0.6)   # smaller farms churn more (G-04)
    c_churn = np.where(churn, np.maximum(c_reg, START) + g.integers(90, 1500, C), BIG)
    c_react = np.where(churn & (g.random(C) < cfg["reactivation_fraction"]), c_churn + g.integers(180, 540, C), BIG)
    c_react = np.where(churn, c_react, BIG)
    c_aff = CROP_AFFINITY[c_crop]  # C x F
    dealer_aff = np.array([c_aff[c_dealer == d].mean(0) if (c_dealer == d).any() else np.ones(F) for d in range(D)])
    cust_by_dealer = [np.flatnonzero(c_dealer == d) for d in range(D)]
    cust_by_terr = [np.flatnonzero(c_terr == t) for t in range(len(TERRITORIES))]

    def active(c, t):
        return (c_reg[c] <= t) & ~((c_churn[c] <= t) & (t < c_react[c]))

    # --- units, ownership, shipments, movements (growing lists)
    U_prod, U_origin, U_mfg, U_recv = [], [], [], []
    own = []          # [unit, customer, start, end(-1 open), acquisition_type]
    cust_owned = [[] for _ in range(C)]  # active ownership indices
    ships = []        # (unit, dealer, shipped, received, invoice_cents, fp_expiry)
    moves = []        # (unit, day, type, from, to, source_event_id)

    def new_unit(p, origin, mfg):
        U_prod.append(p); U_origin.append(origin); U_mfg.append(mfg); U_recv.append(None)
        return len(U_prod) - 1

    # legacy installed fleet (pre-2022 opening state)
    g = R["fleet"]
    for c in np.flatnonzero(~is_new):
        n = min(g.poisson(c_acres[c] / 1000 * cfg["legacy_units_per_1000_acres"] + 0.5), cfg["max_legacy_units_per_customer"])
        if n == 0:
            continue
        fams = g.choice(F, n, p=c_aff[c] * SHARE / (c_aff[c] * SHARE).sum())
        for f in fams:
            pool = np.flatnonzero(fam_idx[:P] == f)
            p = int(g.choice(pool))
            mfg = int(g.integers(max(day("2004-01-01"), c_reg[c] - 365), day("2021-06-30")))
            start = int(min(max(mfg + g.integers(30, 400), c_reg[c]), day("2021-12-31")))
            u = new_unit(p, "legacy_fleet", mfg)
            own.append([u, c, start, -1, "legacy_opening"])
            cust_owned[c].append(len(own) - 1)

    # purchase-cycle and replacement state (G-03, G-04): oldest owned unit per family, last purchase day, buying frailty
    Gb = R["behavior"]
    frailty = Gb.gamma(cfg["purchase_frailty_shape"], 1 / cfg["purchase_frailty_shape"], C)   # persistent customer buying propensity, mean 1
    last_buy = np.full(C, -100_000)
    cust_old = np.full((C, F), -1)   # manufacture day of the oldest owned unit of each family, -1 = none

    def refresh_old(c):
        cust_old[c] = -1
        for o_ in cust_owned[c]:
            f_ = fam_idx[U_prod[own[o_][0]]]
            m_ = U_mfg[own[o_][0]]
            if cust_old[c, f_] < 0 or m_ < cust_old[c, f_]:
                cust_old[c, f_] = m_

    for c in range(C):
        if cust_owned[c]:
            refresh_old(c)

    def replace_hazard(age_y):
        """Relative propensity to buy another unit of a family: low with none or a young unit, rising as the oldest ages."""
        return 0.25 + 1.75 / (1 + np.exp(-(age_y - cfg["replacement_midpoint_years"]) / cfg["replacement_scale_years"]))

    # --- macro scenario (synthetic, monthly)
    g = R["macro"]
    mo0, mo1 = int(months_of([day("2021-10-01")])[0][0]), int(months_of([day("2027-12-01")])[0][0])
    mos = np.arange(mo0, mo1 + 1)
    tt = (mos - months_of([START])[0][0]).astype(float)
    rk, ck = cfg.get("macro_rate_knots", MACRO_RATE_KNOTS), cfg.get("macro_crop_knots", MACRO_CROP_KNOTS)
    rate = np.clip(np.interp(tt, rk["t"], rk["v"]) + g.normal(0, cfg.get("macro_rate_noise", 0.05), len(mos)), 0.05, None)
    crop_idx = np.interp(tt, ck["t"], ck["v"]) * np.exp(np.cumsum(g.normal(0, cfg.get("macro_crop_noise", 0.015), len(mos))))
    for sh in cfg.get("macro_shocks", []):   # scenario overlays (S1, S2, S8): applied after the random draws, so streams do not move
        m0, m1 = (int(months_of([day(sh[k] + "-01")])[0][0]) for k in ("start", "end"))
        sel = (mos >= m0) & (mos <= m1)
        rate = np.where(sel, np.clip(rate + sh.get("rate_add", 0.0), 0.05, None), rate)
        crop_idx = np.where(sel, crop_idx * sh.get("crop_mult", 1.0), crop_idx)
    macro_mult = dict(zip(mos, np.exp(0.6 * (crop_idx - 1) - 0.04 * (rate - 2))))
    macro_rate = dict(zip(mos, rate))
    synthetic_macro = pd.DataFrame({"month": np.repeat(mos, 2), "series_id": ["synthetic_interest_rate_pct", "synthetic_crop_price_index"] * len(mos),
                                    "value": np.column_stack([np.round(rate, 3), np.round(crop_idx, 4)]).ravel(),
                                    "unit": ["percent", "index_2021=1.0"] * len(mos)})
    synthetic_macro["source_kind"] = "synthetic_scenario"

    # --- demand intensities [W, D, F]
    g = R["demand"]
    wk_start = np.arange(START, END + 1, 7)
    W = len(wk_start)
    w_mo, w_cal = months_of(wk_start)
    dq = g.normal(0, 0.15, D)
    perf = np.zeros((D, len(mos)))
    x = g.normal(0, 0.15, D)
    for i in range(len(mos)):
        x = 0.85 * x + g.normal(0, 0.08, D)
        perf[:, i] = np.exp(x + dq)
    shock = {(t, y): g.lognormal(0, 0.08) for t in range(len(TERRITORIES)) for y in range(2022, 2028)}
    w_year = years_of(wk_start)
    base = SHARE[None, None, :] * size_mult[None, :, None] * dealer_aff[None] * SEASON[w_cal][:, None, :] * carried[None]
    mmult = np.array([macro_mult[m] for m in w_mo])
    pidx = w_mo - mo0
    shk = np.array([[shock[d_terr[d], w_year[w]] for d in range(D)] for w in range(W)])
    lam = base * mmult[:, None, None] * perf[:, pidx].T[:, :, None] * shk[:, :, None]
    scale = cfg["target_retail_units"] / lam.sum()
    lam *= scale
    for inj in cfg.get("anomaly_injections", []):   # scenario S7: a labelled demand spike or drop for one dealer-month
        m0 = int(months_of([day(inj["month"] + "-01")])[0][0])
        lam[w_mo == m0, inj["dealer_index"], :] *= inj["demand_multiplier"]
    plan = base * scale  # dealer planning view: no latent performance, shocks or noise

    def planned_8wk(w):
        return plan[w:w + 8].sum(0) * mmult[w] * (1 + d_optimism)[:, None]  # D x F

    capacity = np.ceil(np.array([max(planned_8wk(w)[d].sum() for w in range(0, W, 4)) for d in range(D)])
                       * 1.6 * g.uniform(0.9, 1.2, D)).astype(int) + 2

    # --- opening dealer stock (pre-2022 receipts, explicit opening state)
    stock = {(d, f): [] for d in range(D) for f in range(F)}  # unit ids incl. in-transit
    g = R["supply"]

    def ship(d, f, shipped, received, origin):
        ids, w = prods(d, f, shipped)
        p = int(g.choice(ids, p=w))
        u = new_unit(p, origin, int(shipped - g.integers(5, 30)))
        U_recv[u] = received
        inv = int(round(list_cents[p] * esc(shipped) * 0.82 * g.uniform(0.98, 1.02)))
        ships.append((u, d, shipped, received, inv, received + FAMILIES[FAM[f]][3]))
        stock[d, f].append(u)
        return u, len(ships) - 1

    p0 = planned_8wk(0)
    for d in range(D):
        for f in np.flatnonzero(carried[d]):
            for _ in range(int(round(p0[d, f] * d_cover[d] * g.uniform(0.8, 1.2)))):
                rcv = int(g.integers(day("2021-01-01"), START))
                u, s = ship(d, f, rcv - int(g.integers(2, 10)), rcv, "opening_stock")
                moves.append((u, START, "opening", None, d, ("WS", s)))

    # --- weekly simulation
    quoted, orders = [], []   # quoted product per opportunity (G-05); replenishment orders (G-17)
    sales, opps, stages = [], [], []   # sales: (unit, dealer, cust, day, retail, discount, finance, opp)
    gs, gc = R["sales"], R["crm"]
    fill = {int(k): v for k, v in cfg["supply_fill_rate_by_year"].items()}
    # annual allocation per product family = fill rate x demand headroom x that year's expected demand (G-23)
    alloc = {int(y): [float(lam[w_year == y][:, :, f].sum() * cfg["allocation_headroom"] * fill[int(y)]) for f in range(F)] for y in np.unique(w_year)}
    adj_p = cfg["adjustment_rate_per_unit_year"] / 52
    n_transfer = n_adjust = 0
    gt = R["transfer"]
    hold_until = {}  # unit -> first day its current dealer may sell it (set by a transfer)
    hold_lo, hold_hi = cfg["transfer_hold_days"]
    members = [[d for d in range(D) if d_terr[d] == tr] for tr in range(len(TERRITORIES))]
    sold_hist = np.zeros((W, D, F))  # retail units per week, dealer and family: the transfer trigger

    def new_opp(c, d, p, created):
        opps.append((c, d, p, created, int(round(list_cents[p] * esc(created) * gc.uniform(0.97, 1.06)))))
        quoted.append(p)
        return len(opps) - 1

    def write_events(oid, created, path, last_day, terminal=None):
        """Stage events from `created` to `last_day`; `terminal` ('won' or 'lost') is written on `last_day`.
        Events after the end of history are not recorded: the opportunity is still open (censored)."""
        inner = np.sort(gc.integers(created, max(last_day, created + 1), len(path) - 1)) if len(path) > 1 else []
        names, days = (path + [terminal], [created, *inner, last_day]) if terminal else (path, [created, *inner])
        for seq, (stg, dt) in enumerate(zip(names, days), 1):
            if dt > END:
                break
            stages.append((oid, int(dt), stg, seq))

    def pick_customer(d, f, t):
        pool = cust_by_dealer[d] if gs.random() < 0.9 else cust_by_terr[d_terr[d]]
        pool = pool[active(pool, t)]
        if len(pool) == 0:
            return None
        old = cust_old[pool, f]
        hz = np.where(old < 0, cfg["no_unit_propensity"], replace_hazard((t - old) / 365.25))
        cycle = 0.03 + 0.97 * np.clip((t - last_buy[pool]) / cfg["purchase_refractory_days"], 0, 1)   # recent buyers rarely buy again
        w = c_acres[pool] ** cfg["customer_weight_acres_exponent"] * c_aff[pool, f] * hz * cycle * frailty[pool]
        return int(gs.choice(pool, p=w / w.sum()))

    # --- CRM first: opportunities are created going forward, with outcomes unknown at creation (generator 1a.3).
    # Latent outcome per opportunity: won (a purchase attempt at the close day), lost, stale (stops moving, never
    # closes) or open (negotiating at the end of history). A won opportunity may slip: its close day is pushed out.
    # Sales volume stays calibrated to `lam` because creation rate = demand `lag` weeks ahead / win probability.
    lag, burn = cfg["crm_demand_lag_weeks"], cfg["crm_burn_in_weeks"]
    p_win = cfg["crm_win_probability"]
    mix_lost, mix_stale = cfg["crm_nonwin_mix"]["lost"], cfg["crm_nonwin_mix"]["stale"]
    scheduled = [[] for _ in range(W)]   # close week -> won-intent opportunities
    opp_outcome = {"won_intent": 0, "lost": 0, "stale": 0, "open": 0, "slipped": 0}
    for cw in range(-burn, W):
        cs = START + 7 * cw
        rate = lam[min(max(cw + lag, 0), W - 1)] * (1 - cfg["walk_in_sale_fraction"]) / p_win
        cnt = gc.poisson(rate * gc.gamma(4, 0.25, (D, F)))
        for d, f in zip(*np.nonzero(cnt)):
            for _ in range(cnt[d, f]):
                created = max(cs + int(gc.integers(0, 7)), START)
                if created > END:
                    continue
                c = pick_customer(d, f, created)
                if c is None:
                    continue
                ids, pw = prods(d, f, created)
                p = int(gc.choice(ids, p=pw))
                oid = new_opp(c, d, p, created)
                u = gc.random()
                if u < p_win:
                    cycle = int(np.clip(14 + gc.gamma(2.5, 22), 14, 220))
                    if gc.random() < cfg["crm_slip_probability"]:
                        cycle += int(gc.integers(*cfg["crm_slip_extra_days"]))
                        opp_outcome["slipped"] += 1
                    close = created + cycle
                    opp_outcome["won_intent"] += 1
                    if close > END:  # won after the end of history: open now
                        write_events(oid, created, ["lead", "quote"] + (["negotiation"] if gc.random() < 0.85 else []), END)
                    else:
                        scheduled[(close - START) // 7].append((oid, c, d, f, p, close, created))
                    continue
                v = gc.random()
                if v < mix_lost:
                    path = ["lead"] + (["quote"] if gc.random() < 0.8 else []) + (["negotiation"] if gc.random() < 0.4 else [])
                    write_events(oid, created, path, created + int(gc.integers(14, 150)), "lost")
                    opp_outcome["lost"] += 1
                else:
                    stale = v < mix_lost + mix_stale
                    path = ["lead"] + (["quote"] if gc.random() < 0.6 else []) if stale else ["lead", "quote", "negotiation"]
                    last_day = created + int(gc.integers(5, 60)) if stale else created + int(gc.integers(30, 200))
                    write_events(oid, created, path, last_day)
                    # CRM hygiene: a stalled opportunity is auto-closed as lost after an expiry period; those that would expire
                    # after the end of history are still open (censored)
                    expiry = max(created + int(gc.integers(*cfg["crm_expiry_days"])), last_day + 1)
                    if expiry <= END:
                        stages.append((oid, expiry, "lost", len(path) + 1))
                    opp_outcome["stale" if stale else "open"] += 1

    for w in range(W):
        ws = int(wk_start[w])
        we = min(ws + 6, END)
        # stock adjustments (damage / write-off), rare
        for (d, f), lst in stock.items():
            for u in [u for u in lst if U_recv[u] < ws and gs.random() < adj_p]:
                lst.remove(u)
                moves.append((u, ws, "adjustment", d, None, ("ADJ", n_adjust)))
                n_adjust += 1
        # stock rebalancing between dealers of one territory. A transferred unit is held (inspection,
        # preparation, delivery) for transfer_hold_days before its new dealer can sell it.
        # trigger: observed sales velocity over the trailing 8 weeks, not the planning view
        rate = sold_hist[max(0, w - 8):w].sum(0) / 8.0  # units per week, D x F
        for tr_members in members:
            for f in range(F):
                cands = [d for d in tr_members if carried[d, f]]
                if len(cands) < 2:
                    continue
                short = [d for d in cands if rate[d, f] > 0 and len(stock[d, f]) < cfg["transfer_dest_cover_weeks"] * rate[d, f]]
                if not short or gt.random() >= cfg["transfer_probability"]:
                    continue
                dst = min(short, key=lambda d: len(stock[d, f]) / rate[d, f])
                want = int(np.ceil(cfg["transfer_target_cover_weeks"] * rate[dst, f])) - len(stock[dst, f])
                sellable = {d: [u for u in stock[d, f] if U_recv[u] < ws and hold_until.get(u, 0) <= ws] for d in cands if d != dst}
                surplus = {d: len(v) - int(np.ceil(cfg["transfer_source_cover_weeks"] * rate[d, f])) for d, v in sellable.items()}
                src = max(surplus, key=surplus.get)
                k = min(want, surplus[src], cfg["transfer_max_units_per_event"])
                if surplus[src] < cfg["transfer_min_source_surplus"] or k < 1:
                    continue
                for u in sorted(sellable[src], key=lambda u: U_recv[u])[:k]:  # oldest stock moves first
                    t_tr = min(ws + int(gt.integers(0, 4)), we)  # never after end_date
                    stock[src, f].remove(u); stock[dst, f].append(u)
                    hold_until[u] = t_tr + int(gt.integers(hold_lo, hold_hi + 1))
                    moves.append((u, t_tr, "transfer", src, dst, ("TR", n_transfer)))
                    n_transfer += 1
        # demand and retail: purchase attempts come from won-intent opportunities closing this week, plus walk-ins
        intents = [("opp", x) for x in scheduled[w]]
        walk = gs.poisson(lam[w] * cfg["walk_in_sale_fraction"] * gs.gamma(4, 0.25, (D, F)))
        for d, f in zip(*np.nonzero(walk)):
            for _ in range(walk[d, f]):
                tw = int(min(ws + gs.integers(0, 7), we))
                c = pick_customer(d, f, tw)
                if c is not None:
                    intents.append(("walk", (-1, c, d, f, None, tw, None)))
        for kind, (oid, c, d, f, want_p, t, created) in intents:
            if kind == "opp":
                t = min(t, we)
                if not active(np.array([c]), t)[0]:  # customer churned before the deal closed
                    write_events(oid, created, ["lead", "quote"], t, "lost")
                    continue
            avail = [u for u in stock[d, f] if U_recv[u] < ws and hold_until.get(u, 0) <= t]
            exact = [u for u in avail if U_prod[u] == want_p] if kind == "opp" else []
            link = oid
            if kind == "opp" and not avail:     # stockout: the opportunity is lost
                write_events(oid, created, ["lead", "quote", "negotiation"], t, "lost")
                continue
            pool = exact or avail
            if kind == "walk" and not pool:
                continue
            u = min(pool, key=lambda u: U_recv[u]) if gs.random() < 0.4 else pool[gs.integers(len(pool))]
            stock[d, f].remove(u)
            p = U_prod[u]
            price = int(round(list_cents[p] * esc(t)))
            disc = int(round(price * min(0.22, gs.uniform(0.02, 0.07) + 0.025 * (t - U_recv[u]) / 180)))
            fin = bool(gs.random() < np.clip(0.6 - 0.04 * (macro_rate[w_mo[w]] - 2), 0.2, 0.8))
            if kind == "opp":
                if U_prod[u] != want_p:        # the customer changed specification: the CRM record follows the unit sold
                    o_ = opps[oid]
                    opps[oid] = (o_[0], o_[1], U_prod[u], o_[3], o_[4])
                    opp_outcome["product_changed"] = opp_outcome.get("product_changed", 0) + 1
                write_events(oid, created, ["lead", "quote"] + (["negotiation"] if gc.random() < 0.85 else []), t, "won")
            sold_hist[w, d, f] += 1
            sales.append((u, d, c, t, price - disc, disc, fin, link))
            moves.append((u, t, "retail", d, None, ("RS", len(sales) - 1)))
            # trade-in of the customer's oldest same-family unit: likelihood rises with its age (G-03); leaves the dataset
            same = [o for o in cust_owned[c] if fam_idx[U_prod[own[o][0]]] == f and own[o][2] < t]
            if same:
                o = min(same, key=lambda o: U_mfg[own[o][0]])
                age_o = (t - U_mfg[own[o][0]]) / 365.25
                if gs.random() < min(0.9, cfg["trade_in_probability"] * (0.03 + (age_o / 6.0) ** 1.5)):
                    own[o][3] = t
                    cust_owned[c].remove(o)
            own.append([u, c, t, -1, "new_retail"])
            cust_owned[c].append(len(own) - 1)
            last_buy[c] = t
            refresh_old(c)
        # replenishment orders (planning view, capacity and supply constrained)
        need = np.ceil(planned_8wk(w) * d_cover[:, None] - np.array([[len(stock[d, f]) for f in range(F)] for d in range(D)]))
        need = np.where(carried, np.maximum(need, 0), 0)
        pos = np.array([sum(len(stock[d, f]) for f in range(F)) for d in range(D)])
        room = np.maximum(capacity - pos, 0)
        over = need.sum(1) > room
        need[over] = np.floor(need[over] * (room[over] / need[over].sum(1))[:, None])
        filled = g.binomial(need.astype(int), cfg["supply_base_fill"])
        yr = int(w_year[w])
        order = [(d, f) for d, f in zip(*np.nonzero(filled))]
        g.shuffle(order)
        req = {(d, f): int(need[d, f]) for d, f in zip(*np.nonzero(need))}   # requested before supply allocation
        got = {}
        for d, f in order:
            for _ in range(filled[d, f]):
                if alloc[yr][f] <= 0:    # the family's annual allocation is exhausted: later orders are not filled
                    break
                alloc[yr][f] -= 1
                shipped = ws + int(g.integers(7, 35))
                rcv = shipped + int(g.integers(2, 10))
                if rcv > END:
                    continue
                u, s = ship(d, f, shipped, rcv, "new")
                moves.append((u, rcv, "receipt", None, d, ("WS", s)))
                got.setdefault((d, f), []).append((U_prod[u], rcv))
        for (d, f), q in req.items():
            if q > 0 and ws + 7 <= END:
                lst = got.get((d, f), [])
                prod_ = max(set(x[0] for x in lst), key=[x[0] for x in lst].count) if lst else int(prods(d, f, ws)[0][0])
                orders.append((ws, d, prod_, q, len(lst), max((x[1] for x in lst), default=None)))

    # --- assemble core frames
    equipment_unit = pd.DataFrame({"product_id": U_prod, "manufactured_on": U_mfg, "origin": U_origin})
    fleet_ownership = pd.DataFrame(own, columns=["unit_id", "customer_id", "start_date", "end_date", "acquisition_type"])
    fleet_ownership["end_date"] = fleet_ownership["end_date"].replace(-1, pd.NA).astype("Int64")
    wholesale_shipment = pd.DataFrame(ships, columns=["unit_id", "dealer_id", "shipped_on", "received_on", "invoice_usd", "floorplan_expiry_on"])
    retail_sale = pd.DataFrame(sales, columns=["unit_id", "dealer_id", "customer_id", "sale_date", "retail_usd", "discount_usd", "finance_flag", "opportunity_id"])
    retail_sale["opportunity_id"] = retail_sale["opportunity_id"].replace(-1, pd.NA).astype("Int64")
    inventory_movement = pd.DataFrame(moves, columns=["unit_id", "event_date", "event_type", "from_dealer_id", "to_dealer_id", "source_event_id"])
    for col in ("from_dealer_id", "to_dealer_id"):
        inventory_movement[col] = inventory_movement[col].astype("Int64")
    crm_opportunity = pd.DataFrame(opps, columns=["customer_id", "dealer_id", "product_id", "created_on", "quoted_value_usd"])
    crm_stage_event = pd.DataFrame(stages, columns=["opportunity_id", "event_date", "stage", "sequence"])

    # --- inventory snapshots derived from the movement ledger
    weeks = inventory.week_end_dates(START, END)
    stays = inventory.stock_intervals(inventory_movement, END + 1)
    first_rcv = wholesale_shipment.set_index("unit_id")
    # a unit's first stay began at its original receipt (opening stock arrived before history_start);
    # later stays begin at the transfer, so days_at_dealer restarts while days_in_stock does not
    first_stay = ~stays.duplicated("unit_id")
    stays["since"] = np.where(first_stay, first_rcv["received_on"].reindex(stays["unit_id"]).to_numpy(), stays["start"])
    snap = inventory.expand_snapshots(stays, weeks)
    snap["product_id"] = equipment_unit["product_id"].to_numpy()[snap["unit_id"]]
    snap["days_in_stock"] = snap["snapshot_date"] - first_rcv["received_on"].reindex(snap["unit_id"]).to_numpy()
    snap["days_at_dealer"] = snap["snapshot_date"] - snap.pop("since")
    snap["floorplan_expiry_on"] = first_rcv["floorplan_expiry_on"].reindex(snap["unit_id"]).to_numpy()
    inventory_snapshot = snap

    # --- service, parts, upgrades from ownership intervals (vectorised)
    o = fleet_ownership
    o_fam = fam_idx[equipment_unit["product_id"].to_numpy()[o["unit_id"]]]
    o_lo = np.maximum(o["start_date"].to_numpy(), START)
    o_hi = np.where(o["end_date"].isna(), END, o["end_date"].fillna(0).to_numpy(np.int64) - 1)
    o_hi = np.minimum(o_hi, END)
    o_years = np.maximum(o_hi - o_lo + 1, 0) / 365.25
    o_mfg = equipment_unit["manufactured_on"].to_numpy()[o["unit_id"]]
    o_cust = o["customer_id"].to_numpy()

    def events_in_windows(rng, idx, rate, season=None):
        """Poisson event days within each ownership window; drops churned-inactive days."""
        n = rng.poisson(rate * o_years[idx])
        rep = np.repeat(idx, n)
        t = o_lo[rep] + np.floor(rng.random(len(rep)) * (o_hi[rep] - o_lo[rep] + 1)).astype(np.int64)
        keep = active(o_cust[rep], t)
        if season is not None:
            keep &= rng.random(len(rep)) < season[months_of(t)[1]] / season.max()
        return rep[keep], t[keep]

    g = R["service"]
    age_mult = lambda a: (0.5 + 0.15 * np.minimum(a, 12.0)) / 1.4   # service hazard relative to a mid-life unit (R2)
    rep, t = events_in_windows(g, np.arange(len(o)), cfg["service_visits_per_unit_year"] * SERVICE_SEASON.max() * age_mult(12.0), SERVICE_SEASON)
    age_y = (t - o_mfg[rep]) / 365.25
    keep = g.random(len(rep)) < age_mult(age_y) / age_mult(12.0)       # thin to the age-dependent hazard; draws stay independent
    rep, t, age_y = rep[keep], t[keep], age_y[keep]
    p_rep = np.clip(0.12 + 0.035 * age_y, 0.12, 0.55)                  # repairs become a larger share as units age
    u_ = g.random(len(rep))
    stype = np.where(u_ < p_rep, "repair", np.where(u_ < p_rep + 0.5 * (1 - p_rep), "scheduled_maintenance",
                     np.where(u_ < p_rep + 0.8 * (1 - p_rep), "inspection", "warranty")))
    stype = np.where((stype == "warranty") & (age_y > 3), "repair", stype)
    hours_rate = np.array([FAMILIES[f][4] or 0 for f in FAM], float)[o_fam[rep]]
    # engine hours: cumulative usage over the unit's life. Each unit has a persistent intensity and each year its own
    # variation; use declines slowly with age. Cumulative hours never decrease (C0.1).
    Gu = R["behavior"]
    n_units = len(equipment_unit)
    yrs = 30
    unit_usage = Gu.uniform(0.7, 1.3, n_units)
    yearly = np.exp(Gu.normal(0, cfg["usage_year_sigma"], (n_units, yrs))) * (1 - cfg["usage_age_decay"]) ** np.arange(yrs)
    cum = np.concatenate([np.zeros((n_units, 1)), np.cumsum(yearly, axis=1)], axis=1)
    uid = o["unit_id"].to_numpy()[rep]
    k = np.minimum(np.floor(age_y).astype(int), yrs - 1)
    cum_age = cum[uid, k] + (age_y - k) * yearly[uid, k]
    hours = np.round(hours_rate * unit_usage[uid] * cum_age)
    service_record = pd.DataFrame({
        "unit_id": o["unit_id"].to_numpy()[rep], "customer_id": o_cust[rep], "dealer_id": c_dealer[o_cust[rep]],
        "service_date": t, "engine_hours": pd.array(np.where(hours_rate > 0, hours, np.nan)).astype("Int64"),
        "service_type": stype,
        "labor_usd": np.round(pd.Series(stype).map(SERVICE_LABOR).to_numpy() * g.lognormal(0, 0.5, len(rep)) * esc(t) * 100).astype(np.int64),
    }).sort_values(["service_date", "unit_id"], kind="stable").reset_index(drop=True)

    g = R["parts"]
    cats = list(PARTS)
    k = g.poisson(cfg["parts_lines_per_service"], len(service_record))
    srep = np.repeat(np.arange(len(service_record)), k)
    linked = pd.DataFrame({"service_id": srep, "customer_id": service_record["customer_id"].to_numpy()[srep],
                           "dealer_id": service_record["dealer_id"].to_numpy()[srep], "unit_id": service_record["unit_id"].to_numpy()[srep],
                           "transaction_date": service_record["service_date"].to_numpy()[srep]})
    rep, t = events_in_windows(g, np.arange(len(o)), cfg["counter_parts_per_unit_year"])
    counter = pd.DataFrame({"service_id": -1, "customer_id": o_cust[rep], "dealer_id": c_dealer[o_cust[rep]],
                            "unit_id": o["unit_id"].to_numpy()[rep], "transaction_date": t})
    c_lo = np.maximum(c_reg, START)
    n = g.poisson(cfg["shop_supply_purchases_per_customer_year"] * (END - c_lo + 1) / 365.25)
    crep = np.repeat(np.arange(C), n)
    ct = c_lo[crep] + np.floor(g.random(len(crep)) * (END - c_lo[crep] + 1)).astype(np.int64)
    keep = active(crep, ct)
    shop = pd.DataFrame({"service_id": -1, "customer_id": crep[keep], "dealer_id": c_dealer[crep[keep]], "unit_id": -1, "transaction_date": ct[keep]})
    parts_transaction = pd.concat([linked, counter, shop], ignore_index=True)
    np_ = len(parts_transaction)
    parts_transaction["category"] = np.where(parts_transaction["unit_id"] < 0, "shop_supplies", g.choice(cats, np_, p=[0.35, 0.25, 0.12, 0.12, 0.08, 0.08]))
    parts_transaction["quantity"] = g.integers(1, 7, np_)
    unit_price = parts_transaction["category"].map({**PARTS, "shop_supplies": 60}).to_numpy()
    parts_transaction["net_usd"] = np.round(unit_price * g.lognormal(0, 0.4, np_) * parts_transaction["quantity"].to_numpy()
                                            * esc(parts_transaction["transaction_date"].to_numpy()) * 100).astype(np.int64)
    for col in ("service_id", "unit_id"):
        parts_transaction[col] = parts_transaction[col].replace(-1, pd.NA).astype("Int64")
    parts_transaction = parts_transaction.sort_values(["transaction_date", "customer_id"], kind="stable").reset_index(drop=True)

    g = R["upgrade"]
    compat = product_compatibility[product_compatibility["status"] == "compatible"].groupby("base_product_id")["upgrade_product_id"].apply(list).to_dict()
    o_prod = equipment_unit["product_id"].to_numpy()[o["unit_id"]]
    up = []
    mid_age = ((o_lo + o_hi) / 2 - o_mfg) / 365.25
    crop_mult = np.array(cfg["ptx_crop_multiplier"])[c_crop[o_cust]]
    mult = np.clip((c_acres[o_cust] / np.median(c_acres)) ** cfg["ptx_acres_exponent"], 0.4, 2.5) * crop_mult * np.exp(-((mid_age - 3.0) / 5.0) ** 2 / 2 + 0.3)
    mult = mult / mult.mean()
    n_up = g.poisson(cfg["upgrade_purchases_per_unit_year"] * o_years * mult)
    for i in np.flatnonzero(n_up > 0):
        opts = compat.get(int(o_prod[i]))
        if not opts:
            continue
        chosen = g.permutation(opts)
        for j in range(min(int(n_up[i]), len(chosen))):
            if j > 0 and g.random() > cfg["ptx_repeat_probability"]:   # a unit that already has PTx is less likely to take more
                continue
            ug = int(chosen[j])
            ut = int(o_lo[i] + g.integers(0, o_hi[i] - o_lo[i] + 1))
            if active(o_cust[i], ut):
                up.append((o_cust[i], c_dealer[o_cust[i]], int(o["unit_id"].iloc[i]), ug, ut,
                           int(round(list_cents[ug] * esc(ut) * g.uniform(0.88, 1.0)))))
    upgrade_purchase = pd.DataFrame(up, columns=["customer_id", "dealer_id", "unit_id", "upgrade_product_id", "purchase_date", "net_usd"])
    upgrade_purchase = upgrade_purchase.sort_values(["purchase_date", "unit_id"], kind="stable").reset_index(drop=True)

    # --- sales targets: planned each Oct 15 from information available by Sep 30
    g = R["target"]
    rs = retail_sale.assign(fam=fam_idx[equipment_unit["product_id"].to_numpy()[retail_sale["unit_id"]]])
    season_share = SEASON / SEASON.sum(0)
    trows = []
    last_obs_month = int(months_of([END])[0][0])
    horizon_last_month = last_obs_month + cfg["forecast_horizon_months"]  # C0.4: a target for every horizon month
    for y in range(2022, 1970 + horizon_last_month // 12 + 1):
        planned_on = day(f"{y - 1}-10-15")
        lo, hi = max(day(f"{y - 2}-10-01"), START), day(f"{y - 1}-09-30")
        hist = rs[(rs["sale_date"] >= lo) & (rs["sale_date"] <= hi)]
        agg = hist.groupby(["dealer_id", "fam"]).agg(units=("unit_id", "size"), rev=("retail_usd", "sum"))
        for d in range(D):
            for f in np.flatnonzero(carried[d]):
                fam_list_avg = list_cents[:P][fam_idx[:P] == f].mean() * (1 + cfg["annual_price_escalation"]) ** (y - 2022)
                if y == 2022:  # no in-window history yet: planning baseline
                    annual = plan[:, d, f].sum() / (W / 52.18) * mmult[0]
                    avg_price = fam_list_avg * 0.95
                else:
                    u_, r_ = agg.loc[(d, f)] if (d, f) in agg.index else (0, 0)
                    # annualise by the seasonal share of the (whole-month) history window
                    win_months = months_of(np.arange(lo, hi + 1))[1]
                    frac = season_share[np.unique(win_months), f].sum()
                    annual = u_ / frac
                    avg_price = (r_ / u_ if u_ else fam_list_avg * 0.95) * (1 + cfg["annual_price_escalation"])
                annual *= max(0.0, 1 + g.normal(0.04, 0.06))
                for m in range(12):
                    if int(months_of([day(f"{y}-{m + 1:02d}-01")])[0][0]) > horizon_last_month:
                        break
                    units = annual * season_share[m, f]
                    trows.append((d, FAM[f], day(f"{y}-{m + 1:02d}-01"), int(round(units * avg_price)), int(round(units)), planned_on))
    sales_target = pd.DataFrame(trows, columns=["dealer_id", "product_family", "month", "target_retail_usd", "target_retail_units", "planned_on"])

    dealer = pd.DataFrame({"territory_id": territory["territory_id"].to_numpy()[d_terr], "state": d_state, "county_fips": d_county,
                           "capacity_units": capacity, "size_band": d_size, "opened_on": d_opened})
    customer = pd.DataFrame({"home_dealer_id": c_dealer, "county_fips": c_county, "state": c_state,
                             "crop_segment": np.array(CROPS)[c_crop], "acres": c_acres, "registered_on": c_reg})
    # --- schema v2 tables (docs/data/DATA_SCHEMA_V2.md)
    crm_opportunity["quoted_product_id"] = quoted
    ev = crm_stage_event
    close_estimate = extensions.close_estimates(ext[1], crm_opportunity, ev, END, cfg)
    crm_activity = extensions.activities(ext[2], crm_opportunity, ev, service_record, c_dealer, c_reg, active, START, END, cfg)
    financing_offer, fin_cols = extensions.financing(ext[3], retail_sale, crm_opportunity, ev, c_acres, macro_rate, months_of, START, END, cfg)
    retail_sale = pd.concat([retail_sale, fin_cols], axis=1)
    product_cost = extensions.product_costs(ext[4], product, launch_p, list_cents, esc, START, END, day, cfg)
    dealer_cost = extensions.dealer_costs(ext[4], dealer_frame := pd.DataFrame({"size_band": d_size}), retail_sale.assign(fam=fam_idx[equipment_unit["product_id"].to_numpy()[retail_sale["unit_id"]]]), FAM, day, years_of, END, cfg)
    allocation_window = extensions.allocation_windows(ext[5], plan, wk_start, fill, FAM, day, END, carried, cfg)
    dealer_order = extensions.dealer_orders(ext[6], orders, END, cfg)
    return {
        "territory": territory, "dealer": dealer, "dealer_brand": dealer_brand, "customer": customer,
        "product": product.drop(columns=["fam_idx"]), "product_compatibility": product_compatibility,
        "equipment_unit": equipment_unit, "fleet_ownership": fleet_ownership, "wholesale_shipment": wholesale_shipment,
        "retail_sale": retail_sale, "inventory_movement": inventory_movement, "inventory_snapshot": inventory_snapshot,
        "crm_opportunity": crm_opportunity, "crm_stage_event": crm_stage_event, "service_record": service_record,
        "parts_transaction": parts_transaction, "upgrade_purchase": upgrade_purchase, "sales_target": sales_target,
        "synthetic_macro_scenario": synthetic_macro,
        "crm_activity": crm_activity, "crm_close_estimate": close_estimate, "financing_offer": financing_offer,
        "product_cost": product_cost, "dealer_cost_assumption": dealer_cost, "allocation_window": allocation_window,
        "dealer_order": dealer_order,
    }


# ---------------------------------------------------------- output / schema --
ID_PREFIX = {"territory_id": None, "dealer_id": ("D", 4), "home_dealer_id": ("D", 4), "from_dealer_id": ("D", 4),
             "to_dealer_id": ("D", 4), "customer_id": ("C", 6), "product_id": ("P", 4), "base_product_id": ("P", 4),
             "upgrade_product_id": ("P", 4), "unit_id": ("EU", 7), "ownership_id": ("OW", 7), "shipment_id": ("WS", 7),
             "sale_id": ("RS", 7), "movement_id": ("IM", 7), "opportunity_id": ("OP", 7), "stage_event_id": ("SE", 7),
             "service_id": ("SV", 7), "parts_id": ("PT", 7), "upgrade_id": ("UP", 7), "quoted_product_id": ("P", 4),
             "offer_id": ("FO", 7), "finance_offer_id": ("FO", 7), "activity_id": ("AC", 7), "estimate_id": ("CE", 7),
             "cost_id": ("PC", 6), "assumption_id": ("DA", 6), "window_id": ("AW", 6), "order_id": ("DO", 7)}
PRIMARY = {"dealer": "dealer_id", "customer": "customer_id", "product": "product_id", "equipment_unit": "unit_id",
           "fleet_ownership": "ownership_id", "wholesale_shipment": "shipment_id", "retail_sale": "sale_id",
           "inventory_movement": "movement_id", "crm_opportunity": "opportunity_id", "crm_stage_event": "stage_event_id",
           "service_record": "service_id", "parts_transaction": "parts_id", "upgrade_purchase": "upgrade_id",
           "crm_activity": "activity_id", "crm_close_estimate": "estimate_id", "financing_offer": "offer_id", "product_cost": "cost_id",
           "dealer_cost_assumption": "assumption_id", "allocation_window": "window_id", "dealer_order": "order_id"}
MONEY = {"simulated_list_price_usd", "invoice_usd", "retail_usd", "discount_usd", "quoted_value_usd", "labor_usd",
         "net_usd", "target_retail_usd", "down_payment_usd", "finance_down_payment_usd", "manufacturer_cost_usd",
         "dealer_cost_usd", "amount_usd"}
DATES = {"opened_on", "registered_on", "manufactured_on", "start_date", "end_date", "shipped_on", "received_on",
         "floorplan_expiry_on", "sale_date", "event_date", "snapshot_date", "created_on", "service_date",
         "transaction_date", "purchase_date", "month", "planned_on", "launched_on", "finance_effective_on", "activity_date",
         "effective_date", "expected_close_on", "effective_on", "expires_on", "effective_start", "effective_end", "window_start",
         "window_end", "order_date", "filled_on"}


def fmt_id(values, prefix, width):
    s = pd.Series(values)
    out = prefix + s.astype("Int64").astype(str).str.zfill(width)
    return out.where(s.notna(), None)


def to_arrow(name: str, df: pd.DataFrame) -> pa.Table:
    df = df.copy()
    if name in PRIMARY:
        df.insert(0, PRIMARY[name], np.arange(len(df)))
    cols = {}
    for c in df.columns:
        v = df[c]
        if c in ID_PREFIX and ID_PREFIX[c]:
            cols[c] = pa.array(fmt_id(v.to_numpy(), *ID_PREFIX[c]), pa.string())
        elif c == "source_event_id":
            cols[c] = pa.array([f"{p}{i:07d}" for p, i in v], pa.string())
        elif c in MONEY:
            cols[c] = pa.array([None if pd.isna(x) else Decimal(int(x)).scaleb(-2) for x in v], pa.decimal128(18, 2))
        elif c in DATES:
            cols[c] = pa.array(pd.array(v, dtype="Int64"), pa.int64()).cast(pa.int32()).cast(pa.date32())
        else:
            cols[c] = pa.array(v.tolist() if v.dtype == object else v)
    tbl = pa.table(cols)
    nullable_int = [f.name for f in tbl.schema if pa.types.is_integer(f.type) and tbl[f.name].null_count and f.name not in DATES]
    if nullable_int:   # embed pandas metadata so a pandas read restores Int64 instead of float64 for integer columns with nulls
        pdf = tbl.to_pandas()
        pdf[nullable_int] = pdf[nullable_int].astype("Int64")
        tbl = pa.Table.from_pandas(pdf, schema=tbl.schema, preserve_index=False)
    return tbl


def ids_to_strings(tables: dict) -> dict:
    """Arrow tables with stable string IDs, decimal money and date32 dates."""
    out = {name: to_arrow(name, df) for name, df in tables.items()}
    # synthetic_macro month is a month ordinal; store as first day of month
    m = tables["synthetic_macro_scenario"]["month"].to_numpy().astype("datetime64[M]").astype("datetime64[D]")
    out["synthetic_macro_scenario"] = out["synthetic_macro_scenario"].set_column(0, "month", pa.array(m, pa.date32()))
    return out


def write(cfg: dict, out_root: Path, manifest_copy: Path | None = None) -> dict:
    t0 = time.perf_counter()
    tables = build(cfg)
    t_build = time.perf_counter() - t0
    failures = validation.validate(tables, cfg)
    t_valid = time.perf_counter() - t0 - t_build
    if failures:
        raise RuntimeError("Validation failed (fail closed):\n" + "\n".join(failures))
    arrow = ids_to_strings(tables)
    final = out_root / cfg["profile"]
    tmp = out_root / f".{cfg['profile']}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    chash = config_hash(cfg)
    build_id = f"syn-{cfg['profile']}-s{cfg['seed']}-v{GENERATOR_VERSION}-{chash[:10]}"
    entries = {}
    for name, tbl in arrow.items():
        path = tmp / f"{name}.parquet"
        pq.write_table(tbl, path, compression="zstd")
        date_cols = [f.name for f in tbl.schema if pa.types.is_date32(f.type)]
        entries[name] = {
            "rows": tbl.num_rows, "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "schema": {f.name: str(f.type) for f in tbl.schema},
            "date_ranges": {},
        }
        for c in date_cols:
            arr = tbl[c].to_pandas().dropna()
            entries[name]["date_ranges"][c] = [str(arr.min()), str(arr.max())] if len(arr) else [None, None]
    elapsed = time.perf_counter() - t0
    manifest = {
        "build_id": build_id, "profile": cfg["profile"], "seed": cfg["seed"], "config_sha256": chash, "config": cfg,
        "config_hash": chash, "history_start": cfg["start_date"], "history_end": cfg["end_date"],
        "snapshot_weekday": "sunday", "inventory_age_basis": "original",
        "forecast_horizon_months": cfg["forecast_horizon_months"], "retail_usd_basis": "net_of_discount",
        "generator_version": GENERATOR_VERSION, "source_kind": "synthetic", "injected_anomalies": cfg.get("anomaly_injections", []),
        "note": "All tables are simulated. No real dealers, customers, prices or public observations.",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "timing_seconds": {"build": round(t_build, 2), "validate": round(t_valid, 2), "total_incl_write": round(elapsed, 2)},
        "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024 if sys.platform == "darwin" else 1024), 1),
        "environment": {"python": platform.python_version(), "platform": platform.platform(), "numpy": np.__version__,
                        "pandas": pd.__version__, "pyarrow": pa.__version__},
        "total_rows": sum(e["rows"] for e in entries.values()),
        "total_bytes": sum(e["bytes"] for e in entries.values()),
        "validation": {"status": "passed", "checks": validation.CHECKS},
        "tables": entries,
    }
    (tmp / "manifest.json").write_text(json.dumps(manifest, indent=2))
    if final.exists():
        shutil.rmtree(final)
    os.replace(tmp, final)
    if manifest_copy:
        manifest_copy.parent.mkdir(parents=True, exist_ok=True)
        manifest_copy.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", default="data/bronze/synthetic")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    m = write(cfg, Path(a.out), Path("artifacts/manifests") / f"synthetic_{cfg['profile']}_manifest.json")
    print(json.dumps({k: m[k] for k in ("build_id", "total_rows", "total_bytes", "timing_seconds", "peak_rss_mb")}, indent=2))
    for name, e in m["tables"].items():
        print(f"{name:28s} {e['rows']:>10,d} rows {e['bytes']:>12,d} B")


if __name__ == "__main__":
    main()
