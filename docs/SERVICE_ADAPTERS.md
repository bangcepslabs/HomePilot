# 서비스 Adapter

공통 Adapter 결과는 service id, execution/health/task 상태, task 이름 및 시작/완료 시각, error type, observed 시각, source, quality로 모델링합니다. 각 상태축은 서로 독립이며 컨테이너 실행만으로 application health를 HEALTHY로 바꾸지 않습니다. Adapter가 실제 작업 상태를 알 수 없으면 task 상태는 `UNKNOWN`입니다.

| Adapter | 상태 | 관측 범위 |
|---|---|---|
| Generic HTTP | 구현 | 관리자 allowlist에 등록된 HTTP/HTTPS GET health 결과만 |
| Docker | parser/interface 및 API skeleton | 실제 Docker 접근은 안전 경계 미확인으로 미구현, API는 NOT_CONFIGURED |
| BlogPilot | Health URL generic HTTP 가능 | 로컬 `/health`가 process health. 콘텐츠 생성/발행 job API는 관리 인증/업무 의미 검토 전 미연동 |
| PublicHub | Health URL generic HTTP 가능 | 로컬 `/api/v1/health`는 API/DB `UP` 확인. 수집 작업 상태는 public route에 없음 |
| Immich | Generic HTTP로 ping URL 설정 가능 | `/api/server/ping`은 pong liveness 확인일 뿐 DB/worker/작업 상태를 증명하지 않음 |
| Mock | 구현 | 테스트 전용, `source=MOCK`, `quality=MOCK`, 실제 값과 분리 |

BlogPilot 저장소 코드를 읽기 전용으로 확인했습니다. 공개 `/health`와 생성 job detail route는 있으나 생성 job detail은 관리자 인증 경계가 보장되지 않는 범위까지 검토되지 않아 HomePilot에서 조회하지 않습니다. Publish 작업은 현재 주의(attended) 프로세스이며 승인 없이 외부 상태 조회를 시도하지 않습니다. PublicHub의 `/api/v1/health`는 `JdbcTemplate SELECT 1` 결과로 UP/DOWN만 반환합니다. task 상태 endpoint는 확인하지 못했습니다.

Immich 공식 API는 OpenAPI로 생성·버전 관리됩니다. 공식 server controller는 public `GET /api/server/ping`을 정의하며 응답의 의미는 Pong입니다. 이것은 liveness 신호로만 취급하고 작업 또는 DB/worker 종속 health로 해석하지 않습니다. 공식 monitoring 문서는 Prometheus metrics endpoint가 기본 비활성이며 `IMMICH_TELEMETRY_INCLUDE` 설정 변경이 필요하다고 설명하므로 이번 단계에서는 이를 켜지 않습니다.

실제 상태 연동은 안전한 관리자 전용 read-only API, allowlist와 credentials 관리가 별도 검증된 경우에만 추가합니다. 사용자 서비스의 소스/설정은 수정하지 않았습니다.

참고: [Immich API](https://docs.immich.app/api/), [Immich monitoring](https://docs.immich.app/features/monitoring/), [Immich ServerController](https://github.com/immich-app/immich/blob/main/server/src/controllers/server.controller.ts), BlogPilot `/health`와 PublicHub endpoint는 개발 PC의 다른 저장소 소스에서 읽기 전용으로 확인했습니다.
