# Phase 6-E focused Worker verification

- Duration: 60.28s (Windows local Python process, temporary SQLite, loopback fixture)
- Active scale: 5 isolated services and 5 policies; 1s sampling
- API requests/failures: 26/0
- API average/p95/p99/max: 4.366/14.634/30.574/30.574 ms
- Action rows: 1; final state: SUCCEEDED; verification: SUCCEEDED
- Executor calls/duplicates: 1/0; UNKNOWN_OUTCOME: 0
- Worker ERROR logger records: 0
- CPU average/max: 5.389%/99.9%
- RSS average/max: 91809423/92295168 bytes
- SQLite DB initial/final/delta: 4096/450560/446464 bytes
- SQLite WAL initial/final: 894072/0 bytes
- No Docker daemon, production service, or external notification channel was used.
- This short run is separate from the 900.45s soak and is not an Ubuntu/Docker measurement.
