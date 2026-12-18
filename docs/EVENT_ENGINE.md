# 이벤트 엔진

이벤트는 UTC 시각과 service ID, 출처, 전/후 상태 및 비민감 error type을 보유합니다. 네트워크 장애 메시지·응답본문·URL query·secret은 저장하지 않습니다. 이벤트는 실제 관측/전이 또는 관리자 승인된 registry 등록에서 생성합니다.

현재 생성되는 유형:

- `SERVICE_DISCOVERED`: 관리자 명시 등록이 성공했을 때 registry 출처로 기록(자동 발견/등록은 아님)
- `SERVICE_ONLINE`, `SERVICE_OFFLINE`, `HEALTH_CHANGED`, `SERVICE_RECOVERED`: health 전이 확인
- `HEALTH_CHECK_FAILED`: 연속 실패 구간의 첫 실패에 한 번 기록, 같은 연속 장애는 반복 억제
- `DATA_STALE`: 마지막 관측이 임계 시간보다 오래된 경우 한 번 기록

`COLLECTOR_FAILED/RECOVERED`, `TASK_STARTED/COMPLETED/FAILED` 유형은 모델에서 사용할 수 있지만, 현재 Adapter가 실제 Docker/job collector를 제공하지 않으므로 해당 이벤트를 임의로 만들지 않습니다. Collector 또는 업무 작업을 연결한 이후 확인된 신호에서만 생성합니다. 사용자 서비스의 task state가 UNKNOWN일 때 가짜 작업 이벤트를 만들지 않습니다.

기본 이벤트 보존 기간은 90일이며 `HOMEPILOT_EVENT_RETENTION_DAYS`(1~3650일)로 바꿀 수 있습니다. 만료 정리는 서비스 scheduler가 시간당 수행합니다. API에는 최근 24시간 event type count summary와 기간/서비스 필터, 500개 상한 pagination이 있습니다.
