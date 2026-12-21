# Docker 수집 권한 경계 검토

검토일: 2026-12-21

## 후보 비교

| 구조 | 요청 차단 능력 | 침해 시 권한 | 배포 영향 | 판단 |
| --- | --- | --- | --- | --- |
| Docker API socket proxy | 메서드/URL을 allowlist로 제한 가능. 경로 정규화와 기본 거부를 별도 검증해야 함 | proxy가 socket을 열 수 있으므로 proxy 자체 침해 시 daemon API 권한이 남음 | 별도 proxy image와 업그레이드/취약점 관리 필요 | 검증 후보. 이번에는 생산 활성화 불가 |
| 최소 권한 Host Agent | 고정된 읽기 전용 DTO만 노출 가능. API 요청은 인증·재생방지·크기 제한 가능 | agent가 socket 권한을 보유하면 agent 침해 시 daemon 권한이 남음. 사용자 지정 Unix socket ACL만으로 Docker API 권한 세분화 불가 | Ubuntu 호스트에 별도 서비스와 업데이트 경로 필요 | daemon 수준 권한 제한 없이는 proxy와 같은 잔여 위험 |
| Docker Authorization Plugin | daemon이 요청 method/path와 인증 주체를 확인해 작업을 거부할 수 있는 유일 후보 | plugin 우회/침해는 daemon 보안 경계에 직접 영향 | daemon 설정 변경, plugin 설치, Docker 재시작과 장애 대응 필요 | 가장 강한 후보. 운영 호스트 접근/변경 승인 없이 구현 또는 검증할 수 없음 |

## 현재 경계

현재 `docker-collector`는 Compose `docker-collector` profile에서만 시작하며 기본 Compose 실행에서는 비활성이다. API 컨테이너에는 socket이 없다. Collector HTTP 표면은 bearer token을 요구하며 `/v1/containers` 하나의 정확한 경로만 GET 처리한다. 비허용 path는 404, control methods는 405, daemon 오류는 세부 예외 없이 503으로 응답한다. Docker 요청은 코드에 고정된 `GET /containers/json?all=1&limit=200`, `GET /containers/{id}/json`, 실행 중 컨테이너에 대한 `GET /containers/{id}/stats?stream=false`뿐이며 원본 inspect·임의 labels·environment·mounts를 반환하지 않는다. 중지된 컨테이너는 `STOPPED` projection으로 유지하고 runtime stats에는 null 및 `metrics_state=NOT_RUNNING`을 준다. 컨테이너 삭제는 다음 수집 응답에서 후보 목록에서 빠진다. 요청 수와 idle socket 시간을 제한한다.

이것은 **프로세스 코드의 allowlist**이며 daemon 권한 경계가 아니다. Collector 침해 시 socket 접근으로 Docker daemon 권한을 행사할 수 있다. socket의 read-only mount는 이 권한을 제한하지 않는다. 따라서 profile은 운영에서 활성화하지 않는다. 이 리스크를 제거하려면 daemon Authorization Plugin을 통해 허용 GET 경로와 주체를 강제하거나, Docker socket을 갖지 않는 권한 중계가 가능한 신뢰 경계를 별도로 검증해야 한다. 단순히 socket을 다른 컨테이너로 옮긴 뒤 “최소 권한”이라 부르지 않는다.

## 격리 검증

CI integration workflow는 GitHub-hosted Ubuntu runner의 폐기 가능한 Docker daemon에서만 test marker container를 사용한다. 테스트는 목록/health/stats projection, 민감 label/environment 제거, 서비스 API 응답 일치, 컨테이너 중지·복구, Collector 중지·복구, 재생성 후 논리 ID를 검증한다. Runner 이외의 Docker daemon은 접속하지 않는다. 테스트는 authorization plugin 경계를 입증하지 않으며 해당 항목을 별도 미완료로 유지한다.

## Collector 수집 및 API 응답 경계

Collector는 첫 성공 snapshot까지 `/ready`에서 HTTP 503과 `UNKNOWN`을 반환한다. 첫 관측 전 API 목록은 빈 `items`와 `source=UNAVAILABLE`, `quality=UNKNOWN`을 표시한다. 첫 성공 이후 Collector 백그라운드 task가 5초 간격으로 snapshot을 갱신하며, API read는 Docker daemon을 호출하지 않고 atomic snapshot을 반환한다. 마지막 성공 관측이 15초보다 오래되면 quality는 `STALE`이다. 컨테이너별 inspect/stats 작업은 최대 4개 worker로 제한한다.

짧은 Docker CI는 readiness 시간, 첫 API 요청, 5/10/30개 후보 수, 연속 API latency 평균/p95/최대, 중복 logical ID, Collector 중단·복구를 격리 daemon에서 측정한다. Artifact에는 상태 코드, 시간, source/quality, item 개수와 response byte 수만 기록하고 원본 inspect 및 응답 본문은 저장하지 않는다. 이 검증은 Full Soak이나 운영 daemon 권한 승인에 해당하지 않는다.
