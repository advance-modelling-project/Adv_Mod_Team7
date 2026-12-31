# CLSC RTI Simulation Project: KPI Framework and Calculation Logic Specification

## 1. Framework Overview and Design Logic

This KPI framework is constructed based on the Closed-Loop Supply Chain (CLSC) simulation logs (comprising four data sheets: `Stock`, `Flows`, `Backorders`, and `Orders`). It adopts a two-dimensional matrix architecture of **"Three Evaluation Dimensions × Four Supply Chain Roles"**:

* **Three Evaluation Dimensions** (strictly aligned with the project assignment requirements):
  1. **Effectiveness**: Measures order fulfillment capability, backorder/stockout risk, and supply-demand responsiveness reliability.
  2. **Efficiency**: Measures inventory holding across all supply chain nodes, buffer allocation rationality, and forward/reverse flow throughput efficiency.
  3. **RTI Circularity**: Measures the rotational utilization intensity of Returnable Transport Items (RTIs), end-to-end reverse closure rate, and pooling re-injection ratio.

* **Four Supply Chain Roles**:
  1. **POOL (RTI Pooling Center, Core Hub)**: Owns and manages system-wide RTI assets, responsible for receiving returned empty crates, screening, washing/repairing, and dispatching available empty crates to producers. Because POOL serves as the closed-loop asset hub and the primary focus of Task 1 decision redesign, this framework defines the finest granularity of observation metrics for it.
  2. **PRO (Producers, `PRO_1` – `PRO_7`)**: Orders and holds empty crates, loads finished goods, and ships filled crates to the regional distribution center.
  3. **RDC (Regional Distribution Center)**: Places product orders with PROs, distributes goods to retail stores, and consolidates empty crates returned from stores for full-truckload return shipments to POOL.
  4. **STORE / RPOS (Retail Stores / Points of Sale, 20 outlets)**: Displays products on shelves, empties the crates, and consolidates batches for return to the RDC.

### General Statistical Preprocessing Rules
* **Observation Horizon**: Excludes the initial static system snapshot at `Step == 0`, evaluating only active simulation steps (`Step >= 1`, standard horizon $T = 365$ days).
* **Unit Standardization**: In the `Orders` table, empty crate orders placed by PROs to POOL are typically recorded in Unit Loads (`UL`). All quantities are uniformly converted at $1\text{ UL} = 200\text{ RTIs}$ into individual crate counts (`Qty_RTI`) to ensure unit consistency with `Stock`, `Flows`, and `Backorders`.
* **Dual Statistical Summary Reporting**: For metrics passing the Shapiro-Wilk normality test ($p > 0.05$), **Mean ± 95% Confidence Interval (CI)** is reported as the primary summary; for heavily skewed/heavy-tailed backorder metrics, **Median and Interquartile Range (IQR)** are reported alongside parametric statistics.

---

## 2. Panoramic Mapping Matrix: Four Roles × Three Dimensions

| Supply Chain Role | Effectiveness | Efficiency | RTI Circularity |
| :--- | :--- | :--- | :--- |
| **System-Wide (System)** | `Total_Backorders_RTI`<br>`Total_Backorder_Days`<br>`Stockout_Occurred` | `Mean_System_Stock_RTI` (Baseline constant reference) | `RTI_Circulation_Intensity`<br>`Reverse_Closure_Ratio`<br>`POOL_to_PRO_Supply_Ratio` |
| **POOL (Pooling Center, Focus)** | `POOL_Washed_Backorders_RTI`<br>`POOL_Unwashed_Backorders_RTI` (Diagnostic)<br>`POOL_Delivery_to_Demand_Ratio` | `Mean_POOL_Total_Stock_RTI`<br>`Mean_POOL_Washed_Stock_RTI`<br>`Mean_POOL_Unwashed_Stock_RTI`<br>`Mean_POOL_Buffer_Stock_RTI`<br>`POOL_Unwashed_Stock_Share` | `POOL_to_PRO_Supply_Ratio`<br>`Reverse_Closure_Ratio` (POOL recovery inbound side) |
| **PRO (Producers)** | `PRO_Backorders_RTI` | `Mean_PRO_Empty_Stock_RTI` | Contributes to forward loading turnover in `RTI_Circulation_Intensity` |
| **RDC (Distribution Center)** | `RDC_Demand_Fulfillment_Proxy` | `Mean_RDC_Reverse_Stock_RTI`<br>`Tot_RDC_to_POOL_Flow_RTI` | `Reverse_Closure_Ratio` (RDC reverse return outbound side) |
| **STORE / RPOS (Retail Stores)** | — (Store demand is captured via RDC orders) | `Mean_RPOS_Display_Stock_RTI`<br>`Mean_RPOS_Reverse_Stock_RTI`<br>`Tot_RDC_RPOS_Flow_RTI` | Store emptying & reverse return (reflected in `Mean_RPOS_Reverse_Stock_RTI` & `Tot_RDC_RPOS_Flow_RTI`) |

---

## 3. KPI Definitions and Exact Calculation Logic by Dimension

### 3.1 Effectiveness (7 Core Metrics)

#### 1. System-Wide Cumulative Backorders (`Total_Backorders_RTI`)
* **Assigned Role**: System-Wide (`System`)
* **Operational Meaning**: Cumulative unfulfilled backorder volume across all nodes over the entire simulation horizon (unit: $\text{RTI}\cdot\text{day}$), reflecting overall supply chain service level loss.
* **Formula**:
  $$\text{Total\_Backorders\_RTI} = \text{POOL\_Washed\_Backorders\_RTI} + \text{POOL\_Unwashed\_Backorders\_RTI} + \text{PRO\_Backorders\_RTI}$$

#### 2. POOL Washed Crate Cumulative Backorders (`POOL_Washed_Backorders_RTI`)
* **Assigned Role**: POOL (Pooling Center)
* **Operational Meaning**: Cumulative overdue unfulfilled orders for washed empty crates (`POOL_WASHED`) requested by PROs, pinpointing structural shortages in washed inventory at the pooling center.
* **Formula**:
  $$\text{POOL\_Washed\_Backorders\_RTI} = \sum_{t=1}^{T} \sum_{c} \text{Backorders}(t, \text{Warehouse}=\text{"POOL\_WASHED"}, c)$$

#### 3. PRO Finished Goods Cumulative Backorders (`PRO_Backorders_RTI`)
* **Assigned Role**: PRO (Producers `PRO_1` – `PRO_7`)
* **Operational Meaning**: Cumulative overdue unfulfilled orders for loaded product crates ordered by the RDC from producers, capturing the downstream propagation of upstream empty crate shortages onto product fulfillment.
* **Formula**:
  $$\text{PRO\_Backorders\_RTI} = \sum_{t=1}^{T} \sum_{w \in \text{PRO\_*}} \sum_{c} \text{Backorders}(t, w, c)$$

#### 4. System-Wide Total Backorder Days (`Total_Backorder_Days`)
* **Assigned Role**: System-Wide (`System`)
* **Operational Meaning**: Total number of days during the simulation horizon on which at least one unfulfilled backorder exists anywhere in the system. This mitigates heavy-tailed variance caused by extreme single-day spikes and robustly measures stockout duration.
* **Formula**:
  $$\text{Total\_Backorder\_Days} = \sum_{t=1}^{T} \mathbb{I}\left(\sum_{w, c} \text{Backorders}(t, w, c) > 0\right)$$
  where $\mathbb{I}(\cdot)$ is the indicator function ($1$ if the condition holds, $0$ otherwise).

#### 5. Stockout Event Occurrence Indicator / Probability (`Stockout_Occurred`)
* **Assigned Role**: System-Wide (`System`)
* **Operational Meaning**: Binary indicator ($0/1$) denoting whether any stockout occurred during a single simulation replication; taking the mean across multiple replications yields the empirical probability of system stockout risk.
* **Formula**:
  $$\text{Stockout\_Occurred} = \mathbb{I}(\text{Total\_Backorders\_RTI} > 0)$$

#### 6. RDC Demand Fulfillment Proxy (`RDC_Demand_Fulfillment_Proxy`)
* **Assigned Role**: RDC (Distribution Center) & PRO Supply-Demand Interface
* **Operational Meaning**: Ratio of total loaded product crates actually delivered by PROs to the RDC over the simulation horizon to the total cumulative order quantity placed by the RDC (capped at $1.0$).
* **Formula**:
  $$\text{RDC\_Demand\_Fulfillment\_Proxy} = \min\left(1.0,\; \frac{\sum_{t=1}^{T} \text{Flows}(t, \text{Origin} \in \text{PRO\_*}, \text{Destination}=\text{"RDC"})}{\sum_{t=1}^{T} \text{Orders\_RTI}(t, \text{Issuer} \in \text{RDC\_*})}\right)$$

#### 7. POOL-to-PRO Empty Crate Delivery-to-Demand Ratio (`POOL_Delivery_to_Demand_Ratio`)
* **Assigned Role**: POOL (Pooling Center) & PRO Supply-Demand Interface
* **Operational Meaning**: Ratio of total empty crates actually dispatched by POOL to PROs to the total cumulative empty crate order quantity placed by PROs to POOL (converted at $200\text{ RTI/UL}$).
* **Formula**:
  $$\text{POOL\_Delivery\_to\_Demand\_Ratio} = \frac{\sum_{t=1}^{T} \text{Flows}(t, \text{Origin}=\text{"POOL"}, \text{Destination} \in \text{PRO\_*})}{\sum_{t=1}^{T} \text{Orders\_RTI}(t, \text{Supplier} \in \text{POOL\_*})}$$

---

### 3.2 Efficiency (11 Core Metrics Covering All Four Roles)

#### 1. Mean Daily Total Empty Crate Stock at POOL (`Mean_POOL_Total_Stock_RTI`)
* **Assigned Role**: POOL (Pooling Center)
* **Operational Meaning**: Average daily total empty crate inventory held across all three storage zones within POOL (washed stock, unwashed stock, and processing buffer), reflecting asset accumulation at the pooling hub.
* **Formula**:
  $$\text{Mean\_POOL\_Total\_Stock\_RTI} = \frac{1}{T} \sum_{t=1}^{T} \sum_{w \in \{\text{POOL\_WASHED},\, \text{POOL\_UNWASHED},\, \text{POOL\_BUFFER}\}} \sum_{c} \text{Stock}(t, w, c)$$

#### 2. Mean Daily Washed Empty Crate Stock at POOL (`Mean_POOL_Washed_Stock_RTI`)
* **Assigned Role**: POOL (Pooling Center)
* **Operational Meaning**: Average daily available washed inventory at POOL that has completed washing/reconditioning and is ready to fulfill downstream PRO orders.
* **Formula**:
  $$\text{Mean\_POOL\_Washed\_Stock\_RTI} = \frac{1}{T} \sum_{t=1}^{T} \sum_{c} \text{Stock}(t, \text{"POOL\_WASHED"}, c)$$

#### 3. Mean Daily Unwashed Empty Crate Stock at POOL (`Mean_POOL_Unwashed_Stock_RTI`)
* **Assigned Role**: POOL (Pooling Center)
* **Operational Meaning**: Average daily unwashed inventory returned to POOL that has not yet been washed/sorted into ready-to-use washed stock; excessive levels indicate bottlenecks in recovery capacity or screening policies.
* **Formula**:
  $$\text{Mean\_POOL\_Unwashed\_Stock\_RTI} = \frac{1}{T} \sum_{t=1}^{T} \sum_{c} \text{Stock}(t, \text{"POOL\_UNWASHED"}, c)$$

#### 4. Mean Daily Processing Buffer Stock at POOL (`Mean_POOL_Buffer_Stock_RTI`)
* **Assigned Role**: POOL (Pooling Center)
* **Operational Meaning**: Average daily quantity of RTIs residing in POOL's internal washing/repair processing buffer queue, reflecting work-in-process (WIP) inventory tied up in reconditioning operations.
* **Formula**:
  $$\text{Mean\_POOL\_Buffer\_Stock\_RTI} = \frac{1}{T} \sum_{t=1}^{T} \sum_{c} \text{Stock}(t, \text{"POOL\_BUFFER"}, c)$$

#### 5. POOL Unwashed Stock Share (`POOL_Unwashed_Stock_Share`)
* **Assigned Role**: POOL (Pooling Center)
* **Operational Meaning**: Time-averaged daily proportion of unwashed empty crates relative to total POOL inventory, directly quantifying internal inventory structural imbalance at POOL.
* **Formula**:
  $$\text{POOL\_Unwashed\_Stock\_Share} = \frac{1}{T} \sum_{t=1}^{T} \frac{\sum_{c} \text{Stock}(t, \text{"POOL\_UNWASHED"}, c)}{\sum_{w \in \text{POOL\_*}} \sum_{c} \text{Stock}(t, w, c)}$$

#### 6. Mean Daily Empty Crate Stock at PROs (`Mean_PRO_Empty_Stock_RTI`)
* **Assigned Role**: PRO (Producers `PRO_1` – `PRO_7`)
* **Operational Meaning**: Average daily total inventory of empty crates held across all producer nodes awaiting product loading, reflecting safety buffer levels and asset tie-up at producers.
* **Formula**:
  $$\text{Mean\_PRO\_Empty\_Stock\_RTI} = \frac{1}{T} \sum_{t=1}^{T} \sum_{w \in \text{PRO\_*}} \sum_{c} \text{Stock}(t, w, c)$$

#### 7. Mean Daily Reverse Staging Stock at RDC (`Mean_RDC_Reverse_Stock_RTI`)
* **Assigned Role**: RDC (Distribution Center)
* **Operational Meaning**: Average daily quantity of empty crates collected from retail stores and staged in the RDC reverse zone (`RDC_REVERSE`) prior to full-truckload dispatch back to POOL.
* **Formula**:
  $$\text{Mean\_RDC\_Reverse\_Stock\_RTI} = \frac{1}{T} \sum_{t=1}^{T} \sum_{c} \text{Stock}(t, \text{"RDC\_REVERSE"}, c)$$

#### 8. Mean Daily Display Stock at STORE / RPOS (`Mean_RPOS_Display_Stock_RTI`)
* **Assigned Role**: STORE / RPOS (Retail Stores)
* **Operational Meaning**: Average daily quantity of loaded RTIs actively used for product display (`RPOS_DISPLAY`) on shelves across all 20 retail stores.
* **Formula**:
  $$\text{Mean\_RPOS\_Display\_Stock\_RTI} = \frac{1}{T} \sum_{t=1}^{T} \sum_{c} \text{Stock}(t, \text{"RPOS\_DISPLAY"}, c)$$

#### 9. Mean Daily Reverse Return Stock at STORE / RPOS (`Mean_RPOS_Reverse_Stock_RTI`)
* **Assigned Role**: STORE / RPOS (Retail Stores)
* **Operational Meaning**: Average daily quantity of emptied crates held in the store reverse zone (`RPOS_REVERSE`) awaiting batch consolidation for return to the RDC.
* **Formula**:
  $$\text{Mean\_RPOS\_Reverse\_Stock\_RTI} = \frac{1}{T} \sum_{t=1}^{T} \sum_{c} \text{Stock}(t, \text{"RPOS\_REVERSE"}, c)$$

#### 10. Total Forward & Reverse Flow Between RDC and RPOS (`Tot_RDC_RPOS_Flow_RTI`)
* **Assigned Role**: RDC & STORE / RPOS
* **Operational Meaning**: Total two-way transport throughput between the RDC and retail stores over the simulation horizon, combining forward shipments of loaded crates (`RDC -> RPOS`) and reverse returns of empty crates (`RPOS -> RDC`).
* **Formula**:
  $$\text{Tot\_RDC\_RPOS\_Flow\_RTI} = \sum_{t=1}^{T} \text{Flows}(t, \text{RDC} \to \text{RPOS}) + \sum_{t=1}^{T} \text{Flows}(t, \text{RPOS} \to \text{RDC})$$

#### 11. Total Reverse Return Flow from RDC to POOL (`Tot_RDC_to_POOL_Flow_RTI`)
* **Assigned Role**: RDC & POOL
* **Operational Meaning**: Total volume of consolidated empty crates shipped in full truckloads from the RDC back to the pooling center over the simulation horizon, measuring trunk reverse logistics throughput.
* **Formula**:
  $$\text{Tot\_RDC\_to\_POOL\_Flow\_RTI} = \sum_{t=1}^{T} \sum_{c} \text{Flows}(t, \text{Origin}=\text{"RDC"}, \text{Destination}=\text{"POOL"}, c)$$

---

### 3.3 RTI Circularity (3 Core Metrics)

#### 1. Annualized RTI Circulation Intensity (`RTI_Circulation_Intensity`)
* **Assigned Role**: System-Wide (`System`)
* **Operational Meaning**: Average number of times per year (365 days) each RTI in the system is loaded by producers and dispatched into forward circulation ($\text{cycles / crate}\cdot\text{year}$), directly measuring asset reuse velocity.
* **Formula**:
  $$\text{RTI\_Circulation\_Intensity} = \frac{\sum_{t=1}^{T} \text{Flows}(t, \text{PRO\_*} \to \text{RDC})}{\frac{1}{T} \sum_{t=1}^{T} \sum_{w, c} \text{Stock}(t, w, c)} \times \frac{365}{T}$$

#### 2. End-to-End Reverse Closure Ratio (`Reverse_Closure_Ratio`)
* **Assigned Role**: POOL & RDC (End-to-End Loop Closure)
* **Operational Meaning**: Ratio of total empty crates returned from the RDC to POOL to total empty crates injected by POOL to PROs over the simulation horizon, verifying whether the reverse recovery network achieves complete loop closure (approaching $1.0$ under steady state).
* **Formula**:
  $$\text{Reverse\_Closure\_Ratio} = \frac{\sum_{t=1}^{T} \text{Flows}(t, \text{RDC} \to \text{POOL})}{\sum_{t=1}^{T} \text{Flows}(t, \text{POOL} \to \text{PRO\_*})}$$

#### 3. POOL-to-PRO Circular Supply Ratio (`POOL_to_PRO_Supply_Ratio`)
* **Assigned Role**: POOL & PRO
* **Operational Meaning**: Ratio of total empty crates replenished by POOL to PROs to total loaded crates shipped by PROs to the RDC, reflecting how well pooled recirculation supports downstream forward shipments.
* **Formula**:
  $$\text{POOL\_to\_PRO\_Supply\_Ratio} = \frac{\sum_{t=1}^{T} \text{Flows}(t, \text{POOL} \to \text{PRO\_*})}{\sum_{t=1}^{T} \text{Flows}(t, \text{PRO\_*} \to \text{RDC})}$$