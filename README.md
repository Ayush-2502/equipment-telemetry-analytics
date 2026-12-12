# Industrial Equipment Telemetry, Data Quality & Statistical Failure Analytics

An end-to-end **Data Analytics & Statistical Profiling** project analyzing **10,000 industrial sensor observations** (UCI AI4I 2020 Predictive Maintenance dataset) to automate **data quality & IQR/Z-score outlier auditing**, execute **SQL operational threshold profiling**, run **non-parametric hypothesis testing (`SciPy`)**, and identify physical failure signatures.

> **Built by:** Ayush Bapusaheb Jawale — B.Tech AI & Data Science (DSY), Sanjivani University  
> **Live Interactive Telemetry Explorer:** https://ayush-2502.github.io/equipment-telemetry-analytics/  
> **Core Stack:** Python (Pandas, NumPy, SciPy, scikit-learn, Matplotlib, Seaborn) • SQL (SQLite Normalized Schema, Window Functions `NTILE(10)`) • Power BI DAX Spec

---

## 1. Objective
Inspired by predictive maintenance problem statements, this project focuses strictly on **data engineering hygiene, SQL telemetry profiling, statistical validation, and root-cause diagnostics**:
1. Audit raw sensor logs for missing values, IQR / Z-score anomalies, and failure-label inconsistencies.
2. Engineer domain-grounded physical telemetry metrics (`delta_temp_k`, `power_watts`, `wear_torque_index`).
3. Validate statistically whether failed equipment differs significantly across sensor distributions (`Mann-Whitney U`) and machine quality tiers (`Chi-Square`).
4. Derive clear, SQL-executable operating envelope thresholds that capture failures early.

---

## 2. Key Quantified Findings

### A. Data Integrity & Outlier Audit (`data/processed/data_quality_audit.csv`)
- **Label Integrity Anomalies Caught (`SQL Q2`):**
  - **18 records** flagged Random Failure (`RNF = 1`) while `Machine failure = 0`.
  - **9 records** flagged `Machine failure = 1` with **0 deterministic mode flags** (`TWF`, `HDF`, `PWF`, `OSF` all `0`, including `8` records with all 5 mode flags `= 0`).
  - **23 multi-mode failures** triggered 2–3 simultaneous failure flags (e.g., `11` overlapping `PWF + OSF` failures).
- **Sensor IQR Outliers (`1.5 × IQR`) Concentrate Failures:**
  - **Mechanical Power (`60` IQR outliers, `30` `|Z| > 3`):** **100.00% failure rate**.
  - **Wear × Torque Index (`20` IQR outliers, `19` `|Z| > 3`):** **100.00% failure rate**.
  - **Torque (`69` IQR outliers, `25` `|Z| > 3`):** **89.86% failure rate** (vs. `3.39%` baseline across 10,000 runs).

### B. Statistical Hypothesis Testing (`SciPy`)
- **Mann-Whitney U Tests (Healthy `n=9,661` vs. Failed `n=339`, non-parametric due to skewed RPM/Torque):**
  - **Torque:** Healthy median `39.90 Nm` vs. Failed median **`53.70 Nm`** (`+13.80 Nm`, $p = 2.26 \times 10^{-64}$, rank-biserial $r = 0.5405$).
  - **Rotational Speed:** Healthy median `1,507 rpm` vs. Failed median **`1,365 rpm`** (`-142 rpm`, $p = 9.71 \times 10^{-63}$, $r = -0.5334$).
  - **Mechanical Power:** Healthy median `6,243.05 W` vs. Failed median **`7,611.43 W`** (`+1,368.38 W`, $p = 1.66 \times 10^{-53}$).
  - **Tool Wear:** Healthy median `107.00 min` vs. Failed median **`165.00 min`** (`+58.00 min`, $p = 2.92 \times 10^{-24}$).
  - **Temp Differential ($\Delta T$):** Healthy median `9.80 K` vs. Failed median **`9.30 K`** (`-0.50 K`, $p = 3.09 \times 10^{-24}$).
- **Chi-Square Test (`Machine Quality Tier` vs. `Failure Rate`):**
  - **Low (`L`, `6,000` runs):** **3.92%** failure rate (`235` failures)
  - **Medium (`M`, `2,997` runs):** **2.77%** (`83` failures)
  - **High (`H`, `1,003` runs):** **2.09%** (`21` failures)
  - $\chi^2 = 13.7517$, $df = 2$, **$p = 0.001032$** — Low-tier equipment fails at **1.88×** the rate of High-tier equipment.

### C. SQL Operating Envelope Rules Capture 81.4% of Failures (`SQL Q7`)
| Operating Zone (SQL Rule) | Observations | Failures | Failure Rate |
| :--- | ---: | ---: | ---: |
| **Thermal Dissipation Zone** ($\Delta T < 8.6\text{ K}$ & $\text{RPM} < 1,380$) | 103 | 103 | **100.00%** |
| **Power Out-of-Band** ($< 3,500\text{ W}$ or $> 9,000\text{ W}$) | 92 | 92 | **100.00%** |
| **High Wear-Torque Zone** ($\text{Wear} \times \text{Torque} \ge 11,000\text{ min}\cdot\text{Nm}$) | 104 | 81 | **77.88%** |
| **Normal Operating Envelope** (`97.01%` of runs) | 9,701 | 63 | **0.65%** |

- Just **299 observations (`2.99%` of total runtime)** crossing those three SQL thresholds account for **276 of all 339 failures (`81.42%`)**.
- **Top Stress Decile (`NTILE(10)` `Q6`):** Decile 10 (`8,282 – 16,497 min·Nm`) suffers a **15.40% failure rate** (`154` failures, including all `98` Overstrain `OSF` failures), compared to `1.10%–3.20%` across Deciles 1–9.
- **5-Fold Balanced Random Forest Risk Attribution:** Achieved **0.9818 mean ROC-AUC** and **0.8921 mean PR-AUC**, ranking `rotational_speed` (`20.76%`), `torque_nm` (`19.58%`), `power_watts` (`16.92%`), and `tool_wear_min` (`13.74%`) as top non-linear failure drivers.

---

## 3. Statistical & Diagnostic Visualizations

### Healthy vs. Failed Telemetry Distributions
![Sensor Distributions](reports/figures/01_sensor_distributions_and_outliers.png)

### Failure Mode Composition & Quality-Tier Risk
![Failure Modes and Quality Tiers](reports/figures/02_failure_modes_and_quality_tiers.png)

### Empirical Operating Envelopes (PWF & HDF Boundaries)
![Operating Envelope Thresholds](reports/figures/03_operating_envelope_thresholds.png)

### Spearman Correlations & Risk-Driver Importance
![Correlation and Driver Importance](reports/figures/04_correlation_and_driver_importance.png)

---

## 4. Repository Structure

```text
equipment-telemetry-analytics/
├── data/
│   ├── raw/ai4i2020.csv                    # Official UCI AI4I 2020 dataset (10,000 rows, 14 columns)
│   └── processed/                          # Normalized CSVs, IQR audit, Mann-Whitney CSV & SQL exports
├── sql/
│   ├── 01_telemetry_schema.sql             # 3-table schema (dim_machines, fact_telemetry, fact_failure_flags)
│   └── 02_quality_and_failure_profiling.sql # 7 analytical SQL queries (audit, UNION ALL modes, NTILE(10), rules)
├── src/
│   ├── run_pipeline.py                     # Audit -> SQLite -> SQL pack -> SciPy tests -> RF -> 4 charts
│   └── build_dashboard.py                  # Builds self-contained HTML Telemetry Explorer
├── reports/figures/                        # 300 DPI statistical figures
├── dashboard/
│   └── index.html                          # Live interactive Telemetry & Data Quality Explorer
└── powerbi/
    └── telemetry_powerbi_dax.md            # Power BI relationships & telemetry DAX measures
```

---

## 5. Run Locally

```bash
pip install -r requirements.txt
python src/run_pipeline.py
python src/build_dashboard.py
```
