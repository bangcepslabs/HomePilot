# 알림 시스템 아키텍처

## 책임과 흐름

알림 엔진은 기존 `HostMetric`, `ServiceObservation` 및 서비스 레지스트리의 최신 표본을 읽는다. 메트릭이나 Health Check를 다시 요청하거나 별도 collector를 만들지 않는다. 2초 주기의 단일 asyncio 작업이 동기 SQLite 평가와 전송을 worker thread에서 수행한다. 평가 중에는 최신 데이터의 측정 시각을 저장해 같은 표본을 반복 계산하지 않는다.

1. 수집기와 서비스 모니터가 기존 저장 구조에 표본을 기록한다.
2. 규칙 엔진은 새 표본에서만 조건을 계산한다. 데이터가 UNKNOWN, 미구성, 비활성 또는 오래된 경우 정상/0으로 추정하지 않는다.
3. 지속 시간과 연속 표본 조건을 모두 충족하면 `(규칙, 대상)`별 활성 장애 사건을 SQLite partial unique index로 한 건만 연다.
4. 장애, 심각도 상승, cooldown 경과 알림, 복구 전환은 내부 알림과 notification delivery outbox에 기록한다.
5. 전송 작업은 규칙에 지정된 활성 채널로 제한된 timeout과 재시도 정책을 적용한다. 이 작업은 메트릭 수집 및 API 요청과 별도 worker thread에서 동작한다.

## 규칙 평가

지원 유형은 CPU, MEMORY, DISK, SERVICE_HEALTH, SERVICE_EXECUTION, RESPONSE_TIME, TASK_FAILURE, COLLECTOR, DATA_FRESHNESS다. 기본 호스트 CPU는 80%/5분 경고와 95%/3분 장애, 메모리는 85%/5분과 95%/3분, 디스크는 85%/95%를 권장값으로 만든다. 서비스 등록 시 Health 규칙은 서비스의 연속 실패 및 복구 표본 설정을 사용한다.

지속 시간 판단은 현재 수집 간격의 연속 표본에서 계산한다. 중간에 3개 수집 주기보다 긴 표본 공백이 있으면 연속 지속 시간을 초기화한다. 서비스 Health는 기존 Health 상태와 `ServiceObservation`을 사용한다. 장애 확인(ACKNOWLEDGED)은 장애 자체를 복구하지 않는다. 정상 관측이 복구 표본 수에 도달해야 RESOLVED 된다.

UNKNOWN, STALE, UNAVAILABLE, NOT_CONFIGURED 및 비활성 서비스는 일반 metric/Health 규칙에서 제외된다. `DATA_FRESHNESS`는 마지막 관측 시각이 신선도 제한을 넘었을 때만 별도 장애로 판단한다. Docker Collector는 기본 미구성이므로 이를 정상 또는 실패로 임의 추정하지 않는다.

## 상태 저장 및 동시성

`AlertRuleState`는 현재 평가 조건, 연속 breach/recovery 표본, 마지막 데이터/평가/알림 시각을 저장한다. `Incident`는 OPEN, ACKNOWLEDGED, RESOLVED 상태와 첫/최근 관측, severity, 실제 관측값, 원인, 복구 시각 및 종료 사유를 보존한다. 활성 사건에는 `(rule_id, target_key)` partial unique index를 둔다. 여러 프로세스를 동시에 운영하는 구성은 현재 지원하지 않으며 SQLite 단일 애플리케이션 worker가 기준이다.

규칙 삭제는 이미 발생한 사건을 삭제하지 않고 `rule_id` 연결만 해제한다. 규칙 비활성화 또는 관측 서비스 비활성화는 장애를 복구 처리하지 않는다. 서비스 장애와 복구 시 `ServiceEvent` 기록도 추가한다.

## Outbox와 전달 보장

채널 전달 상태는 PENDING, SENDING, SENT, FAILED다. 전송 오류는 최대 5회, exponential backoff를 적용하며 429 응답은 정수 또는 HTTP-date `Retry-After`를 최대 1시간으로 제한해 반영한다. 기본 제한은 전역 분당 30건, 채널별 분당 10건이다. 장애별 cooldown과 재알림 주기를 별도로 적용한다.

프로세스 시작 시 SENDING 행을 PENDING으로 복구한다. 원격 서비스가 요청을 수신한 직후 HomePilot이 중단되면 재시도에서 중복 메시지가 갈 수 있으므로 정확히 한 번 전달은 보장하지 않는다. 전송 응답은 5초 안에 처리하고 원격 응답 본문은 저장하지 않는다.

## 채널

- 내부 알림: 기본 활성. 데이터베이스 notification 목록으로 제공한다.
- Telegram: 선택 기능. bot token과 chat ID는 각각 `HOMEPILOT_TELEGRAM_BOT_TOKEN`, `HOMEPILOT_TELEGRAM_CHAT_ID` 환경변수에만 둔다. API 응답/로그에는 포함하지 않는다.
- ntfy: 선택 기능. 채널 설정에서는 server URL과 Topic을 보관하되 API 응답에서는 Topic을 노출하지 않는다. 정확한 호스트를 `HOMEPILOT_NOTIFICATION_ALLOWED_HOSTS` 또는 명시적 사설망 허용 목록에 등록해야 한다. HTTPS, 포트 443, credentials/query 차단, redirect 거부, DNS 결과 검증 후 IP 고정 접속을 적용한다. loopback/link-local/metadata 대역은 항상 차단한다.

외부 채널은 기본 비활성이고 자격정보가 설정되지 않으면 전송 성공으로 취급하지 않는다. 이번 Phase 검증은 격리 mock transport만 사용하며 실제 Telegram/ntfy 계정에는 보내지 않는다.

## 보존

기본값은 notification 365일, resolved incident 365일, delivery 이력 90일이다. 보존 만료 데이터는 기존 정리 작업에서 500건 batch로 제거한다. OPEN/ACKNOWLEDGED 장애와 규칙, 규칙 상태는 보존 기간 정리 대상이 아니다. 사용자/API 삭제와 자동 복구는 별개다.
