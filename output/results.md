# Recorded offline evaluation

All packages start at PENDING and remain NOT_EXECUTED.

| Input | Class | Outcome | Severity | Score / 100 | Tools | Wall s | CPU s | Peak MiB |
|---|---|---|---|---:|---:|---:|---:|---:|
| pipeline | data_pipeline | incident | high | 70 | 5 | 0.02507 | 0.02458 | 84.3 |
| schema | schema_contract | incident | high | 70 | 5 | 0.00692 | 0.00684 | 84.3 |
| sql | sql_transformation | incident | high | 70 | 5 | 0.00609 | 0.00609 | 84.41 |
| gcp | gcp_service | incident | critical | 68 | 5 | 0.00576 | 0.00574 | 84.41 |
| auth | auth_connectivity | incident | critical | 70 | 5 | 0.00595 | 0.00576 | 84.42 |
| infra | infrastructure_config | incident | high | 70 | 5 | 0.00956 | 0.00921 | 84.42 |
| api | api_dependency | incident | critical | 68 | 5 | 0.00576 | 0.00576 | 84.42 |
| quality | data_quality | incident | high | 70 | 4 | 0.00537 | 0.00537 | 84.42 |
| code | application_code | incident | high | 70 | 5 | 0.00592 | 0.0057 | 84.44 |
| false_alarm | unknown | false_alarm | low | 60 | 1 | 0.00351 | 0.00351 | 84.44 |
| uncertain | unknown | uncertain | low | 25 | 1 | 0.00521 | 0.00395 | 84.48 |
| conflicting | unknown | incident | medium | 37 | 3 | 0.00815 | 0.00598 | 84.5 |
| platform | sql_transformation | incident | high | 70 | 5 | 0.00956 | 0.00745 | 84.55 |

## Totals

~~~json
{
  "duration_seconds": 0.10283,
  "process_cpu_seconds": 0.09594,
  "tool_call_count": 54,
  "model_invocations": 0,
  "prompt_tokens": 0,
  "completion_tokens": 0,
  "external_api_requests": 0,
  "investigations": 13,
  "peak_process_rss_mib": 84.55,
  "changes_applied": 0
}
~~~

CPU time and memory cover this process. Peak memory is a high-water mark across runs.
