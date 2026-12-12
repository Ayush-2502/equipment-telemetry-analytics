# Power BI Telemetry Model & DAX Measures

Import `dim_machines.csv`, `fact_telemetry.csv`, and `fact_failure_flags.csv` from `data/processed/` into Power BI Desktop:

## Relationships
- `dim_machines[product_id]` (`1`) → `fact_telemetry[product_id]` (`*`)
- `fact_telemetry[udi]` (`1`) → `fact_failure_flags[udi]` (`1`)

## Core DAX Measures
```dax
Total Observations = COUNTROWS ( fact_telemetry )

Total Failures =
CALCULATE (
    COUNTROWS ( fact_failure_flags ),
    fact_failure_flags[machine_failure] = 1
)

Failure Rate % = DIVIDE ( [Total Failures], [Total Observations], 0 )

IQR Outlier Count =
CALCULATE (
    COUNTROWS ( fact_telemetry ),
    fact_telemetry[is_iqr_outlier_any] = 1
)

Avg Mechanical Power (W) = AVERAGE ( fact_telemetry[power_watts] )

Avg Temp Differential (K) = AVERAGE ( fact_telemetry[delta_temp_k] )

Envelope Breach Failures =
CALCULATE (
    [Total Failures],
    FILTER (
        fact_telemetry,
        ( fact_telemetry[delta_temp_k] < 8.6 && fact_telemetry[rotational_speed] < 1380 )
            || fact_telemetry[power_watts] < 3500
            || fact_telemetry[power_watts] > 9000
            || fact_telemetry[wear_torque_index] >= 11000
    )
)
```
