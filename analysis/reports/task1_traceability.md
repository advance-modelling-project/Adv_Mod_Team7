# Task 1 | RFID traceability in the closed-loop supply chain

## Reproduce the pilot

From the repository root in PowerShell, with the project environment active, run

```powershell
$env:PYTHONHASHSEED = '0'
python -m Modularized_Code.main --scenario baseline --seed 42
python -m Modularized_Code.main --scenario traceability --seed 42
```

The default is the professor's baseline. The optional seed initializes Python's random generator before the model creates any RTIs. The hash setting fixes iteration over producer crate-type sets. Each run writes a workbook under `run_<scenario>_<timestamp>/`. Generated UUIDs vary and play no role in ranking. Use distinct folders for repeated runs within a minute.

## Baseline bottleneck and RFID pilot

Each column describes one 365-day run at seed 42 with `PYTHONHASHSEED=0`. Both conserved 322,800 RTIs daily, including by crate type. All orders reconciled with flows and backorders. Both workbooks had identical schemas and loaded in ORBIT.

| Observed measure | Baseline | RFID |
| --- | ---: | ---: |
| Orders recorded | 3,950 | 3,952 |
| Producer on-time fulfillment | 99.95% | 100.00% |
| Pooler on-time fulfillment | 94.42% | 93.66% |
| Pooler RTIs due | 2,534,400 | 2,534,400 |
| Pooler RTIs delivered late | 133,800 | 160,600 |
| Pooler RTIs overdue at day 365 | 7,600 | 0 |
| Screening utilization | 90.96% | 100.00% |
| Days at capacity | 332 | 365 |
| New arrivals screened, ULs | 6,640 | 3,533 |
| Backlog screened, ULs | 0 | 3,767 |
| Arrival bypass rate | 48.27% | 72.41% |

The baseline's 141,400 Pooler RTIs missed on their due dates all belonged to washed-only orders. Type 4 accounted for 94,400 and ended 110 days with zero washed stock. Type 1 accounted for 43,200 and ended 65 days with zero washed stock. Type 3 accounted for 3,800. The Pooler had large unwashed stocks, but they could not serve strict orders without recovery. The one-day recovery lead time and type-specific supply constrain service even when aggregate inventory is ample.

The RFID pilot used every screening slot. Pooler on-time fulfillment fell by 0.76 percentage points. All 160,600 late Pooler RTIs were washed-only demand for Type 3 (56,800) or Type 4 (103,800). Those types ended 95 and 224 days with zero washed stock, respectively. All due Pooler orders were eventually filled by day 365. The higher arrival bypass rate reflects the allocation of 3,767 slots to backlog. The pilot shows that full utilization alone did not secure timely washed supply.

## Information and decisions

The modular policy ports the selection rules from `origin/feature/rfid-traceability-task1-v3` at `05721b8`. A tag identifies an RTI and its crate type, last recorded product, and current node arrival time. The product catalog maps a product to its dirt-making flag. A wash record and the Pooler's washed and unwashed inventory identify eligible stock. The Pooler's open order book supplies due dates, remaining quantities, and wash requirements.

| Decision | Selection | Operational purpose |
| --- | --- | --- |
| Producer dispatch | Within the ordered type, send RTIs with the longest current-node detention first. | Rotate idle stock and limit long waits. |
| Retail and RDC returns | Retail packs the oldest reverse RTIs of each type into full 200-RTI loads. The RDC fills 33-load trucks in descending mean detention order. | Move older returns first while retaining batching and transport constraints. |
| Strict Pooler orders | Use only washed loads of the requested type, longest mean detention first. Carry any shortfall forward. | Meet explicit wash requirements. |
| Flexible Pooler orders | Prefer unwashed loads with no positive dirty-product tags, then other unwashed loads, then washed stock. Within each group, use longest mean detention first. | Preserve washed inventory and favor lower indicated contamination risk. |
| Screening | Prioritize types with uncovered washed-only demand. Within each type, rank by count of dirty-product tags, then mean detention. | Direct scarce washing slots to expected shortages and recover loads with stronger risk signals. |

The history field holds one product from the latest use. It survives the Pooler receipt and clears on recovery or reissue. Initial stock may have no product record. An absent tag contributes zero positive signals, so the first flexible group includes unknown histories. The policy reads neither simulated breakage nor actual dirt flags. A flexible order may receive a load with positive signals. These are assignment eligibility rules and provide no food-safety certification. Age means elapsed time at the current node. The model has no lifetime age or reuse count.

For each type, the Pooler sums remaining washed-only orders due through the next completion day, including overdue orders. It subtracts washed stock and loads already processing, flooring the deficit at zero. The one-day lead time makes those loads available by the horizon. Each slot goes to the eligible type maximizing remaining deficit divided by one plus slots already assigned to that type. Ties favor larger remaining deficits and then descending type name. Each admission reduces the remaining deficit by one. With no eligible deficit, the best dirty-tag count and mean detention across types determine selection. Exact ties within a type retain inventory order.

New returns and unwashed backlog share 20 daily slots. The Pooler can screen backlog on days without arrivals. A selected backlog load leaves unwashed inventory immediately. Repeated scans of a load already on site are ignored before condition evaluation. Recovery completes one day later. The policy retains the professor's due-order sequence, order creation rules, forward RDC allocation and physical movements. It uses the teammate's elapsed timestamp for ranking and the separate assignment-compatible end-of-day counter for parity.

## Measurement and limitations

Both scenarios export Stock, Flows, Backorders, Orders, Screening, Fulfillment and OrderAudit when orders exist. Screening distinguishes new admissions from `screened_backlog_uls`. Utilization uses both counts. Bypass measures new arrivals that were not admitted on receipt, including loads recovered later. Fulfillment measures on-time RTIs divided by RTIs due within the horizon. One UL equals 200 RTIs.

The port retains the seven-sheet modular contract and the existing fulfillment tracker. The older prototype's additional Detention and ScreeningByType sheets are outside this contract. The standalone ten-KPI specification was unavailable in the checkout and visible remote branches. Compatibility was checked against the existing exports and ORBIT reader.

The earlier v3 single-seed run reported a Pooler decline from 95.62% to 93.97%, full screening utilization and Type 3 and Type 4 washed shortages. Those figures describe that older run. The two current pilots start from the same seed, but replacing random selections changes subsequent draws, including demand and wash requirements. The pilots describe individual trajectories and cannot isolate a policy effect. The screening rule sees only current orders and does not reserve washed inventory against competing flexible demand.
