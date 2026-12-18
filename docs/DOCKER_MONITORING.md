# Docker 관제

## 현재 구현 상태

HomePilot API에는 Docker 컨테이너 목록 및 상세 경로와 Docker 응답을 민감 필드 없이 투영하는 parser가 있습니다. **현재 실제 Docker API Collector는 연결되어 있지 않습니다.** API는 `source=UNAVAILABLE`, `quality=NOT_CONFIGURED`, 빈 컨테이너 결과를 반환합니다. 등록된 Docker 서비스만 후보 형태로 나열하며 자동 등록하지 않습니다.

컨테이너 parser의 허용 필드: ID(64자 제한), 첫 이름(255자), 이미지(512자), 상태/health, created/started/finished UTC 시각, restart count 및 memory limit. Config.Env, command/args, labels, mount paths, raw inspect 객체는 반환하지 않습니다. health check가 없는 경우 health는 `UNKNOWN`입니다.

Docker stats parser는 Docker CPU delta를 `cpu_delta / system_delta × online_core_count × 100`으로 계산합니다. 메모리는 Engine `memory_stats.usage` 및 limit(바이트) 그대로이며 cache 차감은 하지 않습니다. 네트워크/Block I/O는 stats 누적 카운터(바이트)입니다. 필요한 입력이 없거나 CPU 초기화/감소로 delta가 유효하지 않으면 `null`입니다. 실제 수집 경로가 없으므로 이 값들은 parser 단위 테스트에만 사용되고 운영 API에 실측값으로 표시되지 않습니다.

## 접근 구조 비교

| 구조 | 장점 | 위험/검증 필요 | 판단 |
|---|---|---|---|
| A. 제한 Docker API Proxy | API 컨테이너에 socket을 직접 넣지 않고 method/path allowlist 가능 | GET inspect에 Env/config/label이 포함될 수 있어 응답 재구성 필수. Proxy가 데몬 권한 경계이며 우회·API 버전·기본 거부 설정을 검증해야 함 | 구현 보류 |
| B. 별도 최소 기능 Collector | 고정된 읽기 작업과 응답 필드만 API에 전달 가능 | Collector가 socket을 가지면 Docker daemon 강한 권한을 보유. 침해 시 호스트 영향이 큼; 이미지/IPC/요청 인증/출력 필터 필요 | 향후 별도 격리 검토 |
| C. 호스트 Agent | HomePilot에서 daemon 제어면을 분리하고 여러 서버에 outbound 확장 가능 | Agent 역시 socket 접근 시 강한 권한. 서명/인증, 최소 응답, 설치·업데이트·권한 검토 필요 | 다중 호스트 후보 |

Phase 2에서 A/B/C 어느 구성이든 안전한 실행 경계와 이미지 검사를 실제 검증하지 못했으므로 실제 연동을 활성화하지 않았습니다. API 컨테이너 socket mount, `:ro` socket mount, privileged, 호스트 rootfs mount, daemon TCP 노출을 사용하지 않습니다. Docker CLI는 동일한 daemon 권한을 이용하므로 대안으로 쓰지 않습니다.

## API

- `GET /api/v1/docker/containers`: 현재는 비구성 상태와 등록된 Docker 서비스 목록만 반환합니다.
- `GET /api/v1/docker/containers/{container_id}`: Collector 미구성 시 503입니다.

두 API는 관리자 인증이 필요합니다. 실제 Container 및 CPU/RAM/네트워크/Block I/O를 운영 데이터로 노출하는 일은 Collector 보안 설계와 검증을 마친 별도 작업입니다.
