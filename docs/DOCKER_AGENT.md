# Docker 수집 권한 경계 검토

검토일: 2026-12-21

## 후보 비교

| 구조 | 요청 차단 능력 | 침해 시 권한 | 배포 영향 | 판단 |
| --- | --- | --- | --- | --- |
| Docker API socket proxy | 메서드/URL을 allowlist로 제한 가능. 경로 정규화와 기본 거부를 별도 검증해야 함 | proxy가 socket을 열 수 있으므로 proxy 자체 침해 시 daemon API 권한이 남음 | 별도 proxy image와 업그레이드/취약점 관리 필요 | 검증 후보. 이번에는 생산 활성화 불가 |
| 최소 권한 Host Agent | 고정된 읽기 전용 DTO만 노출 가능. API 요청은 인증·재생방지·크기 제한 가능 | agent가 socket 권한을 보유하면 agent 침해 시 daemon 권한이 남음. 사용자 지정 Unix socket ACL만으로 Docker API 권한 세분화 불가 | Ubuntu 호스트에 별도 서비스와 업데이트 경로 필요 | daemon 수준 권한 제한 없이는 proxy와 같은 잔여 위험 |
| Docker Authorization Plugin | daemon이 요청 method/path와 인증 주체를 확인해 작업을 거부할 수 있는 유일 후보 | plugin 우회/침해는 daemon 보안 경계에 직접 영향 | daemon 설정 변경, plugin 설치, Docker 재시작과 장애 대응 필요 | 가장 강한 후보. 운영 호스트 접근/변경 승인 없이 구현 또는 검증할 수 없음 |

## 현재 경계

현재 `docker-collector` profile은 기본 비활성이다. API 컨테이너와 일반 Collector에는 Docker Socket이 없다. Compose의 `docker-gateway`도 Socket을 마운트하지 않고 HTTPS daemon endpoint, 검증된 CA, `homepilot-collector` client certificate/key를 사용한다. daemon AuthZ plugin이 collector TLS subject에 정확한 GET route만 허용하는 구성에서 Gateway는 목록, 컨테이너 inspect, non-streaming stats를 요청한다. readiness 단계에서 Collector identity로 bodyless container-create 요청을 보내 daemon AuthZ가 이를 403으로 거부하는지 확인한다. Docker API는 image 없는 create를 수행하지 못하므로 상태를 바꾸지 않는다. AuthZ deny가 확인되지 않으면 Gateway는 unready 상태다. Gateway startup은 mTLS 설정이 없으면 fail-closed이며 Unix socket transport는 GitHub-hosted integration test에서만 허용한다. 비표준 query, encoding, path 우회, body, method와 protocol upgrade는 거부한다. Gateway는 Docker 응답을 Collector가 쓰는 allowlist DTO로 재구성해 임의 environment, label, mount, inspect 원문과 network 이름을 내보내지 않는다. Collector는 내부 observer network에서 projection을 받아 자신의 bearer token으로 API에 요약만 전달한다. 중지 컨테이너는 `STOPPED` projection으로 유지하고 runtime stats에는 null 및 `metrics_state=NOT_RUNNING`을 준다. 컨테이너 삭제는 다음 수집 응답에서 후보 목록에서 빠진다. 두 HTTP surface는 요청 수와 응답 크기 및 시간을 제한한다.

Gateway의 고정 route와 DTO projection은 **API allowlist**이고 그 자체로 daemon-level 권한 경계가 아니다. 실제 경계는 daemon AuthZ plugin이 collector TLS subject의 메서드·경로를 제한할 때 성립한다. readiness deny probe는 잘못 설정된 daemon에서 연동을 감지해 사용 가능한 관측 상태로 표시하지 않는다. 다만 Gateway 침해 시 유효한 client key를 사용해 허용된 daemon route를 호출할 수 있고, AuthZ native gRPC/Upgrade 처리 제한과 관리 identity 권한은 별도 잔여 위험이다. 이 profile은 운영 검증 전까지 계속 비활성화한다. 단순히 Socket을 다른 컨테이너로 옮긴 것은 권한 경계 완료가 아니다.

## 격리 검증

CI integration workflow는 GitHub-hosted Ubuntu runner의 폐기 가능한 Docker daemon에서만 test marker container를 사용한다. 일반 collector workflow는 runner-local socket transport를 test-only flag로 검증한다. 별도 disposable AuthZ daemon workflow는 AuthZ plugin에 등록된 mTLS Collector identity로 실제 Gateway 프로세스의 목록 및 inspect 요청과 DTO projection을 검증하고, Gateway의 잘못된 token 및 쓰기 method 거부도 확인한다. 테스트는 service API 응답 일치, 컨테이너 중지·복구, Collector 중지·복구, 재생성 후 논리 ID도 검증한다. Runner 이외의 Docker daemon은 접속하지 않는다. 이 검증은 운영 daemon 설정, key 배포와 gRPC/upgrade 경계를 입증하지 않는다.

## Collector 수집 및 API 응답 경계

Collector는 첫 성공 snapshot까지 `/ready`에서 HTTP 503과 `UNKNOWN`을 반환한다. 첫 관측 전 API 목록은 빈 `items`와 `source=UNAVAILABLE`, `quality=UNKNOWN`을 표시한다. 첫 성공 이후 Collector 백그라운드 task가 5초 간격으로 snapshot을 갱신하며, API read는 Docker daemon을 호출하지 않고 atomic snapshot을 반환한다. 마지막 성공 관측이 15초보다 오래되면 quality는 `STALE`이다. 컨테이너별 inspect/stats 작업은 최대 4개 worker로 제한한다.

짧은 Docker CI는 readiness 시간, 첫 API 요청, 5/10/30개 후보 수, 연속 API latency 평균/p95/최대, 중복 logical ID, Collector 중단·복구를 격리 daemon에서 측정한다. Artifact에는 상태 코드, 시간, source/quality, item 개수와 response byte 수만 기록하고 원본 inspect 및 응답 본문은 저장하지 않는다. 이 검증은 Full Soak이나 운영 daemon 권한 승인에 해당하지 않는다.
