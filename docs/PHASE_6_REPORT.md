# HomePilot Phase 6 구현 및 검증 보고서

## 작업 기준

- 저장소: `bangcepslabs/HomePilot`
- 기준 브랜치/SHA: `feature/phase-5-alerting` / `a0ef2e5391e829b300bf0b38e4b4042de34b3158`
- 작업 브랜치: `feature/phase-6-recovery`
- 포트: `8094` (로컬 loopback 기본값)
- 현재 결과: 로컬 개발 및 테스트 단계. 원격 push, main 병합, 운영 배포 없음.

## 구현 내용

- SQLAlchemy 모델 및 Alembic `138d874eb9a8`을 추가해 복구 정책, 요청, 승인, attempt, 유지보수 구간, 감사 로그와 세션 최근 재인증 시간을 저장합니다.
- 고정 작업 enum은 START, STOP, RESTART, HEALTH_CHECK입니다. 임의 명령이나 Docker 제어 API는 없습니다.
- `/api/v1/recovery/dry-run`은 차단 근거와 예상 영향만 반환하며 서비스 상태를 변경하지 않습니다. 정책이 없는 서비스 경로의 오류를 브라우저 테스트에서 찾아 수정했습니다.
- 수동 요청은 idempotency key, 단일 활성 요청/서비스 DB 제약, 관리자 재인증, 만료되는 승인, policy version/target snapshot fingerprint, 단일 소비를 확인합니다.
- 테스트 전용 Mock은 서비스 작업을 실행하지 않고 `SIMULATED`로 기록합니다. 운영 및 development executor/automatic recovery는 설정 검증으로 비활성 상태입니다.
- 재시작으로 RUNNING/VERIFYING이 남으면 `UNKNOWN_OUTCOME`으로 변경하고 자동 재실행하지 않습니다. reconcile은 action 시작 이후 새 관측이 없으면 UNKNOWN을 유지합니다.
- 유지보수의 알림 억제는 알림 생성/전달에만 적용하며 관측/incident 상태는 계속 유지합니다.
- 가상 사무실 CharacterState에 recovery action/status를 별도 overlay로 노출합니다. 실제 서비스 상태나 WORKING 상태를 복구 요청으로 바꾸지 않습니다.
- 복구 관리 화면에서 Dry Run, 정책 조회/편집, 승인 필수 정책 생성, 요청 이력과 유지보수 구간을 볼 수 있습니다.

## 실행·보안 한계

- 운영 Docker socket은 API/Collector에 연결하지 않았고 운영 제어 실행기는 구현/활성화하지 않았습니다.
- 현재 mock은 no-op으로 운영 재시작 성공, command timeout, 실행 결과 유실 뒤 실제 서비스 검증을 재현하지 않습니다. 단일 executor 시나리오 단위 테스트와 실제 executor 검증은 남아 있습니다.
- 승인 후 실제 post-action Health 관측 및 incident 해소 통합은 운영 executor가 없어서 완료되지 않았습니다. incident는 기존 Phase 5 규칙 엔진의 정상 관측 조건으로만 해소됩니다.
- 감사 DB는 SQLite 행위 기록이며 변조 방지 저장소가 아닙니다. 자동 보존/삭제 정책은 적용하지 않았습니다.
- SQLite partial unique index가 서비스별 활성 요청을 직렬화합니다. 여러 DB backend/worker와 lease 경합 검증은 하지 않았습니다.
- 자동 복구 평가 API/worker, circuit breaker 자동 개방, 실제 action queue worker는 포함되지 않았습니다. 정책의 `circuit_open` 수동 상태와 Dry Run 차단만 있습니다.

## 검증 결과

아래 표는 실제 실행 결과로 갱신합니다. 원격 GitHub Actions는 push 전이라 이 브랜치에서 실행하지 않았습니다.

| 검사 | 결과 |
| --- | --- |
| Backend pytest | 78 passed |
| Ruff / compileall | 통과 |
| Frontend typecheck / ESLint / Vitest / build | 통과; Vitest 3 files / 9 tests |
| 실제 FastAPI+SQLite browser smoke | 통과; 로그인, Dry Run stale 차단, 익명 API 401, 로그아웃 |
| 15분 격리 안정성 측정 | 900.01초, 세부 수치는 아래 표 |
| pip-audit runtime/dev, npm audit | runtime/dev 알려진 취약점 없음; npm audit 0 vulnerabilities |
| Gitleaks / Trivy / SBOM | 로컬 도구 미설치로 미검증; SBOM 미생성 |
| Compose profile 및 이미지 build | 기본/test/docker-collector Compose 설정 검증 통과; Docker 이미지 빌드 미실행 |
| GitHub Actions | push 승인 후 미실행 |

15분 결과(JSON 원본은 `artifacts/verification/phase6/phase6-soak.json`):

| 지표 | 실측 |
| --- | ---: |
| 시간 | 900.01초 |
| 서비스 규모 | 5 / 10 / 30, 90개 규모별 cycle |
| 정책 조회 규모 | 10 / 50 / 100개 |
| Dry Run 요청 / 저장 행 | 1,350 / 1,350 |
| API 실패 / 중복 ID / 예기치 않은 UNKNOWN·STALE | 0 / 0 / 0 |
| API 평균 / p95 / p99 / 최대 | 9.287 / 15.890 / 29.298 / 61.668 ms |
| 정책 목록 조회 평균(ms), 10 / 50 / 100 | 5.078 / 10.113 / 10.923 |
| 정책 목록 조회 p95(ms), 10 / 50 / 100 | 8.254 / 32.648 / 19.737 |
| DB 파일 delta / WAL delta | 2,002,944 / 2,867,520 bytes |
| 테스트 프로세스 RSS 평균 / 최대 | 91,017,079 / 91,922,432 bytes |
| 테스트 프로세스 CPU 평균 / 최대 | 10.847% / 109.3% |

CPU/RSS는 Windows Python soak 프로세스 전체 값이며 HomePilot 컨테이너나 Ubuntu host 값이 아닙니다. CPU 100% 초과는 프로세스가 여러 논리 CPU를 사용한 구간을 뜻할 수 있으며 장애 판정에 쓰지 않았습니다. 정책 평가 시간은 별도 microbenchmark가 아니라 Dry Run API 시간에 포함됩니다. 동시 승인 경쟁, 다중 worker, executor timeout 및 실패 시나리오는 검증하지 않았습니다.

브라우저 검증은 테스트 임시 SQLite와 임시 관리자 인증으로 로그인, 실제 FastAPI 기반 Dry Run, stale 관측 차단, 익명 API 401, 로그아웃을 검사합니다. 실제 장애 생성→승인→실행→새 Health 관측→복구 incident 종료 전체 browser E2E는 운영 executor가 없어 검증하지 않았습니다. 이전 Phase의 임시 인증정보는 사용하지 않았습니다. 검증 스크립트는 [phase6_live_e2e.py](../scripts/phase6_live_e2e.py)입니다.

15분 측정은 임시 SQLite와 합성 관측/incident를 사용한 Dry Run 전용입니다. 운영 서비스에는 요청하지 않았고 Docker 컨테이너를 생성하지 않았습니다. JSON과 요약은 [artifacts/verification/phase6](../artifacts/verification/phase6)에 보존하고 실행 스크립트는 [phase6_soak.py](../scripts/phase6_soak.py)입니다.

## 검증 임시 파일 잔여

초기 harness 실패 때 생성된 temp DB 및 실패 trace 경로는 실행 환경 정책이 명시적 재귀 삭제를 막아 현재 사용자 계정에서 자동 정리하지 못했습니다. 이 DB에는 임시 관리자 비밀번호의 hash만 포함되며 평문 비밀번호는 저장하지 않았습니다. 기존 비밀번호가 아니고 재사용하지 않았습니다. 수동 정리 대상은 아래 사용자 로컬 `CreatorTemp`의 `homepilot-phase6-live-uzjxvkfd`, `homepilot-phase6-soak-4z7pvgbt`, `homepilot-phase6-soak-q48ipszr` 디렉터리와 저장소의 `frontend/test-results-phase6-live/`입니다. 모두 현재 Phase 6 테스트에서 생성된 임시 산출물입니다. 성공한 900초 soak의 temp DB는 정상 정리됐고, 검증 JSON/Markdown은 artifact 경로에 보존했습니다.

## 운영 보류 항목

운영 Docker/host executor 권한 경계, Ubuntu CLI 동작, 실제 운영 adapter의 action contract, 운영 승인 절차와 TLS, 연결 장애/프로세스 종료 뒤 실제 결과 판별은 운영 적용 전 별도 검증이 필요합니다. BlogPilot, PublicHub, Immich 또는 기타 기존 서비스에 요청을 보내거나 변경하지 않았습니다.

## Git 상태

검증 기준 구현 커밋은 `efb08ce` (`Phase 6 복구 관리 기능과 검증 추가`)입니다. 이 보고서의 최종 보완 변경도 `feature/phase-6-recovery`에 로컬 커밋합니다. 원격 push는 하지 않았고 branch upstream은 설정하지 않았습니다. Phase 7은 시작하지 않습니다.

## 보완 작업 결과

### Worker와 상태 전이

- 승인된 요청의 `/execute` 호출은 executor를 동기 호출하지 않고 `QUEUED` 상태로 반환합니다.
- TEST 환경과 `MOCK` executor 설정이 모두 맞을 때만 앱 lifespan이 recovery worker를 시작합니다. 기본/운영 설정은 그대로 비활성입니다.
- Worker는 SQLite 조건부 상태 변경으로 queue 항목을 한 번 claim하고, 승인 사용 여부·만료·fingerprint·대상·정책 버전·서비스 활성 및 최신 건강 상태를 실행 직전에 재확인합니다.
- claim 및 attempt 기록을 먼저 commit한 다음 Mock executor를 호출합니다. Mock 실행은 외부 서비스를 변경하지 않으며 `SIMULATED` 결과를 내부 알림과 감사 로그에 기록합니다.
- Worker 프로세스 재시작 시 `RUNNING`만 `UNKNOWN_OUTCOME`으로 바뀝니다. `VERIFYING`은 후속 검증을 재개할 실제 구현이 없으므로 상태를 보존하지만, 이 상태에서 새 관측을 소비하거나 성공을 확정하지는 않습니다.
- 예외 발생 후 outcome이 불확실하면 `UNKNOWN_OUTCOME`으로 남기고 자동 재실행하지 않습니다. Mock은 no-op이라 실제 실행 timeout, 연결 실패, 권한 거부와 fixture 기반 장애/복구를 검증하지 않았습니다.

### 범위별 상태

| 항목 | 결과 |
| --- | --- |
| API와 executor 분리, TEST 전용 queue worker | 구현 및 기존 API 테스트에서 queue → worker → SIMULATED 확인 |
| 원자적 queue claim | 단일 SQLite 조건부 UPDATE 구현. 다중 프로세스 경쟁 실측은 미완료 |
| 승인 일회성 소비 | worker claim transaction에서 소비. 중복 요청 API 회귀 테스트 통과 |
| 재시작 안전성 | RUNNING을 UNKNOWN_OUTCOME으로 변경하고 자동 재시도하지 않음. VERIFYING 보존 테스트 추가 |
| 자동 복구 평가 loop 및 자동 작업 생성 | 미구현 |
| circuit breaker 자동 개방 및 제한 영속화 | 미구현. 기존 수동 circuit_open 차단만 유지 |
| post-action 신규 Health 관측으로 성공 확인 | 미구현 |
| 실제 fixture executor와 실제 브라우저 복구 E2E | 미구현 |
| 실패/timeout/lease 만료/다중 worker 경합 테스트 | 미완료 |
| Phase 5 SQLite 데이터 보존 migration 검증 | 이번 변경은 schema 변경 없음. 격리 Phase 5 DB 복제본 전체 보존 시험은 미실행 |
| 신규 Worker 15분 안정성 측정 | 미실행. 기존 Dry Run 900.01초 증거는 worker 검증으로 간주하지 않음 |

핵심 복구 확정 경로가 미구현 상태이므로 Phase 6 완료로 표시하지 않습니다. Phase 7 진입은 불가합니다. 운영 executor, automatic recovery와 Docker 권한 경계는 계속 비활성/보류 상태입니다.

### 실행한 추가 검증

- `tests/test_recovery_api.py` 대상 8개 통과
- `ruff check` 변경 Python 파일 통과
- 새 재시작 테스트는 구현 전 실패를 확인했습니다. 원인은 기존 시작 정리 함수가 VERIFYING까지 UNKNOWN_OUTCOME으로 변경하던 동작이었습니다.
- 전체 pytest 79개, Ruff, compileall, runtime/dev pip-audit, 프론트엔드 typecheck·ESLint·Vitest 9개·production build·npm audit 및 Compose 전체 profile config 검증을 이 보완 변경 기준으로 실행했고 모두 통과했습니다.
- Gitleaks, Trivy, Syft 실행 파일은 로컬에서 확인되지 않아 현재 commit 기준으로 미실행입니다. Docker image build 및 GitHub Actions도 아직 미실행입니다. 이 항목들은 push 후 원격 CI 결과가 확인되기 전까지 미검증입니다.
- 기존 브라우저 smoke/900초 Dry Run 결과만 재사용했습니다. 요청된 복구 화면별 실제 API 스크린샷은 새로 확보하지 않았습니다.

### 임시 파일 읽기 전용 확인

삭제는 시도하지 않았습니다. 이전 자동 승인 검토가 삭제 작업을 차단한 상태를 유지합니다.

- `C:\Users\Public\Documents\ESTsoft\CreatorTemp\homepilot-phase6-live-uzjxvkfd\phase6.db` — SQLite DB, 4,096 bytes
- `C:\Users\Public\Documents\ESTsoft\CreatorTemp\homepilot-phase6-soak-4z7pvgbt\phase6-soak.db` — SQLite DB, 348,160 bytes
- `C:\Users\Public\Documents\ESTsoft\CreatorTemp\homepilot-phase6-soak-q48ipszr\phase6-soak.db` — SQLite DB, 348,160 bytes
- 위 각 directory에서 WAL/SHM sidecar는 read-only 검사 시 발견되지 않았습니다.
- `G:\Bang\HomePilot\frontend\test-results-phase6-live\.last-run.json` — Playwright 상태 JSON, 45 bytes. 현재 읽을 수 있는 실패 스크린샷/trace는 발견되지 않았습니다.

사용자 직접 정리가 필요하면 각 파일을 열어 실행 중인 HomePilot/pytest 프로세스가 없고 보존할 DB 증거가 없음을 먼저 확인한 뒤, 위에 열거된 개별 파일만 파일 탐색기에서 제거할 수 있습니다. 폴더 재귀 삭제는 권하지 않습니다. 파일 내용, 인증 hash 및 비밀번호는 출력하거나 보고서에 기록하지 않았습니다.

### Git 및 원격 상태

최신 구현 commit `6fadcd541c31dc2b84f02dc4b204a642e54cef9f`을 승인된 신규 원격 브랜치 `feature/phase-6-recovery`로 push했고 로컬/원격 SHA가 일치했습니다. 두 workflow 모두 해당 SHA 기준 성공했습니다.

- [기본 CI run 52204875724](https://github.com/bangcepslabs/HomePilot/actions/runs/52204875724) — backend pytest/coverage, compileall, Ruff, runtime/dev pip-audit, Compose 기본/test profile, runtime build+Trivy 및 frontend typecheck, ESLint, Vitest, production build, Playwright, npm audit가 성공했습니다.
- [Docker integration and security run 52204875643](https://github.com/bangcepslabs/HomePilot/actions/runs/52204875643) — Gitleaks, runtime/dev pip-audit, runtime+Collector tag build, 두 Trivy 검사, CycloneDX SBOM 및 격리 daemon integration이 성공했습니다.
- Gitleaks는 workflow 기본 `actions/checkout` depth의 현재 checkout을 검사했습니다. 전체 Git 이력 검사는 아니며 이력 전체에서의 결과로 확대 해석하지 않습니다.
- Trivy는 HIGH,CRITICAL severity 필터에서 runtime과 Collector tag 모두 성공했습니다. 이 workflow는 `docker build --target runtime` 이미지 하나에 두 tag를 붙이므로 Collector tag 결과를 별도 Collector image 검증으로 표현하지 않습니다. Trivy DB revision은 log에 명확히 기록된 값을 확보하지 못해 미확인입니다.
- CycloneDX 파일은 두 tag에 대해 생성됐고 Actions Artifact에 업로드됐습니다. 두 tag가 같은 이미지 ID를 가리키므로 두 SBOM은 독립 Collector 산출물이 아닙니다.
- 정제된 Docker integration JSON 및 workflow의 SBOM/Gitleaks artifact 사본은 `artifacts/verification/phase6/github-actions/` 아래 보존했습니다. Docker integration evidence는 5/10/30 candidate 규모에서 빠진 후보 및 중복 logical ID가 0, collector 연결 중단/복구와 서비스 실패/복구·재생성 확인을 기록합니다. metric 동적 수치 자체의 daemon 대조는 하지 않았다고 artifact가 명시합니다.
- CI annotation에 사용 중 GitHub Actions의 Node.js 20 deprecation 경고가 남았습니다. 검사 단계는 성공했으며 이번 작업 범위에서 workflow dependency를 바꾸지 않았습니다.

이 commit과 보고서 갱신은 `feature/phase-6-recovery`만 변경했습니다. main, 이전 Phase 브랜치, 운영 서버 및 기존 서비스를 변경하지 않았습니다.

## Phase 6-B Worker 안정성 보완 (2026-12-28)

이 절은 위의 이전 검증 기록에서 “worker 미완료”로 적힌 항목을 Phase 6-B 변경으로 갱신합니다. 전체 Phase 6 완료를 의미하지 않습니다.

### 구현 결과

- `/execute`는 승인된 요청을 `QUEUED`로 기록하고 background worker가 처리합니다. Worker는 TEST 환경의 `MOCK` 또는 `LOOPBACK_FIXTURE` 설정에서만 시작합니다. 기본 및 운영 설정은 executor 비활성 상태입니다.
- SQLite 조건부 UPDATE가 queue claim의 단일 승자를 정하고 `worker_id` 및 lease를 보관합니다. `31a6b8e9c442` migration은 nullable worker 소유자와 `(status, lease_expires_at)` 인덱스를 추가하며 기존 queue 행을 보존합니다.
- DB partial unique index는 서비스별 `AWAITING_APPROVAL`, `APPROVED`, `QUEUED`, `RUNNING`, `VERIFYING`, `UNKNOWN_OUTCOME` 활성 action 중복을 막습니다.
- Worker는 승인 일회성 소비 전 approval fingerprint와 만료, 대상 설정 snapshot, 정책 버전, 서비스 활성, incident, 최신 관측 상태, 유지보수 및 정책 제한을 재검증합니다. 검증 실패는 실행 없이 `BLOCKED` 또는 `EXPIRED`로 기록됩니다.
- 이전 Phase 6 형식의 service-ID-only target snapshot은 target 설정 불변성을 입증할 수 없어 실행 전에 차단합니다. 신규 요청은 서비스 설정 fingerprint를 저장합니다.
- heartbeat는 worker owner가 유효하고 lease가 만료되지 않았을 때만 연장합니다. 만료된 실행은 `UNKNOWN_OUTCOME`으로 바꾸고 자동 재시도하지 않습니다. 결과 저장도 동일 worker의 유효한 lease에 한정해 늦은 응답을 fencing합니다.
- Loopback fixture는 고정 ID `phase6-fixture`, `RESTART`, `127.0.0.1`의 고정 HTTP path와 test-only token만 허용합니다. 요청 URL이나 command를 사용자 입력으로 받지 않습니다. 성공 응답은 `VERIFYING`, 명시적 실패는 `FAILED`, 권한 거부는 `DENIED`, timeout/연결 오류/불명확 응답은 `UNKNOWN_OUTCOME`입니다.
- 프로세스 재시작에서 `RUNNING`을 `UNKNOWN_OUTCOME`으로 바꾸고 lease/owner를 지웁니다. `VERIFYING` 상태와 감사 이력은 보존합니다. 실제 Health 확인 및 incident 해결은 구현하지 않았습니다.

### Phase 6-B 검증 결과

| 검증 항목 | 결과 |
| --- | --- |
| Worker/API/migration 집중 테스트 | 32 passed |
| 단일 queue 항목의 두 SQLite worker 경합 | executor 실제 fixture 호출 1회, 두 번째 worker는 claim하지 않음 |
| 승인 동시 소비 경쟁 | compare-and-set로 승인 1회만 소비 |
| 서비스당 동시 활성 요청 | DB partial unique index가 제한 |
| 거부/실패/timeout/연결 결과 유실 | 각각 DENIED/FAILED/UNKNOWN_OUTCOME으로 저장, 불확실 결과 자동 재시도 0회 |
| lease 연장/만료/소유권 상실 후 늦은 결과 | owner 검증, UNKNOWN_OUTCOME 전환 및 stale 결과 fencing 테스트 통과 |
| 실행 직전 승인/대상/정책/유지보수 재검사 | 차단 시 fixture 호출 0회 |
| 재시작 상태 | RUNNING → UNKNOWN_OUTCOME, VERIFYING 유지 테스트 통과 |
| migration 데이터 보존 | 기존 queued action 및 target snapshot 유지, 새 worker_id는 null |
| 전체 backend pytest | 101 passed |
| Ruff / compileall | 통과 |
| Frontend typecheck / ESLint / Vitest / production build | 통과; Vitest 3 files / 9 tests |

집중 테스트 명령: `.venv\Scripts\python.exe -m pytest tests/test_recovery_worker.py tests/test_recovery_api.py tests/test_migrations.py -q` — 32 passed. 최종 전체 pytest는 101 passed, Ruff 및 compileall도 통과했습니다. Frontend typecheck, ESLint, Vitest(3 files / 9 tests), production build도 통과했습니다. 이번 backend 보완 후 요청된 범위대로 추가 비용이 있는 GitHub Actions나 Docker build는 실행하지 않았습니다.

### Phase 6-B 판정 및 미완료 범위

Phase 6-B worker 구현과 지정된 격리 테스트는 완료했습니다. 두 경쟁 worker가 같은 queued action을 처리할 때 loopback fixture의 실제 HTTP 호출은 1회였고 다른 worker는 claim하지 못했습니다. timeout/connection uncertainty 뒤 재호출은 0회였습니다. 승인 만료, 대상/정책 변경, 유지보수 중, 비허용 fixture 대상은 fixture 요청 0회였습니다. 서비스별 활성 요청 DB unique index 테스트도 통과했습니다. 이 완료 판정은 worker 실행 안정성 범위에만 적용됩니다. 외부 action의 exactly-once는 보장하지 않으며 fixture mode가 운영 권한 경계를 증명하지 않습니다.

Phase 6-C의 새 Health 관측 기반 복구 확정, incident 종료 및 복구 알림, Phase 6-D 자동 평가/cooldown/circuit breaker, Phase 6-E browser E2E·15분 worker soak·CI/보안 검증은 미완료이며 시작하지 않았습니다. 운영 Docker/host executor, 운영 배포 및 기존 서비스 변경도 없습니다. 기존 900.01초 Dry Run soak은 재사용 증거이며 worker soak으로 계산하지 않습니다.

이번 작업은 `feature/phase-6-recovery`에 로컬 커밋합니다. 원격 push는 하지 않습니다.

## Phase 6-C 실행 후 Health 관측 검증 (2026-12-28)

### 구현 범위

- 기존 Health collector가 각 probe 시작 직전의 UTC `collection_started_at`과 service target fingerprint를 `ServiceObservation`에 기록합니다. 실행 완료 뒤 DB에 늦게 저장된 사전 probe는 복구 근거가 되지 않습니다.
- `ActionRequest`는 executor `execution_result`와 Health verification 결과를 분리하고, 완료/검증 시작/deadline/완료 시각, 마지막 관측 ID·시각, 연속 성공 수 및 사유를 보존합니다. migration head는 `6d812f3a4b90`입니다. 결과 알림 타입 컬럼도 PostgreSQL 길이 제한에 맞춰 48자로 확장했습니다.
- 검증기는 기존 저장 observation만 비동기로 읽습니다. 동일 관측 중복 평가 방지, fingerprint·source·quality·freshness 확인, 설정 변경 차단, 연속 성공 threshold, deadline의 FAILED/UNKNOWN_OUTCOME 구분을 적용합니다. executor를 다시 호출하거나 Health probe를 중복 생성하지 않습니다.
- START/RESTART는 새 HEALTHY 관측을 정책 횟수만큼 요구합니다. Docker adapter가 execution state를 제공하면 RUNNING/STARTED도 요구하며 HTTP adapter처럼 실행 상태가 관측되지 않는 adapter에는 임의 상태를 채우지 않습니다. STOP은 명시적 STOPPED observation으로 작업만 완료하고 incident를 해소하지 않습니다. HEALTH_CHECK는 관측 완료와 실제 health 결과를 분리합니다.
- incident를 검증 worker에서 직접 바꾸지 않습니다. 기존 Phase 5 규칙 엔진이 별도 신규 정상 observation으로 복구 threshold를 만족할 때만 해결합니다. terminal 감사 이벤트 및 in-app 알림은 한 번 기록하며 Telegram/ntfy를 전송하지 않습니다. CharacterState와 Recovery 화면은 executor 결과 및 검증 결과를 별도로 표시합니다.

### 격리 실측 E2E

`tests/test_recovery_verification.py::test_real_fastapi_worker_health_collector_and_incident_recovery`에서 실제 FastAPI, SQLite, HTTP Health collector, test-only loopback fixture 및 Phase 5 rule engine을 사용했습니다. API 응답을 fixture로 가로채거나 Incident/Observation을 직접 삽입하지 않았습니다. fixture 서비스의 시작 장애 관측으로 incident를 열고, 관리자 acknowledgement 후 승인된 fixture recovery action을 실행했으며, 이후 새 Health 관측으로 복구를 평가했습니다.

| 항목 | 결과 |
| --- | --- |
| Executor 호출 | 1회 |
| Action execution result / verification | `SUCCESS` / `SUCCEEDED` |
| 연속 신규 HEALTHY observation | 2회로 threshold 충족 |
| terminal verification audit / notification | 각 1건 |
| 중복 재평가 결과 | 추가 처리 0건 |
| Incident 흐름 | OPEN → ACKNOWLEDGED → RESOLVED |
| 실제 Docker/운영 서비스/외부 알림 | 사용 안 함 |

정제된 비밀정보 없는 JSON 증거: [phase6c-live-recovery.json](../artifacts/verification/phase6/verification/phase6c-live-recovery.json). 서로 다른 신규 관측, 사전 probe 시작 제외, UNKNOWN/STALE/MOCK 제외, 다른 service/fingerprint 제외, timeout에서 장애 지속과 관측 부족 분리, STOP, HEALTH_CHECK, 경쟁 검증 worker, SQLite 재시작 복원도 unit/integration 테스트로 확인했습니다.

### 검증 결과

| 검사 | 결과 |
| --- | --- |
| Backend 전체 pytest | 111 passed |
| Ruff | 통과 |
| Python compileall | 통과 |
| Frontend typecheck | 통과 |
| ESLint | 통과 |
| Vitest | 3 files / 9 tests 통과 |
| Frontend production build | 통과 |
| GitHub Actions / Docker build / 신규 soak | 실행하지 않음 (요청 범위 밖) |

15분 Phase 6-B Dry Run soak의 900.01초 기존 증거는 그대로 재사용했으며 Phase 6-C worker soak으로 간주하지 않았습니다. 운영 executor, 운영 Docker 권한, 실제 외부 알림, Phase 6-D 자동 정책 평가 및 Phase 6 전체 완료는 검증/구현하지 않았습니다. 로컬 작업만 수행하며 원격 push는 하지 않습니다.

## Phase 6-D — TEST 자동 복구 정책 평가 및 실행 제한 (2026-12-28)

### 구현 범위

- 기존 TEST recovery worker loop에 설정 가능한 자동 정책 평가 주기를 연결했습니다. `HOMEPILOT_RECOVERY_POLICY_INTERVAL_SECONDS` 기본값은 10초이며, global automatic enable 기본값은 계속 꺼져 있습니다. 운영 환경에서는 자동 실행을 허용하지 않습니다.
- 평가기는 기존 Incident와 서로 다른 실제 `ServiceObservation`을 사용합니다. 같은 관측을 반복 계산하지 않고 observation ID/수집 시작 시각 cursor를 정책별 평가 행에 저장합니다. 대상 fingerprint 불일치, MOCK/미지원 source, 품질 오류, HEALTHY/UNKNOWN/STALE 등은 연속 실패 근거가 아닙니다.
- 정책별 최신 평가, 차단 사유, 연속 실패, Incident/hour/day 실행 횟수, 마지막 관측, cooldown과 마지막 queue action을 `RecoveryPolicyEvaluation`에 영속화했습니다. 같은 차단 상태를 loop마다 감사/알림으로 반복 기록하지 않습니다.
- 허용된 경우 `request_source=AUTOMATIC_POLICY`, requester 없음, approval 없음인 `AUTOMATIC` RESTART 요청을 기존 queue에 넣습니다. 관리자의 승인을 가장하지 않습니다. 자동 대상은 명시적으로 검증한 dependency 안전성, allowlist, 유지보수 상태, incident, 최신 장애 관측 및 기타 정책 조건을 모두 충족해야 합니다. dependency 안전성은 기본 미확인으로 닫힙니다.
- Worker가 executor 호출 직전 transaction에서 observation·incident·fingerprint·cooldown·hourly/daily/incident 제한·breaker를 다시 확인하고 `ActionAttempt`를 예약합니다. 실행 결과가 불확실해도 attempt 기록은 유지됩니다.
- Incident 최대 횟수까지 실패하거나 `UNKNOWN_OUTCOME`이면 durable circuit breaker가 열리고 자동 재시도를 막습니다. 관리자는 관리자 세션, same-origin, 최근 재인증과 사유를 갖춘 reset 요청으로 breaker만 해제할 수 있습니다. Reset은 실행 횟수, cooldown 또는 실패 이력을 초기화하지 않습니다.
- Recovery API가 평가/제한/breaker 상태를 제공하며 CharacterState와 가상 사무실은 실제 서비스 Health/작업 상태와 별도인 recovery overlay로 이를 표시합니다.

### 격리 통합 증거

격리 FastAPI, SQLite 및 loopback HTTP fixture를 사용한 테스트로 자동 queue부터 executor와 새 Health 관측 검증까지 확인했습니다. 테스트는 운영 서비스/Docker daemon/외부 알림을 호출하지 않았습니다.

| 시나리오 | 결과 |
| --- | --- |
| 정상 장애에서 자동 RESTART 및 새 관측 복구 | Action `SUCCEEDED`, verification `SUCCEEDED`, Incident `RESOLVED`, executor 1회, 중복 action 0 |
| 반복 실패와 제한 도달 | 2회 시도 후 breaker OPEN, breaker 감사/관리자 알림 각 1회, 세 번째 executor 호출 없음 |
| 응답 시간 초과 및 결과 불확실 | `UNKNOWN_OUTCOME`에서 breaker OPEN; 앱/DB 재시작 후 action/attempt 1건 보존, executor 재호출 없음 |
| worker 실행 직전 cooldown 재검사 | 호출 슬롯 예약 전 `COOLDOWN_ACTIVE`로 차단 |
| 관리자 breaker reset | 미인증·CSRF·최근 재인증 미충족 차단; 승인된 관리자 요청은 사유와 함께 reset하고 attempt 이력 보존 |

정제된 JSON 증거는 [automation](../artifacts/verification/phase6/automation/)에 저장했습니다. `phase6d-automatic-success.json`, `phase6d-repeated-failure-circuit.json`, `phase6d-unknown-outcome-restart.json`은 실제 테스트 실행에서 생성됐습니다.

### 검증 결과

| 검사 | 결과 |
| --- | --- |
| Backend 전체 pytest | 122 passed, 1 기존 SQLAlchemy auth session 삭제 경고 (72.79초) |
| Ruff | 통과 |
| Python compileall | 통과 |
| Frontend typecheck | 통과 |
| ESLint | 통과 |
| Vitest | 3 files, 9 tests 통과 |
| Frontend production build | 통과 |
| GitHub Actions / Docker 이미지 빌드 / 보안 스캐너 | 이번 로컬 범위에서 실행하지 않음 |
| 15분 worker soak | 실행하지 않음; 기존 900.01초 Dry Run 증거는 worker soak으로 간주하지 않음 |

Phase 6-D 코드는 TEST 전용으로만 활성화할 수 있습니다. 운영 자동 복구, Docker/host executor 권한 경계, 운영 서비스 연동은 검증하거나 승인하지 않았습니다. Phase 6-E 브라우저 E2E, migration을 포함한 기존 데이터 업그레이드 검증, 장시간 worker soak, CI/보안 검증은 미완료이며 Phase 6 전체 완료로 표시하지 않습니다. 이번 작업은 로컬 브랜치에만 반영하며 원격 push와 Phase 6-E는 시작하지 않습니다.
## Phase 6-E 최종 통합 검증 (2026-12-28)

### 기준 커밋과 원격 검증

- 대상 브랜치: `feature/phase-6-recovery`
- 기준 커밋 `b843dd19c135996b2254dc1797ee2ce1d2dfc38f`를 원격에 push했고, 로컬 HEAD와 `origin/feature/phase-6-recovery`가 일치한다.
- 기준 커밋 CI: [run 52236675772](https://github.com/bangcepslabs/HomePilot/actions/runs/52236675772) 실패. Python 3.13 runner에서 `test_manual_action_approval_is_single_use_and_mock_is_non_operational`가 TestClient가 시작한 TEST/MOCK background worker와 테스트의 직접 `process_next_action` 호출이 경합해 실패했다. 테스트가 실제 worker의 `SIMULATED` 상태를 제한 시간 동안 관찰하도록 수정했고, 로컬에서 해당 테스트를 5회 반복 통과시킨 뒤 전체 pytest 123개가 통과했다. 수정은 아직 원격 CI로 재검증되지 않았다.
- 기준 커밋 Docker 통합 및 보안 workflow [run 52236675778](https://github.com/bangcepslabs/HomePilot/actions/runs/52236675778)은 성공했다. 격리 Docker 통합, security-audit, runtime/Collector 이미지 검사 및 CycloneDX 이미지 SBOM 단계를 포함한다. Trivy High/Critical 기준 실패는 없었다. 실행 로그에서 Trivy DB revision은 확보하지 못했다.
- 해당 run의 Gitleaks는 checkout 범위에서 1 commit을 검사해 leak 없음으로 종료했다. 전체 Git 이력 검사는 별도 증거가 아니며 이번 결과로 전체 이력 통과를 주장하지 않는다.
- 수정 커밋의 기본 CI [run 52239161911](https://github.com/bangcepslabs/HomePilot/actions/runs/52239161911)은 pytest, compileall, Ruff, runtime/dev pip-audit, Compose, runtime build/Trivy 및 frontend typecheck, ESLint, Vitest, build, Playwright를 포함해 성공했다.
- 수정 커밋 Docker workflow [run 52239161834](https://github.com/bangcepslabs/HomePilot/actions/runs/52239161834)의 Docker integration 및 image-security는 성공했다. 통합 JSON은 [docker-integration.json](../artifacts/verification/phase6/integration/run-52239161834/docker-integration.json)에 저장했다. 실제 격리 daemon과 collector/API projection, 중지/복구/삭제/재생성 처리 통과, collector 준비 2043.819ms, 첫 API 요청 25.234ms, 5/10/30 container short-scale 21/45/74 요청에서 누락 및 중복 logical ID 0건을 기록했다. 동적 metric 값 자체는 daemon과 직접 비교하지 않았다.
- 기준 SHA `0f84dfdf9da5c99501afddf2dfdc39817e3f126f`의 shallow checkout Gitleaks 검사에서 rule `generic-api-key`가 `docs/PHASE_6_REPORT.md:281`을 탐지했다. 원인은 테스트 incident grouping 식별자를 보고서 예시에 다시 적은 것이며 인증정보가 아니다. 문서에서 식별자 문자열을 제거했고 Gitleaks 예외는 추가하지 않았다.

### 구현 결함과 데이터 보존 수정

- SQLite에서 `notifications` 길이 변경 migration이 batch table rebuild를 수행하면서 FK cascade로 기존 `notification_deliveries`를 지울 수 있음을 Phase 5 revision `f15a9c6e2d71`부터 임시 DB를 만든 migration 보존 검사로 재현했다. SQLite는 `VARCHAR` 길이를 강제하지 않으므로 이 migration의 SQLite upgrade/downgrade는 no-op으로 바꾸고 다른 DB용 변경은 유지했다.
- 수정 후 관리자, 서비스, 메트릭, 집계, 관측, 규칙, OPEN/ACKNOWLEDGED/RESOLVED incident, notification 및 delivery, event 각 fixture 행과 참조값이 모두 보존됐고 서비스/incident API 조회는 HTTP 200이었다. 증거: [phase6e-phase5-migration-preservation.json](../artifacts/verification/phase6/integration/phase6e-phase5-migration-preservation.json). 실제 운영 DB에는 접속하거나 migration을 실행하지 않았다.
- 동률인 incident 시각에서 API와 policy evaluator가 다른 active incident를 고를 수 있는 문제를 ID tie-break로 결정적으로 만들고 회귀 테스트를 추가했다. `verification_last_observation_id`가 NULL일 때 SQLAlchemy에 NULL 복합 키 조회를 요청하지 않도록 했고, RecoveryPolicy 입력 모델의 중복 선언을 제거했다.

### 로컬 검증 결과

| 검사 | 결과 |
| --- | --- |
| Backend 전체 pytest | 123 passed (73.05초) |
| Ruff | 통과 |
| Python compileall (`backend`, `scripts`) | 통과 |
| runtime `pip-audit` | 알려진 취약점 없음 |
| dev `pip-audit` | 알려진 취약점 없음 |
| Frontend typecheck | 통과 |
| Frontend ESLint | 테스트 harness 선택자 보정 후 통과 |
| migration 보존 스크립트 | 통과; 격리 SQLite fixture만 사용 |
| 전체 브라우저 E2E | 미완료. 저장된 Playwright failure context에서 실제 마지막 성공 단계는 로그인 페이지 로드였고, label 인코딩이 손상된 사용자명 선택자에서 첫 입력이 대기하다 timeout 됐다. 로그인 API 호출, incident, 복구 action, breaker, executor 호출은 발생하지 않았다. |
| 신규 실제 Worker soak | 900.45초 실행. 세부 측정과 스키마 정책 수 제한은 후속 절에 기록 |

실패 증거는 [phase6e-browser-timeout.json](../artifacts/verification/phase6/integration/phase6e-browser-timeout.json) 및 ignored Playwright 결과에 보존되어 있다. 이전 보고서의 breaker 전이 timeout 설명은 틀렸으며 로그인 단계 선택자 문제로 정정한다. 실제 executor 호출과 복구 검증은 이 실패에서 0회였다.

### 완료 여부 및 남은 항목

Phase 6-E와 Phase 6 전체 완료 조건은 아직 충족되지 않았다. 핵심 미완료 항목은 실제 브라우저 전체 흐름의 안정적인 완료, 실제 Worker/정책 평가/복구 검증을 포함하는 900초 이상 soak, Gitleaks 수정 후 원격 security-audit 성공이다. 기본 CI와 Docker 통합/image-security는 수정 커밋에서 성공했지만, Gitleaks 탐지 수정 커밋의 CI는 아직 실행 전이다. 따라서 Phase 7 진입 근거가 아니다.

운영 Executor, 자동 복구, Docker 권한 경계, Ubuntu 운영 환경 및 외부 서비스 연동은 계속 비활성/미검증이다. Phase 7은 시작하지 않는다.

## Phase 6-E 잔여 검증 후속 결과 (2026-12-28)

### timeout 원인과 브라우저 증거

- 300초 timeout artifact의 실제 오류는 복구 breaker 단계가 아니었다. 로그인 페이지가 렌더된 뒤 인코딩이 깨진 label 선택자가 사용자명 입력을 찾지 못해 기다렸다. 로그인 API는 0회, incident/action/executor 생성·호출은 모두 0회였다. 따라서 이를 제품 복구 기능 실패로 분류하지 않는다.
- 기존의 격리 FastAPI 브라우저 smoke를 다시 실행해 관리자 로그인, 실제 API 기반 STALE Dry Run 차단, 익명 상세 API 401, 로그아웃을 확인했다. 결과: `scripts/phase6_live_e2e.py` 성공, 실제 브라우저 1건 통과. 이는 전체 복구 시나리오 E2E를 대체하지 않는다.
- 일반 fixture 기반 Playwright는 18/18 통과했으나 화면 fixture가 API 응답을 가로채는 suite이므로 실제 API 연동 증거와 구분한다.
- A-F 전체를 분리한 실제 브라우저 복구 시나리오는 이번 작업에서도 확보하지 못했다. 특히 브라우저를 통한 수동 승인 실행, 반복 실패/차단기 reset, UNKNOWN_OUTCOME 재시작은 미검증이다. 브라우저 E2E gate는 미완료로 유지한다.

### 실제 Worker 900초 soak

- 증거: [phase6e-worker-soak.json](../artifacts/verification/phase6/soak/phase6e-worker-soak.json), [phase6e-worker-soak.md](../artifacts/verification/phase6/soak/phase6e-worker-soak.md).
- 900.45초, 격리 Windows Python 프로세스에서 실행했다. 실제 FastAPI service monitor, alert/policy evaluator, recovery Worker, loopback test executor가 활성화됐다. 운영 daemon, 운영 서비스, 외부 알림은 연결하지 않았다.
- 5/10/30 서비스 구간은 각각 300/300/300.45초였다. 기존 schema가 `RecoveryPolicy.service_id`를 unique로 제한하므로 서비스 5/10/30개에 정책 10/50/100개를 동시에 매핑할 수 없다. 스키마를 바꾸지 않고 활성 서비스/정책을 5/5, 10/10, 30/30으로 측정했으며, 정책 수 요구의 나머지는 미검증이다.
- API 요청 360건, 실패 0건. 평균/p95/p99/최대 4.094/8.315/24.006/32.886ms.
- action row 3건, worker attempt 2건, 실제 fixture executor 호출 2회, 실행 성공 2건, 실패 및 UNKNOWN_OUTCOME 0건, 중복 호출 0건. 세 번째 action row의 종료 상태는 soak JSON에 저장되지 않아 미확인으로 남겼다.
- CPU 평균/최대 7.868%/120.2%, RSS 평균/최대 95,009,594/99,049,472 bytes. 이는 Windows의 Python test process 수치이며 Ubuntu 또는 컨테이너 성능으로 일반화하지 않는다.
- SQLite DB 4,096→1,949,696 bytes(+1,945,600), WAL 894,072→0 bytes. 이는 시작 WAL checkpoint가 포함된 파일 크기 변화다. Worker logger 예외는 전용 counter로 수집하지 않아 오류 건수는 미측정이다.
- soak 뒤 TestClient/Worker와 fixture 서버, SQLAlchemy engine이 종료됐다. 임시 DB는 해당 테스트의 고유 TemporaryDirectory에서 정리됐다. 사용자가 제외한 CreatorTemp 경로는 조회·삭제하지 않았다.

### Gitleaks 및 보안 검사

- Gitleaks 8.30.1 공식 Windows archive를 checksum 검증 후 사용했다. 현재 저장소 snapshot 199개 파일을 redacted JSON 출력으로 검사해 탐지 0건을 확인했다: [phase6e-gitleaks-current.json](../artifacts/verification/phase6/security/phase6e-gitleaks-current.json). 이 검사는 현재 파일 기준이며 전체 Git history 검사가 아니다.
- 전체 로컬 workspace를 그대로 스캔했을 때 427건이 탐지됐지만, 조사한 모든 탐지 경로는 Git에서 무시되는 로컬 venv, 기존 로컬 Trivy 결과, 로컬 도구 README 등으로 확인했다. Git checkout 검사는 이 로컬 파일들을 포함하지 않는다. 이 broad scan은 CI 결과로 사용하지 않았다.
- runtime/dev pip-audit 모두 알려진 취약점 0건, npm audit High 이상 0건. Trivy image-security 및 Docker integration은 기준 커밋의 기존 workflow [run 52239916303](https://github.com/bangcepslabs/HomePilot/actions/runs/52239916303)에서 통과했다. 이 run의 Gitleaks security-audit는 보고서 문구 탐지로 실패했으므로 workflow 전체를 성공으로 표시하지 않는다. 기본 CI [run 52239916281](https://github.com/bangcepslabs/HomePilot/actions/runs/52239916281)는 통과했다.
- 로컬 코드/문서 수정 후 GitHub Actions는 아직 다시 실행하지 않았다. 현재 브랜치 변경본 기준 remote CI 및 SBOM 재생성은 미확인이다. Dockerfile, runtime dependency lock 및 Collector image 입력은 변경하지 않아 기준 커밋의 Trivy/SBOM 결과를 재사용 범위로만 인용한다.
- npm audit 0건, Compose 기본 및 전체 profile 구성 검사 통과. 일반 Playwright fixture suite 18/18 통과. Backend pytest 123 passed, Ruff 전체 통과, compileall 통과, frontend typecheck/ESLint/Vitest 9 tests/production build 통과.

### 진행 판정

이번 후속 작업에서 timeout 설명과 Gitleaks 문구를 바로잡고, 실제 Worker soak 및 기존 회귀를 확인했다. 그러나 A-F 전체 실제 브라우저 E2E, 정책 규모 10/50/100, 변경본 기준 원격 CI/Gitleaks workflow 결과가 남아 Phase 6 완료 조건은 충족되지 않았다. 승인된 push 조건도 충족되지 않아 원격 push는 수행하지 않았다. Phase 6은 미완료이며 Phase 7 진입 가능 판정은 보류한다.

GitHub Actions 추가 실행 비용은 저장소가 공개이고 workflow가 standard GitHub-hosted runner만 사용하면 무료라고 GitHub 공식 문서가 안내한다. [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions). 이번 후속 로컬 검증의 추가 Actions 실행은 0회.

## Phase 6 최종 잔여 검증 결과 (2026-12-28)

### 브라우저 로그인 locator

- 이전 timeout은 인증 페이지의 깨진 사용자명 label 문자열 locator에 입력 단계가 걸려 생겼다. 기존 입력에 안정적으로 존재하는 `#username`, `#password` id locator로 교체했다.
- 브라우저 테스트는 로그인 POST의 HTTP 200 응답, 로그인 후 보호 API `/api/v1/auth/me`의 HTTP 200, 인증된 화면 진입을 각각 확인한다. 로그인 요청 실패는 locator 대기나 전체 timeout까지 진행하지 않고 즉시 실패한다.
- 구현 변경은 테스트 locator와 테스트 harness에 한정했다. 앱 인증 동작은 변경하지 않았다.

### 실제 FastAPI 및 브라우저 복구 검증

세 시나리오는 서로 다른 임시 SQLite DB와 loopback fixture를 사용했다. 브라우저에서 실제 FastAPI를 호출했고 API 응답 가로채기나 incident DB 삽입은 사용하지 않았다. 운영 Docker/Executor, 외부 알림은 연결하지 않았다.

| 흐름 | 실제 결과 | Executor 호출 | Worker 오류 |
| --- | --- | ---: | ---: |
| 수동 복구 | 로그인, 보호 경로, Health 장애 관측, Incident OPEN, Dry Run, 재인증, 승인, 큐 등록, 신규 HEALTHY 관측 후 Action 및 Incident `SUCCEEDED`/`RESOLVED` | 1 | 0 |
| 자동 복구 | TEST 정책 evaluator가 실제 장애 Incident에서 작업 생성, Worker 실행, 신규 HEALTHY 관측 후 `SUCCEEDED`/`RESOLVED` | 1 | 0 |
| Circuit Breaker | 의도한 fixture 실패 2회, breaker OPEN, 재인증 후 reset API 성공, `RECOVERY_CIRCUIT_RESET` 감사 로그 확인. breaker가 열린 동안 추가 executor 호출 없음 | 2 | 0 |

브라우저 검증 요약 JSON은 `artifacts/verification/phase6/integration/phase6e-{manual,automatic,circuit}-browser.json`에 저장했다. 테스트 비밀번호와 fixture token은 JSON에 기록하지 않았다. 데스크톱/모바일 화면 PNG는 `artifacts/verification/phase6/screenshots/phase6e-{manual,automatic,circuit}-{desktop,mobile}.png`에 있다. 캡처 전에 사용자 chip을 가려 계정 식별자를 제외했다.

기존 회귀 증거와 분리해 `tests/test_recovery_automation.py` 12개를 추가 실행했고 모두 통과했다. 이 모듈은 automatic success, 연속 실패 후 breaker, UNKNOWN outcome 재시작 제한, 실행 제한 재검증, CSRF/재인증 circuit reset의 기존 backend 통합 사례를 포함한다.

### Worker soak 잔여 증거

- 기존 900.45초 soak JSON은 보존했다. 3개 Action row 중 2개는 성공으로 기록되어 있고 실제 executor 호출 2회와 성공 2건이 맞는다. 나머지 1개 Action의 종료 상태는 JSON에 보존되지 않았고 당시 임시 DB와 로그도 남아 있지 않아 현재 상태를 읽기 전용으로 재확인할 수 없다. 해당 row는 미확인으로 유지한다.
- 기존 soak에는 전용 Worker 오류 counter가 없었다. 이번 세 브라우저 run에서는 `homepilot.recovery` ERROR logger를 계측했으며 예상하지 못한 Worker 오류는 0건이었다. fixture가 돌려준 `FAILED` 두 응답은 Circuit Breaker 검증용 의도된 실패로 분류했다.
- 이번 실제 브라우저 run의 Action 상태는 수동 `SIMULATED` Dry Run + `SUCCEEDED`, 자동 `SUCCEEDED`, breaker 시나리오 `FAILED` 2건이다. executor 호출은 총 4회이며 중복 호출 0회, breaker OPEN 이후 호출 0회다. 기존 soak의 상태와 이번 결과를 합쳐 표시하지 않았다.
- 세 독립 브라우저 run의 누적 실행 시간은 약 110초였으나, 이는 단일 연속 soak가 아니다. timeout/UNKNOWN outcome, 금지 실행 차단의 별도 근거는 앞서 통과한 backend 통합 테스트에서 재사용했다. 별도 60–180초 연속 Worker soak로 측정하지 않은 CPU/RAM/DB 수치는 이번 결과에 추가하지 않았다.

### 검증 대상 및 잔여 사항

- 현재 로컬 기준 checkout은 작업 시작 SHA `bde9b33e652234c6aca23ec7da4519798a348cc2`였다. 당시 원격은 `0f84dfdf9da5c99501afddf2dfdc39817e3f126f`였고 로컬에는 이미 앞선 보고서 커밋 1개가 있었다.
- 이번 변경은 브라우저 테스트 locator, 격리 E2E harness, 테스트 결과 JSON/PNG, `.gitignore`, 이 보고서로 제한했다. 앞선 Phase 6 자동 복구 JSON을 테스트가 덮어쓴 사실을 확인해 기준 커밋 버전으로 복원했다.
- 최종 로컬 보안 및 회귀 검사, push 이후 GitHub Actions는 아직 결과를 기록하지 않았다. 따라서 이 시점에서 Phase 6 완료나 Phase 7 진입 가능으로 판정하지 않는다.
- 기존 900.45초 soak의 세 번째 Action terminal 상태, 전체 Git 이력 Gitleaks 범위, Ubuntu 운영 검증, 운영 Executor와 Docker 권한 경계는 미완료/운영 이관 상태다.


### ?? Gitleaks 8.30.1 ??

- CI checkout ??? ??? ?? ???? Git checkout ?? ? 49? ???? 4?? ????. ?? checkout? ?? ??? ?? ??/??? ?? ?? snapshot?? ??? ??? 0???. ? ??? ?? ?? ?? ???? ?? Git ?? ??? checkout ??? ???? ???.
- ?? ??? ? `generic-api-key` ?? ?? ??/???? ?? `target_key` ?? incident ?? ?? ?????. ?? ???? ????? ???. ? ?? ? ???? ??? ? checkout snapshot??? ???? ???.
- ??? ? ?? Phase 2 Trivy ??? ?? ???? ?? Python ???? `GPG_KEY` ?????? base image config? `created_by`? `Env`? ??? ???. ?? Python Dockerfile? ? fingerprint? Python source ?? ??? ????. [Docker Official Python ??? ??](https://github.com/docker-library/python/blob/master/3.11/slim-bookworm/Dockerfile), [Docker Official Images ?? ?? ??](https://github.com/docker-library/official-images#security).
- ?? ??, allowlist ?? ?? ??? ?? ???. Gitleaks JSON ??? `artifacts/verification/phase6/security/phase6e-gitleaks-checkout.json` (49??) ? `phase6e-gitleaks-working-tree.json` (?? checkout snapshot)? ??. ?? secret value? redacted??.

### ??/?? ?? ??? ??

- 390px ??? viewport?? ???? CSS viewport, ?? ?? ??, ?? ??? ?? ? document `scrollWidth`? ????. 390px ?? ?? overflow? ???. ??? ??? ?? ??? stitching?? fixed sidebar? ?? ??? ??? ???? viewport ??? ????.
- ?? ?? ??: backend ?? pytest 123 passed, Ruff ?? ??, compileall ??, frontend typecheck/ESLint ??, Vitest 9 passed, production build ??, runtime/dev pip-audit ?? ??? ??? ??, npm audit ??? 0, `docker compose --profile '*' config -q` ??.
- push ? GitHub Actions? ??? ?? ?? ??? ?? ??. ? ?? ?? SHA ? ?? ???? push/CI ?? ? ? ???? ????. ??? Phase 6 ?? ? Phase 7 ??? ?? ?? CI ?? ?? ????.


### ?? UI ?? ? ??? ?? ??

- Circuit UI ??? breaker OPEN ???? ?? `Breaker ?? ??` ??? ???. ? prompt? ???? ?? ??? ?? ??? ????? ???? UI? ??? reset API HTTP 200, ??? `circuit_open=false`, `maximum_attempts=2`, ?? ??? ????. ?? ?? Action count? ??? ??? evaluator? ?? breaker? ?? ? ? ??? ?? ?? ?? ?? ????. reset ?? ? executor ?? ??? ???.
- ?? ?? ? ??? ?? overflow? ????. `.field-grid`? 2? `1fr` intrinsic ?? ?? select ????? ???? ?? ????. ?? `minmax(0,1fr)`? ??? input/select? `min-width:0`? ????. ?? ? ??????breaker ? ????? ??? ? ??? ?? ????. ????? API ?? ??? ??.
- ?? breaker ????? ?? envelope? ??? ??? ??? harness ??? ???? `/recovery/policies.items`? ?? ????. ? ??? ???/Worker ??? ??? ?? circuit run? ???? ??? ?? ??, Action `FAILED` 2?(??? fixture ??), executor 2?, ?? ? Worker ?? 0???.
- ?? ???? suite ? ??? ?? ?? ???? ????. ??/??/?? ?? ??? JSON? ???/???? ??? ? ?? ???? ??? ? ??.

### ?? ?? ??

- GitHub ??? ???? ??? visibility? Public? ?? ????. [bangcepslabs/HomePilot](https://github.com/bangcepslabs/HomePilot)
- workflow? runner ??? push ? ?? workflow metadata? ?? ????. ?? ??? ?? GitHub-hosted Linux runner??? ????? ?? compute ?? ??? USD 0??, ?? ?? ??? ?? ???. ?? runner? ???? push/?? ?? ?? ?? ??? ?? ????.


### ??? ??? ??

- ? ???? ?? FastAPI/fixture/Vite ????? ???? ?? 8094 ? 5173? listen ??? ???. ?? SQLite? ? ??? ?? ????? ???? ????. Docker ????? ?? Docker ???? ???? ???? ???.
- Playwright? ?? trace? ?? `frontend/test-results-phase6e-recovery/`? ? ???? ???? `.gitignore`? ????. ?? ?? ??? ?? ??? ?? ???? ???? ???? ???. ??? ???? ?? Git ???? ???? ???. ?? ??? ????.

## 최종 잔여 검증 갱신 (2026-12-28, 최종 push 대상)

### 브라우저 및 복구 흐름

- 로그인 입력은 `#username` / `#password` ID locator를 사용한다. 실제 로그인 POST 성공, 보호된 `/api/v1/auth/me` 요청 성공, 인증 이후 화면 접근을 확인한다. 실패 시 요청 응답을 기준으로 즉시 실패한다.
- 수동 복구 E2E: 실제 loopback Health 장애 관측으로 Incident를 열고 Dry Run, 재인증, 승인, Worker 실행을 거쳤다. 새 HEALTHY 관측 후 Action `SUCCEEDED`, Incident `RESOLVED`; executor 1회.
- 자동 복구 E2E: TEST 정책 평가가 Action을 생성했고 Worker 실행과 새 HEALTHY 확인을 거쳐 `SUCCEEDED` / `RESOLVED`; executor 1회.
- Circuit Breaker E2E: loopback fixture의 의도된 실패 2회 뒤 breaker가 OPEN됐다. 관리자 재인증과 사유 입력 후 실제 reset API가 200을 반환했고 `RECOVERY_CIRCUIT_RESET` 감사 로그를 확인했다. breaker OPEN 동안 추가 실행은 0회.
- 위 세 브라우저 시나리오의 테스트 계정 정보와 fixture token은 저장된 JSON/PNG에 포함하지 않았다. 기존 123개 backend 테스트도 모두 통과했다. Worker 회귀에는 timeout/UNKNOWN_OUTCOME 재시도 차단, 승인·lease, circuit breaker 및 allowlist 밖 target 실행 차단이 포함된다.

### 별도 단기 Worker 검증

- 기존 900.45초 soak와 별도로 격리 FastAPI/SQLite/loopback fixture에서 60.28초 실행했다. 결과: [phase6e-worker-focused.json](../artifacts/verification/phase6/soak/phase6e-worker-focused.json), 요약: [phase6e-worker-focused.md](../artifacts/verification/phase6/soak/phase6e-worker-focused.md).
- 5개 활성 서비스/정책, API 26건 중 실패 0건. 평균/p95/최대 응답시간은 4.366/14.634/30.574 ms였다.
- Action 1건은 `SUCCEEDED`, verification `SUCCEEDED`; executor 호출 1회, 중복 0회, UNKNOWN_OUTCOME 0건. `homepilot.recovery` ERROR logger 0건.
- Windows Python 프로세스 CPU 평균/최대 5.389%/99.9%, RSS 평균/최대 91,809,423/92,295,168 bytes. SQLite DB는 4,096→450,560 bytes(+446,464), WAL은 894,072→0 bytes였다. 이 값은 Ubuntu/Docker 수치가 아니다.
- 사전 focused harness 실행에서 fixture POST가 HTTP 501을 반환했는데, 원인은 테스트 handler가 잘못된 class에 놓인 harness 결함이었다. handler 배치를 수정하고 위 최종 실행에서 executor 1회와 복구 성공을 확인했다. 제품 Worker 코드 결함은 아니었다.
- 기존 900.45초 soak의 세 번째 Action terminal 상태는 저장 증거에서 빠져 있다. 해당 테스트의 임시 DB/log가 남아 있지 않아 미확인으로 유지한다. 최종 단기 검증 row와 혼합하거나 과거 상태를 추정하지 않았다.

### 최신 원격 검사와 보안

- 최종 대상 branch: `feature/phase-6-recovery`. 첫 검증 push SHA `317ef35af4d703952c6165f4d5109e533aed1972`에서 [기본 CI run 52251254250](https://github.com/bangcepslabs/HomePilot/actions/runs/52251254250) 및 [Docker integration/security run 52251254236](https://github.com/bangcepslabs/HomePilot/actions/runs/52251254236)가 모두 전체 성공했다. 두 run의 head SHA가 해당 커밋과 일치한다.
- 기본 CI: backend pytest, compileall, Ruff, runtime/dev pip-audit, Compose 기본/test profile, runtime image build 및 Trivy가 성공했다. Frontend typecheck, ESLint, Vitest, production build, Playwright, npm audit도 성공했다.
- Docker workflow의 `security-audit`, `docker-integration`, `image-security` 세 job이 전부 성공했다. Gitleaks CI checkout 검사는 성공했고, docker daemon 격리 통합 테스트도 성공했다.
- Trivy v0.77.0 OS/library 검사에서 runtime 및 Collector tag 검사 단계가 High/Critical exit gate를 통과했다. 두 tag는 같은 `docker build --target runtime` 산출물에 붙인 tag이므로 서로 독립적인 이미지 빌드 두 개로 해석하지 않는다. CycloneDX runtime/Collector tag SBOM 2개 생성 Artifact도 업로드됐다. (동일 이미지 산출물의 두 tag.)
- 저장소 visibility는 Public이며 해당 workflow는 GitHub-hosted standard Linux runner를 사용했다. 실행 비용은 추가 결제 없이 공개 저장소 무료 실행 범위로 확인했다. 결제 설정은 변경하지 않았다.
- 로컬 Gitleaks 8.30.1은 checksum 검증된 공식 Windows release로 실행했다. 전체 Git history 결과는 50 commits에서 기존 공개 메타데이터/fixture 관련 4건이며, 이를 무시하거나 CI에서 예외 처리하지 않았다. CI checkout scan은 별도 범위로 성공했다. `.venv` 등 로컬 도구/캐시를 포함한 전체 폴더 scan은 427건을 반환해 checkout 기준 결과로 취급하지 않았다.
- 로컬에서 tracked 및 non-ignored checkout 파일만 모은 현재 snapshot scan도 별도로 수행했고 0건이었다. 이 검사는 전체 Git history 4건과 무관하게 현재 checkout 파일만 대상으로 했다.

### Phase 6 판정

- 핵심 수동 복구, 자동 복구, circuit reset 브라우저 흐름, 별도 단기 Worker 검증, 전체 로컬 회귀 및 두 원격 workflow가 성공했다. Phase 6 기능 개발 완료로 동결할 수 있다.
- 잔여 미확인: 기존 900.45초 soak의 세 번째 Action 종료 상태, Ubuntu 실서버 검증, 운영 Executor 및 Docker daemon 권한 경계. 이들은 운영 적용 전 별도 검증 대상이며 운영 활성화는 하지 않았다.
- Phase 7 개발 준비는 가능하다. Phase 7 구현은 별도 사용자 승인을 기다린다.
- 최종 문서 커밋 SHA와 그 SHA 기준 CI 결과는 이 문서 수정 후 별도 push에서 확인한다.
