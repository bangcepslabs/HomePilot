# Phase 1 추가 검증 보고서

작성 기준: 2026-12-17 UTC. 대상 브랜치 `feature/phase-1-host-monitoring`.

## 1. Push 및 GitHub Actions

- 승인된 초기 구현 커밋 `08e34411d29b12ed25d640410d0dbb084ca09e42`를 `bangcepslabs/HomePilot`에 push했고, 로컬 및 원격 브랜치 SHA가 일치함을 확인했습니다.
- 첫 CI 실행: [GitHub Actions run 49985278519](https://github.com/bangcepslabs/HomePilot/actions/runs/49985278519). pytest, Ruff, runtime `pip-audit`, 두 Compose 구성 검사, Docker runtime build는 통과했고 Trivy 단계는 High/Critical 발견 때문에 실패했습니다.
- CI 로그에서 최초 검사기는 Trivy `v0.70.0`이었습니다. 후속 run [49992023339](https://github.com/bangcepslabs/HomePilot/actions/runs/49992023339)은 pytest, Ruff, runtime/dev pip-audit, Compose, 이미지 빌드까지 통과했습니다. Trivy DB 148.77 MiB 다운로드가 5분 timeout을 넘어 이 실행은 취약점 판정을 내지 못했습니다. 지원되는 timeout 입력을 15분으로 늘린 뒤 run [49993262273](https://github.com/bangcepslabs/HomePilot/actions/runs/49993262273)에서 Trivy `v0.77.0` 판정이 완료됐고 OS High 49건, Critical 0건으로 실패했습니다. 테스트, lint, 두 pip-audit, Compose와 이미지 빌드는 모두 통과했습니다. 취약점 예외는 추가하지 않았습니다.

## 2. Trivy 이미지 및 의존성 결과

### 최초 CI 이미지 결과와 대응

초기 이미지(Bookworm, CI의 Trivy 0.70.0)는 OS 패키지 39건(High 37, Critical 2), Python 패키지 6건(High 5, Critical 1)을 보고했습니다. Python 이슈는 실행에 불필요한 Python 이미지 내 pip/setuptools와 vendored package에서 탐지됐습니다. 수정 가능한 Debian 패키지도 고정된 오래된 베이스 이미지에서 발견됐습니다.

수정 사항:

- Python `3.13.16`은 유지하고 Debian Trixie slim 다중 아키텍처 digest를 고정했습니다.
- runtime 이미지 빌드 중 Debian 보안 업데이트를 적용해 apt, glibc, OpenSSL, zlib 등의 수정 버전을 받습니다.
- 설치 후 runtime 이미지에서 실행에 필요 없는 pip, setuptools, ensurepip를 제거했습니다. 테스트 빌드에는 pip을 유지합니다.
- `requirements.lock` 기반 `pip-audit`은 runtime 및 dev lock 모두 알려진 취약점이 없다고 보고했습니다.

베이스 이미지 index digest와 Python 의존성은 고정했지만, Debian OS 패키지는 Docker build 시점의 보안 저장소에서 업데이트됩니다. 따라서 같은 Dockerfile도 재빌드 시 OS 패키지 구성이 달라질 수 있습니다. 이 검증은 Trivy 이미지 ID와 DB 시각을 함께 기록했습니다. OS 패키지까지 재현 가능한 빌드가 필요하면 Debian snapshot 시각을 잠그고 보안 업데이트마다 snapshot/lock을 의도적으로 갱신하는 절차가 필요합니다.

### 수정 후 Trivy 0.77.0 이미지 결과

- 검사 시각: `2026-12-17 05:53:01 UTC`
- 이미지: `homepilot:phase1-remediated`, Debian `13.8`, image config `sha256:d8c8d38db86521c889cc511fd213c386aad86b9679079ffc21682fc5671b3b33`
- Trivy DB metadata: schema version `2`, `UpdatedAt=2026-12-17T01:08:52.705384824Z`, `DownloadedAt=2026-12-17T05:50:21.461019242Z`, `NextUpdate=2026-12-18T01:08:52.705384353Z`
- 결과: OS 패키지 High 49건, Critical 0건. 애플리케이션 Python 패키지는 High/Critical 0건.
- High 49건은 13개 CVE로 중복 매핑되어 있습니다. Trivy DB가 현재 Debian Trixie 버전을 `affected` 또는 `fix_deferred`로 보고했고, 고정 버전은 제시하지 않았습니다. 주요 패키지는 util-linux, SQLite, ncurses, dpkg, libacl, systemd/libudev, perl-base입니다.
- 고유 High 항목: `CVE-2026-76642`, `CVE-2026-78408`, `CVE-2026-78409`, `CVE-2026-78410` (util-linux 계열); `CVE-2026-91094` (dpkg); `CVE-2026-54369` (libacl); `CVE-2025-69720` (ncurses); `CVE-2026-119373`, `CVE-2026-119374`, `CVE-2026-119379`, `CVE-2026-119586` (SQLite); `CVE-2026-16742` (systemd/libudev); `CVE-2026-9538` (perl-base, fix deferred).
- 이 결과는 예외·ignore 설정 없이 생성됐습니다. CI의 `exit-code: 1`, `severity: HIGH,CRITICAL`, `ignore-unfixed: false` 정책을 유지합니다. 따라서 High가 남아 있는 동안 CI는 실패하며 운영 배포와 Phase 2 진입의 차단 조건입니다.

Debian Security Tracker에서 Trixie의 util-linux CVE-2026-76642 및 관련 CVE, systemd CVE-2026-16742, ncurses CVE-2025-69720, SQLite CVE-2026-119373 계열이 미수정/보류로 표시된 상태도 대조했습니다. [util-linux tracker](https://security-tracker.debian.org/tracker/source-package/util-linux), [systemd tracker](https://security-tracker.debian.org/tracker/source-package/systemd), [ncurses tracker](https://security-tracker.debian.org/tracker/source-package/ncurses), [SQLite tracker](https://security-tracker.debian.org/tracker/source-package/sqlite3). 패치가 게시되면 베이스 패키지를 다시 빌드하고 전체 스캔을 반복해야 합니다.

## 3. 15분 연속 구동 측정

기본 수집 5초 및 이력 저장 60초 설정을 유지했습니다. 전용 Compose 프로젝트 `homepilot-soak`, 전용 named volume, 8094 포트에서 930초(15분 30초) 실측했습니다. 8093은 기존 BlogPilot 컨테이너가 사용 중이어서 그대로 두었습니다.

- 측정 시간: 2026-12-17 06:03:31–06:19:01 UTC
- CPU: 평균 1.408%, 최대 20.780%; RAM: 평균 67,864,515 bytes(64.7 MiB), 최대 68,388,126 bytes(65.2 MiB). Docker Desktop Linux 컨테이너 범위 값이며 Windows 호스트 값이 아닙니다.
- `/health`: 평균 6.263ms, p95 22.724ms, 93회 모두 200. `/ready`: 평균 3.976ms, p95 11.402ms, 93회 모두 200.
- SQLite DB 73,728→73,728 bytes; WAL 502,672→922,912 bytes. DB+WAL 순증가 420,240 bytes.
- metric 저장 16건, 예상 16건, 누락 추정 0, 중복 측정시각 0, 90초 초과 간격 0. 최대 간격 60.009초.
- 수집/저장/보관 정리 오류 0회. 컨테이너는 05:44:34 UTC부터 연속 실행, healthy, 재시작 0회, OOM 0회.

**저장량 추정(실측 기반):** 관측된 16건의 DB+WAL 증가를 건당 약 26,265 bytes로 환산하면 보존 정리 전 하루 약 37,821,600 bytes(36.1 MiB)입니다. 7일 보존 상한 증가량은 약 264,751,200 bytes(252.5 MiB), 시작 파일 크기를 포함한 DB+WAL 추정 footprint는 약 265,327,600 bytes(253.0 MiB)입니다. 30일은 7일 보존이 정상 작동한다는 가정 아래 같은 footprint를 추정합니다. 15분 자료의 선형 환산이며 실제 크기는 SQLite 파일 재사용/checkpoint에 따라 다를 수 있습니다. 보존 정리는 1시간 주기이므로 soak 중 자동 만료 삭제 자체는 관측하지 않았습니다.

## 4. TestClient 경고

근본 원인은 `fastapi.testclient.TestClient`가 Starlette TestClient를 import할 때 dev dependency의 일반 `httpx`를 fallback으로 선택해 deprecation warning을 낸 것입니다. 경고는 API 코드 호환 문제가 아니라 테스트 transport dependency 선택 문제였습니다.

Starlette 공식 [TestClient 문서](https://www.starlette.io/testclient/)는 `httpx2`를 사용하며 일반 `httpx` fallback은 deprecated라고 안내합니다. 개발 의존성을 `httpx==0.29.0`에서 `httpx2==2.18.1`로 교체하고 dev lock을 갱신했습니다. 경고를 숨기지 않았습니다. 교체 뒤 Windows 테스트 19개 및 Docker test target 19개가 경고 없이 통과했습니다.

## 5. 추가 기능 검증

- 로그아웃 후 세션 무효화 및 HttpOnly/SameSite cookie: 기존 테스트 통과
- 만료 세션 거부: 신규 테스트 통과
- 로그인 실패 횟수 제한과 Retry-After: 기존 테스트 통과
- 이력 역순 시간 범위, 설정된 최대 행 수/truncated: 테스트 통과
- 보관 기간을 지난 metric 삭제: `_cleanup_expired` 함수 단위 테스트 통과. 주기 실행 자체는 1시간 주기이므로 15분 soak으로 자동 스케줄 실행까지 검증할 수 없습니다.
- 수집 실패 후 측정값 없음: `/metrics/current`가 `freshness=UNKNOWN`, `collection_state=DEGRADED`, null 값 및 일반화된 사유를 반환하는 테스트 통과
- CONTAINER 수집은 cgroup 범위로 표기하고 호스트 이름, boot time, 물리 코어 및 센서 정보를 host 값인 것처럼 표시하지 않는 기존 테스트 통과
- 실제 Compose 컨테이너 재시작 후 collector 복구: 최종 이미지로 테스트 컨테이너만 재생성한 뒤 `/health`, `/ready` 정상 응답과 metric 행 수 36→37(70초 대기), healthy, 재시작 0회, OOM false를 확인했습니다. 테스트 전용 named volume은 보존합니다.

## 6. 변경 파일

`.github/workflows/ci.yml`, `Dockerfile`, `backend/homepilot/api/routes.py`, `docs/ARCHITECTURE.md`, `docs/DEVELOPMENT_ENVIRONMENT.md`, `docs/PHASE_1_REPORT.md`, `requirements-dev.txt`, `requirements-dev.lock`, `tests/test_api_contract.py`, `scripts/phase1_soak.py`, `docs/PHASE_1_VERIFICATION_REPORT.md`를 변경했습니다. soak 원시 결과는 Git에서 제외되는 `data/`에 보존합니다.

## 7. 남은 조건 및 Phase 2

미완료: 후속 push 이후 GitHub Actions 결과 확인, Debian Trixie High 취약점 수정 버전 배포 후 재빌드/재검사. 현재 CI는 High 취약점을 예외 없이 실패시킵니다.

Ubuntu 실서버 검증은 운영 배포 전 필수로 유지합니다. 실제 서버 접속은 이 검증에서 수행하지 않았습니다.
