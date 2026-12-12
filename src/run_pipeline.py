"""End-to-end Data Analytics pipeline: Data Quality Audit -> SQLite -> Statistical Tests -> EDA Visuals."""

from __future__ import annotations

import json
import math
import re
import sqlite3
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy import stats
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold

ROOT = Path(__file__).resolve().parent.parent
RAW_CSV = ROOT / "data" / "raw" / "ai4i2020.csv"
PROCESSED_DIR = ROOT / "data" / "processed"
SQL_OUT_DIR = PROCESSED_DIR / "sql_outputs"
SQL_DIR = ROOT / "sql"
FIG_DIR = ROOT / "reports" / "figures"
DASHBOARD_DIR = ROOT / "dashboard"
DB_PATH = ROOT / "data" / "telemetry_analytics.db"

QUALITY_LABELS = {
    "L": "Low (60% of fleet)",
    "M": "Medium (30% of fleet)",
    "H": "High (10% of fleet)",
}


def classify_flag_audit(row: pd.Series) -> str:
    det = int(row["twf"] + row["hdf"] + row["pwf"] + row["osf"])
    mf = int(row["machine_failure"])
    rnf = int(row["rnf"])
    if mf == 0 and rnf == 0 and det == 0:
        return "Valid Healthy"
    if mf == 0 and rnf == 1:
        return "Flag Anomaly: RNF=1 with Failure=0"
    if mf == 1 and det >= 1:
        return "Valid Multi-Mode Failure" if det > 1 else "Valid Single-Mode Failure"
    if mf == 1 and rnf == 1 and det == 0:
        return "Valid Random-Only Failure"
    return "Flag Anomaly: Failure=1 with All Mode Flags=0"


def build_and_audit(raw_csv: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = pd.read_csv(raw_csv)
    df = df.rename(
        columns={
            "UDI": "udi",
            "Product ID": "product_id",
            "Type": "machine_type",
            "Air temperature [K]": "air_temp_k",
            "Process temperature [K]": "process_temp_k",
            "Rotational speed [rpm]": "rotational_speed",
            "Torque [Nm]": "torque_nm",
            "Tool wear [min]": "tool_wear_min",
            "Machine failure": "machine_failure",
            "TWF": "twf",
            "HDF": "hdf",
            "PWF": "pwf",
            "OSF": "osf",
            "RNF": "rnf",
        }
    )

    df["quality_tier"] = df["machine_type"].map(QUALITY_LABELS)
    df["delta_temp_k"] = (df["process_temp_k"] - df["air_temp_k"]).round(2)
    df["power_watts"] = (df["torque_nm"] * df["rotational_speed"] * 2.0 * math.pi / 60.0).round(2)
    df["wear_torque_index"] = (df["tool_wear_min"] * df["torque_nm"]).round(2)
    df["deterministic_modes"] = df[["twf", "hdf", "pwf", "osf"]].sum(axis=1)
    df["flag_audit_status"] = df.apply(classify_flag_audit, axis=1)

    sensor_cols = [
        ("air_temp_k", "Air Temperature [K]"),
        ("process_temp_k", "Process Temperature [K]"),
        ("delta_temp_k", "Temp Differential dT [K]"),
        ("rotational_speed", "Rotational Speed [rpm]"),
        ("torque_nm", "Torque [Nm]"),
        ("power_watts", "Mechanical Power [W]"),
        ("tool_wear_min", "Tool Wear [min]"),
        ("wear_torque_index", "Wear x Torque Index [min*Nm]"),
    ]

    outlier_mask = pd.Series(False, index=df.index)
    audit_rows = []
    for col, label in sensor_cols:
        s = df[col]
        q1, q3 = float(s.quantile(0.25)), float(s.quantile(0.75))
        iqr = q3 - q1
        low_iqr, high_iqr = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        iqr_flags = (s < low_iqr) | (s > high_iqr)
        z_scores = (s - s.mean()) / s.std(ddof=1)
        z_flags = z_scores.abs() > 3.0

        # Track IQR outliers on core raw sensors
        if col in {"air_temp_k", "process_temp_k", "rotational_speed", "torque_nm", "tool_wear_min"}:
            outlier_mask = outlier_mask | iqr_flags

        iqr_failure_rate = float(df.loc[iqr_flags, "machine_failure"].mean() * 100.0) if iqr_flags.sum() > 0 else 0.0
        audit_rows.append(
            {
                "feature": col,
                "label": label,
                "null_count": int(s.isnull().sum()),
                "min": round(float(s.min()), 2),
                "median": round(float(s.median()), 2),
                "mean": round(float(s.mean()), 2),
                "max": round(float(s.max()), 2),
                "iqr_low_bound": round(low_iqr, 2),
                "iqr_high_bound": round(high_iqr, 2),
                "iqr_outliers": int(iqr_flags.sum()),
                "zscore_outliers_gt3": int(z_flags.sum()),
                "iqr_outlier_failure_rate_pct": round(iqr_failure_rate, 2),
            }
        )

    df["is_iqr_outlier_any"] = outlier_mask.astype(int)
    audit_df = pd.DataFrame(audit_rows)
    return df, audit_df


def load_sqlite(df: pd.DataFrame, db_path: Path) -> sqlite3.Connection:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    conn.executescript((SQL_DIR / "01_telemetry_schema.sql").read_text(encoding="utf-8"))

    dim_machines = df[["product_id", "machine_type", "quality_tier"]].drop_duplicates(subset=["product_id"])
    fact_telemetry = df[
        [
            "udi",
            "product_id",
            "air_temp_k",
            "process_temp_k",
            "delta_temp_k",
            "rotational_speed",
            "torque_nm",
            "power_watts",
            "tool_wear_min",
            "wear_torque_index",
            "is_iqr_outlier_any",
        ]
    ]
    fact_failure_flags = df[
        [
            "udi",
            "machine_failure",
            "twf",
            "hdf",
            "pwf",
            "osf",
            "rnf",
            "deterministic_modes",
            "flag_audit_status",
        ]
    ]

    dim_machines.to_csv(PROCESSED_DIR / "dim_machines.csv", index=False)
    fact_telemetry.to_csv(PROCESSED_DIR / "fact_telemetry.csv", index=False)
    fact_failure_flags.to_csv(PROCESSED_DIR / "fact_failure_flags.csv", index=False)

    dim_machines.to_sql("dim_machines", conn, if_exists="append", index=False)
    fact_telemetry.to_sql("fact_telemetry", conn, if_exists="append", index=False)
    fact_failure_flags.to_sql("fact_failure_flags", conn, if_exists="append", index=False)
    conn.commit()
    return conn


def split_named_queries(sql_text: str) -> list[tuple[str, str]]:
    pattern = re.compile(r"^--\s*(Q\d+):\s*(.+)$", re.MULTILINE)
    matches = list(pattern.finditer(sql_text))
    results = []
    for idx, match in enumerate(matches):
        qid = match.group(1)
        title = match.group(2).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(sql_text)
        stmt = sql_text[start:end].strip().rstrip(";")
        slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:48]
        results.append((f"{qid}_{slug}", stmt))
    return results


def run_sql_pack(conn: sqlite3.Connection) -> dict[str, pd.DataFrame]:
    SQL_OUT_DIR.mkdir(parents=True, exist_ok=True)
    outputs = {}
    text = (SQL_DIR / "02_quality_and_failure_profiling.sql").read_text(encoding="utf-8")
    for name, stmt in split_named_queries(text):
        res = pd.read_sql_query(stmt, conn)
        res.to_csv(SQL_OUT_DIR / f"{name}.csv", index=False)
        outputs[name] = res
    return outputs


def run_statistical_tests(df: pd.DataFrame) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    features = [
        ("air_temp_k", "Air Temperature [K]"),
        ("process_temp_k", "Process Temperature [K]"),
        ("delta_temp_k", "Temp Differential dT [K]"),
        ("rotational_speed", "Rotational Speed [rpm]"),
        ("torque_nm", "Torque [Nm]"),
        ("power_watts", "Mechanical Power [W]"),
        ("tool_wear_min", "Tool Wear [min]"),
        ("wear_torque_index", "Wear x Torque Index"),
    ]

    healthy = df[df["machine_failure"] == 0]
    failed = df[df["machine_failure"] == 1]

    mw_rows = []
    for col, label in features:
        u_stat, p_val = stats.mannwhitneyu(failed[col], healthy[col], alternative="two-sided")
        # Rank-biserial correlation: r = 2*U/(n1*n2) - 1
        r_rb = (2.0 * u_stat) / (len(failed) * len(healthy)) - 1.0
        rho, sp_p = stats.spearmanr(df[col], df["machine_failure"])
        mw_rows.append(
            {
                "feature": col,
                "label": label,
                "healthy_median": round(float(healthy[col].median()), 2),
                "failed_median": round(float(failed[col].median()), 2),
                "median_diff": round(float(failed[col].median() - healthy[col].median()), 2),
                "mann_whitney_u": round(float(u_stat), 1),
                "mann_whitney_p": float(p_val),
                "significant_alpha_0_01": bool(p_val < 0.01),
                "rank_biserial_effect": round(float(r_rb), 4),
                "spearman_rho_failure": round(float(rho), 4),
            }
        )
    mw_df = pd.DataFrame(mw_rows)
    mw_df.to_csv(PROCESSED_DIR / "mann_whitney_hypothesis_tests.csv", index=False)

    # Chi-Square test: Machine Quality Tier (L, M, H) vs Failure
    ct = pd.crosstab(df["machine_type"], df["machine_failure"])
    chi2, chi_p, dof, _ = stats.chi2_contingency(ct)
    n_total = ct.to_numpy().sum()
    cramers_v = math.sqrt(chi2 / (n_total * (min(ct.shape) - 1)))

    # 5-fold Stratified CV Random Forest for non-linear risk driver ranking
    model_cols = [
        "air_temp_k",
        "process_temp_k",
        "delta_temp_k",
        "rotational_speed",
        "torque_nm",
        "power_watts",
        "tool_wear_min",
        "wear_torque_index",
    ]
    X = pd.get_dummies(df[model_cols + ["machine_type"]], columns=["machine_type"], drop_first=False)
    y = df["machine_failure"].values

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    rocs, prs = [], []
    importances = np.zeros(X.shape[1])
    for tr_idx, va_idx in skf.split(X, y):
        clf = RandomForestClassifier(
            n_estimators=200,
            max_depth=10,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )
        clf.fit(X.iloc[tr_idx], y[tr_idx])
        probs = clf.predict_proba(X.iloc[va_idx])[:, 1]
        rocs.append(roc_auc_score(y[va_idx], probs))
        prs.append(average_precision_score(y[va_idx], probs))
        importances += clf.feature_importances_ / 5.0

    imp_df = (
        pd.DataFrame({"feature": X.columns, "importance_pct": np.round(importances * 100.0, 2)})
        .sort_values("importance_pct", ascending=False)
        .reset_index(drop=True)
    )
    imp_df.to_csv(PROCESSED_DIR / "risk_driver_importance.csv", index=False)

    summary_stats = {
        "chi_square_type_vs_failure": {
            "chi2": round(float(chi2), 4),
            "p_value": round(float(chi_p), 6),
            "dof": int(dof),
            "cramers_v": round(float(cramers_v), 4),
            "significant_0_05": bool(chi_p < 0.05),
        },
        "rf_cv_diagnostics": {
            "cv_roc_auc_mean": round(float(np.mean(rocs)), 4),
            "cv_pr_auc_mean": round(float(np.mean(prs)), 4),
        },
    }
    return mw_df, summary_stats, imp_df


def generate_figures(
    df: pd.DataFrame,
    outputs: dict[str, pd.DataFrame],
    imp_df: pd.DataFrame,
) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", context="notebook")
    plt.rcParams["font.family"] = "DejaVu Sans"

    # 1. Sensor Distributions: Healthy vs Failed (2x2)
    plot_df = df.copy()
    plot_df["Status"] = np.where(plot_df["machine_failure"] == 1, "Failed (n=339)", "Healthy (n=9,661)")
    panels = [
        ("torque_nm", "Torque [Nm]"),
        ("rotational_speed", "Rotational Speed [rpm]"),
        ("delta_temp_k", "Temp Differential dT [K]"),
        ("tool_wear_min", "Tool Wear [min]"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(11.2, 7.2), dpi=300)
    palette = {"Healthy (n=9,661)": "#1E3A8A", "Failed (n=339)": "#DC2626"}
    for ax, (col, title) in zip(axes.flat, panels):
        sns.boxplot(
            data=plot_df,
            x="Status",
            y=col,
            hue="Status",
            palette=palette,
            legend=False,
            width=0.48,
            fliersize=2.5,
            ax=ax,
        )
        ax.set_title(title, fontsize=11.5, fontweight="bold")
        ax.set_xlabel("")
        ax.set_ylabel(title, fontsize=9.5)
    fig.suptitle("Telemetry Distribution Shift: Healthy vs. Failed Equipment (Mann-Whitney p < 0.001 on Core Stressors)", fontsize=12.5, fontweight="bold", y=0.99)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "01_sensor_distributions_and_outliers.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # 2. Failure Modes & Machine Quality Tiers
    q4_key = next(k for k in outputs if k.startswith("Q4_"))
    q3_key = next(k for k in outputs if k.startswith("Q3_"))
    df_modes = outputs[q4_key].sort_values("occurrences", ascending=True)
    df_tiers = outputs[q3_key].copy()

    fig, (ax_l, ax_r) = plt.subplots(1, 2, figsize=(12.2, 4.8), dpi=300)
    mode_colors = ["#64748B" if "RNF" in m else "#1E3A8A" for m in df_modes["failure_mode"]]
    bars_m = ax_l.barh(df_modes["failure_mode"], df_modes["occurrences"], color=mode_colors, height=0.55)
    ax_l.set_title("Failure Mode Occurrences (incl. Overlaps)", fontsize=11, fontweight="bold")
    ax_l.set_xlabel("Flagged Event Count", fontsize=9.5)
    ax_l.set_xlim(0, df_modes["occurrences"].max() * 1.25)
    for b, cnt in zip(bars_m, df_modes["occurrences"]):
        ax_l.text(cnt + 2.5, b.get_y() + b.get_height() / 2, f"{int(cnt)}", va="center", fontsize=9.5, fontweight="bold")

    tier_colors = ["#DC2626", "#F59E0B", "#059669"]
    bars_t = ax_r.bar(df_tiers["machine_type"], df_tiers["failure_rate_pct"], color=tier_colors, width=0.5)
    ax_r.set_title("Failure Rate (%) by Quality Tier (Chi² p=0.001)", fontsize=11, fontweight="bold")
    ax_r.set_xlabel("Quality Tier (L=Low, M=Medium, H=High)", fontsize=9.5)
    ax_r.set_ylabel("Failure Rate (%)", fontsize=9.5)
    ax_r.set_ylim(0, df_tiers["failure_rate_pct"].max() * 1.32)
    for b, r, obs in zip(bars_t, df_tiers["failure_rate_pct"], df_tiers["observations"]):
        ax_r.text(b.get_x() + b.get_width() / 2, r + 0.12, f"{r:.2f}%\n(n={obs:,})", ha="center", va="bottom", fontsize=9, fontweight="bold")

    fig.suptitle("Failure Mode Composition & Quality-Tier Risk Stratification", fontsize=12.5, fontweight="bold", y=1.02)
    plt.tight_layout(w_pad=2.5)
    fig.savefig(FIG_DIR / "02_failure_modes_and_quality_tiers.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # 3. Operating Envelope Thresholds (Power vs Speed/Torque & Thermal Dissipation Zone)
    healthy_pts = df[df["machine_failure"] == 0]
    pwf_pts = df[df["pwf"] == 1]
    hdf_pts = df[df["hdf"] == 1]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.0, 5.0), dpi=300)
    ax1.scatter(healthy_pts["rotational_speed"], healthy_pts["torque_nm"], s=8, alpha=0.22, color="#94A3B8", label="Healthy")
    ax1.scatter(pwf_pts["rotational_speed"], pwf_pts["torque_nm"], s=24, alpha=0.88, color="#DC2626", label="Power Failure (PWF, n=95)")
    rpm_grid = np.linspace(1150, 2900, 300)
    ax1.plot(rpm_grid, 3500.0 / (rpm_grid * 2 * np.pi / 60.0), "--", color="#1E3A8A", linewidth=1.6, label="3,500 W Lower Bound")
    ax1.plot(rpm_grid, 9000.0 / (rpm_grid * 2 * np.pi / 60.0), "--", color="#D97706", linewidth=1.6, label="9,000 W Upper Bound")
    ax1.set_ylim(0, 82)
    ax1.set_title("Mechanical Power Envelope (Torque vs. RPM)", fontsize=11, fontweight="bold")
    ax1.set_xlabel("Rotational Speed [rpm]", fontsize=9.5)
    ax1.set_ylabel("Torque [Nm]", fontsize=9.5)
    ax1.legend(loc="upper right", fontsize=8, frameon=True)

    ax2.scatter(healthy_pts["rotational_speed"], healthy_pts["delta_temp_k"], s=8, alpha=0.22, color="#94A3B8", label="Healthy")
    ax2.scatter(hdf_pts["rotational_speed"], hdf_pts["delta_temp_k"], s=24, alpha=0.88, color="#DC2626", label="Heat Dissipation Failure (HDF, n=115)")
    ax2.axvline(1380, linestyle="--", color="#1E3A8A", linewidth=1.6, label="RPM = 1,380 Threshold")
    ax2.axhline(8.6, linestyle="--", color="#D97706", linewidth=1.6, label="dT = 8.6 K Threshold")
    ax2.set_title("Thermal Dissipation Zone (dT [K] vs. RPM)", fontsize=11, fontweight="bold")
    ax2.set_xlabel("Rotational Speed [rpm]", fontsize=9.5)
    ax2.set_ylabel("Process - Air Temp dT [K]", fontsize=9.5)
    ax2.legend(loc="lower right", fontsize=8, frameon=True)

    fig.suptitle("Empirical Operating Envelopes Explaining Power (PWF) & Heat Dissipation (HDF) Failures", fontsize=12.5, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "03_operating_envelope_thresholds.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # 4. Spearman Correlation Heatmap & Driver Importance
    corr_cols = [
        "delta_temp_k",
        "rotational_speed",
        "torque_nm",
        "power_watts",
        "tool_wear_min",
        "wear_torque_index",
        "machine_failure",
    ]
    corr_labels = ["dT [K]", "RPM", "Torque", "Power [W]", "Tool Wear", "Wear*Torque", "Failure"]
    corr_mat = df[corr_cols].corr(method="spearman")
    corr_mat.index = corr_labels
    corr_mat.columns = corr_labels

    top_imp = imp_df.head(8).sort_values("importance_pct", ascending=True)

    fig, (ax_c, ax_i) = plt.subplots(1, 2, figsize=(12.2, 5.0), dpi=300, gridspec_kw={"width_ratios": [1.15, 1.0]})
    sns.heatmap(corr_mat, annot=True, fmt=".2f", cmap="RdBu_r", center=0, vmin=-1, vmax=1, linewidths=0.5, ax=ax_c)
    ax_c.set_title("Spearman Rank Correlation Matrix", fontsize=11, fontweight="bold")

    bars_i = ax_i.barh(top_imp["feature"], top_imp["importance_pct"], color="#1E3A8A", height=0.55)
    ax_i.set_title("Top Telemetry Failure Drivers (5-Fold Balanced RF)", fontsize=11, fontweight="bold")
    ax_i.set_xlabel("Relative Feature Importance (%)", fontsize=9.5)
    ax_i.set_xlim(0, top_imp["importance_pct"].max() * 1.25)
    for b, val in zip(bars_i, top_imp["importance_pct"]):
        ax_i.text(val + 0.4, b.get_y() + b.get_height() / 2, f"{val:.1f}%", va="center", fontsize=8.5, fontweight="bold")

    fig.suptitle("Statistical Telemetry Correlations & Non-Linear Failure Driver Ranking", fontsize=12.5, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "04_correlation_and_driver_importance.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def export_dashboard_payload(
    df: pd.DataFrame,
    audit_df: pd.DataFrame,
    mw_df: pd.DataFrame,
    summary_stats: dict,
    outputs: dict[str, pd.DataFrame],
    imp_df: pd.DataFrame,
) -> None:
    DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)
    # Build compact cube grouped by machine_type x machine_failure x operating_zone for live UI filters
    def zone_fn(r: pd.Series) -> str:
        if r["delta_temp_k"] < 8.6 and r["rotational_speed"] < 1380:
            return "Thermal Risk (dT<8.6 & RPM<1380)"
        if r["power_watts"] < 3500 or r["power_watts"] > 9000:
            return "Power Out-of-Band (<3.5kW or >9kW)"
        if r["wear_torque_index"] >= 11000:
            return "High Wear-Torque (>=11,000)"
        return "Normal Envelope"

    df_dash = df.copy()
    df_dash["operating_zone"] = df_dash.apply(zone_fn, axis=1)

    cube = (
        df_dash.groupby(["machine_type", "machine_failure", "operating_zone", "flag_audit_status"], as_index=False)
        .agg(
            observations=("udi", "count"),
            iqr_outliers=("is_iqr_outlier_any", "sum"),
            twf=("twf", "sum"),
            hdf=("hdf", "sum"),
            pwf=("pwf", "sum"),
            osf=("osf", "sum"),
            rnf=("rnf", "sum"),
            sum_torque=("torque_nm", "sum"),
            sum_rpm=("rotational_speed", "sum"),
            sum_power=("power_watts", "sum"),
            sum_delta_t=("delta_temp_k", "sum"),
            sum_wear=("tool_wear_min", "sum"),
        )
    )
    for c in ["sum_torque", "sum_power", "sum_delta_t"]:
        cube[c] = cube[c].round(2)

    q6_key = next(k for k in outputs if k.startswith("Q6_"))
    payload = {
        "cube": cube.to_dict(orient="records"),
        "audit": audit_df.to_dict(orient="records"),
        "mann_whitney": mw_df.to_dict(orient="records"),
        "stress_deciles": outputs[q6_key].to_dict(orient="records"),
        "driver_importance": imp_df.head(8).to_dict(orient="records"),
        "summary_stats": summary_stats,
    }
    (DASHBOARD_DIR / "telemetry_data.json").write_text(json.dumps(payload), encoding="utf-8")


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    df, audit_df = build_and_audit(RAW_CSV)
    audit_df.to_csv(PROCESSED_DIR / "data_quality_audit.csv", index=False)

    conn = load_sqlite(df, DB_PATH)
    outputs = run_sql_pack(conn)
    conn.close()

    mw_df, summary_stats, imp_df = run_statistical_tests(df)
    generate_figures(df, outputs, imp_df)
    export_dashboard_payload(df, audit_df, mw_df, summary_stats, outputs, imp_df)

    print("=== DATA QUALITY AUDIT ===")
    print(audit_df.to_string(index=False))
    print("\n=== SQL QUERY OUTPUTS ===")
    for k, v in outputs.items():
        print(f"\n--- {k} ---")
        print(v.to_string(index=False))
    print("\n=== MANN-WHITNEY U TESTS ===")
    print(mw_df.to_string(index=False))
    print("\n=== SUMMARY STATS & RF DIAGNOSTICS ===")
    print(json.dumps(summary_stats, indent=2))
    print("\n=== TOP RISK DRIVERS ===")
    print(imp_df.to_string(index=False))


if __name__ == "__main__":
    main()
