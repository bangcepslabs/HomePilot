# Phase 7-B synthetic AI queue benchmark

Measured UTC: 2026-12-28T11:35:48.296053+00:00
Synthetic rows in isolated temporary SQLite. No production data or external AI call.
CPU/RSS are process snapshots, not HomePilot-only resource attribution.

| Services | Input bytes | Build avg/p95 ms | Rule avg ms | Mock avg ms | Queue ms | API avg/p95/max ms | DB/WAL bytes | Duplicate jobs | Errors |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | 2402 | 1.515/2.669 | 0.196 | 0.164 | 7.71 | 7.55/8.451/49.556 | 4096/1182472 | 1 | 0 |
| 10 | 4552 | 1.511/2.075 | 0.172 | 0.139 | 7.159 | 8.385/28.02/41.61 | 4096/1215432 | 1 | 0 |
| 30 | 13192 | 2.859/3.712 | 0.213 | 0.167 | 6.329 | 9.135/21.893/96.093 | 4096/1260752 | 1 | 0 |
