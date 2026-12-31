import glob
import os
import numpy as np
import pandas as pd
from scipy import stats

UL_SIZE = 200  # 1 UL = 200 RTIs


def extract_single_run_kpis(xlsx_path: str) -> dict:
    stock = pd.read_excel(xlsx_path, sheet_name="Stock")
    flows = pd.read_excel(xlsx_path, sheet_name="Flows")
    backorders = pd.read_excel(xlsx_path, sheet_name="Backorders")
    orders = pd.read_excel(xlsx_path, sheet_name="Orders")

    stock_run = stock[stock["Step"] > 0] if (stock["Step"] > 0).any() else stock
    flows_run = flows[flows["Step"] > 0] if (flows["Step"] > 0).any() else flows
    bo_run = backorders[backorders["Step"] > 0] if (backorders["Step"] > 0).any() else backorders
    orders_run = orders[orders["Step"] > 0] if (orders["Step"] > 0).any() else orders

    n_steps = max(1, int(stock_run["Step"].nunique()))

    orders_run = orders_run.copy()
    if "UoM" in orders_run.columns:
        orders_run["Qty_RTI"] = np.where(
            orders_run["UoM"].astype(str).str.upper() == "UL",
            orders_run["Quantity"] * UL_SIZE,
            orders_run["Quantity"],
        )
    else:
        orders_run["Qty_RTI"] = orders_run["Quantity"]

    # 1. Effectiveness
    pool_bo_washed = float(bo_run[bo_run["Warehouse"] == "POOL_WASHED"]["Quantity"].sum())
    pool_bo_unwashed = float(bo_run[bo_run["Warehouse"] == "POOL_UNWASHED"]["Quantity"].sum())
    pro_bo_total = float(bo_run[bo_run["Warehouse"].str.startswith("PRO_")]["Quantity"].sum())
    total_bo_rti = pool_bo_washed + pool_bo_unwashed + pro_bo_total

    total_bo_days = int((bo_run.groupby("Step")["Quantity"].sum() > 0).sum())
    stockout_occurred = int(total_bo_rti > 0)

    rdc_orders = float(orders_run[orders_run["Issuer"].astype(str).str.startswith("RDC")]["Qty_RTI"].sum())
    pro_to_rdc_flow = float(
        flows_run[
            (flows_run["Origin"].astype(str).str.startswith("PRO_"))
            & (flows_run["Destination"].astype(str) == "RDC")
        ]["Quantity"].sum()
    )
    rdc_fulfillment_proxy = min(1.0, pro_to_rdc_flow / rdc_orders) if rdc_orders > 0 else np.nan

    pool_orders = float(orders_run[orders_run["Supplier"].astype(str).str.startswith("POOL")]["Qty_RTI"].sum())
    pool_to_pro_flow = float(
        flows_run[
            (flows_run["Origin"].astype(str) == "POOL")
            & (flows_run["Destination"].astype(str).str.startswith("PRO_"))
        ]["Quantity"].sum()
    )
    pool_delivery_to_demand_ratio = pool_to_pro_flow / pool_orders if pool_orders > 0 else np.nan

    # 2. Efficiency (POOL / PRO / RDC / RPOS)
    pool_whs = ["POOL_WASHED", "POOL_UNWASHED", "POOL_BUFFER"]
    daily_pool_total = stock_run[stock_run["Warehouse"].isin(pool_whs)].groupby("Step")["Quantity"].sum()
    daily_pool_washed = stock_run[stock_run["Warehouse"] == "POOL_WASHED"].groupby("Step")["Quantity"].sum()
    daily_pool_unwashed = stock_run[stock_run["Warehouse"] == "POOL_UNWASHED"].groupby("Step")["Quantity"].sum()
    daily_pool_buffer = stock_run[stock_run["Warehouse"] == "POOL_BUFFER"].groupby("Step")["Quantity"].sum()

    mean_pool_total_stock = float(daily_pool_total.mean())
    mean_pool_washed_stock = float(daily_pool_washed.mean())
    mean_pool_unwashed_stock = float(daily_pool_unwashed.mean())
    mean_pool_buffer_stock = float(daily_pool_buffer.mean())
    pool_unwashed_share = float((daily_pool_unwashed / daily_pool_total.replace(0, np.nan)).mean())

    mean_pro_empty_stock = float(
        stock_run[stock_run["Warehouse"].astype(str).str.startswith("PRO_")].groupby("Step")["Quantity"].sum().mean()
    )
    mean_rdc_rev_stock = float(
        stock_run[stock_run["Warehouse"] == "RDC_REVERSE"].groupby("Step")["Quantity"].sum().mean()
    )
    mean_rpos_display_stock = float(
        stock_run[stock_run["Warehouse"] == "RPOS_DISPLAY"].groupby("Step")["Quantity"].sum().mean()
    )
    mean_rpos_reverse_stock = float(
        stock_run[stock_run["Warehouse"] == "RPOS_REVERSE"].groupby("Step")["Quantity"].sum().mean()
    )

    rdc_to_rpos_flow = float(
        flows_run[(flows_run["Origin"] == "RDC") & (flows_run["Destination"] == "RPOS")]["Quantity"].sum()
    )
    rpos_to_rdc_flow = float(
        flows_run[(flows_run["Origin"] == "RPOS") & (flows_run["Destination"] == "RDC")]["Quantity"].sum()
    )
    rdc_to_pool_flow = float(
        flows_run[(flows_run["Origin"] == "RDC") & (flows_run["Destination"] == "POOL")]["Quantity"].sum()
    )
    tot_rdc_rpos_flow = rdc_to_rpos_flow + rpos_to_rdc_flow

    # 3. Circularity
    mean_sys_stock = float(stock_run.groupby("Step")["Quantity"].sum().mean())
    rti_circulation_intensity = (
        (pro_to_rdc_flow / mean_sys_stock) * (365.0 / n_steps) if mean_sys_stock > 0 else np.nan
    )
    reverse_closure_ratio = rdc_to_pool_flow / pool_to_pro_flow if pool_to_pro_flow > 0 else np.nan
    pool_to_pro_supply_ratio = pool_to_pro_flow / pro_to_rdc_flow if pro_to_rdc_flow > 0 else np.nan

    return {
        "Run_File": os.path.basename(xlsx_path),
        "Total_Backorders_RTI": total_bo_rti,
        "POOL_Washed_Backorders_RTI": pool_bo_washed,
        "PRO_Backorders_RTI": pro_bo_total,
        "Total_Backorder_Days": total_bo_days,
        "Stockout_Occurred": stockout_occurred,
        "RDC_Demand_Fulfillment_Proxy": rdc_fulfillment_proxy,
        "POOL_Delivery_to_Demand_Ratio": pool_delivery_to_demand_ratio,
        "Mean_POOL_Total_Stock_RTI": mean_pool_total_stock,
        "Mean_POOL_Washed_Stock_RTI": mean_pool_washed_stock,
        "Mean_POOL_Unwashed_Stock_RTI": mean_pool_unwashed_stock,
        "Mean_POOL_Buffer_Stock_RTI": mean_pool_buffer_stock,
        "POOL_Unwashed_Stock_Share": pool_unwashed_share,
        "Mean_PRO_Empty_Stock_RTI": mean_pro_empty_stock,
        "Mean_RDC_Reverse_Stock_RTI": mean_rdc_rev_stock,
        "Mean_RPOS_Display_Stock_RTI": mean_rpos_display_stock,
        "Mean_RPOS_Reverse_Stock_RTI": mean_rpos_reverse_stock,
        "Tot_RDC_RPOS_Flow_RTI": tot_rdc_rpos_flow,
        "Tot_RDC_to_POOL_Flow_RTI": rdc_to_pool_flow,
        "RTI_Circulation_Intensity": rti_circulation_intensity,
        "Reverse_Closure_Ratio": reverse_closure_ratio,
        "POOL_to_PRO_Supply_Ratio": pool_to_pro_supply_ratio,
    }


def summarize_kpis(per_run_df: pd.DataFrame, alpha: float = 0.05, target_rel_hw: float = 0.15) -> pd.DataFrame:
    metric_cols = [c for c in per_run_df.columns if c not in ("Run", "Run_File")]
    rows = []
    for col in metric_cols:
        x = pd.to_numeric(per_run_df[col], errors="coerce").dropna().values
        n = len(x)
        mean = float(np.mean(x)) if n > 0 else np.nan
        sd = float(np.std(x, ddof=1)) if n > 1 else 0.0
        median = float(np.median(x)) if n > 0 else np.nan
        iqr = float(np.percentile(x, 75) - np.percentile(x, 25)) if n > 0 else np.nan

        t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df=max(1, n - 1)))
        hw = t_crit * (sd / np.sqrt(n)) if n > 0 else np.nan
        rel_hw_pct = (hw / abs(mean) * 100.0) if (n > 0 and not np.isnan(mean) and mean != 0 and not np.isnan(hw)) else np.nan
        sw_p = float(stats.shapiro(x).pvalue) if (n >= 3 and np.ptp(x) > 0) else np.nan
        is_normal = bool(sw_p > 0.05) if not np.isnan(sw_p) else False

        req_n = None
        if n > 0 and not np.isnan(mean) and mean != 0 and sd > 0:
            target_c = target_rel_hw * abs(mean)
            for n_try in range(5, 10005, 5):
                if stats.t.ppf(1.0 - alpha / 2.0, df=n_try - 1) * (sd / np.sqrt(n_try)) <= target_c:
                    req_n = n_try
                    break
            if req_n is None:
                req_n = ">10000"
        elif sd == 0 and n > 0:
            req_n = 5

        rows.append({
            "KPI": col,
            "N": n,
            "Mean": mean,
            "SD": sd,
            "Median": median,
            "IQR": iqr,
            "CI95_HalfWidth": hw,
            "Rel_HW_pct": rel_hw_pct,
            f"Est_N_for_{int(target_rel_hw*100)}pct": req_n,
            "Shapiro_p": sw_p,
            "Normal_p>0.05": is_normal,
            "Preferred_Summary": "Mean+CI95" if is_normal else "Median+IQR",
        })
    return pd.DataFrame(rows)


def compare_scenarios(base_per_run_csv: str, trace_per_run_csv: str) -> pd.DataFrame:
    b_df = pd.read_csv(base_per_run_csv)
    t_df = pd.read_csv(trace_per_run_csv)
    common_cols = [c for c in b_df.columns if c in t_df.columns and c not in ("Run", "Run_File")]

    out = []
    for c in common_cols:
        bx = pd.to_numeric(b_df[c], errors="coerce").dropna().values
        tx = pd.to_numeric(t_df[c], errors="coerce").dropna().values
        b_mean, t_mean = float(np.mean(bx)), float(np.mean(tx))
        b_med, t_med = float(np.median(bx)), float(np.median(tx))
        pct_change_mean = ((t_mean - b_mean) / abs(b_mean) * 100.0) if b_mean != 0 else np.nan
        pct_change_med = ((t_med - b_med) / abs(b_med) * 100.0) if b_med != 0 else np.nan
        out.append({
            "KPI": c,
            "Base_Mean": b_mean,
            "Trace_Mean": t_mean,
            "Mean_Change_pct": pct_change_mean,
            "Base_Median": b_med,
            "Trace_Median": t_med,
            "Median_Change_pct": pct_change_med,
        })
    return pd.DataFrame(out)


if __name__ == "__main__":
    files = sorted(glob.glob("**/sim_log_*.xlsx", recursive=True))
    per_run_df = pd.DataFrame([extract_single_run_kpis(f) for f in files])
    per_run_df.insert(0, "Run", range(1, len(per_run_df) + 1))
    summary_df = summarize_kpis(per_run_df)

    per_run_df.to_csv("kpi_per_run.csv", index=False)
    summary_df.to_csv("kpi_summary.csv", index=False)
    print(summary_df.to_string(index=False))