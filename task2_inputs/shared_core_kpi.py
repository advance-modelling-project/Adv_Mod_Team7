import argparse
import glob
import os
import sys
import time
import numpy as np
import pandas as pd
from scipy import stats

UL_SIZE = 200  # 1 UL = 200 RTIs

SHARED_CORE_KPIS = [
    # Effectiveness (4)
    "Total_Backorders_RTI",
    "POOL_Washed_Backorders_RTI",
    "PRO_Backorders_RTI",
    "Total_Backorder_Days",
    # Efficiency (4)
    "Mean_POOL_Total_Stock_RTI",
    "Mean_POOL_Unwashed_Stock_RTI",
    "POOL_Unwashed_Stock_Share",
    "Mean_PRO_Empty_Stock_RTI",
    # RTI Circularity (2)
    "RTI_Circulation_Intensity",
    "Reverse_Closure_Ratio",
]


def _filter_run_steps(df: pd.DataFrame) -> pd.DataFrame:
    """Exclude Step == 0 initial snapshot and keep simulation steps (Step > 0)."""
    if "Step" not in df.columns:
        return df.copy()
    step_num = pd.to_numeric(df["Step"], errors="coerce")
    mask = step_num > 0
    if mask.any():
        run_df = df[mask].copy()
        run_df["Step"] = step_num[mask]
        return run_df
    return df.copy()


def _orders_to_rti(orders_df: pd.DataFrame) -> pd.Series:
    """Convert Order Quantity to RTIs (1 UL = 200 RTIs)."""
    qty = pd.to_numeric(orders_df["Quantity"], errors="coerce").fillna(0.0)
    if "UoM" in orders_df.columns:
        is_ul = orders_df["UoM"].astype(str).str.strip().str.upper() == "UL"
        return pd.Series(np.where(is_ul, qty * UL_SIZE, qty), index=orders_df.index)
    return qty


def discover_log_files(input_dir: str = ".", recursive: bool = True) -> list[str]:
    """Search for sim_log_*.xlsx files using the recursive glob pattern from kpi_summary."""
    base_dir = os.path.abspath(input_dir)
    pattern = (
        os.path.join(base_dir, "**", "sim_log_*.xlsx")
        if recursive
        else os.path.join(base_dir, "sim_log_*.xlsx")
    )
    return sorted(set(glob.glob(pattern, recursive=recursive)))


def extract_shared_core_kpis(xlsx_path: str) -> dict:
    """Extract the 10 shared core KPIs from Stock, Flows, Backorders, and Orders sheets."""
    with pd.ExcelFile(xlsx_path, engine="openpyxl") as xl:
        stock = pd.read_excel(xl, sheet_name="Stock")
        flows = pd.read_excel(xl, sheet_name="Flows")
        backorders = pd.read_excel(xl, sheet_name="Backorders")
        orders = pd.read_excel(xl, sheet_name="Orders")

    stock_run = _filter_run_steps(stock)
    flows_run = _filter_run_steps(flows)
    bo_run = _filter_run_steps(backorders)
    orders_run = _filter_run_steps(orders)

    for df in (stock_run, flows_run, bo_run):
        if "Quantity" in df.columns:
            df["Quantity"] = pd.to_numeric(df["Quantity"], errors="coerce").fillna(0.0)

    if not orders_run.empty and "Quantity" in orders_run.columns:
        orders_run["Qty_RTI"] = _orders_to_rti(orders_run)

    n_steps = max(1, int(stock_run["Step"].nunique())) if "Step" in stock_run.columns else 365

    # 1. Effectiveness (4)
    pool_bo_washed = float(bo_run[bo_run["Warehouse"] == "POOL_WASHED"]["Quantity"].sum())
    pool_bo_unwashed = float(bo_run[bo_run["Warehouse"] == "POOL_UNWASHED"]["Quantity"].sum())
    pro_bo_total = float(
        bo_run[bo_run["Warehouse"].astype(str).str.startswith("PRO_")]["Quantity"].sum()
    )
    total_bo_rti = float(pool_bo_washed + pool_bo_unwashed + pro_bo_total)

    daily_bo_all = bo_run.groupby("Step")["Quantity"].sum() if not bo_run.empty else pd.Series(dtype=float)
    total_bo_days = int((daily_bo_all > 0).sum())

    # 2. Efficiency (4)
    pool_whs = ["POOL_WASHED", "POOL_UNWASHED", "POOL_BUFFER"]
    daily_pool_total = (
        stock_run[stock_run["Warehouse"].isin(pool_whs)]
        .groupby("Step")["Quantity"]
        .sum()
    )
    daily_pool_unwashed = (
        stock_run[stock_run["Warehouse"] == "POOL_UNWASHED"]
        .groupby("Step")["Quantity"]
        .sum()
    )
    aligned_pool = pd.DataFrame(
        {"total": daily_pool_total, "unwashed": daily_pool_unwashed}
    ).fillna(0.0)

    mean_pool_total_stock = float(aligned_pool["total"].mean()) if not aligned_pool.empty else 0.0
    mean_pool_unwashed_stock = float(aligned_pool["unwashed"].mean()) if not aligned_pool.empty else 0.0
    pool_unwashed_share = (
        float((aligned_pool["unwashed"] / aligned_pool["total"].replace(0.0, np.nan)).mean())
        if not aligned_pool.empty
        else np.nan
    )

    daily_pro_empty = (
        stock_run[stock_run["Warehouse"].astype(str).str.startswith("PRO_")]
        .groupby("Step")["Quantity"]
        .sum()
    )
    mean_pro_empty_stock = float(daily_pro_empty.mean()) if not daily_pro_empty.empty else 0.0

    # 3. RTI Circularity (2)
    pro_to_rdc_flow = float(
        flows_run[
            (flows_run["Origin"].astype(str).str.startswith("PRO_"))
            & (flows_run["Destination"].astype(str) == "RDC")
        ]["Quantity"].sum()
    )
    rdc_to_pool_flow = float(
        flows_run[
            (flows_run["Origin"].astype(str) == "RDC")
            & (flows_run["Destination"].astype(str) == "POOL")
        ]["Quantity"].sum()
    )
    pool_to_pro_flow = float(
        flows_run[
            (flows_run["Origin"].astype(str) == "POOL")
            & (flows_run["Destination"].astype(str).str.startswith("PRO_"))
        ]["Quantity"].sum()
    )

    daily_sys_stock = stock_run.groupby("Step")["Quantity"].sum()
    mean_sys_stock = float(daily_sys_stock.mean()) if not daily_sys_stock.empty else 0.0

    rti_circulation_intensity = (
        float((pro_to_rdc_flow / mean_sys_stock) * (365.0 / n_steps))
        if mean_sys_stock > 0
        else np.nan
    )
    reverse_closure_ratio = (
        float(rdc_to_pool_flow / pool_to_pro_flow)
        if pool_to_pro_flow > 0
        else np.nan
    )

    return {
        "Run_File": os.path.basename(xlsx_path),
        "Total_Backorders_RTI": total_bo_rti,
        "POOL_Washed_Backorders_RTI": pool_bo_washed,
        "PRO_Backorders_RTI": pro_bo_total,
        "Total_Backorder_Days": total_bo_days,
        "Mean_POOL_Total_Stock_RTI": mean_pool_total_stock,
        "Mean_POOL_Unwashed_Stock_RTI": mean_pool_unwashed_stock,
        "POOL_Unwashed_Stock_Share": pool_unwashed_share,
        "Mean_PRO_Empty_Stock_RTI": mean_pro_empty_stock,
        "RTI_Circulation_Intensity": rti_circulation_intensity,
        "Reverse_Closure_Ratio": reverse_closure_ratio,
    }


def summarize_shared_kpis(
    per_run_df: pd.DataFrame, alpha: float = 0.05, target_rel_hw: float = 0.15
) -> pd.DataFrame:
    """Summarize Mean, SD, Median, IQR, 95% CI half-width, required N, and Shapiro-Wilk normality."""
    metric_cols = [c for c in SHARED_CORE_KPIS if c in per_run_df.columns]
    rows = []

    for col in metric_cols:
        x = pd.to_numeric(per_run_df[col], errors="coerce").dropna().to_numpy(dtype=float)
        n = len(x)
        mean = float(np.mean(x)) if n > 0 else np.nan
        sd = float(np.std(x, ddof=1)) if n > 1 else 0.0
        median = float(np.median(x)) if n > 0 else np.nan
        iqr = float(np.percentile(x, 75) - np.percentile(x, 25)) if n > 0 else np.nan

        t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df=max(1, n - 1)))
        hw = float(t_crit * (sd / np.sqrt(n))) if n > 0 else np.nan
        rel_hw_pct = (
            float(hw / abs(mean) * 100.0)
            if (n > 0 and not np.isnan(mean) and mean != 0 and not np.isnan(hw))
            else np.nan
        )
        sw_p = float(stats.shapiro(x).pvalue) if (n >= 3 and np.ptp(x) > 0) else np.nan
        is_normal = bool(sw_p > 0.05) if not np.isnan(sw_p) else False

        req_n = None
        if n > 0 and not np.isnan(mean) and mean != 0 and sd > 0:
            target_c = target_rel_hw * abs(mean)
            for n_try in range(5, 10005, 5):
                c_try = stats.t.ppf(1.0 - alpha / 2.0, df=n_try - 1) * (sd / np.sqrt(n_try))
                if c_try <= target_c:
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
            f"Est_N_for_{int(target_rel_hw * 100)}pct": req_n,
            "Shapiro_p": sw_p,
            "Normal_p>0.05": is_normal,
            "Preferred_Summary": "Mean+CI95" if is_normal else "Median+IQR",
        })

    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract and summarize the 10 shared core KPIs from sim_log_*.xlsx files."
    )
    parser.add_argument("--input-dir", type=str, default=".", help="Root directory to search logs")
    parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="Search only top-level directory instead of **/sim_log_*.xlsx",
    )
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Ignore existing per-run CSV and recompute all files",
    )
    args = parser.parse_args()

    start_all = time.perf_counter()
    work_dir = os.path.abspath(args.input_dir)
    recursive = not args.no_recursive
    print(f"[INFO] Working dir: {work_dir} (recursive={recursive})", flush=True)

    files = discover_log_files(work_dir, recursive=recursive)
    if not files:
        print(f"[ERROR] No sim_log_*.xlsx found under: {work_dir}", file=sys.stderr, flush=True)
        sys.exit(1)

    per_run_csv = os.path.join(work_dir, "shared_core_kpis_per_run.csv")
    summary_csv = os.path.join(work_dir, "shared_core_kpis_summary.csv")

    existing_df = pd.DataFrame()
    done_files = set()
    if (not args.no_resume) and os.path.exists(per_run_csv):
        try:
            existing_df = pd.read_csv(per_run_csv)
            if "Run_File" in existing_df.columns:
                done_files = set(existing_df["Run_File"].astype(str))
        except Exception as exc:
            print(f"[WARN] Failed to read existing {per_run_csv}, recomputing: {exc}", flush=True)
            existing_df = pd.DataFrame()
            done_files = set()

    total = len(files)
    print(f"[INFO] Found {total} log files ({len(done_files)} already completed).", flush=True)

    new_rows = []
    for idx, fpath in enumerate(files, start=1):
        fname = os.path.basename(fpath)
        if fname in done_files:
            print(f"[{idx}/{total}] Skip completed: {fname}", flush=True)
            continue

        t0 = time.perf_counter()
        print(f"[{idx}/{total}] Processing: {fname} ...", end=" ", flush=True)
        row = extract_shared_core_kpis(fpath)
        new_rows.append(row)

        combined_temp = pd.concat([existing_df, pd.DataFrame(new_rows)], ignore_index=True)
        combined_temp.to_csv(per_run_csv, index=False, encoding="utf-8-sig")

        dt = time.perf_counter() - t0
        elapsed = time.perf_counter() - start_all
        processed_now = max(1, len(new_rows))
        eta = (elapsed / processed_now) * max(0, total - idx)
        print(f"Done ({dt:.2f}s | elapsed {elapsed:.1f}s | ETA {eta:.1f}s)", flush=True)

    final_per_run = (
        pd.read_csv(per_run_csv) if os.path.exists(per_run_csv) else pd.DataFrame(new_rows)
    )
    if "Run_File" in final_per_run.columns:
        final_per_run = final_per_run.drop_duplicates(subset=["Run_File"], keep="last").reset_index(drop=True)
    if "Run" in final_per_run.columns:
        final_per_run["Run"] = range(1, len(final_per_run) + 1)
    else:
        final_per_run.insert(0, "Run", range(1, len(final_per_run) + 1))

    final_per_run.to_csv(per_run_csv, index=False, encoding="utf-8-sig")
    summary_df = summarize_shared_kpis(final_per_run)
    summary_df.to_csv(summary_csv, index=False, encoding="utf-8-sig")

    print(f"\n[SUCCESS] Completed {len(final_per_run)}/{total} runs in {time.perf_counter() - start_all:.2f}s.", flush=True)
    print(f"  - Per-run CSV: {per_run_csv}", flush=True)
    print(f"  - Summary CSV: {summary_csv}\n", flush=True)
    print(summary_df.to_string(index=False), flush=True)


if __name__ == "__main__":
    main()