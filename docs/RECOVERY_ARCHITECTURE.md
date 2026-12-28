# 복구 시스템 아키텍처

## 범위와 상태 경계

복구 요청, 정책 판정, 관리자 승인, 감사 기록과 실행 상태는 서비스 Health 상태와 별도로 관리합니다. `QUEUED`, `RUNNING`, `VERIFYING`, `FAILED`, `DENIED`, `UNKNOWN_OUTCOME`은 작업 상태입니다. 실행기가 요청을 수락해도 서비스가 복구됐다고 간주하지 않습니다. 성공 응답은 `VERIFYING`으로만 전이하며 실제 Health 관측에 따른 확정은 Phase 6-C 범위입니다.

기본값은 `DRY_RUN`, executor `DISABLED`, 자동 복구 비활성입니다. Worker와 fixture executor는 `TEST` 환경에서만 실행할 수 있습니다. 운영 executor, Docker daemon 제어, 자동 복구는 구현·활성화하지 않았습니다.

## 데이터 흐름

1. 관측기와 Health Check가 `ServiceObservation`을 기록합니다.
2. Dry Run은 관측 신선도, incident, 정책, cooldown, 시도 제한, 유지보수 구간 및 활성 요청을 검사합니다.
3. 승인 요청은 서비스 대상 구성의 SHA-256 snapshot과 정책 버전을 고정합니다. 관리자 승인 레코드는 fingerprint, 관리자 ID 및 만료 시각으로 요청에 결합됩니다. 이전 형식의 service-ID-only 요청은 target 불변성을 입증하지 못하므로 실행 전 차단합니다.
4. `/execute`는 executor를 기다리지 않고 승인된 요청을 `QUEUED`로 전환합니다.
5. Worker는 조건부 SQLite UPDATE로 queue 항목을 원자적으로 claim하고 worker ID와 lease를 저장합니다. 실행 직전 승인, fingerprint, 만료, 서비스 snapshot, 정책 버전, 서비스 활성, incident, 최신 Health, 유지보수, cooldown 및 허용 action을 재검사합니다.
6. 승인은 claim transaction 안에서 한 번 소비되고 attempt와 감사 이벤트가 executor 호출 전에 commit됩니다.
7. TEST 전용 Mock은 외부 동작 없이 `SIMULATED`를 기록합니다. TEST 전용 loopback fixture는 고정된 `phase6-fixture` 서비스, `RESTART` action, `127.0.0.1` 및 고정 HTTP path만 허용합니다. 설정된 test token으로 fixture 요청을 인증합니다.
8. Fixture 성공 응답은 `VERIFYING`, 명시된 실패는 `FAILED`, 거부는 `DENIED`, timeout·연결 실패·해석할 수 없는 응답은 `UNKNOWN_OUTCOME`으로 남습니다. 불확실한 작업은 자동 재시도하지 않습니다.

## 동시성, lease 및 재시작

- SQLite 조건부 claim으로 동일 queue 항목에 대한 경합을 막습니다. DB partial unique index는 서비스당 활성 복구 요청을 하나로 제한합니다.
- Worker ID 소유권과 만료 시각이 일치할 때만 heartbeat로 lease를 연장합니다.
- lease가 만료된 `RUNNING` 요청은 `UNKNOWN_OUTCOME`으로 바뀌며 다시 queue로 돌리지 않습니다.
- 완료 결과는 같은 worker ID의 유효한 lease가 남아 있을 때만 기록합니다. lease를 잃은 이전 worker의 늦은 응답은 상태를 덮어쓰지 못합니다.
- 프로세스 재시작 시 중단된 `RUNNING`만 `UNKNOWN_OUTCOME`으로 전환합니다. `VERIFYING`은 보존하며 새 관측으로 후속 확정하는 기능은 Phase 6-C에서 다룹니다.

이 구조는 중복 실행 위험을 줄이고 결과가 모호한 경우 사람 확인으로 보냅니다. 외부 action의 exactly-once 실행을 보장한다고 주장하지 않습니다.

## 캐릭터 및 서비스 상태

서비스 Health와 작업 상태는 독립적으로 표시합니다. 복구 요청은 `/api/v1/characters/states`의 `recovery_action` 및 `recovery_status` overlay로만 표현하며 실행 중이라는 이유로 서비스 `WORKING`을 만들지 않습니다. `UNKNOWN` 또는 `STALE` 관측은 복구 실행 근거로 허용되지 않습니다.

## 이후 단계

- Phase 6-C: 새 Health 관측으로 복구를 확정하고 incident 종료·복구 알림 연결
- Phase 6-D: 자동 정책 평가, cooldown, 실행 제한, circuit breaker
- Phase 6-E: browser E2E, migration·운영 데이터 보존, 15분 worker soak, CI 및 보안 검증
- Phase 8: 승인된 운영 Docker/host executor 권한 경계 검증
