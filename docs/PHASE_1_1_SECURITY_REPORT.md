# HomePilot Phase 1-1 보안 개선 및 검증 보고서

작성일: 2026-12-17 (UTC 기준 측정 시각 병기)
기준 브랜치/커밋: `feature/phase-1-host-monitoring` / `23bd56a19097fb2832f3bcc4a472a0a5da575dec`
상태: 구현 및 로컬 검증 완료. 원격 push와 GitHub Actions 결과는 push 이후 기록한다.

## 요약

Trivy 기준 기존 런타임 이미지에서 OS High 49건, Critical 0건이 확인되었다. 같은 Trivy 0.77.0 및 동일 DB 스냅샷으로 공식 Python 이미지 후보를 비교했다. `python:3.13.18-alpine3.25`를 선택했고 OS 및 Python 라이브러리 High/Critical은 각각 0건이다. Alpine 전환에 따른 기능 회귀와 기존 SQLite 데이터 호환을 격리된 컨테이너에서 확인했다. 운영 Ubuntu 서버는 접속하거나 변경하지 않았다.

## 1. 기존 49건 분석

기준 검사: GitHub Actions run [499935](https://github.com/bangcepslabs/HomePilot/actions/runs/49993587539). 이 run에서는 OS High 49, Critical 0, Python 라이브러리 High/Critical 0이었다. 앞선 run 499852는 다른 이미지/검사 시점의 결과이며 OS 37 High+2 Critical, Python 라이브러리 5 High+1 Critical이므로 49건 기준과 혼합하지 않는다.

49건은 13개 CVE로, 모두 Trixie의 공식 Python 베이스 이미지에서 상속된 OS 패키지다. Dockerfile에서 해당 패키지를 직접 설치하지 않았다. 당시 Trivy DB에는 수정 버전이 없어 상태가 affected 또는 fix-deferred였고, 따라서 당시 Debian 저장소 패키지 업그레이드만으로 해결할 수 있다고 간주하지 않았다. `libsqlite3-0`은 Python sqlite3 및 HomePilot DB에 필요한 런타임 구성요소이며 나머지 영향 패키지는 HomePilot 애플리케이션의 직접 런타임 요구사항이 아니다(일부는 배포판 기본/선택 구성요소).

| CVE | 심각도 | 영향 패키지 (설치 버전) | 수정 버전/가능 여부 | 출처 및 HomePilot 필요성 |
|---|---|---|---|---|
| CVE-2025-69720 | High | libncursesw6, libtinfo6, ncurses-base, ncurses-bin (모두 6.5+20250216-2) | 검사 DB상 미제공 | Trixie 베이스 상속, 직접 설치 아님. 앱 필수 아님 |
| CVE-2026-119373 | High | libsqlite3-0 (3.46.1-7+deb13u2) | 미제공 | 베이스 상속. Python SQLite에 필요 |
| CVE-2026-119374 | High | libsqlite3-0 (동일) | 미제공 | 베이스 상속. Python SQLite에 필요 |
| CVE-2026-119379 | High | libsqlite3-0 (동일) | 미제공 | 베이스 상속. Python SQLite에 필요 |
| CVE-2026-119586 | High | libsqlite3-0 (동일) | 미제공 | 베이스 상속. Python SQLite에 필요 |
| CVE-2026-16742 | High | libsystemd0, libudev1 (257.13-1~deb13u1) | 미제공 | 베이스 상속, 앱 직접 요구 아님 |
| CVE-2026-54369 | High | libacl1 (2.3.2-2+b1) | 미제공 | 베이스 상속, 앱 직접 요구 아님 |
| CVE-2026-76642 | High | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1 (각 2.41.5-0+deb13u1); login (1:4.16.0-2+really2.41.5-0+deb13u1); mount, util-linux (2.41.5-0+deb13u1) | 미제공 | util-linux 패키지군, 베이스 상속. 앱 직접 요구 아님 |
| CVE-2026-78408 | High | 위 util-linux 9개 패키지 | 미제공 | 동일 패키지군/원인 |
| CVE-2026-78409 | High | 위 util-linux 9개 패키지 | 미제공 | 동일 패키지군/원인 |
| CVE-2026-78410 | High | 위 util-linux 9개 패키지 | 미제공 | 동일 패키지군/원인 |
| CVE-2026-91094 | High | dpkg (1.22.22) | 미제공 | 베이스 상속, 앱 직접 요구 아님 |
| CVE-2026-9538 | High | perl-base (5.40.1-6+deb13u1) | 검사 시 fix-deferred | 베이스 상속, 앱 직접 요구 아님 |

근본 원인은 Python 3.13.16 Trixie 이미지에 포함된 배포판 패키지군(util-linux, SQLite, ncurses 등)의 보안 권고/수정 패키지가 검사 시점에 해당 Trixie 저장소/Trivy 취약점 정보에서 제공되지 않은 점이다. 이슈가 패키지별로 여러 CVE에 집계되어 49건이 되었다. Critical은 기준 run에서 없었다. 패키지별 원본 JSON은 로컬 검증 데이터에 보관했으며 민감정보가 없는 SBOM만 추적한다.

## 2. 후보 이미지 비교

이미지 태그 및 멀티아키텍처 인덱스 digest는 Docker 공식 이미지 레지스트리에서 pull해 확인했다. 세 후보 모두 동일 Trivy 버전과 DB로 실제 빌드/검사했다. Python 3.13.18은 3.13 보안 패치 릴리스이며, 기능 버전 변경보다 호환 위험이 작아 유지했다.

| 후보 | OS/지원 상태 | 인덱스 digest | OS H/C | 라이브러리 H/C | 로컬 이미지 크기 | 빌드/호환 검증 |
|---|---|---|---:|---:|---:|---|
| 기존 `python:3.13.16-slim-trixie` | Debian 13 Trixie | `sha256:cf50a4f6ac4f026458b08d5222023d700ac806410dff5e9ca8728fa44f2b850f` | 49/0 | 기준 CI 0/0 | 72,574,814 B (기존 이미지) | 기존 런타임 |
| `python:3.13.18-slim-trixie` | Debian 13, 지원 중 | `sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7` | 49/0 | 0/0 | 70,159,486 B | 빌드/검사 통과 |
| `python:3.13.18-slim-bookworm` | Debian 12 LTS(2028-06) | `sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3` | 15/2 | 0/0 | 70,795,692 B | 빌드, Critical 잔존 |
| `python:3.13.18-alpine3.25` | Alpine 3.25 지원(2028-11-01 예정) | `sha256:8451adc2cf05f2fb0c76ef80e3a9f9b6866b1d20137f6d39e9dc955c41cb7f56` | 0/0 | 0/0 | 34,805,455 B | 빌드 및 기능/데이터 호환 통과 |

검사 조건: Trivy `0.77.0`, 스캐너 이미지 digest `sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36`, 동일 DB 캐시 및 `--skip-db-update`, DB `UpdatedAt=2026-12-17T01:08:52.705384824Z`, `DownloadedAt=2026-12-17T05:50:21.461019242Z`, `NextUpdate=2026-12-18T01:08:52.705384353Z`. 스캔 시각 2026-12-17 06:57~07:02 UTC. `--scanners vuln --pkg-types os,library --severity HIGH,CRITICAL --exit-code 1`; `ignore-unfixed` 및 취약점 제외 목록 미사용. Alpine 결과는 High/Critical 모두 0으로 exit 0. Trivy의 Alpine 3.25 EOL 목록 경고는 공식 Alpine 지원 일정과 달랐으며, 공식 릴리스 상태를 확인해 스캐너 EOL 데이터 지연으로 기록했다. 취약점 예외로 처리하지 않았다.

선택: `python:3.13.18-alpine3.25@sha256:8451adc2cf05f2fb0c76ef80e3a9f9b6866b1d20137f6d39e9dc955c41cb7f56`. 취약점 수뿐 아니라 지원 중인 공식 이미지, Python 3.13 호환, psutil/SQLite/argon2/SQLAlchemy/Pydantic 네이티브 모듈 구동, 축소 이미지와 실제 기능 테스트 결과를 함께 고려했다. Alpine은 glibc 대신 musl을 사용하므로 Debian 기반의 사전 빌드 휠 호환성을 그대로 가정하지 않았다. 설치 잠금 파일로 이미지 빌드 후 import 및 API/테스트를 실행했다.

공식 근거: [Python 3.13.18 릴리스](https://www.python.org/downloads/release/python-31318/), [Python 지원 일정](https://devguide.python.org/versions/), [공식 Python Docker 이미지](https://hub.docker.com/_/python), [Alpine 릴리스 지원](https://www.alpinelinux.org/releases/), [Debian 릴리스 지원](https://www.debian.org/releases/), [Debian util-linux 보안 추적기](https://security-tracker.debian.org/tracker/source-package/util-linux), [SQLite 보안 추적기](https://security-tracker.debian.org/tracker/source-package/sqlite3).

## 3. Docker 이미지 및 SBOM

Dockerfile은 공식 베이스 태그와 digest를 함께 고정한다. 의존성 설치는 별도 build stage에서 수행하고 필요한 Python 런타임 파일만 복사한다. 런타임에서 pip/setuptools/ensurepip를 제거했고 컴파일러/헤더는 설치하지 않는다. OS 패키지는 별도 추가하지 않으며 베이스 OS 보안 업데이트만 적용한다. UID/GID 10001 비루트 실행, `/data` 경로와 기존 볼륨 계약을 유지했다. Compose의 read-only rootfs, cap drop, no-new-privileges 설정도 유지한다. Docker Socket·privileged 모드·호스트 파일시스템 마운트는 없다.

최종 이미지 ID: `sha256:3d8359f6ab77033f5e6bf6b9b5f2edcc3b24f45ded9a886dce97af86c1ddf4ab`. 로컬 이미지 크기 34,805,455 B로 기존 72,574,814 B 대비 52.0% 작다. Trivy rootfs 기준도 212,325,888 B에서 102,472,704 B로 약 51.7% 감소했다. 이 값은 이미지 레이어/스캐너 rootfs 크기이며 실행 시 RAM과 동일한 척도가 아니다.

CycloneDX SBOM 생성 완료: [`artifacts/sbom/homepilot-runtime.cdx.json`](../artifacts/sbom/homepilot-runtime.cdx.json), CycloneDX 1.7, 56 components. 이 파일은 이미지 digest의 구성요소 인벤토리이며 취약점 없는 상태를 보증하지 않는다. 취약점 여부는 위 Trivy 스캔으로 별도 판단했다.

## 4. 기능 및 보안 회귀 검증

| 검증 | 결과 |
|---|---|
| 전체 pytest | 통과, 19 tests |
| Ruff | 통과 |
| pip-audit runtime/dev 잠금 파일 | 알려진 취약점 없음 |
| Compose 기본 및 test profile 구성 | 통과 |
| Docker runtime/test 이미지 빌드 및 컨테이너 테스트 | 통과 |
| 컨테이너 내부 SQLite, psutil, argon2, SQLAlchemy, pydantic_core import | 통과; SQLite 3.54.1, psutil 7.2.2 |
| `/health`, `/ready` | 200 및 ready 확인 |
| 미인증 상세 API | 401 확인 |
| 비루트/권한 | UID 10001, read-only rootfs, cap-drop ALL, no-new-privileges 확인 |
| 이전 SQLite 데이터 복사본 | 42행 및 Alembic revision 읽기, 신규 수집 후 43행 확인. 원본 볼륨은 읽기 전용 |
| 재시작 복구 | 격리 앱 재시작 후 ready/healthy, 수집 재개 확인 |
| Trivy OS 및 라이브러리 High/Critical | 0/0, 0/0 |
| SBOM | CycloneDX 생성, 56 components |

### 15분 연속 구동 측정

격리 Compose 프로젝트 `homepilot-phase11`, 포트 8094, 전용 네트워크/데이터 볼륨 사용. 수집 5초, 이력 저장 60초 설정. 측정 구간 2026-12-17 07:04:46.814–07:20:16.823 UTC (930초), 93회 API 폴링.

| 항목 | 실측 |
|---|---:|
| 컨테이너 CPU 평균/최대 | 1.219% / 29.44% |
| RAM 평균/최대 | 68,040,292 / 68,734,156 B (64.85 / 65.56 MiB) |
| `/health` 평균/p95 | 4.982 / 15.773 ms (93/93 성공) |
| `/ready` 평균/p95 | 3.862 / 13.683 ms (93/93 성공) |
| DB 크기 | 시작/종료 73,728 / 73,728 B |
| WAL 크기 | 시작/종료 28,872 / 428,512 B |
| DB+WAL 변화 | +399,640 B |
| 신규 이력/예상 | 15 / 15, 누락 0, 중복 0, 최대 간격 60.010초 |
| 수집기 오류 및 재시작/OOM | 0 / 0 / false |

비교 가능한 기존 이미지 15분 측정은 CPU 평균/최대 1.408%/20.78%, RAM 평균/최대 67,864,515/68,388,126 B, health 평균/p95 6.263/22.724ms, ready 3.976/11.402ms, DB+WAL +420,240 B, 이력 16/16이었다. 신규 이미지 RAM 평균은 약 0.3% 높고 최대 CPU 순간값은 더 높았으며, 두 표본 모두 짧아 성능 차이의 일반화는 불가하다. 이력 건수 차이는 측정 경계의 저장 주기 정렬 차이로 보며 각 실행에서 예상치와 일치했다.

### 데이터 증가량 추정

실측 399,640 B / 15행 = 약 26,642.7 B/행(15분 짧은 표본). 이를 선형 환산하면 보관 정리 전 하루 약 38,365,440 B, 7일 약 268,558,080 B가 추가될 수 있다. 시작 데이터/DB 기본 크기를 포함한 7일 보유 예상 총량은 약 268,660,680 B (256.2 MiB)다. 보관 기간이 7일이므로 안정화 후 30일 시점 추정치도 약 7일분 수준으로 약 256.2 MiB다. 이는 추정치이며 압축/체크포인트/페이지 재사용, 실제 데이터 크기, 정리 주기에 따라 달라진다. 15분 시험은 1시간 정리 작업의 실행을 관찰하지 못했다.

## 5. GitHub Actions 및 변경 이력

기존 기준 CI run: [49993587539](https://github.com/bangcepslabs/HomePilot/actions/runs/49993587539), Trivy OS High 49 때문에 실패했고 다른 검사 단계는 통과했다. 개선 커밋 600f86fdc40ba7bd06d64bd26bdf3bb1f0445018의 GitHub Actions run 50003126146 (https://github.com/bangcepslabs/HomePilot/actions/runs/50003126146)은 2026-12-17 07:44 UTC 완료, 전체 성공이다. pytest, Ruff, runtime/dev pip-audit, Compose 설정, Docker runtime 빌드 및 Trivy가 통과했다. CI Trivy 로그에서 Alpine 3.25.1의 취약점 수는 0이며, severity HIGH,CRITICAL / exit-code 1 조건을 유지했다.

예정 변경 파일: `Dockerfile`, `.github/workflows/ci.yml`, `README.md`, `docs/ARCHITECTURE.md`, `docs/DEVELOPMENT_ENVIRONMENT.md`, `docs/PHASE_1_REPORT.md`, 본 보고서, SBOM. 커밋 600f86fdc40ba7bd06d64bd26bdf3bb1f0445018은 feature/phase-1-host-monitoring에 push했고 로컬/원격 SHA가 일치한다. main (9af07e8b6f0cde3865b756613efe6707a7d2dd7c)과 Phase 0 (a980054154f16b0cf0f662636365679830a68873)은 변경하지 않았다. 이 문서의 CI 결과 반영은 후속 커밋으로 추가한다.

## 6. 잔여 위험 및 미검증 사항

- Alpine 3.25 지원 종료 예정(2028-11-01) 전 정기적으로 공식 Python 이미지 패치와 Trivy 결과를 갱신해야 한다.
- Debian/Alpine 공급망 레지스트리와 패키지 저장소는 빌드 시 외부 의존성이다. 베이스 digest 고정은 베이스를 재현 가능하게 하지만 저장소 인덱스 스냅샷까지 고정하지 않는다.
- soak는 Windows Docker Desktop의 Linux 컨테이너 경계에서 실행했으며 Ubuntu 실제 호스트 메트릭/운영 성능을 증명하지 않는다.
- Ubuntu 운영 서버 검증, HTTPS 종단 구성 및 실제 운영 디스크 증가율은 미검증이며 배포 전 필수다. 운영 서버에 접속하지 않았다.
- Trivy Alpine EOL 메타데이터 경고는 공식 지원 일정과 대조해 기록했으나 이미지 수명 주기 변경 시 재확인해야 한다.
- GitHub Actions 전체 성공은 push 뒤 확인한다. 성공 전 Phase 2 진행 가능으로 간주하지 않는다.

운영 배포 전 Ubuntu CLI에서 수행할 읽기 전용 확인: OS/커널과 아키텍처(`cat /etc/os-release; uname -a; uname -m`), Docker/Compose 버전(`docker version; docker compose version`), 포트 사용(`ss -ltnp`), 기존 프로젝트/컨테이너 및 리소스 목록(`docker ps --format ...; docker volume ls; docker network ls`), 디스크/메모리(`df -h; free -h`). 서비스 변경이나 컨테이너 정리 없이 결과를 검토한 뒤 별도 배포 승인을 받아야 한다.

## 7. 최종 판정

로컬 및 GitHub Actions 보안 기준 High/Critical 0건과 전체 회귀 검증은 통과했다. Actions run 50003126146은 성공했고 기준 코드 커밋의 로컬/원격 SHA가 일치한다. 보고서에 최종 상태를 추가한 후속 커밋의 CI도 다시 확인한다. 기존 서비스는 계속 동작하며 HomePilot 격리 테스트 컨테이너는 검증 증거와 데이터 보존을 위해 종료할 예정이다(컨테이너만 stop, 볼륨 유지). Ubuntu 운영 환경은 미검증이다. Phase 2는 GitHub Actions 성공 확인 후에도 별도 사용자 승인 전에는 시작하지 않는다.
