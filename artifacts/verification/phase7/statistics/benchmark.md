# Phase 7-A synthetic benchmark

Measured (UTC): 2026-12-28T08:46:42.917262+00:00
Environment: Windows-10-10.0.26300-SP0 · logical CPUs 12

| Services | Rows | Analyze s | API avg/p95/max ms | DB/WAL B | RSS avg/max B | Anomaly/dup |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 3600 | 0.101 | 6.997 / 6.927 / 44.761 | 4096 / 2208352 | 105870336/117116928 | 0 / 0 |
| 10 | 7200 | 0.242 | 7.15 / 8.065 / 40.968 | 4096 / 3411392 | 115580928/123490304 | 0 / 0 |
| 30 | 21600 | 0.629 | 9.738 / 22.743 / 48.761 | 7589888 / 8165872 | 148936294/194191360 | 0 / 0 |

All rows are generated fixtures in temporary SQLite databases.
No production or Docker daemon data was used.
