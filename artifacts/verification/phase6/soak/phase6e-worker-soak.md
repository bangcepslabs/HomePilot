# Phase 6-E 실제 Worker soak

- 실제 경과: 900.45초
- 실제 Worker/정책 evaluator/격리 loopback executor 경로 사용
- API 요청: 360, 실패: 0
- executor 호출: 2, 성공: 2, 실패: 0, UNKNOWN_OUTCOME: 0
- CPU avg/max: {'average': 7.868, 'maximum': 120.2}
- RSS avg/max bytes: {'average': 95009594, 'maximum': 99049472}
- SQLite DB/WAL delta bytes: 1945600/-894072
- 서비스 5/10/30 단계별 정책 요구 수는 기존 DB의 서비스당 단일 정책 제약으로 5/10/30으로 제한됨.
- 이 결과는 Windows Python 프로세스 자원 측정이며 Ubuntu/Docker 수치가 아님.
