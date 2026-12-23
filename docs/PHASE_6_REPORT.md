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
