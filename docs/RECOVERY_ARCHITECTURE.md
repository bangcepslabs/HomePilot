# 복구 시스템 아키텍처

## 범위와 상태 경계

복구 요청, 정책 판정, 관리자 승인, 감사 기록과 실행 상태는 서비스 Health 상태와 별도로 관리합니다. `QUEUED`, `RUNNING`, `VERIFYING`, `FAILED`, `DENIED`, `UNKNOWN_OUTCOME`은 작업 상태입니다. 실행기가 요청을 수락해도 서비스가 복구됐다고 간주하지 않습니다. 성공 응답은 `VERIFYING`으로만 전이하며 실제 Health 관측에 따른 확정은 Phase 6-C 범위입니다.

기본값은 `DRY_RUN`, executor `DISABLED`, 자동 복구 비활성입니다. Action Worker와 자동 정책 평가는 `TEST` 환경에서만 격리 executor와 전역 자동 실행 설정을 모두 켜야 동작합니다. 운영 executor, Docker daemon 제어, 운영 자동 복구는 구현·활성화하지 않았습니다.

## 데이터 흐름

1. 관측기와 Health Check가 `ServiceObservation`을 기록합니다.
2. Dry Run은 관측 신선도, incident, 정책, cooldown, 시도 제한, 유지보수 구간 및 활성 요청을 검사합니다.
3. 승인 요청은 서비스 대상 구성의 SHA-256 snapshot과 정책 버전을 고정합니다. 관리자 승인 레코드는 fingerprint, 관리자 ID 및 만료 시각으로 요청에 결합됩니다. 이전 형식의 service-ID-only 요청은 target 불변성을 입증하지 못하므로 실행 전 차단합니다.
4. `/execute`는 executor를 기다리지 않고 승인된 요청을 `QUEUED`로 전환합니다.
5. Worker는 조건부 SQLite UPDATE로 queue 항목을 원자적으로 claim하고 worker ID와 lease를 저장합니다. 실행 직전 승인, fingerprint, 만료, 서비스 snapshot, 정책 버전, 서비스 활성, incident, 최신 Health, 유지보수, cooldown 및 허용 action을 재검사합니다.
6. 승인은 claim transaction 안에서 한 번 소비되고 attempt와 감사 이벤트가 executor 호출 전에 commit됩니다.
7. TEST 전용 Mock은 외부 동작 없이 `SIMULATED`를 기록합니다. TEST 전용 loopback fixture는 고정된 `phase6-fixture` 서비스, `RESTART` action, `127.0.0.1` 및 고정 HTTP path만 허용합니다. 설정된 test token으로 fixture 요청을 인증합니다.
8. Fixture 성공 응답은 `VERIFYING`, 명시된 실패는 `FAILED`, 거부는 `DENIED`, timeout·연결 실패·해석할 수 없는 응답은 `UNKNOWN_OUTCOME`으로 남습니다. 불확실한 작업은 자동 재시도하지 않습니다.
9. 실행 완료 시각과 검증 deadline을 UTC로 저장합니다. 기존 Health collector가 probe 시작 전에 기록한 수집 시각과 service target fingerprint를 `ServiceObservation`에 보관합니다. 검증기는 executor 완료 이후 시작된 실제 관측만 읽으며 별도 probe나 executor 호출을 하지 않습니다.
10. 검증기는 관측 ID/시각 cursor를 조건부 갱신하여 같은 관측을 두 번 세지 않습니다. 대상 fingerprint 불일치, MOCK/미지원 source, 품질 불량, UNKNOWN/STALE/NOT_CONFIGURED/UNAVAILABLE 관측은 성공 근거가 아닙니다. 대상이 바뀌거나 비활성화되면 `BLOCKED`로 종료합니다.
11. START/RESTART는 서로 다른 신규 HEALTHY 관측을 service recovery threshold 횟수만큼 확인합니다. adapter가 실행 상태를 제공하는 경우 RUNNING/STARTED도 요구합니다. STOP은 신규 STOPPED 관측으로만 작업을 완료하고 Healthy 복구나 incident 해소로 표현하지 않습니다. HEALTH_CHECK는 실제 신규 관측 완료를 기록하되 서비스가 HEALTHY라고 주장하지 않습니다.
12. deadline까지 최신의 명확한 장애 관측이 계속되면 `FAILED`, 충분한 새 근거가 없으면 `UNKNOWN_OUTCOME`입니다. 결과 알림과 감사 행은 terminal compare-and-set transaction에서 한 번만 작성하며 알림은 in-app outbox에만 추가합니다.
13. 자동 정책 loop는 설정된 간격(기본 10초)으로 Incident가 열린 서비스 정책을 평가합니다. 서비스별 `RecoveryPolicyEvaluation` 행에 마지막 관측 cursor, 연속 실패, 마지막 판정/사유, 실행 제한 수와 cooldown을 덮어써 같은 차단 상태를 반복 로그로 적재하지 않습니다. 정책이 허용되면 `request_source=AUTOMATIC_POLICY`, requester 없음, `execution_mode=AUTOMATIC`인 요청을 같은 queue에 넣습니다. Loop는 executor를 호출하지 않습니다.
14. 자동 실행은 TEST runtime, 전역 자동 허용, TEST executor, approval 미요구, 명시적 dependency safety attestation, 서비스·incident allowlist, 새 실제 장애 관측, 시간·일·incident 제한, cooldown, maintenance와 breaker CLOSED를 모두 요구합니다. 자동 동작은 RESTART만 허용합니다. 알려진 core target 이름과 Docker adapter는 차단합니다. 의존 관계 모델이 없으므로 확인하지 않은 서비스 의존성은 fail-closed로 차단합니다.
15. Worker는 실제 executor 호출 직전 같은 DB transaction에서 cooldown/시간·일/incident 시도를 다시 확인하고 `ActionAttempt`를 만들어 실행 슬롯을 예약합니다. 이 행에는 성공·실패·불확실 결과가 모두 포함되어 재시작이나 timeout으로 limit이 초기화되지 않습니다.
16. 자동 작업의 명시적/검증된 실패 후 Incident별 최대 시도에 도달하거나 executor 결과가 `UNKNOWN_OUTCOME`이면 영속 breaker를 OPEN으로 바꾸고 관리자 알림/감사 로그를 한 번 생성합니다. OPEN은 자동 재시작으로 해제되지 않습니다. 관리자는 same-origin, 최근 재인증 및 이유 입력을 거쳐 수동 해제할 수 있지만 시도 횟수와 cooldown을 초기화하지 않습니다.

## 동시성, lease 및 재시작

- SQLite 조건부 claim으로 동일 queue 항목에 대한 경합을 막습니다. DB partial unique index는 서비스당 활성 복구 요청을 하나로 제한합니다.
- Worker ID 소유권과 만료 시각이 일치할 때만 heartbeat로 lease를 연장합니다.
- lease가 만료된 `RUNNING` 요청은 `UNKNOWN_OUTCOME`으로 바뀌며 다시 queue로 돌리지 않습니다.
- 완료 결과는 같은 worker ID의 유효한 lease가 남아 있을 때만 기록합니다. lease를 잃은 이전 worker의 늦은 응답은 상태를 덮어쓰지 못합니다.
- 프로세스 재시작 시 중단된 `RUNNING`만 `UNKNOWN_OUTCOME`으로 전환합니다. `VERIFYING`과 deadline/cursor는 보존되고 worker가 재시작된 뒤 새 관측으로 다시 평가합니다. `UNKNOWN_OUTCOME`은 정상 관측만으로 실행을 성공으로 바꾸지 않습니다.

이 구조는 중복 실행 위험을 줄이고 결과가 모호한 경우 사람 확인으로 보냅니다. 외부 action의 exactly-once 실행을 보장한다고 주장하지 않습니다.

## 캐릭터 및 서비스 상태

서비스 Health와 작업 상태는 독립적으로 표시합니다. 복구 요청은 `/api/v1/characters/states`의 `recovery_action` 및 `recovery_status` overlay로만 표현하며 실행 중이라는 이유로 서비스 `WORKING`을 만들지 않습니다. `UNKNOWN` 또는 `STALE` 관측은 복구 실행 근거로 허용되지 않습니다.

## Phase 6-C 범위와 이후 단계

- Phase 6-C는 기존 incident rule engine과 Health collector를 재사용합니다. 검증 worker는 incident를 직접 변경하지 않으며, incident는 기존 규칙의 정상 관측 횟수가 충족될 때만 RESOLVED가 됩니다.
- Phase 6-D 로컬 구현: TEST 전용 자동 정책 loop, 자동 queue 요청, 원자적 실행 제한 재검사, breaker 및 관리자 수동 해제. 전체 Phase 6 완료는 아닙니다.
- Phase 6-E: browser E2E, migration·운영 데이터 보존, 15분 worker soak, CI 및 보안 검증
- Phase 8: 승인된 운영 Docker/host executor 권한 경계 검증
