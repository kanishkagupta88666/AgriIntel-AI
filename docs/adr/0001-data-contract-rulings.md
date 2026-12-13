# ADR 0001: Data contract rulings C0.1 to C0.5
Status: accepted 2026-12-13. C0.1 and C0.2 were approved by the project lead. C0.3 to C0.5 were settled by the integration lead; C0.4 changes data and is open for review in the pull request.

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
