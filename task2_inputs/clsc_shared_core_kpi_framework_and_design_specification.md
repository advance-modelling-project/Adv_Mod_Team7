# CLSC RTI Simulation Project: Shared Core KPI Framework and Design Specification

## 1. Why Do We Need to Establish "Shared Core KPIs"?

When progressing from **Task 1 (Baseline Scenario Diagnosis and Traceability Decision Design)** to **Task 2 (Baseline vs. Traceability Value Assessment)** and **Task 3 (ANOVA Experimental Analysis)**, not all newly observable metrics in the traceability scenario can be directly used for cross-scenario comparisons. Based on the existing simulation logging framework, establishing a set of **10 Shared Core KPIs** is essential for the following four reasons:

1. **Ensuring "Apples-to-Apples Comparison" Across Scenarios**
   The primary objective of Task 2 is to quantitatively evaluate the system performance improvements brought by introducing RFID traceability information. All Shared Core KPIs are computed using standardized simulation log tables common to both the Baseline and Traceability scenarios (`Stock`, `Flows`, `Backorders`, and `Orders`) along with identical mathematical formulas. This prevents analytical discontinuities caused by asymmetric data dimensions or metrics that are only observable under the Traceability scenario.
2. **Constructing a Two-Tier Argumentation Structure: "Outcome Comparison + Mechanism Attribution"**
   With Traceability enabled, the system gains additional access to crate-level and batch-level state and trajectory logs (e.g., true contamination/damage identification, crate dwell time, and unnecessary washing interception rate). Locking the **10 Shared Core KPIs** into the main comparison table at the "outcome and structural level," while listing fine-grained process metrics unique to Traceability as supplementary diagnostic indicators, allows us to rigorously quantify performance gains while thoroughly explaining the underlying operational mechanisms.
3. **Focusing on Core Bottlenecks Without Multi-Dimensional Redundancy**
   The original panoramic framework encompasses 21 metrics spanning three major dimensions and four supply chain roles. Distilling this into 10 Shared Core KPIs preserves the integrity of the three core dimensions—**Effectiveness, Efficiency, and RTI Circularity**—while highlighting the **POOL (Pooling Center)** as the central hub for system-wide asset dispatching and reconditioning, alongside upstream and downstream spillover effects on **PRO (Producers)** and **RDC (Regional Distribution Center)**, making reporting and comparison much more focused.
4. **Providing a Stable and Sensitive Pool of Dependent Variables for Task 3 (ANOVA)**
   Task 3 requires selecting at least 3 performance metrics from Task 1 as dependent variables for ANOVA. These 10 Shared Core KPIs possess clear physical meanings, link directly to inventory states and inter-node flows, and have undergone preliminary distribution screening (distinguishing between normally distributed parametric metrics and heavy-tailed, right-skewed non-parametric metrics), making them ideal candidate dependent variables for experimental design and managerial insights.

---

## 2. General Data Preprocessing and Statistical Summary Rules

* **Observation Horizon**: Exclude the initial static snapshot at `Step == 0` and include only valid simulation execution steps (`Step >= 1`, with a standard horizon of $T = 365$ days).
* **Unit Standardization**: In the `Orders` table, empty-crate orders placed by PROs to the POOL are typically recorded in Unit Loads (`UL`). All order quantities are uniformly converted into individual crate counts (`Qty_RTI`) using $1\text{ UL} = 200\text{ RTIs}$ to maintain dimensional consistency with `Stock`, `Flows`, and `Backorders`.
* **Dual Statistical Summary**: For metrics passing the Shapiro-Wilk normality test ($p > 0.05$), prioritize reporting **Mean ± 95% Confidence Interval (CI)**. For backorder-related metrics exhibiting pronounced right-skewness and heavy tails, report **Median and Interquartile Range (IQR)** alongside the mean to prevent extreme tail runs from masking typical system performance.

---

## 3. Definitions and Calculation Logic of the 10 Shared Core KPIs

### 3.1 Panoramic Overview

| No. | Evaluation Dimension | KPI Code Name | Associated Role | Preferred Statistical Metric | Core Analytical Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Effectiveness | `Total_Backorders_RTI` | System | Median + IQR | Measure cumulative system-wide service level loss |
| 2 | Effectiveness | `POOL_Washed_Backorders_RTI` | POOL | Median + IQR | Identify structural shortages of usable washed crates at the pooling center |
| 3 | Effectiveness | `PRO_Backorders_RTI` | PRO | Median + IQR | Capture the downstream propagation of upstream empty-crate shortages to finished goods fulfillment |
| 4 | Effectiveness | `Total_Backorder_Days` | System | Median + IQR | Robustly characterize the duration of stockouts while mitigating the impact of single-day extreme spikes |
| 5 | Efficiency | `Mean_POOL_Total_Stock_RTI` | POOL | Median + IQR / Mean | Measure total inventory asset accumulation at the pooling center |
| 6 | Efficiency | `Mean_POOL_Unwashed_Stock_RTI` | POOL | Mean ± 95% CI | Diagnose unwashed return-crate backlogs and reconditioning bottlenecks |
| 7 | Efficiency | `POOL_Unwashed_Stock_Share` | POOL | Mean ± 95% CI | Quantify internal structural imbalance between unwashed and washed inventory at the POOL |
| 8 | Efficiency | `Mean_PRO_Empty_Stock_RTI` | PRO | Median + IQR / Mean | Evaluate empty-crate safety buffers and asset tie-up at producer facilities |
| 9 | RTI Circularity | `RTI_Circulation_Intensity` | System | Mean ± 95% CI | Measure the annualized reuse turnover rate per unit RTI across the system |
| 10 | RTI Circularity | `Reverse_Closure_Ratio` | POOL & RDC | Median + IQR / Mean | Verify the end-to-end closed-loop completeness of the reverse logistics network |

---

### 3.2 Detailed Definitions and Formulas by Dimension

#### I. Effectiveness (4 Metrics)

##### 1. Total Cumulative Backorders (`Total_Backorders_RTI`)
* **Associated Role**: System-wide (`System`)
* **Operational Meaning**: Total cumulative overdue unfulfilled backorders across all nodes throughout the simulation horizon (unit: $\text{RTI}\cdot\text{day}$), comprehensively reflecting overall supply chain service loss.
* **Formula**:
  $$\text{Total\_Backorders\_RTI} = \text{POOL\_Washed\_Backorders\_RTI} + \text{POOL\_Unwashed\_Backorders\_RTI} + \text{PRO\_Backorders\_RTI}$$

##### 2. POOL Washed Empty-Crate Cumulative Backorders (`POOL_Washed_Backorders_RTI`)
* **Associated Role**: Pooling Center (`POOL`)
* **Operational Meaning**: Cumulative overdue unfulfilled quantities generated when PROs order washed empty crates (`POOL_WASHED`) from the POOL, directly measuring the supply shortfall of ready-to-use washed crates at the pooling center.
* **Formula**:
  $$\text{POOL\_Washed\_Backorders\_RTI} = \sum_{t=1}^{T} \sum_{c} \text{Backorders}(t, \text{Warehouse}=\text{"POOL\_WASHED"}, c)$$

##### 3. PRO Filled-Crate Cumulative Backorders (`PRO_Backorders_RTI`)
* **Associated Role**: Producers (`PRO_1` – `PRO_7`)
* **Operational Meaning**: Cumulative overdue unfulfilled quantities generated when the RDC orders filled product crates from producers, capturing how upstream empty-crate shortages propagate downstream to finished product delivery.
* **Formula**:
  $$\text{PRO\_Backorders\_RTI} = \sum_{t=1}^{T} \sum_{w \in \text{PRO\_*}} \sum_{c} \text{Backorders}(t, w, c)$$

##### 4. Total System Backorder Days (`Total_Backorder_Days`)
* **Associated Role**: System-wide (`System`)
* **Operational Meaning**: Total number of days within the observation horizon on which at least one node in the system carries unfulfilled backorders. This metric smooths heavy-tailed variance from extreme single-day backlog spikes and robustly reflects stockout persistence.
* **Formula**:
  $$\text{Total\_Backorder\_Days} = \sum_{t=1}^{T} \mathbb{I}\left(\sum_{w, c} \text{Backorders}(t, w, c) > 0\right)$$
  where $\mathbb{I}(\cdot)$ is the indicator function (equal to $1$ if the condition holds, and $0$ otherwise).

---

#### II. Efficiency (4 Metrics)

##### 5. Mean POOL Total Empty-Crate Stock (`Mean_POOL_Total_Stock_RTI`)
* **Associated Role**: Pooling Center (`POOL`)
* **Operational Meaning**: Daily average sum of empty-crate inventory across all three storage zones inside the POOL (washed stock, unwashed stock, and processing buffer), reflecting total asset accumulation at the pooling hub.
* **Formula**:
  $$\text{Mean\_POOL\_Total\_Stock\_RTI} = \frac{1}{T} \sum_{t=1}^{T} \sum_{w \in \{\text{POOL\_WASHED},\, \text{POOL\_UNWASHED},\, \text{POOL\_BUFFER}\}} \sum_{c} \text{Stock}(t, w, c)$$

##### 6. Mean POOL Unwashed Empty-Crate Stock (`Mean_POOL_Unwashed_Stock_RTI`)
* **Associated Role**: Pooling Center (`POOL`)
* **Operational Meaning**: Daily average inventory of returned crates at the POOL that have not yet completed screening/washing reconditioning; elevated values typically indicate throughput or prioritization bottlenecks in sorting and reconditioning.
* **Formula**:
  $$\text{Mean\_POOL\_Unwashed\_Stock\_RTI} = \frac{1}{T} \sum_{t=1}^{T} \sum_{c} \text{Stock}(t, \text{"POOL\_UNWASHED"}, c)$$

##### 7. POOL Unwashed Stock Share (`POOL_Unwashed_Stock_Share`)
* **Associated Role**: Pooling Center (`POOL`)
* **Operational Meaning**: Time-averaged daily ratio of unwashed empty-crate stock to total POOL inventory, directly quantifying internal inventory structural imbalance (the coexistence of unwashed backlogs and washed-crate shortages).
* **Formula**:
  $$\text{POOL\_Unwashed\_Stock\_Share} = \frac{1}{T} \sum_{t=1}^{T} \frac{\sum_{c} \text{Stock}(t, \text{"POOL\_UNWASHED"}, c)}{\sum_{w \in \text{POOL\_*}} \sum_{c} \text{Stock}(t, w, c)}$$

##### 8. Mean PRO Empty-Crate Stock (`Mean_PRO_Empty_Stock_RTI`)
* **Associated Role**: Producers (`PRO_1` – `PRO_7`)
* **Operational Meaning**: Daily average sum of empty crates awaiting filling across all producer nodes, reflecting safety buffer levels and capital/space tie-up at the production stage.
* **Formula**:
  $$\text{Mean\_PRO\_Empty\_Stock\_RTI} = \frac{1}{T} \sum_{t=1}^{T} \sum_{w \in \text{PRO\_*}} \sum_{c} \text{Stock}(t, w, c)$$

---

#### III. RTI Circularity (2 Metrics)

##### 9. Annualized RTI Circulation Intensity (`RTI_Circulation_Intensity`)
* **Associated Role**: System-wide (`System`)
* **Operational Meaning**: Average number of times per year (365 days) that each RTI is filled by producers and dispatched to the RDC in forward distribution (unit: $\text{cycles / crate}\cdot\text{year}$), directly measuring the turnover utilization efficiency of circular assets.
* **Formula**:
  $$\text{RTI\_Circulation\_Intensity} = \frac{\sum_{t=1}^{T} \text{Flows}(t, \text{PRO\_*} \to \text{RDC})}{\frac{1}{T} \sum_{t=1}^{T} \sum_{w, c} \text{Stock}(t, w, c)} \times \frac{365}{T}$$

##### 10. End-to-End Reverse Closure Ratio (`Reverse_Closure_Ratio`)
* **Associated Role**: Pooling Center & Distribution Center (`POOL & RDC`)
* **Operational Meaning**: Ratio of total empty crates returned in full truckloads from the RDC to the POOL over the simulation horizon to total empty crates dispatched from the POOL to PROs during the same period, verifying end-to-end closed-loop balance in the reverse network (approaching $1.0$ under steady-state conditions).
* **Formula**:
  $$\text{Reverse\_Closure\_Ratio} = \frac{\sum_{t=1}^{T} \text{Flows}(t, \text{RDC} \to \text{POOL})}{\sum_{t=1}^{T} \text{Flows}(t, \text{POOL} \to \text{PRO\_*})}$$

---

## 4. Recommendations for Coordinated Use in Task 2 and Task 3

1. **Task 2 Main Comparison Table (Baseline vs. Traceability)**: Strictly apply the **10 Shared Core KPIs** above to compute absolute differences ($\Delta$), relative percentage changes ($\%$), and parametric/non-parametric statistical significance test results.
2. **Task 2 Supplementary Diagnostic Table (Traceability-Specific Metrics)**: Place crate-level tracking metrics enabled by RFID (e.g., wash-bypass identification rate, condition-sorting accuracy, and mean crate dwell time) in the mechanism attribution section to explain the operational drivers behind improvements in the 10 Shared Core KPIs.
3. **Task 3 (ANOVA Experiments)**: Prioritize selecting metrics with the most direct physical interpretation and highest sensitivity to experimental factors from the 10 core KPIs (such as `POOL_Washed_Backorders_RTI` or `Total_Backorder_Days`, `POOL_Unwashed_Stock_Share`, and `RTI_Circulation_Intensity`) as representative dependent variables across dimensions.