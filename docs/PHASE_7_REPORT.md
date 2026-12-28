# Phase 7-A 결과 보고서

## 범위

통계 기반 이상 징후, 자원 추세, 반복 장애/복구 통계와 관리자 전용 분석 화면을 구현했습니다. 기존 collector와 집계 데이터만 읽습니다. Health 상태, Incident, Notification, Recovery 정책 또는 Executor를 변경하지 않습니다. Phase 7-B AI와 Phase 7-C는 시작하지 않았습니다.

## 구현

- `analysis_loop`가 기본 60초 주기로 동작하며 분석 작업은 API 요청 경로와 분리했습니다. 실패 시 예외 메시지 대신 예외 유형을 저장합니다.
- 1시간/24시간 robust MAD 기준선을 사용하고 평가 표본은 기준선에서 제외합니다. 기본 최소 표본은 30개이며 MAD=0은 점수화하지 않습니다.
- 호스트 원본, 서비스 응답시간, 사용 가능한 Docker CPU/메모리를 출처와 scope별로 분리합니다. 호스트 장기 추세는 7일 이하는 기존 `5m`, 그보다 긴 기간은 `1h` 집계에서 COMPLETE bucket만 읽습니다.
- 이상 이벤트는 중복 키로 갱신하고, 신선한 정상 관측으로 확인된 경우에만 해결합니다. trend는 대상/metric/source/scope별 최신 결과를 갱신해 반복 주기마다 새 행을 만들지 않습니다.
- 장애 해결 수는 실제 RESOLVED와 `resolved_at`으로 계산합니다. 검증된 복구와 executor 실행 성공은 따로 집계합니다. 동시 사건은 시간적 공존으로 표시하고 원인으로 단정하지 않습니다.
- 관리자 전용 `/api/v1/analysis/{status,runs,anomalies,trends,incidents,correlations}`와 지연 로딩 분석 화면을 추가했습니다.
- Alembic 단일 head는 `4a7c9d2e1f30`입니다. 결과 보관기간은 `HOMEPILOT_ANALYSIS_RETENTION_DAYS`로 설정하고 만료 정리는 실행당 최대 500행입니다.

## 합성 규모 및 성능

Windows 개발 PC의 임시 SQLite에 합성 서비스 관측만 넣었습니다. 서비스 5/10/30개 각각 30일 시간별 row를 만들고 24시간/7일/30일 분석 창을 측정했습니다. 실제 서버나 Docker 관측은 아닙니다.

| 서비스 | 관측 행 | 분석 시간 (24h / 7d / 30d) | API 평균 / p95 / 최대 | 프로세스 CPU 평균 / 최대 | RSS 평균 / 최대 | DB / WAL bytes | 중복 / 오류 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | 3,600 | 0.024 / 0.017 / 0.060초 | 6.997 / 6.927 / 44.761ms | 128.93 / 198.90% | 105,870,336 / 117,116,928 | 4,096 / 2,208,352 | 0 / 0 |
| 10 | 7,200 | 0.026 / 0.041 / 0.175초 | 7.150 / 8.065 / 40.968ms | 136.70 / 215.00% | 115,580,928 / 123,490,304 | 4,096 / 3,411,392 | 0 / 0 |
| 30 | 21,600 | 0.043 / 0.128 / 0.458초 | 9.738 / 22.743 / 48.761ms | 112.01 / 172.00% | 148,936,294 / 194,191,360 | 7,589,888 / 8,165,872 | 0 / 0 |

CPU는 benchmark/test 전체 프로세스의 Windows multi-core utilization이라 100%를 넘을 수 있고 HomePilot 단독 자원 사용량으로 해석하지 않습니다. RSS도 같은 프로세스 전체입니다. DB/WAL은 checkpoint 전 각각 측정했습니다. 근거 파일은 `artifacts/verification/phase7/statistics/benchmark.json`과 `benchmark.md`, 실행 스크립트는 `scripts/phase7_benchmark.py`입니다.

서비스 원본 이력 기본 보관기간은 7일입니다. 따라서 30일 서비스 추세 측정은 합성 성능만 확인했습니다. 운영 30일 추세를 제공하려면 보관기간을 늘리고 실제 저장 증가량을 확인해야 합니다.

## 검증

- Backend 전체 pytest: 128 passed. 분석/API/migration 표적 테스트: 23 passed.
- Ruff, compileall, Alembic migration 검증: 통과, revision head 단일.
- Frontend typecheck, ESLint, Vitest 9개, production build: 통과.
- npm audit 및 runtime/dev pip-audit: 알려진 취약점 0건.
- 기존 만료 세션 테스트에서 SQLAlchemy `SAWarning` 1건이 관찰됐습니다. 분석 코드와 무관한 기존 경고이며 숨기지 않았습니다.
- 합성 benchmark에서 실제 인증된 FastAPI/SQLite 분석 API를 30회 호출했습니다. 별도 실제 브라우저 Playwright/화면 확인은 수행하지 않았습니다.
- Gitleaks, Trivy, GitHub Actions와 이미지 SBOM은 Phase 7-A 로컬 작업에서 실행하지 않았으며 통과로 표시하지 않습니다. Phase 7-C 검증 항목입니다.

## 잔여 한계

- 분석 조회는 enabled service 최대 100개, 서비스별 최근 5,000 observations, Docker 최대 10,000 rows, 호스트 원본 최대 5,000 rows로 제한됩니다. Docker Collector가 미구성/비활성이면 Docker 자료는 없으며 정상으로 대체하지 않습니다.
- 통계는 계절성, 배포 맥락, 서비스 간 인과관계를 분석하지 않습니다. 장기 서비스 원본 이력은 기본 7일 보관이라 표본이 부족하면 30일 결과가 제공되지 않습니다.
- 네트워크/block I/O 추세, 다중 프로세스 간 분석 lease, 실제 브라우저 UI 검증은 미완료입니다. 기존 long soak은 반복하지 않았습니다.

## Git 및 단계 상태

기준 `feature/phase-6-recovery` 커밋 `c3fd465a5c1ebc119b6dab1489e7a71592b3c16a`에서 `feature/phase-7-ai-analysis`를 생성했습니다. 이 보고서 작성 시점에는 로컬 커밋 전이며 원격 push도 하지 않았습니다. 검증 후 로컬 커밋만 만들고 push하지 않습니다. Phase 7-A 구현은 완료 상태로 동결할 수 있으나 실제 브라우저 UI 검증은 잔여입니다. Phase 7-B/7-C는 승인 전 시작하지 않습니다.
