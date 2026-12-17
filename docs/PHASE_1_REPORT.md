# Phase 1 완료 보고서

## 범위

Phase 0 기준 커밋 `a980054154f16b0cf0f662636365679830a68873`에서 분기한 `feature/phase-1-host-monitoring`에서 호스트 모니터링 기반을 구성했습니다. React 화면, 캐릭터 애니메이션, Docker 서비스 제어, 외부 알림, Ubuntu 운영 배포는 포함하지 않습니다.

## 구현

- FastAPI 설정, JSON 구조 로그, 공통 오류 응답, UTC 데이터 처리와 Asia/Seoul 표시
- SQLite/SQLAlchemy, Alembic 초기 마이그레이션, WAL 및 잠금 대기, 시간 조회용 인덱스
- 관리자 초기화/비밀번호 재설정 CLI, Argon2id, 만료 세션과 로그아웃, 로그인 잠금
- `/health`, `/ready`, `/api/v1/system/status`, `/api/v1/host/info`, `/api/v1/host/metrics/current`, `/api/v1/host/metrics/history` 및 인증 API
- MOCK, LOCAL_PROCESS, CONTAINER, HOST_AGENT 수집 범위 구분, psutil 수집, CPU 초기 구간과 네트워크 카운터 감소 처리, 미지원 값의 null 사유, 수집 실패 격리
- 전용 Compose bridge 네트워크/볼륨, localhost 포트 게시, 비루트, read-only rootfs, 권한 제거, healthcheck와 재시작 정책

## 버전과 실행 구성

컨테이너 Python `3.13.16`, Debian Bookworm slim 베이스 이미지 다중 아키텍처 digest를 고정하고 직접 및 전이 의존성을 lock 파일로 고정했습니다. 주요 직접 의존성은 FastAPI, Pydantic Settings, SQLAlchemy, Alembic, psutil, Uvicorn 및 argon2-cffi입니다. 상세 버전은 `requirements.txt`, `requirements.lock`, `requirements-dev.txt`, `requirements-dev.lock`에 기록되어 있습니다.

기본 접속 주소는 `127.0.0.1:8093`입니다. 데이터는 Compose 프로젝트 전용 named volume에 저장합니다. 상태 API에서 SQLite DB/WAL 파일 크기를 확인할 수 있습니다.

## 관측 범위

- `MOCK`: 테스트용 가상 데이터
- `LOCAL_PROCESS`: Python 프로세스가 실행되는 OS에서 psutil로 읽은 데이터입니다. Windows 실행 시 Windows 범위입니다.
- `CONTAINER`: 컨테이너 cgroup/네트워크 namespace에서 읽을 수 있는 범위입니다. Ubuntu 호스트 전체 메트릭으로 표시하지 않습니다. 호스트 전용 정보는 null과 사유로 응답합니다.
- `HOST_AGENT`: 향후 별도 최소 권한 에이전트와 통신하기 위한 모드만 제공하며 실제 에이전트는 구현하지 않았습니다.

Docker Desktop의 컨테이너 측정은 Linux VM/컨테이너 범위이며 Windows 실제 호스트 관측값이 아닙니다. Ubuntu 서버 연동은 미검증입니다.

## 검증 결과

- pytest: 15개 통과. Starlette TestClient가 httpx 호환 경고 1건을 표시했습니다.
- Ruff: 전체 검사 통과
- pip-audit: runtime lock 기준 알려진 취약점 없음
- `docker compose config --quiet` 및 test profile 구성: 통과
- Docker runtime 이미지 빌드와 테스트 이미지 내 pytest 15개 통과
- Compose 앱 `/health`, `/ready` 응답, 인증 없는 상세 API 요청 401 확인
- 앱 컨테이너 재시작 후 `/ready` 복구 확인. SQLite 파일은 전후 73,728/81,920 bytes로 유지됐습니다.
- 앱 컨테이너는 UID/GID 10001, read-only root filesystem, privileged=false, cap_drop=ALL로 실행되는 것을 확인했습니다.
- 실행 중 Windows Docker Desktop 관측치: CPU 0.14%, RAM 62.37 MiB / 512 MiB. 단일 순간 측정치이며 15분 평균이 아닙니다.
- Windows에서 8093 listener 및 게시 충돌이 없음을 확인했고 실제 Compose 게시 후 `127.0.0.1:8093` 접속을 확인했습니다. 기존 BlogPilot/PublicHub/MSSQL 컨테이너 및 볼륨은 변경하지 않았습니다.
- GitHub Actions는 push 전이므로 원격 결과 미검증
- Trivy 이미지 스캔, 15분 연속 구동 및 Ubuntu 실서버 Python/Docker/Compose/호스트 메트릭/HTTPS/포트 검증은 미완료입니다. 운영 배포 전에 `docs/DEPLOYMENT_PLAN.md`의 읽기 전용 명령을 실행해야 합니다.

## 보안 및 제한

기본 비밀번호/secret은 제공하지 않습니다. 상세 API는 인증을 요구하며 로그에는 예외 메시지 대신 유형만 남깁니다. 임의 URL fetch, Docker socket 마운트, privileged 모드, 호스트 파일시스템 마운트는 없습니다. 별도 로컬 TLS reverse proxy는 이 단계에서 배포하지 않았습니다. Docker Desktop 및 Docker Engine 29.5.3에서 `internal: true` 네트워크에만 연결하면 포트 게시가 동작하지 않는 현상을 확인해 Compose 전용 bridge를 사용합니다. 이 네트워크는 outbound를 차단하지 않으므로 운영 시 호스트 방화벽/네트워크 정책으로 egress를 제한해야 합니다. SQLite는 단일 인스턴스 중심이며 로그인 잠금은 관리자 계정 기준입니다.

## Phase 2 권장 사항

승인 후 API 스키마에 맞춘 반응형 대시보드, 세션 UX, 접근성, API 오류/STALE 상태 표시를 구현합니다. Phase 1 원격 CI 결과와 Ubuntu 읽기 전용 검증을 먼저 확인합니다.
