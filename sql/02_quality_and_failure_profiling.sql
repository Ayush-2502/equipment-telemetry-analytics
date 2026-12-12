-- ============================================================================
-- 02_quality_and_failure_profiling.sql
-- Data Quality Reconciliation, Failure Profiling & Risk Decile SQL Queries
-- ============================================================================

-- Q1: Headline Telemetry & Failure Integrity Summary
SELECT
    COUNT(*) AS total_observations,
    COUNT(DISTINCT product_id) AS unique_machines,
    SUM(machine_failure) AS total_failures,
    ROUND(SUM(machine_failure) * 100.0 / COUNT(*), 2) AS failure_rate_pct,
    SUM(is_iqr_outlier_any) AS iqr_outlier_observations,
    ROUND(AVG(delta_temp_k), 2) AS avg_delta_temp_k,
    ROUND(AVG(power_watts), 1) AS avg_power_watts,
    ROUND(AVG(tool_wear_min), 1) AS avg_tool_wear_min
FROM vw_telemetry_full;

-- Q2: Data Integrity Audit on Failure Labels (Catching Inconsistent Flags)
SELECT
    flag_audit_status,
    COUNT(*) AS record_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS share_pct,
    SUM(machine_failure) AS flagged_failures,
    SUM(rnf) AS random_failure_flags
FROM vw_telemetry_full
GROUP BY flag_audit_status
ORDER BY record_count DESC;

-- Q3: Failure Rate & Mean Sensor Telemetry by Machine Quality Tier (L, M, H)
SELECT
    machine_type,
    quality_tier,
    COUNT(*) AS observations,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS fleet_share_pct,
    SUM(machine_failure) AS failures,
    ROUND(SUM(machine_failure) * 100.0 / COUNT(*), 2) AS failure_rate_pct,
    ROUND(AVG(torque_nm), 2) AS avg_torque_nm,
    ROUND(AVG(rotational_speed), 1) AS avg_rpm,
    ROUND(AVG(power_watts), 1) AS avg_power_watts,
    ROUND(AVG(tool_wear_min), 1) AS avg_tool_wear_min
FROM vw_telemetry_full
GROUP BY machine_type, quality_tier
ORDER BY failure_rate_pct DESC;

-- Q4: Failure Mode Breakdown & Mean Operating Conditions per Mode
WITH mode_unpivoted AS (
    SELECT 'HDF (Heat Dissipation)' AS failure_mode, delta_temp_k, rotational_speed, torque_nm, power_watts, tool_wear_min FROM vw_telemetry_full WHERE hdf = 1
    UNION ALL
    SELECT 'OSF (Overstrain)'       AS failure_mode, delta_temp_k, rotational_speed, torque_nm, power_watts, tool_wear_min FROM vw_telemetry_full WHERE osf = 1
    UNION ALL
    SELECT 'PWF (Power Failure)'    AS failure_mode, delta_temp_k, rotational_speed, torque_nm, power_watts, tool_wear_min FROM vw_telemetry_full WHERE pwf = 1
    UNION ALL
    SELECT 'TWF (Tool Wear)'        AS failure_mode, delta_temp_k, rotational_speed, torque_nm, power_watts, tool_wear_min FROM vw_telemetry_full WHERE twf = 1
    UNION ALL
    SELECT 'RNF (Random Flag)'      AS failure_mode, delta_temp_k, rotational_speed, torque_nm, power_watts, tool_wear_min FROM vw_telemetry_full WHERE rnf = 1
)
SELECT
    failure_mode,
    COUNT(*) AS occurrences,
    ROUND(AVG(delta_temp_k), 2) AS avg_delta_temp_k,
    ROUND(AVG(rotational_speed), 1) AS avg_rpm,
    ROUND(AVG(torque_nm), 2) AS avg_torque_nm,
    ROUND(AVG(power_watts), 1) AS avg_power_watts,
    ROUND(AVG(tool_wear_min), 1) AS avg_tool_wear_min
FROM mode_unpivoted
GROUP BY failure_mode
ORDER BY occurrences DESC;

-- Q5: Multi-Mode Co-Occurrence Combinations
SELECT
    CASE WHEN twf = 1 THEN 'TWF ' ELSE '' END ||
    CASE WHEN hdf = 1 THEN 'HDF ' ELSE '' END ||
    CASE WHEN pwf = 1 THEN 'PWF ' ELSE '' END ||
    CASE WHEN osf = 1 THEN 'OSF ' ELSE '' END AS deterministic_combo,
    deterministic_modes,
    COUNT(*) AS cases
FROM vw_telemetry_full
WHERE machine_failure = 1
GROUP BY deterministic_combo, deterministic_modes
ORDER BY cases DESC;

-- Q6: Tool Wear x Torque Overstrain Decile Risk Profile (NTILE(10) Window)
WITH binned AS (
    SELECT
        udi,
        machine_type,
        wear_torque_index,
        machine_failure,
        osf,
        NTILE(10) OVER (ORDER BY wear_torque_index ASC) AS stress_decile
    FROM vw_telemetry_full
)
SELECT
    stress_decile,
    COUNT(*) AS observations,
    ROUND(MIN(wear_torque_index), 1) AS min_stress_index,
    ROUND(MAX(wear_torque_index), 1) AS max_stress_index,
    SUM(machine_failure) AS failures,
    ROUND(SUM(machine_failure) * 100.0 / COUNT(*), 2) AS failure_rate_pct,
    SUM(osf) AS overstrain_failures
FROM binned
GROUP BY stress_decile
ORDER BY stress_decile;

-- Q7: Operating Envelope Breach Analysis (Empirical Thermal & Power Thresholds)
SELECT
    CASE
        WHEN delta_temp_k < 8.6 AND rotational_speed < 1380 THEN 'Thermal Dissipation Zone (dT<8.6K & RPM<1380)'
        WHEN power_watts < 3500 OR power_watts > 9000       THEN 'Power Out-of-Band (<3.5kW or >9.0kW)'
        WHEN wear_torque_index >= 11000                     THEN 'High Wear-Torque Zone (>=11,000 min*Nm)'
        ELSE 'Normal Operating Envelope'
    END AS operating_zone,
    COUNT(*) AS observations,
    SUM(machine_failure) AS failures,
    ROUND(SUM(machine_failure) * 100.0 / COUNT(*), 2) AS failure_rate_pct
FROM vw_telemetry_full
GROUP BY operating_zone
ORDER BY failure_rate_pct DESC;
