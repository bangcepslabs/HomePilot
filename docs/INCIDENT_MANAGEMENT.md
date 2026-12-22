# 장애 사건 관리

## 상태

- `OPEN`: 규칙 조건이 충족되어 발생한 장애
- `ACKNOWLEDGED`: 관리자가 확인했으나 관측상 장애가 끝나지 않음
- `RESOLVED`: 규칙에 정의된 복구 표본 수를 만족한 장애

Severity는 INFO, WARNING, CRITICAL이다. 발생 시각, 마지막 관측, 관측값, 원인, 규칙명, 대상, 확인 메모, 복구 시각과 종료 사유를 기록한다. 같은 규칙/대상 조합에 ACTIVE 사건 unique index를 둔다.

사용자 확인은 서비스 복구 명령이 아니다. 서비스 재시작·복구 제어는 Phase 6 범위다. 규칙 비활성화나 서비스 삭제를 정상 복구로 기록하지 않는다. 규칙 삭제 후에도 사건 데이터는 rule name snapshot과 target key를 보존한다.

## 알림 이벤트

TRIGGERED, ESCALATED, REMINDER, RECOVERED를 별도 내부 알림으로 기록한다. 반복 장애는 동일 incident를 갱신하고 새 incident를 만들지 않는다. 복구는 정상 표본 조건을 만족해야 하며 실패와 복구 메시지를 구분한다. 관련 서비스 이벤트에는 INCIDENT_OPENED/INCIDENT_RESOLVED가 남는다.

## 목록과 보존

관리 API에서 상태, severity, 대상 필터와 페이지네이션으로 조회한다. 기본 사건 보존은 복구된 사건 365일이며 열린/확인된 사건은 자동 삭제하지 않는다. 내부 notification 기본 보존은 365일, 전송 기록은 90일이다. 보존 만료 삭제는 기존 정리 loop에서 최대 500행씩 처리한다.
