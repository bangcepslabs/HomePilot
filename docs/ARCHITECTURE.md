# 시스템 아키텍처

## 구성과 책임

| 구성 요소 | 책임 |
| --- | --- |
| HomePilot API | 인증, 권한 확인, 상태 조회 API와 인증된 WebSocket 전달. 서비스 제어 API는 초기 범위 밖 |
| Web Dashboard | 추후 반응형 PC/모바일 상태 표시; Phase 3 이전에는 구현하지 않음 |
| Host Metrics Collector | 로컬 호스트 메트릭을 일정 주기로 읽어 정규화. Ubuntu 호스트 권한을 최소화 |
| Docker Collector | 실제 Docker 경계 미검증으로 연결 비활성화; API는 NOT_CONFIGURED. 허용 필드 parser만 제공 |
| Service Registry | 서비스 식별자, 표시 이름, adapter, URL 참조, 주기, timeout 등 비밀이 아닌 설정 관리 |
| Health Check Engine | adapter 실행, 응답 검증, 상태 전이, stale 판정 및 시간 제한 수행 |
| Event Engine | 수집 결과를 상태 전이 이벤트로 변환하고 순서·중복·시각을 관리 |
| Notification Engine | 후속 단계 후보. Phase 2는 외부 알림을 발송하지 않음 |
| Character State Engine | 관측된 서비스/작업 축을 backend character 논리 상태로 파생. 이미지/애니메이션 없음 |
| Authentication | 로컬 관리자 로그인, 안전한 세션/CSRF 정책, API 권한 검사 |
| Database | SQLite에 서비스 설정, health 관측/이력, 이벤트와 기존 host 이력을 저장. 비밀은 저장하지 않음 |

## 데이터 흐름

1. 호스트 수집기와 명시 allowlist의 HTTP adapter가 주기적으로 확인한다. Docker 수집은 보안 경계가 미검증이라 꺼져 있다.
2. 결과에 출처, 관측 시각, 성공 여부를 붙여 공통 모델로 변환한다. 미확인 값은 빈 값/`UNKNOWN`으로 보존한다.
3. Health Check Engine이 정책에 따라 서비스 상태를 계산하고, Event Engine이 이전 상태와 비교해 전이를 기록한다.
4. 상태 및 이벤트를 DB에 저장하고 관리자 API에서 조회한다. WebSocket/외부 알림은 현재 구현하지 않았다.
5. Character State Engine은 실제 작업 이벤트를 서버/서비스 상태와 별개로 계산한다. 화면은 두 축을 각각 표시한다.

## 단일 서버 우선과 다중 서버 확장

초기 설치에서는 API, 수집 스케줄러, SQLite를 한 배포 단위로 묶어 운영 복잡도를 줄입니다. 모듈 경계를 유지하되 마이크로서비스, 메시지 브로커, 별도 DB 서버는 초기부터 요구하지 않습니다. 다중 서버 확장 시 `host_id`를 모든 관측·이벤트의 키에 포함하고, 서버별 outbound agent가 중앙 API에 인증해 상태를 보내는 방식을 우선 검토합니다. 중앙에서 원격 Docker daemon을 직접 열지 않습니다.

## 상태 모델

서비스 상태는 `UNKNOWN`, `HEALTHY`, `DEGRADED`, `UNHEALTHY`, `OFFLINE`, `STALE`입니다. 작업 상태는 `IDLE`, `RUNNING`, `SUCCESS`, `FAILED`입니다. 서버 가동/자원 상태는 별도 축입니다. 서비스가 건강하다고 작업이 성공한 것은 아니며, 작업이 성공했다고 서버가 건강한 것도 아닙니다.

작업 상태는 실제 작업 이벤트 또는 통합 adapter가 제공한 사실만으로 갱신합니다. 진행 중인 작업은 명시적 종료 이벤트, timeout 정책 또는 관측 stale 처리 전까지 임의로 성공 처리하지 않습니다. 실패 이벤트와 마지막 실행 결과를 보존합니다. 서버 장애 시 캐릭터의 빈자리 표현은 UI 정책으로 도출할 수 있지만, 그 표현이 서버 상태를 대체하지 않습니다.

## 후보 기술 평가 및 선택

| 영역 | Phase 1 후보 | 근거 및 조건 |
| --- | --- | --- |
| Backend | Python 3.13.18 / FastAPI / Pydantic | 3.13 보안 릴리스와 잠금 의존성 호환성으로 고정. 런타임은 Python 공식 Alpine 3.25.1 이미지 digest에 고정하고 패키지 업데이트 후 Trivy에서 High/Critical 0건 확인 |
| DB 계층 | SQLAlchemy 2.x / Alembic | SQLite로 시작하고 명시적 마이그레이션을 거쳐 PostgreSQL 전환을 준비. 비동기 DB는 측정 전 도입 보류 |
| 메트릭 | psutil | 호스트에서 직접 실행할 때 낮은 설정 복잡도. 컨테이너 안에서 실행하면 호스트 네임스페이스/마운트가 필요하므로 호스트 systemd 서비스 또는 범위가 제한된 agent 실행을 검토 |
| Frontend | React / TypeScript / Vite | 컴포넌트 구조와 타입 안전성, 빠른 개발 및 정적 빌드. SPA는 API와 같은 origin으로 제공하는 방향 |
| 캐릭터 렌더링 | PixiJS는 후속 평가 | 캔버스 렌더링이 실제 요구가 생기는 Phase에서 도입. Phase 0에는 의존성이나 애니메이션을 추가하지 않음 |
| 저장 | SQLite | 단일 사용 홈서버에서 운영 부담과 자원 사용이 낮음. 쓰기 동시성/보존량 측정 후 필요하면 PostgreSQL |
| 배포 | Docker Compose | 단일 서버 설치·재부팅 자동 시작에 적합. Compose는 HomePilot 전용 서비스만 생성 |
| 수집/알림 | 내부 adapter, 선택형 Discord/Telegram | 외부 장애와 분리하고 기본 관제를 로컬에서 유지. 메트릭 규모가 커지면 Prometheus 연동을 별도 평가 |

Python 3.13.18을 컨테이너 런타임으로 고정했습니다. 3.13 보안 릴리스는 2029년 10월까지 지원 예정이며, 기능 버전을 바꾸지 않고 최신 패치로 올렸습니다. 공식 Python 이미지의 Alpine 기반을 동일한 Trivy 조건으로 빌드·검사하고, psutil·SQLite 네이티브 동작 및 전체 테스트를 확인했습니다. Ubuntu Docker 운영 환경은 아직 미검증이며 배포 전 별도 확인이 필요합니다.

Phase 2는 서비스 registry, bounded HTTP health scheduler, 상태 transition/event와 backend character state를 기존 단일 FastAPI/SQLite 배포 단위 안에 추가합니다. Docker 접근에는 API container socket mount를 사용하지 않으며 실제 collector 보안 경계가 정해질 때까지 비활성화합니다. 외부 HTTP 연결은 환경 host:port allowlist, DNS IP 고정 및 redirect 금지를 적용합니다. 자세한 구조는 [`SERVICE_REGISTRY.md`](SERVICE_REGISTRY.md), [`DOCKER_MONITORING.md`](DOCKER_MONITORING.md), [`HEALTH_CHECK.md`](HEALTH_CHECK.md)를 참고하세요.

## 공식 참고 문서

- [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/latest/)
- [SQLAlchemy](https://docs.sqlalchemy.org/), [Alembic](https://alembic.sqlalchemy.org/)
- [Python 가상 환경](https://docs.python.org/3/library/venv.html), [psutil](https://psutil.readthedocs.io/)
- [React](https://react.dev/learn), [Vite](https://vite.dev/guide/), [PixiJS](https://pixijs.com/)
- [Docker Compose](https://docs.docker.com/compose/), [Prometheus](https://prometheus.io/docs/introduction/overview/)
- [Discord Webhook](https://discord.com/developers/docs/resources/webhook), [Telegram Bot API](https://core.telegram.org/bots/api)
# Phase 3 프런트엔드 추가

React 19.3.1 + TypeScript 5.9.3 + Vite 8.4.5 SPA가 기존 API 계약을 사용합니다. 로컬 개발에서는 Vite가 127.0.0.1:5173에 bind하고 8094 backend로 same-origin 경로를 proxy합니다. Docker runtime은 Node 24.19.0 pinned build stage에서 static assets를 만들고 기존 Python runtime digest로 복사합니다. FastAPI가 기존 API route 이후 static UI fallback을 제공합니다. 자세한 내용은 [프런트엔드 아키텍처](FRONTEND_ARCHITECTURE.md)를 참고하세요.

# Phase 2-1 update

An opt-in Docker Collector is separated from the API container. It alone mounts the Docker socket and emits a fixed projection over an internal-only Compose network. The API never receives inspect payloads. Collector reads are disabled by default; see [DOCKER_AGENT.md](DOCKER_AGENT.md) for the residual daemon privilege and activation guard. No container control endpoint is implemented.
# Phase 5 알림 구성요소

알림 엔진은 FastAPI lifespan에서 단일 백그라운드 작업으로 시작하며 2초마다 새로운 저장 표본만 평가한다. 수집 및 HTTP Health Check는 기존 collector/adapter가 소유하고, alert engine은 저장된 `HostMetric`과 `ServiceObservation`을 읽는다. 이 방식은 관측값 중복 수집을 피한다.

규칙 상태(`AlertRuleState`), 현재 장애(`Incident`), 알림(`Notification`), 채널(`NotificationChannel`), 전송 outbox(`NotificationDelivery`)는 기존 SQLAlchemy/SQLite DB에 추가한다. 사건 중복은 SQLite partial unique index로 제한한다. delivery 작업은 별도 thread에서 외부 HTTP 요청을 처리해 메트릭 loop 및 API가 외부 채널 timeout을 기다리지 않게 한다.

내부 알림은 기본 제공하며 Telegram과 ntfy는 비활성 상태로 등록할 수 있다. token은 Settings SecretStr 환경변수로만 받고 저장/API 응답에 포함하지 않는다. ntfy host allowlist 및 SSRF 보호 정책은 `SECURITY.md`, `NOTIFICATION_CHANNELS.md`를 따른다.

현재 SQLite 단일 프로세스 구조를 유지한다. 외부 채널의 정확히 한 번 전송은 보장하지 않으며, 재시작 복구로 SENDING 행을 재시도할 수 있다. 운영 Docker Collector와 서비스 제어를 활성화하지 않는다.
# Phase 6 복구 관리

복구 정책과 action 요청, 단일 사용 승인, attempt, 유지보수 구간 및 감사 로그를 기존 단일 FastAPI/SQLite 프로세스에 추가했습니다. 승인된 요청은 `QUEUED`로 영속화되고, 별도 asyncio background task가 조건부 UPDATE로 한 작업을 claim합니다. executor 호출은 API 요청 이후 이뤄집니다. claim 뒤 프로세스가 종료된 `RUNNING` 작업은 시작 시 `UNKNOWN_OUTCOME`으로 바꾸며 재실행하지 않습니다. `VERIFYING`은 재시작 시 유지합니다. Worker와 Mock executor는 `TEST` 환경에서 `MOCK` 모드일 때만 동작하고 서비스를 제어하지 않습니다. post-action 신규 관측 기반 복구 확정 및 자동 정책 평가 loop는 아직 미구현입니다. 상세 흐름은 [RECOVERY_ARCHITECTURE.md](RECOVERY_ARCHITECTURE.md)를 참고하세요.
## Phase 7-A 통계 분석

기존 HostMetric, HostMetricAggregate, ServiceObservation, ContainerMetric, Incident 및 ActionRequest를 읽는 백그라운드 분석 계층을 추가했습니다. 분석 결과는 별도 테이블과 관리자 API로 제공합니다. Health 상태, Incident, Notification, Recovery Executor를 변경하지 않습니다. 알고리즘과 제한은 [ANOMALY_DETECTION.md](ANOMALY_DETECTION.md) 및 [ANALYSIS_ARCHITECTURE.md](ANALYSIS_ARCHITECTURE.md)에 기록합니다.

## AI ?? UI ? Worker ???

Phase 7 ?? ??? ?? ?? ?? API? AI Provider/job/report API? ????. ??? Worker? SQLite lease row? ?? ????? ?? claim? ?????. DB transaction? claim ???? ???? Provider ?? ??? ??? ???? ???. ???? ??? ?? ????? ??? ?? CLI ?? ??? Docker ?? ??? ?? ?? ?? ????.


## Phase 8-B 신뢰 경계

Ubuntu Host Agent는 HOST_AGENT 출처와 별도 host ID로 CPU, load average, 메모리, swap, 디스크/네트워크 I/O, uptime 관측을 보냅니다. API는 Agent 관측과 CONTAINER 관측을 섞지 않습니다. Host Agent 연결이 없거나 값이 오래되면 미구성 또는 STALE로 응답합니다.

API에는 Docker socket을 연결하지 않습니다. 기존 Collector는 제한된 projection 계약을 제공하지만 Collector가 daemon socket 권한을 가진다면 daemon 자체의 권한 제한을 보장하지 못합니다. 운영 Collector는 기본 비활성입니다. Recovery Executor guard는 서명, 시간, 재전송, allowlist와 대상 fingerprint를 검사하는 정책 계약일 뿐 실제 실행 서비스가 아닙니다.

운영 reverse proxy는 TLS를 종료하고 loopback upstream으로 연결하도록 준비했습니다. trusted proxy는 관측한 정확한 peer IP만 등록하며 임의 Forwarded 헤더를 신뢰하지 않습니다. SSH tunnel 또는 VPN 접근도 외부 포트 개방 없이 가능한 선택지로 문서화했습니다. 실제 Ubuntu 통합과 경계 검증은 미완료입니다.

## Phase 8-C 연동 계약

[서비스 연동 계약](SERVICE_INTEGRATION_CONTRACTS.md)은 현재 코드에서 확인한 endpoint와 사용 필드만 기술합니다. 실제 작업 상태가 제공되지 않는 경우 캐릭터 상태는 `UNKNOWN`이며 HTTP Health만으로 `WORKING`을 만들지 않습니다. Adapter 오류 및 지원되지 않는 기능도 보고서에 분리했습니다.
