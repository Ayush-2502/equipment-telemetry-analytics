-- ============================================================================
-- 01_telemetry_schema.sql
-- Normalized Telemetry Schema & Analytical Views (SQLite 3.x)
-- Dataset: UCI AI4I 2020 Predictive Maintenance (10,000 sensor observations)
-- ============================================================================

DROP VIEW IF EXISTS vw_telemetry_full;
DROP TABLE IF EXISTS fact_failure_flags;
DROP TABLE IF EXISTS fact_telemetry;
DROP TABLE IF EXISTS dim_machines;

CREATE TABLE dim_machines (
    product_id   TEXT PRIMARY KEY,
    machine_type TEXT NOT NULL CHECK (machine_type IN ('L', 'M', 'H')),
    quality_tier TEXT NOT NULL
);

CREATE TABLE fact_telemetry (
    udi                 INTEGER PRIMARY KEY,
    product_id          TEXT NOT NULL REFERENCES dim_machines(product_id),
    air_temp_k          REAL NOT NULL,
    process_temp_k      REAL NOT NULL,
    delta_temp_k        REAL NOT NULL,
    rotational_speed    INTEGER NOT NULL,
    torque_nm           REAL NOT NULL,
    power_watts         REAL NOT NULL,
    tool_wear_min       INTEGER NOT NULL,
    wear_torque_index   REAL NOT NULL,
    is_iqr_outlier_any  INTEGER NOT NULL
);

CREATE TABLE fact_failure_flags (
    udi                 INTEGER PRIMARY KEY REFERENCES fact_telemetry(udi),
    machine_failure     INTEGER NOT NULL,
    twf                 INTEGER NOT NULL,
    hdf                 INTEGER NOT NULL,
    pwf                 INTEGER NOT NULL,
    osf                 INTEGER NOT NULL,
    rnf                 INTEGER NOT NULL,
    deterministic_modes INTEGER NOT NULL,
    flag_audit_status   TEXT NOT NULL
);

CREATE INDEX idx_fact_tel_product ON fact_telemetry(product_id);
CREATE INDEX idx_fact_fail_flag   ON fact_failure_flags(machine_failure);

CREATE VIEW vw_telemetry_full AS
SELECT
    t.udi,
    t.product_id,
    m.machine_type,
    m.quality_tier,
    t.air_temp_k,
    t.process_temp_k,
    t.delta_temp_k,
    t.rotational_speed,
    t.torque_nm,
    t.power_watts,
    t.tool_wear_min,
    t.wear_torque_index,
    t.is_iqr_outlier_any,
    f.machine_failure,
    f.twf,
    f.hdf,
    f.pwf,
    f.osf,
    f.rnf,
    f.deterministic_modes,
    f.flag_audit_status
FROM fact_telemetry t
JOIN dim_machines       m ON t.product_id = m.product_id
JOIN fact_failure_flags f ON t.udi        = f.udi;
