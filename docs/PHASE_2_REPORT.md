# HomePilot Phase 2 결과 보고서

기준 브랜치/커밋: `feature/phase-1-host-monitoring` / `3a5868365f71027abc223973c884e4a68e44d94f`
작업 브랜치: `feature/phase-2-service-monitoring`
운영 Ubuntu 접속 및 배포: 하지 않음

## 구현 범위

- 관리자 인증 뒤에 서비스 목록, 요약, 등록, 상세, 비활성화, 상태, 이력 API를 추가했습니다. 입력 규모, 조회 범위, 페이지 크기를 제한합니다.
- 설정 기반 Service Registry와 HTTP/HTTPS Health Check Engine을 추가했습니다. TLS 검증, allowlist, DNS 결과 주소 고정, metadata 주소 차단, redirect 미추적, 응답 body 비저장으로 검사 범위를 통제합니다.
- health 상태와 execution/task 상태를 분리하고 `UNKNOWN`, `HEALTHY`, `DEGRADED`, `UNHEALTHY`, `OFFLINE`, `STALE` 전이를 기록합니다. 반복 상태 이벤트를 중복 생성하지 않습니다.
- 캐릭터 상태는 서비스 실행 상태에서 분리해 성공/실패 작업과 장애·오래된 관측 정보를 표시하는 데이터 모델/API까지 구현했습니다. 캐릭터 이미지, 애니메이션, React 화면은 구현하지 않았습니다.
- Docker 응답 projection과 metric 계산 adapter는 구현했습니다. Docker daemon 수집 경로는 연결하지 않아 API가 `UNAVAILABLE`/`NOT_CONFIGURED`를 반환합니다. Docker socket, privileged, host root filesystem mount는 사용하지 않았습니다.
- BlogPilot/PublicHub/Immich는 기존 로컬 소스와 공식 Immich ping endpoint의 의미만 읽어 adapter 범위를 정했습니다. 실제 서비스 endpoint에 요청하거나 설정을 바꾸지 않았습니다.

## 데이터베이스 및 API

Alembic revision `c71e6d9a32b1`은 기존 테이블을 변경하지 않고 다음 테이블을 추가합니다.

| 테이블 | 용도 |
| --- | --- |
| `services` | 설정 기반 등록 정보, host 식별자, adapter, interval/timeout/threshold |
| `service_observations` | execution/health/task 상태의 최신 관측치 및 품질 |
| `health_check_history` | 시간 범위 health 조회 및 결과 추이 |
| `service_events` | 상태 전이와 stale/recovery 이벤트 |
| `container_metrics` | 향후 제한된 Docker collector가 쓸 metric schema |

시간 범위 이력·이벤트와 retention 삭제를 위한 인덱스를 추가했습니다. SQLite는 WAL, busy timeout, 작은 트랜잭션으로 조회/수집 동시 접근을 처리합니다.

신규 API는 `/api/v1/services`, `/services/summary`, `/services/{id}`, `/services/{id}/health`, `/services/{id}/history`, `/docker/containers`, `/events`, `/events/summary`, `/characters/states`, `/dashboard/summary`입니다. 이외에도 로그인된 관리자만 접근할 수 있습니다. `GET /health`는 `{"status":"ok"}`, `GET /ready`는 DB 준비 시 `{"status":"ready"}`를 반환하고 준비되지 않으면 503입니다. API 필드 예시는 `docs/API_REFERENCE.md`에 있습니다.

## 수집 관측 범위

| 실행 위치/모드 | 값이 뜻하는 범위 | 제한 |
| --- | --- | --- |
| Windows + Docker Desktop / `CONTAINER` | Docker Desktop Linux VM의 컨테이너 실행환경에서 보이는 psutil 값 | Windows 실제 host metric으로 표시하지 않음 |
| 직접 실행 / `LOCAL_PROCESS` | HomePilot 프로세스가 실행된 운영체제 | 별도 Ubuntu host에서 실행하지 않음 |
| `MOCK` | 테스트 fixture에서 만든 mock 값 | 실제 데이터와 source/quality 필드로 분리 |
| `HOST_AGENT` | 향후 별도 최소 권한 agent가 전달할 값 | 이 단계에서는 미구현 및 미검증 |
| Docker container metric | projection/parser 계산 | 실제 Docker API 및 운영 컨테이너 수집은 미구현 |

## 보안 및 검사

- runtime 이미지는 `python:3.13.18-alpine3.25`와 고정 digest `sha256:8451adc2cf05f2fb0c76ef80e3a9f9b6866b1d20137f6d39e9dc955c41cb7f56`를 사용합니다. Python 의존성 lock 파일은 바꾸지 않았습니다.
- 프로젝트는 Python `>=3.11`을 선언합니다. Windows 개발 venv는 Python 3.11.9이고 최종 Docker runtime/test 이미지는 Python 3.13.18에서 검증했습니다.
- Trivy `0.77.0`, OS 및 Python 패키지 전체, severity `HIGH,CRITICAL`, ignore/예외 없이 final runtime image를 검사했습니다. 결과: OS 0건, Python 0건, High 0건, Critical 0건. exit code 1 기준 검사가 성공했습니다.
- Trivy DB `UpdatedAt=2026-12-17T19:10:02Z`, download 시각 `2026-12-18T01:17:46Z`; 검사는 `2026-12-18T01:18Z`에 실행했습니다. OS는 Alpine 3.25.1입니다. Trivy가 자체 EOL 목록 경고를 출력했으나 취약점 제외나 ignore 조건으로 사용하지 않았습니다. [Alpine 공식 릴리스 일정](https://www.alpinelinux.org/releases/)의 3.25 지원 종료 예정일은 2028-11-01이며, 고정한 Python 태그는 [Docker Official Image 목록](https://hub.docker.com/_/python/tags?name=3.13.18-alpine3.25)에 확인됩니다.
- Docker engine 기준 runtime image 크기는 34,858,640 bytes (33.2 MiB), UID/GID `10001:10001`입니다.
- CycloneDX SBOM을 생성했습니다. runtime image ID `sha256:b8cd60a7075b16f7a7d0220a4ec37be9ca698ac9f85f540435ad4fac639f544e`, 56개 구성요소입니다. SBOM 원본은 `artifacts/sbom/homepilot-phase2-runtime.cdx.json`입니다. Trivy 전체 JSON은 Gitleaks 오탐이던 공개 Python 서명 fingerprint 필드만 placeholder로 치환되어 `artifacts/verification/homepilot-phase2-trivy.gitleaks-sanitized.json`에 보관합니다. Git의 이전 Phase 2 원본은 그대로 남아 있습니다.
- `pip-audit`는 runtime 및 dev lock 각각 `No known vulnerabilities found`였습니다.
- 앱은 UID/GID `10001:10001`, read-only root filesystem, capability 전체 제거, no-new-privileges, 512 MiB 메모리 제한, 독립 네트워크/볼륨으로 실행했습니다. 공개 주소 또는 Docker socket을 연결하지 않았습니다.
- 관리자 인증/CSRF, URL allowlist, DNS pinning/metadata 차단, redirect 미추적, 상태 threshold/event 중복 억제 테스트가 포함됩니다.

## 검증 결과

| 검증 | 결과 |
| --- | --- |
| pytest 전체 | 29 passed (Windows 개발 venv) |
| Docker test profile pytest | 29 passed |
| Ruff check/format | 통과 |
| Python compileall | 통과 |
| Compose config | 통과 |
| Windows 개발 기본 포트 8094 | 사용 중인 listener/container 없음 |
| 기존 BlogPilot 8093 | 기존 컨테이너가 계속 사용 중; 변경하지 않음 |
| Alembic upgrade 및 기존 Phase 1 DB 보존 | 테스트 통과 |
| final runtime container | `/health=ok`, `/ready=ready`, 미인증 서비스 API `401`; healthy, 재시작 0, OOM 없음 |
| `pip-audit` runtime/dev | 알려진 취약점 없음 |
| Trivy OS/Python High/Critical | 0/0 |
| SBOM | CycloneDX, 56 components 생성 |
| GitHub Actions | Phase 2 push/PR branch trigger를 workflow에 추가했습니다. 원격 push가 없어 GitHub run은 미실행 |
| Ubuntu host/재부팅/실제 운영 서비스 연동 | 미검증. 운영 배포 전 필수 검증으로 유지 |

### 5/10/30 서비스 부하 및 15분 soak

각 단계 300초, 전체 901.82초 동안 격리 HomePilot 컨테이너, 전용 volume/network, 내부 HTTP fixture만 사용합니다. 수집 간격은 5초, health check 간격은 30초입니다. BlogPilot의 포트 8093은 그대로 두고 HomePilot 테스트 포트 8095를 사용합니다. 실측 원본은 `artifacts/verification/phase2-soak-result.json`에 보존합니다.

최종 코드 runtime image `sha256:b8cd60a7075b16f7a7d0220a4ec37be9ca698ac9f85f540435ad4fac639f544e` 기준으로 각 부하 300초, 총 904.34초(2026-12-18 01:21:57–01:37:01 UTC) 측정했습니다. 격리 전용 Compose volume/network, 비루트 HTTP fixture와 포트 8095를 사용했습니다. 서비스 등록 직후 초기 check 기록도 각 stage에 포함했습니다.

| 활성 서비스 수 | CPU 평균/최대 | RAM 평균/최대 | API 평균/p95 | 기록된 check / 예상 | 누락/중복/HTTP 실패 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 1.58% / 43.89% | 70.51 / 82.48 MiB | 10.02 / 29.09 ms | 50 / 50 | 0 / 0 / 0 |
| 10 | 2.30% / 50.40% | 73.51 / 74.48 MiB | 11.84 / 25.23 ms | 100 / 100 | 0 / 0 / 0 |
| 30 | 2.61% / 20.72% | 75.20 / 83.62 MiB | 19.59 / 38.35 ms | 300 / 300 | 0 / 0 / 0 |

전체 CPU 평균/최대는 2.17%/50.40%, RAM은 73.10/83.62 MiB, API 요약 평균/p95는 13.87/30.05 ms(254개 표본)입니다. 서비스 이벤트 135개, 중복 이벤트 0개, collector 오류 로그 0건, 컨테이너 재시작 0회, OOM 없음입니다. 비정상 상태 값으로 계산된 37개 health observation은 최초 관측과 recovery threshold 대기 중 `DEGRADED` 상태였으며, 해당 HTTP 요청은 모두 2xx였습니다.

DB 파일은 147,456 → 417,792 bytes(+270,336 bytes), WAL 파일은 131,872 → 4,173,592 bytes였습니다. DB+WAL 순증가 4,312,056 bytes(4.11 MiB)를 15분 결과로 단순 선형 환산하면 1일 약 394.78 MiB, 7일 약 2.70 GiB, 30일 약 11.57 GiB입니다. 이 계산에는 실행 중 WAL 파일 공간 증가/재사용 영향이 포함되어 장기 저장량 예측으로 쓰기 어렵습니다. 운영 전 체크포인트 이후 DB 크기와 더 긴 기간의 증가량을 별도 측정해야 합니다.

최종 측정 후 HomePilot soak 앱과 fixture만 정지했고 테스트 volume 및 JSON 증거를 보존했습니다. 자동 승인 검토가 임시 암호 제거를 차단해 무작위 테스트 암호가 ignored `data/.phase2-soak-password.tmp`와 테스트 전용 volume의 `/data/.phase2-test-credential`에 남아 있습니다. Git에는 추가하지 않았으며, 두 파일 제거는 남은 수동 정리 항목입니다.

## 남은 제한과 다음 단계

- Docker API 수집 권한 경계를 아직 구현하지 않았습니다. 향후 별도 최소 권한 proxy/agent 모델과 daemon 권한 영향 검토가 필요합니다.
- service target egress는 애플리케이션 allowlist만 제공하며 Compose bridge 자체의 outbound를 차단하지 않습니다. 운영 방화벽/egress 정책 검증이 필요합니다.
- 운영 서비스별 실제 health endpoint 의미와 인증 방식은 미검증입니다. 서비스 상태를 확인할 수 없으면 정상으로 간주하지 않습니다.
- Ubuntu 버전, CPU/메모리, rootless 여부, 포트, volume 백업/복구, 부팅 자동실행, TLS reverse proxy를 운영 서버에서 확인해야 합니다. 서버에는 접속하지 않았습니다.
- Phase 3, UI, animation, Docker control, 외부 알림은 시작하지 않았습니다.

## 변경 파일과 Git

구현은 `backend/homepilot/api/`, `backend/homepilot/services/`, `backend/homepilot/db/models.py`, Alembic migration, `backend/homepilot/main.py`, `backend/homepilot/core/config.py`에 있습니다. 추가로 Compose/환경변수/CI 설정, 회귀 테스트, Phase 2 서비스·보안·DB·배포 문서 및 Trivy/SBOM/soak 증거를 변경했습니다. 작업 브랜치는 `feature/phase-2-service-monitoring`이며 변경은 로컬 커밋으로 보관합니다. 원격 push와 PR은 진행하지 않았습니다. 최종 SHA는 커밋 후 Git 기록에 남습니다.
