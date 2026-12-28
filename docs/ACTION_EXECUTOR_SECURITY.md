# Action Executor 보안 경계

## 현재 경계

HomePilot API 컨테이너에는 Docker Socket을 연결하지 않습니다. 기존 Docker Collector는 읽기 전용 projection만 제공하며 복구 action을 받지 않습니다. `DEVELOPMENT`와 `PRODUCTION` 환경에서는 recovery executor와 자동 복구가 설정 검증 단계에서 거부됩니다. 운영 executor는 없습니다.

Worker와 executor는 `TEST` 환경에서만 허용됩니다. `MOCK`은 외부 명령을 실행하지 않고 `SIMULATED` 결과만 기록합니다. `LOOPBACK_FIXTURE`는 고정된 `phase6-fixture` 서비스의 `RESTART`만 받으며, 사용자 제공 URL·Docker ID·명령 문자열을 사용하지 않습니다. 대상은 127.0.0.1의 고정 path이고 요청에는 최소 32자 test-only token이 필요합니다. token은 `SecretStr` 설정으로 읽히며 응답 및 로그에 쓰지 않습니다. Fixture mode는 테스트 설정이므로 운영 권한 경계의 대체물이 아닙니다.

## 승인과 실행 검사

Same-Origin 검사, 관리자 세션 및 최근 재인증, 승인 만료, 일회성 approval fingerprint, 대상 설정 snapshot, 정책 버전, idempotency key, 서비스당 활성 요청 제한 및 감사 로그를 적용합니다. Worker는 queue claim 직전 승인·대상·정책·incident·최신 관측·서비스 활성·유지보수·cooldown·action 허용을 다시 평가합니다. 이전 service-ID-only snapshot은 구성 변경 여부를 증명하지 못해 fail-closed로 차단합니다. 승인 소비, attempt 기록, claim은 SQLite transaction으로 처리됩니다.

Worker ID와 lease로 소유권을 확인합니다. lease 연장은 현재 owner만 할 수 있고 만료 작업은 `UNKNOWN_OUTCOME`이 됩니다. 이전 worker의 늦은 응답은 owner/lease 조건 때문에 상태를 덮지 않습니다. timeout, 연결 실패 또는 결과 유실은 자동 재시도하지 않습니다. 승인과 DB 중복 방지는 외부 동작 exactly-once를 보장하지 않습니다.

## 운영 적용 보류

운영 제어를 도입하기 전 별도 설계와 승인이 필요합니다. Docker Authorization Plugin, 제한된 API proxy 또는 최소 권한 Host Agent를 daemon 수준에서 검증해야 합니다. 기본 거부, 조회/action 경로 및 메서드 allowlist, 정규화·우회 차단, 요청 인증, 민감 응답 제거, body 크기와 timeout 제한을 시험해야 합니다. Socket을 별도 컨테이너에 옮기는 것만으로 권한이 제한되지 않으며 해당 구성요소 침해 시 daemon 권한이 남을 수 있습니다.

현재 단계에서는 운영 Collector 및 executor를 활성화하지 않고 실제 Docker daemon, 운영 서비스 또는 외부 알림을 호출하지 않습니다. Phase 6-C 검증기는 기존에 저장된 Health observation만 소비하며 probe나 executor를 다시 실행하지 않습니다. 수집 시작시각, target fingerprint, UTC 완료 시각/deadline, 관측 cursor를 확인하고 중복·오래된·다른 대상 관측을 제외합니다. terminal 결과와 감사/in-app 알림은 조건부 갱신 transaction에서 기록됩니다. 이 검증은 TEST loopback fixture와 격리 FastAPI/SQLite에서만 수행했고 운영 Docker 권한 경계를 입증하지 않습니다. Phase 6-D 자동 정책 평가는 시작하지 않았습니다.
