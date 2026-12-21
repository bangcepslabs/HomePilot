# 외부 서비스 연동 계약 조사

실제 서비스에 네트워크 요청을 보내지 않고 소스 및 공식 문서를 확인했습니다. 기존 프로젝트 파일은 변경하지 않았습니다.

## BlogPilot

- `/health`: 앱 생존을 반환하며 Worker/콘텐츠 상태는 포함하지 않습니다.
- `/api/v1/generation-jobs/{job_id}`: generation job 상태 조회 route가 있으나 job 식별자가 필요하고 worker heartbeat/게시 상태 전체를 대체하지 않습니다. 외부 인증 계약으로 보장되는지 별도 검토 전에는 사용하지 않습니다.
- `/api/v1/admin/tistory/status`: worker state, heartbeat 시각, 마지막 성공/실패를 반환하도록 구현되어 있습니다. Admin 세션 가드 및 안정적 외부 계약을 확인한 후에만 연결해야 합니다.
- Worker heartbeat/control/queue GET 경로가 있으나 일부는 인증 dependency가 적용되지 않은 코드 경로이며 queue/status의 정확한 민감도 및 계약 검토가 필요합니다. 제어 POST와 claim/complete 작업은 HomePilot에서 호출하지 않습니다.
- AUTH_REQUIRED, 관리자 중지 상태와 마지막 성공/실패 상태는 admin status에서 확인되는 반면, 콘텐츠 생성 상태는 job detail 별도 조회입니다. 상태를 합치는 전용 read-only 계약이 필요합니다.

## PublicHub

- 공개 `GET /api/v1/health`는 DB `SELECT 1` 결과에 따라 `UP` 또는 `DOWN`을 반환합니다.
- `/api/v1/admin/collections`는 collection run 이력을 조회하지만 admin chain 인증이 필요합니다. 공개 adapter로 접근하지 않습니다.
- 별도 공개 API health에 수집 작업의 마지막 성공/실패를 포함시키는 계약은 확인하지 못했습니다. 관리자 전용 요약 응답 또는 제한된 read-only token 계약이 필요합니다.

## Immich

- 공개 API `GET /api/server/ping`는 API health/liveness에 사용 가능합니다.
- 공식 Jobs and Workers 문서는 작업 상태를 Administration → Jobs UI에서 확인한다고 설명하지만, HomePilot에서 사용할 안정적인 외부 job status API 계약은 이번 검토에서 확인하지 못했습니다. 내부 API 추측/인증정보 재사용/설정 변경은 하지 않습니다.

**결론:** Phase 2-1은 세 서비스의 실제 adapter를 활성화하지 않습니다. 상태 계약, 인증, 응답 최소화와 호출 제한을 서비스 관리자와 확정한 뒤 별도 작업해야 합니다.
