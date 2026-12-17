# 시스템 아키텍처

## 구성과 책임

| 구성 요소 | 책임 |
| --- | --- |
| HomePilot API | 인증, 권한 확인, 상태 조회 API와 인증된 WebSocket 전달. 서비스 제어 API는 초기 범위 밖 |
| Web Dashboard | 반응형 PC/모바일 상태 표시. 서버 상태와 작업 상태를 분리하여 표현 |
| Host Metrics Collector | 로컬 호스트 메트릭을 일정 주기로 읽어 정규화. Ubuntu 호스트 권한을 최소화 |
| Docker Collector | 제한된 읽기 전용 인터페이스에서 컨테이너 목록·상태·허용된 이벤트를 수집 |
| Service Registry | 서비스 식별자, 표시 이름, adapter, URL 참조, 주기, timeout 등 비밀이 아닌 설정 관리 |
| Health Check Engine | adapter 실행, 응답 검증, 상태 전이, stale 판정 및 시간 제한 수행 |
| Event Engine | 수집 결과를 상태 전이 이벤트로 변환하고 순서·중복·시각을 관리 |
| Notification Engine | 이벤트 정책에 따라 Discord/Telegram 등으로 비동기 전달. 외부 실패를 격리 |
| Character State Engine | 작업/서비스 이벤트를 캐릭터용 논리 상태로 매핑. 이미지나 애니메이션은 Phase 0에서 구현하지 않음 |
| Authentication | 로컬 관리자 로그인, 안전한 세션/CSRF 정책, API 권한 검사 |
| Database | 초기 SQLite에 설정, 최근 상태, 이벤트, 감사 레코드를 저장. 비밀은 저장하지 않음 |

## 데이터 흐름

1. 수집기가 호스트와 제한된 Docker 읽기 인터페이스 및 등록된 서비스 endpoint를 주기적으로 확인한다.
2. 결과에 출처, 관측 시각, 성공 여부를 붙여 공통 모델로 변환한다. 미확인 값은 빈 값/`UNKNOWN`으로 보존한다.
3. Health Check Engine이 정책에 따라 서비스 상태를 계산하고, Event Engine이 이전 상태와 비교해 전이를 기록한다.
4. 상태 및 이벤트를 DB에 저장하고 API/WebSocket 구독자에게 제공한다. Notification Engine은 별도 큐/작업에서 알림을 시도한다.
5. Character State Engine은 실제 작업 이벤트를 서버/서비스 상태와 별개로 계산한다. 화면은 두 축을 각각 표시한다.

## 단일 서버 우선과 다중 서버 확장

초기 설치에서는 API, 수집 스케줄러, SQLite를 한 배포 단위로 묶어 운영 복잡도를 줄입니다. 모듈 경계를 유지하되 마이크로서비스, 메시지 브로커, 별도 DB 서버는 초기부터 요구하지 않습니다. 다중 서버 확장 시 `host_id`를 모든 관측·이벤트의 키에 포함하고, 서버별 outbound agent가 중앙 API에 인증해 상태를 보내는 방식을 우선 검토합니다. 중앙에서 원격 Docker daemon을 직접 열지 않습니다.

## 상태 모델

서비스 상태는 `UNKNOWN`, `HEALTHY`, `DEGRADED`, `UNHEALTHY`, `OFFLINE`, `STALE`입니다. 작업 상태는 `IDLE`, `RUNNING`, `SUCCESS`, `FAILED`입니다. 서버 가동/자원 상태는 별도 축입니다. 서비스가 건강하다고 작업이 성공한 것은 아니며, 작업이 성공했다고 서버가 건강한 것도 아닙니다.

작업 상태는 실제 작업 이벤트 또는 통합 adapter가 제공한 사실만으로 갱신합니다. 진행 중인 작업은 명시적 종료 이벤트, timeout 정책 또는 관측 stale 처리 전까지 임의로 성공 처리하지 않습니다. 실패 이벤트와 마지막 실행 결과를 보존합니다. 서버 장애 시 캐릭터의 빈자리 표현은 UI 정책으로 도출할 수 있지만, 그 표현이 서버 상태를 대체하지 않습니다.

## 후보 기술 평가 및 선택

| 영역 | Phase 1 후보 | 근거 및 조건 |
| --- | --- | --- |
| Backend | Python 3.13.16 / FastAPI / Pydantic | 3.13 유지보수 계열의 최신 보안 패치와 라이브러리 호환성을 기준으로 고정. 런타임 이미지는 Debian Trixie slim 다중 아키텍처 digest에 고정하고 빌드 시 Debian 보안 업데이트 적용 |
| DB 계층 | SQLAlchemy 2.x / Alembic | SQLite로 시작하고 명시적 마이그레이션을 거쳐 PostgreSQL 전환을 준비. 비동기 DB는 측정 전 도입 보류 |
| 메트릭 | psutil | 호스트에서 직접 실행할 때 낮은 설정 복잡도. 컨테이너 안에서 실행하면 호스트 네임스페이스/마운트가 필요하므로 호스트 systemd 서비스 또는 범위가 제한된 agent 실행을 검토 |
| Frontend | React / TypeScript / Vite | 컴포넌트 구조와 타입 안전성, 빠른 개발 및 정적 빌드. SPA는 API와 같은 origin으로 제공하는 방향 |
| 캐릭터 렌더링 | PixiJS는 후속 평가 | 캔버스 렌더링이 실제 요구가 생기는 Phase에서 도입. Phase 0에는 의존성이나 애니메이션을 추가하지 않음 |
| 저장 | SQLite | 단일 사용 홈서버에서 운영 부담과 자원 사용이 낮음. 쓰기 동시성/보존량 측정 후 필요하면 PostgreSQL |
| 배포 | Docker Compose | 단일 서버 설치·재부팅 자동 시작에 적합. Compose는 HomePilot 전용 서비스만 생성 |
| 수집/알림 | 내부 adapter, 선택형 Discord/Telegram | 외부 장애와 분리하고 기본 관제를 로컬에서 유지. 메트릭 규모가 커지면 Prometheus 연동을 별도 평가 |

Python 3.13.16을 컨테이너 런타임으로 고정했습니다. Python 3.12는 보안 수정 전용 단계로 전환되었고 2028년 10월까지 지원될 예정입니다. 3.13.16과 Python 3.13을 지원하는 패키지 조합을 선택했지만, 운영 Ubuntu 서버 자체는 미접속이라 해당 서버에서의 호환성은 미검증입니다. Python 릴리스의 지원 단계는 [Python 3.12 릴리스 노트](https://www.python.org/downloads/release/python-31216/) 및 [3.13 릴리스 정보](https://www.python.org/downloads/release/python-31316/)를 참고했습니다. 컨테이너 기반 설정은 [Docker reproducible build 안내](https://docs.docker.com/build/building/reproducible-builds/)에 따라 이미지 digest와 패키지 잠금 파일을 사용합니다.

## 공식 참고 문서

- [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/latest/)
- [SQLAlchemy](https://docs.sqlalchemy.org/), [Alembic](https://alembic.sqlalchemy.org/)
- [Python 가상 환경](https://docs.python.org/3/library/venv.html), [psutil](https://psutil.readthedocs.io/)
- [React](https://react.dev/learn), [Vite](https://vite.dev/guide/), [PixiJS](https://pixijs.com/)
- [Docker Compose](https://docs.docker.com/compose/), [Prometheus](https://prometheus.io/docs/introduction/overview/)
- [Discord Webhook](https://discord.com/developers/docs/resources/webhook), [Telegram Bot API](https://core.telegram.org/bots/api)
