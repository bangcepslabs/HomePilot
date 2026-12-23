# 복구 정책

서비스별 `RecoveryPolicy`는 허용 동작과 incident 유형, 연속 실패 수, incident 최소 지속시간, 시도 횟수, cooldown, 제한시간, 시간·일별 제한, 승인 필요 여부를 저장합니다. 정책 변경은 관리자 인증, 같은 출처 검사와 최근 비밀번호 재인증을 요구하고 정책 버전을 증가시켜 이전 승인 fingerprint를 무효화합니다.

기본값은 정책 비활성, 허용 동작 없음, 승인 필수입니다. Health Check는 저장된 최신 관측만 읽습니다. 실제 probe나 서비스 변경을 하지 않습니다.

판정은 다음 경우 차단합니다: 서비스 미등록/비활성, 관측 UNKNOWN/STALE/NOT_CONFIGURED/UNAVAILABLE, 확인된 장애 부재, 정책 미허용, 유지보수 구간, 근거 부족, 동시 작업, cooldown/횟수 제한, 대상 허용 목록 미충족. 자동 모드는 항상 비활성입니다.

`POST /api/v1/recovery/dry-run`은 근거와 차단 사유를 기록하되 실행하지 않습니다. `MANUAL_APPROVAL`은 `Idempotency-Key`가 필수입니다. 동일 키 재사용은 동일 요청만 돌려주며 다른 요청에는 409입니다.
