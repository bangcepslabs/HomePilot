# Action Executor 보안 경계

## Phase 8-C durable replay primitive

`SQLiteReplayStore`는 Executor 전용 경로의 별도 SQLite 파일에서 `BEGIN IMMEDIATE` 및 unique request ID로 atomic claim을 수행합니다. DB 오류는 예외로 전파되며 메모리 store로 fallback하지 않습니다. 상태는 `CLAIMED`, `RUNNING`, `SUCCEEDED`, `FAILED`, `UNKNOWN_OUTCOME`으로 기록됩니다. durable singleton lock은 별도 store instance 사이 실행을 직렬화합니다. 프로세스가 실행 중 lock을 가진 채 죽으면 lock은 자동 해제되지 않아 운영자는 실제 동작 여부를 조사하고 별도 복구 절차를 거쳐야 합니다. DB 파일은 private permission을 요구하고 기존 다른 테이블이 있으면 HomePilot DB 공유 가능성으로 거부합니다. `ExecutorAllowlist`는 별도 JSON 파일의 정확한 project/service/fingerprint 항목만 읽으며 보호 컴포넌트 이름을 거부합니다. Guard 생성 시에도 전달된 mapping을 다시 검증합니다.

이 replay store는 아래 TEST loopback transport에서 실제 요청 경로로 사용됩니다. 운영 배치, 백업·복원 후 replay 보전, 장기 장애 복구는 검증되지 않았습니다. 실행 기록을 과거 시점으로 복구하면 replay 방지가 되돌아갈 수 있으므로 운영 Executor를 차단한 상태에서 복원 검토가 필요합니다.

## 현재 경계

HomePilot API 컨테이너에는 Docker Socket을 연결하지 않습니다. 기존 Docker Collector는 읽기 전용 projection만 제공하며 복구 action을 받지 않습니다. `DEVELOPMENT`와 `PRODUCTION` 환경에서는 recovery executor와 자동 복구가 설정 검증 단계에서 거부됩니다. 운영 executor는 없습니다.

Worker와 executor는 `TEST` 환경에서만 허용됩니다. `MOCK`은 외부 명령을 실행하지 않고 `SIMULATED` 결과만 기록합니다. `LOOPBACK_FIXTURE`는 고정된 `phase6-fixture` 서비스의 `RESTART`만 Worker가 요청하며 사용자 제공 URL·Docker ID·명령 문자열을 전달하지 않습니다. 전용 listener는 127.0.0.1에만 bind하고 고정 `/v1/actions` + POST, loopback peer, 4 KiB body, 짧은 envelope 만료, HMAC, 정확한 allowlist/fingerprint, approval verifier와 persistent replay claim을 적용합니다. fixture token은 `SecretStr` 설정으로 읽히며 응답 및 로그에 쓰지 않습니다. 이 transport는 TEST callback만 호출하며 운영 Compose에는 listener나 제어 기능이 없습니다.

## 승인과 실행 검사

Same-Origin 검사, 관리자 세션 및 최근 재인증, 승인 만료, 일회성 approval fingerprint, 대상 설정 snapshot, 정책 버전, idempotency key, 서비스당 활성 요청 제한 및 감사 로그를 적용합니다. Worker는 queue claim 직전 승인·대상·정책·incident·최신 관측·서비스 활성·유지보수·cooldown·action 허용을 다시 평가합니다. 이전 service-ID-only snapshot은 구성 변경 여부를 증명하지 못해 fail-closed로 차단합니다. 승인 소비, attempt 기록, claim은 SQLite transaction으로 처리됩니다.

Worker ID와 lease로 소유권을 확인합니다. lease 연장은 현재 owner만 할 수 있고 만료 작업은 `UNKNOWN_OUTCOME`이 됩니다. 이전 worker의 늦은 응답은 owner/lease 조건 때문에 상태를 덮지 않습니다. timeout, 연결 실패 또는 결과 유실은 자동 재시도하지 않습니다. 승인과 DB 중복 방지는 외부 동작 exactly-once를 보장하지 않습니다.

## 운영 적용 보류

운영 제어를 도입하기 전 별도 설계와 승인이 필요합니다. Docker Authorization Plugin, 제한된 API proxy 또는 최소 권한 Host Agent를 daemon 수준에서 검증해야 합니다. 기본 거부, 조회/action 경로 및 메서드 allowlist, 정규화·우회 차단, 요청 인증, 민감 응답 제거, body 크기와 timeout 제한을 시험해야 합니다. Socket을 별도 컨테이너에 옮기는 것만으로 권한이 제한되지 않으며 해당 구성요소 침해 시 daemon 권한이 남을 수 있습니다.

운영 Collector, executor 및 자동 복구는 비활성 상태입니다. Phase 6-D automatic evaluator는 TEST runtime, 명시적 global enable, MOCK 또는 고정 LOOPBACK_FIXTURE만 허용합니다. evaluator는 executor를 직접 호출하지 않고 `AUTOMATIC_POLICY` queue row만 생성합니다. Worker는 execution mode/source, approval 부재, target fingerprint, 신규 실제 실패 observation, incident, dependency safety attestation, maintenance, circuit, cooldown 및 hourly/daily/incident limit을 executor 직전 transaction에서 다시 확인하고 `ActionAttempt`로 호출 슬롯을 예약합니다. 자동 작업은 RESTART만 허용합니다. core target과 알 수 없는 dependency 안전성은 fail-closed로 차단합니다.

UNKNOWN_OUTCOME 및 최대 시도 후 복구 실패는 durable circuit breaker를 열고 자동 재시도를 막습니다. 재설정은 관리자 session, same-origin, 최근 재인증과 이유 기록을 요구하며 제한 count/cooldown은 지우지 않습니다. 이 격리 구현과 fixture test는 운영 Docker 권한 경계나 운영 서비스 제어를 승인하지 않습니다. 실제 Docker daemon, 운영 서비스 및 외부 알림은 호출하지 않았습니다.


## Phase 8-B Executor 경계 준비

기존 Phase 6 승인, lease, 재검증, UNKNOWN_OUTCOME과 circuit breaker 계약은 유지합니다. `backend/homepilot/services/executor_boundary.py`는 독립된 고정 enum 요청 검증기이며 HMAC 인증, 짧은 유효기간, unique request ID와 replay claim, server-side `(compose_project, service_id)` allowlist, 대상 fingerprint, approval reference, concurrency limit을 확인합니다. 자동 STOP은 거부합니다.

Loopback listener와 durable replay 검사는 TEST에서 구현·검증했지만, 운영 Executor transport/구체 action adapter/독립 OS 프로세스 배치는 아직 없습니다. `SignedControllerApprovalVerifier`는 HMAC 서명 요청의 컨트롤러 승인 신뢰를 전제로 하므로 별도 프로세스 간 독립적인 관리자 승인 검증을 뜻하지 않습니다. 운영 Docker/서비스 제어와 자동 복구는 비활성 상태이고 실제 운영 제어 호출은 0건입니다. 운영 적용에는 daemon 수준 권한 경계, 별도 승인 경로, secret lifecycle, replay DB 백업·복원 절차와 Linux 통합 검증이 필요합니다.

### 2026-12-31 제한된 Docker mTLS 실행 adapter

- `DockerTLSExecutor`는 기존 Guarded Executor HTTP handler에 직접 주입할 수 있는 구체 operation callback이다. HMAC·만료·독립 replay claim·approval/fingerprint 검증을 통과한 envelope만 받아 verified CA 및 client certificate를 이용해 Docker Engine TLS endpoint로 고정된 v1.41 start/stop/restart/inspect 요청을 보낸다.
- transport allowlist에는 `(compose_project, service_id, target_fingerprint, container_id)`를 정확히 지정한다. 실행 직전 fingerprint와 container ID가 일치하지 않으면 네트워크 연결을 만들지 않는다. endpoint는 HTTPS origin만 허용하고 hostname verification을 끌 수 없다. response body 크기와 timeout을 제한하며 원문 daemon 오류를 반환하지 않는다. 자동 STOP은 adapter에서도 다시 거부한다.
- Docker AuthZ의 별도 `homepilot-executor` TLS subject는 같은 target allowlist 파일의 container ID와 고정 GET inspect / POST start·stop·restart route만 사용할 수 있다. create, exec, 다른 container ID, body 포함 요청, encoded path 및 upgrade 요청은 기본 거부한다. allowlist 파일을 읽을 수 없거나 잘못되면 executor 주체는 아무 target도 접근할 수 없다.
- loopback Guarded Executor handler와 TLS adapter callback 연결은 Windows에서 6개 테스트가 통과했다. 신규 mTLS 실서버 검사와 실제 daemon AuthZ 시나리오는 Linux CI에 추가했으며 최신 workflow 결과를 기다리는 중이다. Windows pytest 전체는 237 passed, 3 skipped다. skip은 Linux bubblewrap, Unix socket AuthZ 및 OpenSSL 인증서 생성의 플랫폼 제한이다.
- 여전히 운영 Worker 설정, systemd executor process 및 운영 credentials lifecycle에는 연결하지 않았다. Docker daemon admin TLS subject는 기존처럼 전체 HTTP 권한이 있고 AuthZ의 native gRPC/upgrade 한계도 남는다. 따라서 이것은 격리 검증 가능한 transport/권한 정책 구현의 진전이지 운영 권한 경계 승인이나 production activation이 아니다.
