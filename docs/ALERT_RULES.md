# 알림 규칙

## 제공 유형

| 유형 | 관측 근거 | 기본 조건 |
| --- | --- | --- |
| CPU | `HostMetric.cpu_percent` | 경고 80%, 장애 95% |
| MEMORY | `HostMetric.memory_percent` | 경고 85%, 장애 95% |
| DISK | `HostMetric.disk_percent` | 경고 85%, 장애 95% |
| SERVICE_HEALTH | 최신 `ServiceObservation.health_state` | UNHEALTHY/OFFLINE 장애, DEGRADED 경고 |
| SERVICE_EXECUTION | 최신 실행 상태 | 확인된 STOPPED/EXITED/FAILED 상태 |
| RESPONSE_TIME | 최신 `response_ms` | 규칙에서 설정한 경고/장애 임계값 |
| TASK_FAILURE | 실제 `task_state` | FAILED 상태만 장애 |
| COLLECTOR | 최신 host metric 수집 상태/신선도 | 미구성 Docker collector는 제외 |
| DATA_FRESHNESS | 마지막 호스트/서비스 관측 시각 | 제한 시간 초과 시 장애 |

UNKNOWN, STALE, NOT_CONFIGURED, UNAVAILABLE 값은 숫자 0이나 정상으로 바꾸지 않는다. 일반 상태 규칙은 관측 품질과 활성 여부를 확인하고, freshness 자체를 감시하는 규칙만 오래된 관측을 탐지한다.

## 기본 권장값

- CPU: 80% 이상 300초 경고, 95% 이상 180초 장애
- RAM: 85% 이상 300초 경고, 95% 이상 180초 장애
- 디스크: 85% 경고, 95% 장애
- 서비스 Health: 서비스 설정의 실패 표본 수 충족 시 장애, 정상 표본 2회(기본) 후 복구
- 알림 cooldown: 300초

호스트 메트릭 이력 저장은 기본 60초 주기이므로 duration과 표본 수를 함께 고려한다. 수집 공백이 세 번의 수집 주기를 넘으면 연속 지속 시간은 처음부터 다시 계산한다.

## 관리 API

관리자 세션과 같은 Origin 검증을 요구한다. 규칙 이름, 유형, 대상, 활성 여부, 경고/장애 threshold, 각각의 지속 시간, 실패/복구 표본, cooldown, 채널을 설정한다. 목록은 대상별 일반 규칙을 제공하고, 서비스 등록 시 해당 서비스의 Health 규칙을 자동 생성한다. 서비스 규칙은 활성 서비스 ID를 대상으로 한다.

규칙 삭제는 관련 사건을 지우지 않는다. 규칙 비활성화 및 서비스 비활성화도 열린 사건을 복구로 바꾸지 않는다. 실제 정상 표본이 복구 기준을 만족하면 사건 상태를 RESOLVED로 전환한다.

## 평가 및 폭주 제한

새 측정 시각의 표본만 평가해 동일 메트릭을 중복 수집하거나 중복 사건을 만들지 않는다. 같은 규칙과 대상에는 활성 사건 하나만 허용한다. 최초 장애, severity 상승, cooldown 뒤 지속 장애 알림, 복구 알림을 구분한다. 기본 전송 제한은 전역 분당 30건, 채널별 분당 10건이며 설정으로 조정한다.
