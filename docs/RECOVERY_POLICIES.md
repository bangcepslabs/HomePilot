# 복구 정책

서비스별 `RecoveryPolicy`는 허용 동작과 incident 유형, 연속 실패 수, incident 최소 지속시간, 시도 횟수, cooldown, 제한시간, 시간·일별 제한, 승인 필요 여부를 저장합니다. 정책 변경은 관리자 인증, 같은 출처 검사와 최근 비밀번호 재인증을 요구하고 정책 버전을 증가시켜 이전 승인 fingerprint를 무효화합니다.

기본값은 정책 비활성, 허용 동작 없음, 승인 필수입니다. Health Check는 저장된 최신 관측만 읽습니다. 실제 probe나 서비스 변경을 하지 않습니다.

판정은 다음 경우 차단합니다: 서비스 미등록/비활성, 관측 UNKNOWN/STALE/NOT_CONFIGURED/UNAVAILABLE, 확인된 장애 부재, 정책 미허용, 유지보수 구간, 근거 부족, 동시 작업, cooldown/횟수 제한, 대상 허용 목록 미충족. 자동 모드는 항상 비활성입니다.

`POST /api/v1/recovery/dry-run`은 근거와 차단 사유를 기록하되 실행하지 않습니다. `MANUAL_APPROVAL`은 `Idempotency-Key`가 필수입니다. 동일 키 재사용은 동일 요청만 돌려주며 다른 요청에는 409입니다.

## 실행 후 관측 검증

Worker의 executor 완료는 서비스 복구와 별개입니다. executor가 성공을 반환하면 action은 `VERIFYING`으로 전환되며 완료 시각, 검증 시작/기한, service target fingerprint와 마지막 관측 cursor를 저장합니다. 기존 collector가 probe를 시작하기 직전에 기록한 `collection_started_at`이 executor 완료보다 뒤인 실제 관측만 평가합니다. 수집 완료/DB 기록 시각만으로 신규성을 판단하지 않습니다.

START/RESTART는 `recovery_threshold`만큼 서로 다른 새 HEALTHY 관측을 요구하고, adapter가 실행 상태를 제공하면 RUNNING/STARTED도 요구합니다. STOP은 명시적 STOPPED 관측을 작업 성공으로 기록하지만 정상 복구나 incident 해소로 간주하지 않습니다. HEALTH_CHECK 성공은 새 관측을 얻었다는 뜻이며 관측된 Health 상태와 분리합니다. MOCK, 미지원, UNKNOWN, STALE, NOT_CONFIGURED, UNAVAILABLE 및 fingerprint가 달라진 관측은 성공 근거가 아닙니다.

기한까지 최신의 명확한 장애 관측이 지속되면 `FAILED`, 충분한 새 근거가 없으면 `UNKNOWN_OUTCOME`으로 종료합니다. UNKNOWN_OUTCOME은 이후 HEALTHY 관측으로 실행 성공이 되돌려 확정되지 않습니다. incident 상태는 Phase 5 rule engine만 갱신합니다. 검증 worker는 내부 알림과 감사 이벤트만 한 번 기록하고 외부 채널로 보내지 않습니다.
