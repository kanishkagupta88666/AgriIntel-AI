# Data contract review for modeling (Agent 2)

Reviewed: `docs/data/DATA_CONTRACTS.md` v1, `docs/project/PROJECT_SPEC.md`, `docs/project/IMPLEMENTATION_PLAN.md`. Shared files are
**not modified**; each problem points to a requested change (R-ids in
`AGENT1_INTERFACE_REQUIREMENTS.md`) or to a methodology decision (`ML_METHODOLOGY.md`).
Severity: **High** = invalidates a model or metric if unaddressed; **Med** = biases results or blocks
a feature; **Low** = clarity.

| # | Sev | Problem | Consequence | Resolution |
|---|---|---|---|---|
| P1 | High | Target-setting rule is undefined ("from information known before each target period"). | Risk label prevalence may be ~0% or ~100%, or the label may be a deterministic function of past features (trivial model). | R16: document the rule and report per-year miss rate in the manifest; methodology reports prevalence and a seasonal-naive rule baseline. |
| P2 | High | Contract requires targets planned only "before period". A 3-month label at origin *t* uses months *t*+1..*t*+3, so a target planned after *t* is not known at prediction time. | Label definition leaks future planning. | R8: plan month *M* on/before end of *M*−3 (e.g. annual plan by prior 30 Sep). Enforced by `check_targets_known_at_origin`; violating rows excluded and counted. |
| P3 | High | Suggested 12-month replacement horizon combined with the plan's calendar-year partitions gives 1 validation origin and **0 test origins** (computed). | Replacement model cannot be tested. | Methodology uses a 6-month horizon (19/7/5 origins). 12-month only as descriptive statistic. |
| P4 | Med | History ends 2026-10-31, but scoring at 2026-10-31 needs targets for Nov 2026–Jan 2027. | No live risk score/attainment for the inference origin. | R8: emit targets through 2027-01 (validator allows month ≤ history_end + 3 months). |
| P5 | Med | `retail_usd` vs `discount_usd` basis undefined (gross or net), and the matching target basis. | Attainment and revenue at risk ambiguous; possible double subtraction. | R9. |
| P6 | Med | Dealer risk has ~120 dealers; test ≈ 8 overlapping origins ≈ 960 correlated rows (planning arithmetic). | Wide CIs; XGBoost vs logistic difference likely not significant. | Dealer-cluster bootstrap CIs and a pre-stated rule to prefer the simpler model; no claim without CI. |
| P7 | Med | ~45k retail units over 58 months ≈ 1 unit per dealer×family×month. | Dealer-level demand forecasts are intermittent; WAPE unstable. | Primary grain territory×family; dealer level secondary, reconciled bottom-up. |
| P8 | Med | No intra-day order for movements of one unit (receipt+retail or transfer+retail on same day). | Ambiguous state; validator must assume an order. | R6: add `event_seq` or adopt the validator's order (opening < receipt < transfer < adjustment < retail). |
| P9 | Med | `days_in_stock` basis (dealer vs original) is "to document"; opening stock has no original receipt date. | Aging features and 180/365-day KPIs inconsistent for opening stock. | R7: declare `inventory_age_basis`; optionally `opening_received_on`. Validator enforces the declared basis; opening stock treated as a lower bound. |
| P10 | Med | No disposition/trade-in field on `fleet_ownership`. | "Replacement" indistinguishable from fleet expansion. | R12 (optional); otherwise label documented as "same-family purchase by an owner". |
| P11 | Med | Upgrade purchase table is only "if needed"; no `product_kind`. | Precision-ag scoring has no labels; evaluation impossible or circular. | R11; else heuristic score labeled unvalidated. |
| P12 | Med | `market_observation.available_on` nullable; revisions/vintages may be absent; series are national. | Strict point-in-time features impossible for those rows. | Rows with null `available_on` are invisible in truncation; validator warns; national series stay national. |
| P13 | Med | Synthetic macro scenario may drive simulated demand. Used as a feature, the model learns the generator's own driver. | Inflated synthetic performance. | Allowed only flagged `source_kind=synthetic`; ablation without it reported. |
| P14 | Med | Generator latent variables (dealer performance, customer propensity) could leak into exported tables. | Near-perfect, meaningless models. | R15: never in modeled tables; optional separate `_truth/` export for oracle diagnostics only. |
| P15 | Med | Inventory snapshots are weekly; prediction origins are month-ends, which usually fall mid-week. | Snapshot-based stock features are up to 6 days stale or leak days after the origin if the following week-end is used. | Stock features at as_of are computed from movements (exact end-of-day state); snapshots are used only for validation/KPIs. |
| P16 | Low | Missing vs zero target per dealer×family×month not distinguished; target families may not cover all sold families. | Label null vs 0 ambiguous. | R8: explicit zero rows where a dealer carries a family; validator warns on sales without targets. |
| P17 | Low | Opportunity→sale cardinality (multi-unit deals) undefined. | Conversion features ambiguous. | R10: one sale per opportunity, or declare; validator warns on many-to-one. |
| P18 | Low | Legacy service history may predate 2022 but contract asks for history-range dates. | Validator would reject legitimate legacy records. | R18: declare; validator currently requires service dates inside history. |
| P19 | Low | Enumerations for size_band, crop_segment, service_type, parts category, acquisition_type, hp_band, compatibility status not fixed. | Schema cannot validate categorical values; one-hot features unstable. | R17: declare in manifest. Validator assumes compatibility status ∈ {compatible, incompatible, unknown}. |

Planning arithmetic above (row counts per split) comes from contract targets, not measurements.
