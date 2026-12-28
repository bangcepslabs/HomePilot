# 복구 정책

서비스별 `RecoveryPolicy`는 허용 동작과 incident 유형, 연속 실패 수, incident 최소 지속시간, 시도 횟수, cooldown, 제한시간, 시간·일별 제한, 승인 필요 여부를 저장합니다. 정책 변경은 관리자 인증, 같은 출처 검사와 최근 비밀번호 재인증을 요구하고 정책 버전을 증가시켜 이전 승인 fingerprint를 무효화합니다.

기본값은 정책 비활성, 허용 동작 없음, 승인 필수입니다. Health Check는 저장된 최신 관측만 읽습니다. 실제 probe나 서비스 변경을 하지 않습니다.

판정은 다음 경우 차단합니다: 서비스 미등록/비활성, 관측 UNKNOWN/STALE/NOT_CONFIGURED/UNAVAILABLE, 확인된 장애 부재, 정책 미허용, 유지보수 구간, 근거 부족, 동시 작업, cooldown/횟수 제한, 대상 허용 목록 미충족. 자동 모드는 항상 비활성입니다.

`POST /api/v1/recovery/dry-run`은 근거와 차단 사유를 기록하되 실행하지 않습니다. `MANUAL_APPROVAL`은 `Idempotency-Key`가 필수입니다. 동일 키 재사용은 동일 요청만 돌려주며 다른 요청에는 409입니다.

## 실행 후 관측 검증

Worker의 executor 완료는 서비스 복구와 별개입니다. executor가 성공을 반환하면 action은 `VERIFYING`으로 전환되며 완료 시각, 검증 시작/기한, service target fingerprint와 마지막 관측 cursor를 저장합니다. 기존 collector가 probe를 시작하기 직전에 기록한 `collection_started_at`이 executor 완료보다 뒤인 실제 관측만 평가합니다. 수집 완료/DB 기록 시각만으로 신규성을 판단하지 않습니다.

START/RESTART는 `recovery_threshold`만큼 서로 다른 새 HEALTHY 관측을 요구하고, adapter가 실행 상태를 제공하면 RUNNING/STARTED도 요구합니다. STOP은 명시적 STOPPED 관측을 작업 성공으로 기록하지만 정상 복구나 incident 해소로 간주하지 않습니다. HEALTH_CHECK 성공은 새 관측을 얻었다는 뜻이며 관측된 Health 상태와 분리합니다. MOCK, 미지원, UNKNOWN, STALE, NOT_CONFIGURED, UNAVAILABLE 및 fingerprint가 달라진 관측은 성공 근거가 아닙니다.

기한까지 최신의 명확한 장애 관측이 지속되면 `FAILED`, 충분한 새 근거가 없으면 `UNKNOWN_OUTCOME`으로 종료합니다. UNKNOWN_OUTCOME은 이후 HEALTHY 관측으로 실행 성공이 되돌려 확정되지 않습니다. incident 상태는 Phase 5 rule engine만 갱신합니다. 검증 worker는 내부 알림과 감사 이벤트만 한 번 기록하고 외부 채널로 보내지 않습니다.

## 자동 정책 평가 및 제한

자동 평가는 `HOMEPILOT_RECOVERY_AUTOMATIC_ENABLED=true`와 executor가 함께 설정된 `TEST` 환경에서만 실행합니다. 기본값은 false, loop 간격은 `HOMEPILOT_RECOVERY_POLICY_INTERVAL_SECONDS=10`입니다. 운영 환경 설정 검증은 executor 및 자동 실행을 계속 거부합니다. 자동 action은 RESTART만 허용하며 approval 미요구 정책과 관리자가 확인한 `automatic_dependencies_verified`를 요구합니다. dependency model이 없거나 확인을 신뢰할 수 없는 경우 기본 false로 차단합니다. HomePilot, Docker 및 database/core target, 비활성 서비스, 유지보수, 허용되지 않은 adapter/service/incident는 실행하지 않습니다.

평가기는 UTC collection start cursor가 전진한 observation만 처리합니다. 같은 row를 반복 평가해 실패 수를 올리지 않으며 healthy, stale, unknown, mock, 품질 오류, fingerprint 변경은 실패 연속성을 초기화합니다. 열린/확인된 Incident의 실제 신규 UNHEALTHY/OFFLINE 관측만 count합니다. 최소 연속 실패와 장애 지속 시간을 모두 만족해야 합니다.

`RecoveryPolicyEvaluation` 한 행을 정책별 현재 평가 상태로 갱신하며 매 간격마다 동일한 차단 로그/알림을 만들지 않습니다. Queue 요청은 `request_source=AUTOMATIC_POLICY`, `execution_mode=AUTOMATIC`, requester/admin approval 없음으로 기록합니다. Queue 고유 활성 제약 및 결정적 idempotency key가 동시 evaluator 중복 생성을 막습니다.

Worker가 executor 직전에 실제 호출 슬롯을 transaction 안에서 다시 예약합니다. `ActionAttempt` count는 서비스 전체 hourly/daily와 Incident별 maximum 제한에 쓰며 executor 응답이 불명확해도 유지합니다. cooldown은 서비스의 가장 최근 executor reservation부터 시작합니다. Dry Run과 queue 생성은 호출 count에 포함하지 않습니다. 수동 action에도 기존 승인, target 및 policy revalidation을 유지합니다.

UNKNOWN_OUTCOME은 즉시 자동 재실행을 막고 breaker를 OPEN으로 전환합니다. 명확한 복구 실패가 Incident별 최대 attempt에 도달한 경우에도 breaker를 엽니다. breaker는 재시작 후 유지되며 자동 HALF_OPEN/재실행은 없습니다. 관리자는 `POST /api/v1/recovery/policies/{service_id}/circuit-breaker/reset`에 8자 이상 사유를 보내고 same-origin, 관리자 세션, 최근 비밀번호 재인증을 통과해야 합니다. Reset은 breaker flag만 닫고 cooldown·시도 수·UNKNOWN_OUTCOME·target/maintenance 조건을 초기화하지 않습니다.

정책 평가 row는 정책별 최신 상태만 저장하고 감사 로그는 결과/사유 상태가 변하거나 실제 자동 작업·breaker 전이가 있을 때만 추가합니다. 정책을 삭제하면 해당 평가 행도 cascade 삭제됩니다. AuditLog와 circuit reset의 관리자 사유는 기존 감사 보존 원칙을 따릅니다.
