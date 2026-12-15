# ADR 0001: Data contract rulings C0.1 to C0.5
Status: accepted 2026-12-13. The project lead approved all five, with clarifications to C0.3 and C0.4 (last section).

**Context.** The generator and the independent validator were written separately from the same contract. Their first joint run failed 4 checks and exposed five gaps.

| Ruling | Why | Rejected alternative |
|---|---|---|
| C0.1 Keep historical receipts | They hold the only true acquisition date and floor-plan expiry. Without them, opening stock would look new on 2022-01-01 | Delete the rows (loses age); move them to a new table (schema change for 321 rows) |
| C0.2 Fix the generator | Falling hours are physically impossible and would corrupt service and replacement signals | Allow a tolerance in the validator (hides the defect) |
| C0.3 Declare manifest facts; age from original receipt | The validator shouldn't guess. Original age reflects how long capital has been tied up | Dealer age: resets on transfer, so a trade would make old stock look fresh |
| C0.4 Targets through 2027-01 | The live score needs three future target months | Full 2027 plan: 11 unused months that fail rule R8 |
| C0.5 Net retail | Matches what the generator does and what "customer transaction value" means | Gross: would inflate attainment by about 6% |

**Consequences**
- The validator enforces C0.1 both ways: no other unit may be received before history, and opening stock may not be received inside it. Booking a historical receipt again fails.
- C0.2 changes service records, and possibly tables generated after them, so the generator version and build ID must change. Earlier figures for those tables will no longer match.
- **C0.3 is untested by the data.** All 60 simulated transfers are sold the same day, so no transferred unit appears in a snapshot and both age bases fit. Recheck if the simulator adds stock-balancing transfers.
- Dating wholesale revenue by `received_on` is an assumption: the contract has no invoice date.

## Clarifications from the project lead (2026-12-13)
**C0.3: two ages and realistic transfers.** The generator moves a unit only when a customer is already waiting, then sells it the same day, so no transferred unit ever sits in the receiving dealer's stock.
- The generator must add transfers that rebalance stock, with a holding period before sale. Inventory must still reconcile.
- `days_at_dealer` is added beside `days_in_stock`.
- The independent check allows at most 25% same-day sales. That figure is a judgement, not a market statistic; it leaves room for transfers that fill a waiting order.
- *Implication:* retail timing, stock and transfers all change, so miss rates and attainment must be measured again on the new build. ACT-01 gets an outcome history for the first time.

**C0.4: coverage follows the horizon.** The limit was a fixed three-month offset in the validator. It now comes from `forecast_horizon_months`, and missing coverage is a failure.
- *Implication:* supporting a longer forecast means declaring a longer horizon and generating its targets, not editing a date. A manifest may lengthen the horizon, never shorten it below 3 months.

## Approval of the validator checks (2026-12-15, PR #6)
**The 25% same-day limit is a simulation-quality assumption.** It is not an AGCO rule or an industry benchmark. It allows transfers that fill a waiting order while requiring that most transferred stock is held first.
- Whoever runs the validator can change it with `--max-same-day-transfer-share`. The dataset's own manifest cannot.
- The generator's transfer behaviour goes in `config/generation/`, and the dev build must pass on several seeds.
- Records must never be adjusted after generation to pass a check.
- *Alternatives rejected:* no limit (lets the unrealistic pattern stand); a limit read from the manifest (the producer could loosen its own check).
