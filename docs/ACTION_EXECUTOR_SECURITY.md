# Action Executor 보안 경계

## Phase 8-C durable replay primitive

`SQLiteReplayStore`는 Executor 전용 경로의 별도 SQLite 파일에서 `BEGIN IMMEDIATE` 및 unique request ID로 atomic claim을 수행합니다. DB 오류는 예외로 전파되며 메모리 store로 fallback하지 않습니다. 시작/완료/실행 불명 상태는 `CLAIMED`, `RUNNING`, `SUCCEEDED`, `FAILED`, `UNKNOWN_OUTCOME`으로 남길 수 있습니다. durable singleton lock은 독립된 store instance 사이 실행을 직렬화합니다. 프로세스가 lock 해제 전에 죽으면 lock은 안전하게 계속 유지되므로, 실제 실행 여부를 수동 조사하기 전에는 운영자가 lock을 해제하면 안 됩니다. DB 파일은 private permission을 요구하고 기존 다른 테이블이 있으면 HomePilot DB 공유 가능성으로 거부합니다. `ExecutorAllowlist`는 별도 JSON 파일의 정확한 project/service/fingerprint 항목만 읽으며 HomePilot 핵심 컴포넌트 이름을 거부하고 Linux에서 group/world 쓰기 가능한 파일을 거부합니다.

이것은 Executor transport나 Docker 권한 경계가 아닙니다. 운영 Docker transport, daemon-side authorization, durable store backup/restore와 독립 프로세스 동시성은 구현/검증되지 않았습니다. 운영 실행 및 자동 STOP은 계속 비활성입니다. 실행 기록을 과거 시점으로 복구하면 replay 방지가 되돌아갈 수 있으므로 Executor를 차단한 상태에서 복원 검토가 필요합니다.

## 현재 경계

HomePilot API 컨테이너에는 Docker Socket을 연결하지 않습니다. 기존 Docker Collector는 읽기 전용 projection만 제공하며 복구 action을 받지 않습니다. `DEVELOPMENT`와 `PRODUCTION` 환경에서는 recovery executor와 자동 복구가 설정 검증 단계에서 거부됩니다. 운영 executor는 없습니다.

Worker와 executor는 `TEST` 환경에서만 허용됩니다. `MOCK`은 외부 명령을 실행하지 않고 `SIMULATED` 결과만 기록합니다. `LOOPBACK_FIXTURE`는 고정된 `phase6-fixture` 서비스의 `RESTART`만 받으며, 사용자 제공 URL·Docker ID·명령 문자열을 사용하지 않습니다. 대상은 127.0.0.1의 고정 path이고 요청에는 최소 32자 test-only token이 필요합니다. token은 `SecretStr` 설정으로 읽히며 응답 및 로그에 쓰지 않습니다. Fixture mode는 테스트 설정이므로 운영 권한 경계의 대체물이 아닙니다.

## 승인과 실행 검사

Same-Origin 검사, 관리자 세션 및 최근 재인증, 승인 만료, 일회성 approval fingerprint, 대상 설정 snapshot, 정책 버전, idempotency key, 서비스당 활성 요청 제한 및 감사 로그를 적용합니다. Worker는 queue claim 직전 승인·대상·정책·incident·최신 관측·서비스 활성·유지보수·cooldown·action 허용을 다시 평가합니다. 이전 service-ID-only snapshot은 구성 변경 여부를 증명하지 못해 fail-closed로 차단합니다. 승인 소비, attempt 기록, claim은 SQLite transaction으로 처리됩니다.

Worker ID와 lease로 소유권을 확인합니다. lease 연장은 현재 owner만 할 수 있고 만료 작업은 `UNKNOWN_OUTCOME`이 됩니다. 이전 worker의 늦은 응답은 owner/lease 조건 때문에 상태를 덮지 않습니다. timeout, 연결 실패 또는 결과 유실은 자동 재시도하지 않습니다. 승인과 DB 중복 방지는 외부 동작 exactly-once를 보장하지 않습니다.

## 운영 적용 보류

운영 제어를 도입하기 전 별도 설계와 승인이 필요합니다. Docker Authorization Plugin, 제한된 API proxy 또는 최소 권한 Host Agent를 daemon 수준에서 검증해야 합니다. 기본 거부, 조회/action 경로 및 메서드 allowlist, 정규화·우회 차단, 요청 인증, 민감 응답 제거, body 크기와 timeout 제한을 시험해야 합니다. Socket을 별도 컨테이너에 옮기는 것만으로 권한이 제한되지 않으며 해당 구성요소 침해 시 daemon 권한이 남을 수 있습니다.

운영 Collector, executor 및 자동 복구는 비활성 상태입니다. Phase 6-D automatic evaluator는 TEST runtime, 명시적 global enable, MOCK 또는 고정 LOOPBACK_FIXTURE만 허용합니다. evaluator는 executor를 직접 호출하지 않고 `AUTOMATIC_POLICY` queue row만 생성합니다. Worker는 execution mode/source, approval 부재, target fingerprint, 신규 실제 실패 observation, incident, dependency safety attestation, maintenance, circuit, cooldown 및 hourly/daily/incident limit을 executor 직전 transaction에서 다시 확인하고 `ActionAttempt`로 호출 슬롯을 예약합니다. 자동 작업은 RESTART만 허용합니다. core target과 알 수 없는 dependency 안전성은 fail-closed로 차단합니다.

UNKNOWN_OUTCOME 및 최대 시도 후 복구 실패는 durable circuit breaker를 열고 자동 재시도를 막습니다. 재설정은 관리자 session, same-origin, 최근 재인증과 이유 기록을 요구하며 제한 count/cooldown은 지우지 않습니다. 이 격리 구현과 fixture test는 운영 Docker 권한 경계나 운영 서비스 제어를 승인하지 않습니다. 실제 Docker daemon, 운영 서비스 및 외부 알림은 호출하지 않았습니다.


## Phase 8-B Executor 경계 준비

기존 Phase 6 승인, lease, 재검증, UNKNOWN_OUTCOME과 circuit breaker 계약은 유지합니다. `backend/homepilot/services/executor_boundary.py`는 독립된 고정 enum 요청 검증기이며 HMAC 인증, 짧은 유효기간, unique request ID와 replay claim, server-side `(compose_project, service_id)` allowlist, 대상 fingerprint, approval reference, concurrency limit을 확인합니다. 자동 STOP은 거부합니다.

현재 코드에는 listener, Compose service, durable replay store 또는 실제 명령 실행이 없습니다. `MemoryReplayStore`는 테스트 용도이며 production에 사용할 수 없습니다. 이 모듈은 실제 Executor나 daemon 권한 경계의 구현 완료를 뜻하지 않습니다. 운영 Executor와 자동 복구는 비활성 상태이고 실제 운영 제어 호출은 0건입니다. 운영 적용은 별도 Phase 8-D/8-E 검증과 승인이 필요합니다.
