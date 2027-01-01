# Docker Collector 권한 경계

## Phase 8-C 결정 및 Phase 8-A AuthZ prototype

현재 `docker_collector.py`는 Docker socket에 접근 가능한 projection process입니다. method/path/projection 필터는 앱 경계의 노출을 줄이지만 daemon 권한을 제한하지 않으며, process 침해 시 daemon 전체 권한이 남습니다. 단순히 socket을 Collector 컨테이너에만 mount하는 것을 권한 최소화로 취급하지 않습니다.

안전한 운영 경계로는 daemon Authorization Plugin이 요청을 기본 거부하고 목록·inspect·stats에 필요한 제한된 GET만 허용하는 구성이 가장 적합합니다. Docker 공식 문서는 AuthZ plugin의 요청/응답 callback을 정의하지만, 실제 plugin 배포는 daemon 설정과 재시작을 요구할 수 있고 응답 projection 자체는 담당하지 않습니다. 따라서 plugin과 별도 projection process가 모두 필요하며, daemon 변경 전 disposable Linux daemon에서 경로 정규화, API version, query, encoded path, Upgrade/stream, write endpoint 차단을 검증해야 합니다.

Phase 8-C에서는 기존 collector 권한을 운영에 활성화하지 않았고 AuthZ plugin을 설치하거나 daemon을 변경하지 않았습니다. `deploy/compose.yaml`은 socket을 제공하지 않으며 Collector overlay도 운영 기본 구성에 없습니다.

Phase 8-A 자율 개발에서 `docker_authz_plugin.py`와 systemd/spec/config templates를 추가했습니다. plugin은 Docker AuthZ Unix RPC protocol을 처리하고 TLS 인증서 subject만 신뢰합니다. TLS `homepilot-collector` subject는 fixed API v1.41 list/inspect/stats GET만 허용하고, body, write/control method, unknown route, encoded/normalized route, Upgrade 요청을 거부합니다. Unix socket 및 알 수 없는 subject는 기본 거부됩니다. 전체 HTTP API 관리자 허용 subject는 기본 설정하지 않습니다. `HOMEPILOT_DOCKER_AUTHZ_ADMIN_SUBJECT`를 명시하면 지정한 TLS subject에 daemon HTTP API 전권을 주므로 운영 환경에서는 설정하지 않아야 합니다. 격리 CI만 disposable Docker-in-Docker fixture 준비에 임시 지정합니다. Docker AuthZ의 native gRPC 및 HTTP Upgrade 이후 stream 한계 때문에 이를 운영 daemon 경계 완료로 간주하지 않습니다.

AuthZ response callback은 응답을 마스킹하거나 projection하지 않습니다. Collector key는 projection Gateway에만 제공하고, Gateway의 allowlist DTO projection이 env 및 원본 inspect 필드를 제거해야 합니다. Collector나 HomePilot API에는 Docker socket 또는 client key를 연결하지 않습니다.

현재 prototype을 운영 경계로 승인하지 않습니다. Docker 공식 문서는 Authorization Plugin이 native gRPC 호출을 authorize하지 않고, HTTP Upgrade 이후 stream을 검사하지 않으며, non-JSON body를 볼 수 없다고 명시합니다. AuthZ와 TLS identity를 추가해도 Gateway compromise 시 daemon API 접근의 잔여 위험이 남습니다. 운영 기본 비활성화를 유지하고, gRPC/HTTP2 접근을 같은 principal로 제한할 수 있는 추가 daemon/network boundary를 검증하지 못하면 이 방식만으로 운영 활성화하지 않습니다.

`tests/test_docker_authz_plugin.py`는 unit/wire contract를 검증합니다. `scripts/ci_docker_authz_integration.py`는 GitHub-hosted Linux runner에서만 허용되는 disposable nested daemon을 대상으로 TLS subject 분리, 실제 list/inspect/stats, mutation denial, unknown identity, encoded path, denied-write 이후 daemon 상태를 확인합니다. SHA `04e26b5129830f8b29a03bf288d26881517cc6bb`의 Docker integration and security run [52840903285](https://github.com/bangcepslabs/HomePilot/actions/runs/52840903285)에서 AuthZ daemon job이 통과했습니다. Windows 개발 Docker daemon을 선택하거나 Ubuntu 운영 daemon을 변경하지 않았습니다. 이 증거는 HTTP AuthZ prototype의 격리 enforcement만 확인하며 gRPC/Upgrade 및 Ubuntu 운영 경계를 해결하지 않습니다.

공식 근거: [Docker authorization plugins](https://docs.docker.com/engine/extend/plugins_authorization/), [Docker plugin API](https://docs.docker.com/engine/extend/plugin_api/).

## 후보 평가

| 구조 | 제한 능력 | 침해 시 위험 | 이번 단계 판단 |
| --- | --- | --- | --- |
| 제한 API proxy | method, API version, path, query allowlist와 projection | socket을 가진 proxy는 compromise 시 daemon API 권한을 가짐 | code allowlist는 보완 가능하지만 daemon 권한 경계로 승인 불가 |
| Docker Authorization Plugin | daemon 요청과 응답 단계에서 주체·method·URI 등을 검사 가능 | daemon/plugin 설정 오류 또는 plugin 침해는 daemon 보안 경계에 영향 | 실제 운영 daemon 변경·재시작과 격리 검증이 필요해 미적용 |
| socket 없는 관측 Agent | 고정 DTO만 노출하고 daemon 권한 제거 가능 | Agent가 소켓 권한을 가지면 proxy와 같은 권한 위험 | daemon 수준 AuthZ가 없으면 최소권한으로 볼 수 없음 |

Docker의 기본 권한 모델은 daemon 접근 권한을 가진 호출자가 광범위한 Docker API를 사용할 수 있는 형태다. Authorization Plugin은 daemon이 요청을 승인/거부하도록 확장하는 방향이지만, 설치와 daemon 설정 변경·재시작 및 요청/응답 필터 검증이 요구된다. 기존 운영 daemon을 이번 단계에서 건드리지 않는다. 공식 문서: [Docker Authorization Plugin](https://docs.docker.com/engine/extend/plugins_authorization/).

## 기존 Collector 코드 표면

`services/docker_collector.py`는 고정 API prefix와 내부 생성 경로로 list/inspect/stats GET만 호출하고, HTTP 응답은 exact `/health`, `/ready`, `/v1/containers`만 제공한다. control/write methods는 405, 다른 경로는 404다. query, 다른 API version, encoded path 및 중복 slash는 exact path 비교에서 실패한다. projection은 Compose project/service label만 제한적으로 내보내며 env, command, mounts, 임의 labels, ports, 원본 inspect는 반환하지 않는다. 이 부분은 코드 수준 검증이지 Docker daemon의 권한 제한이 아니다.

API container는 Docker socket을 받지 않는다. production Compose에는 Collector가 없다. 개발 Compose의 opt-in Collector profile은 기존 동작을 유지하지만, socket read-only bind는 Docker API의 쓰기를 막지 않는다. Collector 또는 해당 프로세스가 침해되면 Docker daemon 권한이 남는다. 따라서 운영 기본 비활성화를 유지한다.

## 허용·금지 요청

현재 projection 프로세스의 필요한 daemon 요청은 고정된 `GET /containers/json?all=1&limit=200`, `GET /containers/{validated-id}/json`, 실행 중 컨테이너의 `GET /containers/{validated-id}/stats?stream=false`이다. 외부 Collector route는 고정된 `GET /health`, `GET /ready`, 인증된 `GET /v1/containers`만 허용한다.

POST/PUT/PATCH/DELETE/HEAD/OPTIONS/TRACE/CONNECT, start/stop/restart/delete/create, exec/attach, archive/copy, image pull/remove, volume/network, build/prune, daemon 설정과 모든 미등록 경로·query/version은 거부되어야 한다. 요청 응답은 공개하지 않는다. 실 daemon positive/negative 검사는 격리 GitHub Linux runner에서만 해야 하며 이번 단계의 Windows 로컬 검증은 실제 daemon 권한 경계를 입증하지 않는다.

격리 runner에서 disposable daemon을 통해 정상 목록/inspect/stats 및 금지 요청을 검사한다. Docker AuthZ plugin은 raw inspect 응답을 숨기지 않으므로 민감정보 제거는 별도 Gateway projection 검증 대상이다. Collector outage 시 API 지속 동작도 기존 Docker 통합 workflow에서 분리해 확인한다. Ubuntu 운영 daemon에 AuthZ 적용, TLS client identity migration, native gRPC/stream 경계는 미완료다.

## 제한된 Executor TLS subject (격리 검증용)

`homepilot-executor` subject는 `HOMEPILOT_DOCKER_AUTHZ_EXECUTOR_TARGETS_FILE`의 strict JSON allowlist에 명시된 container ID에서만 inspect, start, stop, restart를 할 수 있다. 허용 대상 파일은 같은 JSON 레코드 (`compose_project`, `service_id`, `container_id`, `target_fingerprint`)를 Executor adapter와 AuthZ plugin이 함께 읽는다. 빈 배열, 누락, 권한 오류, 중복, 잘못된 fingerprint/ID는 fail-closed로 처리된다. `deploy/executor-docker-targets.example.json`의 빈 배열은 활성 target이 전혀 없음을 뜻한다.

`DockerTLSExecutor`는 CA 검증과 hostname verification을 사용하는 mTLS HTTP transport다. exact service/fingerprint와 container ID를 먼저 비교하고 고정된 Docker API v1.41 lifecycle path만 요청한다. 자동 STOP 재검증, 응답 제한, timeout 및 UNKNOWN outcome mapping을 적용한다. `scripts/ci_docker_authz_integration.py`는 disposable nested daemon에서 별도 executor cert로 allowlisted inspect/stop/start/restart, 다른 ID와 create 거부를 검사한다. 이 검증은 CI runner 전용이며 실제 Ubuntu daemon을 대상으로 하지 않는다.

Executor target allowlist를 바꾸면 AuthZ 플러그인과 adapter 모두에 같은 파일을 제공해야 한다. container 재생성 뒤 새로운 ID가 등록되지 않으면 제어 요청이 거부된다. 자동 발견값을 승인 없이 allowlist로 승격하지 않는다. 운영용 Executor service 배치와 systemd 실행, 인증서 발급/교체/폐기, Docker plugin 설치는 이번 변경으로 수행하지 않는다.

### URI 원문 제어 문자 차단

Collector 및 Executor 경로 검사는 URL 파서에 전달하기 전에 원문 URI의 C0 제어 문자와 DEL을 거부합니다. Python URL parser가 탭·CR·LF를 제거해 비정규 요청이 허용 경로로 정규화될 수 있는 동작을 차단합니다. 이 검사는 Docker AuthZ native gRPC 및 Upgrade stream 제한이나 운영 daemon 권한 경계 검증을 대신하지 않습니다.
