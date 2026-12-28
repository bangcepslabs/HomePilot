# 복구 감사 로그

`audit_logs`는 행위자, action request, 서비스 ID 및 target snapshot, action type, policy version, incident, execution mode, 결과, 사유 코드와 UTC 발생 시각을 기록합니다. 비밀번호, 세션 토큰, Docker inspect 원문 또는 환경변수는 기록하지 않습니다.

조회: `GET /api/v1/recovery/audit?service_id=...&limit=50&offset=0` (최대 100건/페이지). 변경·승인·거부·취소·Dry Run·Mock 시뮬레이션이 이벤트로 기록됩니다. 기록은 운영 제어의 승인이나 성공을 뜻하지 않습니다.

보존 기간 및 삭제 정책은 DB 유지보수 정책을 따라야 하며 이번 구현은 감사 기록을 자동 삭제하지 않습니다.

Phase 6-D 자동 복구는 정책별 최신 평가 요약을 `recovery_policy_evaluations` 한 행에 저장합니다. 같은 차단 결과가 매 loop 반복돼도 AuditLog나 Notification을 반복 적재하지 않습니다. `RECOVERY_POLICY_BLOCKED`는 평가 결과/사유가 변할 때, `RECOVERY_AUTOMATIC_ENQUEUED`는 자동 queue row가 생성될 때 기록합니다. `RECOVERY_CIRCUIT_OPENED`는 상태 전이 한 번만 기록하고 `RECOVERY_CIRCUIT_RESET`은 해제 관리자, 서비스, 정책 버전, Incident, reason code 및 UTC 시각을 남깁니다. 자동 queue action은 `request_source=AUTOMATIC_POLICY`, 관리자 없는 요청으로 저장해 승인 주체를 위장하지 않습니다.
