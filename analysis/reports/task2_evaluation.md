# Task 2 | Value of RFID traceability

## Decision

RFID reduced the severity of large backorders and protected producer service in this sample. It did **not** reliably prevent washed-crate shortages. Across 20 pairs, mean system backorders fell from 6,086,176 to 203,930 RTI-days. Fifteen pairs improved and five deteriorated. Producers recorded zero backorders in every RFID run. The Pooler still missed delivery dates, and washed Types 3 and 4 spent more days at zero stock.

The most consistent benefit was downstream service. Producer backorders fell in all 15 pairs with positive baseline backorders and tied at zero in the other five. This was the only core measure with a Holm-adjusted sign-test p-value below 0.05. The 20 pairs provide exploratory evidence for the simulated configuration. They do not establish a financial return on RFID or a general service guarantee.

## Experimental design

The question is whether the Task 1 rules reduce service loss, improve inventory use and support RTI circulation. The professor's baseline uses random stock selection. RFID prioritizes longest current-node detention for producer dispatch and reverse returns. The Pooler respects washed-only orders. Flexible orders prefer unwashed loads without a positive dirty-product signal, followed by other unwashed loads and finally washed stock. Screening prioritizes uncovered washed-only demand due through the next recovery day, then product history and detention. The [Task 1 design](task1_traceability.md) documents the rules and the earlier seed-42 pilot, where Pooler on-time service fell from 94.42% to 93.66%.

Both scenarios used the same initial conditions, configuration and starting Python seed within each pair at revision `f215338`. The first three validation pairs count once in the sample. The seed list follows `multiple_runs.py` using an independent Python generator seeded with 42. Each run used `PYTHONHASHSEED=0` to stabilize producer set iteration. Historical CSVs and the earlier Task 1 pilot were excluded.

RFID changes which random selections occur. After the policies diverge, the same seed can produce different demand, wash requirements and breakage sequences. Pairing by starting seed provides limited common-random-number coupling. Differences describe the two policies under their simulated demand trajectories.

Each workbook passed the seven-sheet schema checks, daily key coverage and duplicate checks, conservation of 322,800 RTIs including by crate type, a 20 UL daily screening cap, the one-day processing lag and order reconciliation. One UL is 200 RTIs. The audit checks original quantities, due dates, delivered quantities and outstanding balances against daily flows and backorders. Both supplied reference extractors agreed with the ten core results for the first pair.

## Shared core KPIs

The [shared specification](../../task2_inputs/clsc_shared_core_kpi_framework_and_design_specification.md) defines these ten measures. Days 1–365 contribute to all estimates. The first three measures sum outstanding daily quantities in **RTI-days**. A crate outstanding for three days contributes three RTI-days. Backorder days count days with any positive outstanding quantity. Pooler stock includes washed, unwashed and processing inventory. Unwashed share averages daily fractions, excluding undefined zero-stock days. Circulation is annualized producer-to-RDC throughput divided by mean system stock. Reverse closure divides RDC-to-Pooler returns by Pooler dispatches to producers. Ratios above one can reflect opening inventory and timing.

The difference is RFID minus baseline. Relative change uses the baseline mean as denominator. Per-pair percentages use each paired baseline and stay blank when it is zero. The 95% intervals for mean differences use 50,000 percentile bootstrap resamples of complete seed pairs, with analysis seed 42. The exact two-sided sign test compares the frequency of positive and negative differences, omitting ties. Holm adjustment covers all ten exploratory tests. The sign test assesses direction, while the interval describes mean magnitude. Extreme observations can materially affect means and intervals.

| KPI | Unit | Baseline mean | RFID mean | Mean difference | Relative | 95% CI for difference |
|---|---|---:|---:|---:|---:|---:|
| `Total_Backorders_RTI` | RTI-days | 6,086,176 | 203,930 | -5,882,246 | -96.65% | [-9,188,705, -3,030,020] |
| `POOL_Washed_Backorders_RTI` | RTI-days | 4,633,800 | 203,930 | -4,429,870 | -95.60% | [-6,756,060, -2,368,828] |
| `PRO_Backorders_RTI` | RTI-days | 1,452,376 | 0 | -1,452,376 | -100.00% | [-2,457,885, -638,049] |
| `Total_Backorder_Days` | days | 167.4 | 60.9 | -106.5 | -63.62% | [-157.8, -53.2] |
| `Mean_POOL_Total_Stock_RTI` | RTIs | 196,319 | 188,300 | -8,018 | -4.08% | [-11,973, -4,325] |
| `Mean_POOL_Unwashed_Stock_RTI` | RTIs | 106,927 | 98,143 | -8,783 | -8.21% | [-23,544, 5,198] |
| `POOL_Unwashed_Stock_Share` | ratio | 0.5376 | 0.5210 | -0.0166 | -3.09% | [-0.0797, 0.0443] |
| `Mean_PRO_Empty_Stock_RTI` | RTIs | 106,340 | 114,403 | 8,063 | +7.58% | [4,400, 11,987] |
| `RTI_Circulation_Intensity` | cycles/RTI/year | 7.8349 | 7.8759 | 0.0410 | +0.52% | [-0.0066, 0.0929] |
| `Reverse_Closure_Ratio` | ratio | 1.0181 | 1.0124 | -0.0057 | -0.56% | [-0.0085, -0.0031] |

### Paired distributions and exploratory tests

The median, SD and IQR below describe the paired differences. The standardized effect is the mean difference divided by its sample SD. The counts give the number of positive, negative and tied pairs. Confidence intervals are individual 95% intervals. The adjusted p-values address the ten-test family at 5%.

| KPI | Median | SD | IQR | Paired dz | Positive / negative / tied | Sign p | Holm p |
|---|---:|---:|---:|---:|---:|---:|---:|
| `Total_Backorders_RTI` | -3,535,836 | 7,274,805 | 11,605,610 | -0.81 | 5 / 15 / 0 | 0.0414 | 0.3725 |
| `POOL_Washed_Backorders_RTI` | -3,053,600 | 5,196,813 | 8,249,050 | -0.85 | 5 / 15 / 0 | 0.0414 | 0.3725 |
| `PRO_Backorders_RTI` | -418,817 | 2,154,818 | 2,422,763 | -0.67 | 0 / 15 / 5 | 0.0001 | 0.0006 |
| `Total_Backorder_Days` | -137.5 | 123.6 | 220.8 | -0.86 | 6 / 14 / 0 | 0.1153 | 0.4613 |
| `Mean_POOL_Total_Stock_RTI` | -7,145 | 9,050 | 12,488 | -0.89 | 5 / 15 / 0 | 0.0414 | 0.3725 |
| `Mean_POOL_Unwashed_Stock_RTI` | -4,312 | 33,823 | 49,301 | -0.26 | 10 / 10 / 0 | 1.0000 | 1.0000 |
| `POOL_Unwashed_Stock_Share` | 0.0067 | 0.1457 | 0.2199 | -0.11 | 10 / 10 / 0 | 1.0000 | 1.0000 |
| `Mean_PRO_Empty_Stock_RTI` | 7,216 | 8,971 | 12,529 | 0.90 | 15 / 5 / 0 | 0.0414 | 0.3725 |
| `RTI_Circulation_Intensity` | 0.0228 | 0.1168 | 0.1286 | 0.35 | 12 / 8 / 0 | 0.5034 | 1.0000 |
| `Reverse_Closure_Ratio` | -0.0062 | 0.0063 | 0.0098 | -0.91 | 5 / 15 / 0 | 0.0414 | 0.3725 |

[Paired differences by seed](task2/paired_differences.png) · [Washed shortages by type](task2/washed_shortages.png)

## Operational diagnostics

| Supplementary measure | Baseline mean | RFID mean |
|---|---:|---:|
| Pooler on-time fill (%) | 90.76 | 94.06 |
| Producer on-time fill (%) | 95.38 | 100.00 |
| Pooler late deliveries (RTIs) | 199,530.00 | 149,110.00 |
| Pooler overdue at day 365 (RTIs) | 34,570.00 | 930.00 |
| Screening utilization (%) | 91.77 | 100.00 |
| Days at capacity | 334.95 | 365.00 |
| Backlog admissions (ULs) | 0.00 | 3,489.70 |
| New arrivals bypassed (%) | 47.32 | 70.17 |

| Crate type | Mean days at zero washed stock, baseline | RFID | Mean washed RTI-days, baseline | RFID |
|---|---:|---:|---:|---:|
| Type 1 | 52.7 | 2.9 | 1,118,390 | 2,970 |
| Type 2 | 54.8 | 0.0 | 884,690 | 0 |
| Type 3 | 45.6 | 87.9 | 765,650 | 87,770 |
| Type 4 | 87.7 | 189.3 | 1,865,070 | 113,190 |

The Pooler filled 94.06% of due RTIs on time on average, up 3.31 percentage points. Service improved in 12 pairs and deteriorated in eight. All three baselines with zero system backorders developed backorders under RFID. In seed 116739, Pooler fill fell from 100% to 86.98%. Conversely, seed 442417 fell from 27,342,835 to 77,000 system RTI-days. Removing that largest absolute difference still leaves a mean reduction of 4,756,794 RTI-days. The median paired reduction was 3,535,836 RTI-days.

The 96.65% reduction is a ratio of means. The average of the 17 defined per-pair percentage changes was **+205.43%** because small baselines amplify percentage increases. The median of those changes was −96.78%. Three zero baselines have no relative change. The absolute comparisons retain all 20 pairs.

RFID used all 20 slots every day and screened an average of 3,490 backlog ULs per run. This explains why the share of new arrivals bypassed on receipt rose while total utilization increased. A bypassed load can be recovered later. The one-day delay prevents a newly screened load from covering an order due today.

Mean washed backorders declined for both Type 3 and Type 4, but each worsened in 12 of 20 pairs. The median for Type 3 rose from 2,400 to 71,000 RTI-days and Type 4 rose from zero to 97,200. Zero-stock days increased in 16 pairs for Type 3 and 15 for Type 4. The rules limited the most severe shortfalls while leaving frequent shortages. The screening priority responds to current orders and near-term deficits. Full utilization cannot guarantee that the right type is washed before demand arrives.

Producer inventory increased by about 8,063 RTIs while Pooler stock fell by about 8,018. This is consistent with moving the inventory buffer upstream to producers, where it protects service but ties up more crates. The unwashed share and circulation intensity had intervals spanning zero. Reverse closure moved closer to one on average, with limited evidence for a consistent directional change after adjustment. All 20 pairs differed in producer demand due and 19 differed in Pooler demand due, so attribution to any one RFID rule remains uncertain.

**Managerial conclusion.** The policy is promising when the priority is limiting severe shortages and protecting downstream supply. It falls short of a reliable fix for washed-stock availability. The higher producer stock and the increase in zero-stock days for Types 3 and 4 matter when evaluating the service benefit. The simulation does not assign a cost to inventory, delayed orders or RFID deployment.

The host clock advanced during a pause in the batch. The recorded elapsed seconds for baseline replications 4–14 and RFID replication 13 include that gap. All 40 workbook hashes were verified against the run records.

## Evidence and reproduction

- [Experiment configuration](task2/experiment.json), [baseline runs](task2/baseline/per_run.csv) and [RFID runs](task2/traceability/per_run.csv).
- [Baseline descriptive summaries](task2/baseline/summary.csv) and [RFID descriptive summaries](task2/traceability/summary.csv) include marginal t intervals as half-widths and Shapiro–Wilk diagnostics. Test selection reflects paired differences, skew and ties.
- [Paired observations](task2/paired_differences.csv) and [paired statistics](task2/paired_summary.csv) include absolute and relative differences, medians, sample SDs, IQRs, paired standardized effects and the signed balance of non-tied outcomes. The raw workbooks are under `run_task2_f215338/baseline/` and `run_task2_f215338/traceability/` in the local repository. Each workbook has a JSON receipt. The per-run CSVs identify the workbook, hash, runtime, seed and revision.
- [Full specification](../../task2_inputs/clsc_rti_simulation_kpi_specification.md), [shared implementation](../../task2_inputs/shared_core_kpi.py) and [reference extractor](../../task2_inputs/kpi_summary.py).

With the project environment active, install the simulation requirements and Matplotlib. From the repository root in PowerShell, run

```powershell
$env:PYTHONHASHSEED = '0'
$env:OPENBLAS_NUM_THREADS = '1'
python -m analysis.run_task2 --output run_task2_f215338 --pairs 3 --workers 6
python -m analysis.run_task2 --output run_task2_f215338 --pairs 20 --workers 12
python -m analysis.evaluate_task2 --input run_task2_f215338
```

The runner validates saved workbook hashes before reuse. The larger batch requires a validated pilot. The evaluation reads only the two explicit per-run CSVs and checks replication, seed, hash setting and revision before calculating differences.
