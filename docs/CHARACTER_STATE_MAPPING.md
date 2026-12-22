# 캐릭터 상태 표시 규칙

## 입력 계약

화면은 `GET /api/v1/characters/states` 응답을 서비스 ID로 결합합니다. 캐릭터 API가 제공하지 않은 실행 상태나 Health 값을 조합해 작업 상태를 만들어내지 않습니다. `execution_state=RUNNING` 또는 `task_state=RUNNING`만으로 캐릭터를 작업 중으로 보이지 않습니다.

## 캐릭터 애니메이션

| API 캐릭터 상태 | 화면 표현 | 동작 근거 |
| --- | --- | --- |
| `UNKNOWN` | 물음표/중립 자세 | API가 확인한 작업 상태 없음 |
| `IDLE` | 휴식 자세, 약한 호흡 움직임 | API의 명시적 IDLE |
| `WORKING` | 책상에서 작업, 짧은 손 움직임 | API의 명시적 RUNNING 작업 상태 |
| `SUCCESS` | 완료 색상과 짧은 완료 표시 | API가 최근 작업 성공을 확인 |
| `WARNING` | 주의 색상 표시 | API가 제공한 주의 상태 |
| `ERROR` | 오류 색상 표시 | API가 제공한 실패 상태 |
| `OFFLINE` | 흐린 색상, 빈자리 의미 | API가 제공한 비활성/오프라인 상태 |

## Health 및 신선도

Health는 캐릭터 동작과 별도 Badge로 표시합니다. `HEALTHY`, `DEGRADED`, `UNHEALTHY`, `OFFLINE`, `STALE`, `UNKNOWN`을 독립적으로 유지합니다. `STALE`이면 API 캐릭터 값이 과거 `WORKING`이어도 프런트엔드에서 캐릭터 상태를 `UNKNOWN`으로 보정해 오래된 작업 애니메이션을 지웁니다. 마지막 task 값은 세부 화면에서 `STALE · 마지막 값만 확인됨`으로 식별합니다.

관측 시각은 기존 `when()` 포맷터와 Asia/Seoul 화면 설정을 사용합니다. 없는 관측 시각, 응답 지연, 이벤트를 0 또는 성공 값으로 대체하지 않습니다.

## 역할 이름

역할은 표시 장식이며 상태 판단에 관여하지 않습니다. `blogpilot`, `publichub`, `immich`, `homepilot`을 포함한 안정적 서비스 ID만 이름을 지정합니다. 나머지는 adapter 유형에 따른 일반 설명을 사용합니다. 이름만 보고 작업을 추론하지 않습니다.
