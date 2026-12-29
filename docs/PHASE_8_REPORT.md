# Phase 8-A 보고서

> 현재 브랜치의 제품 UI 보완 기록은 [Phase 8 UI 보고서](PHASE_8_UI_REPORT.md)를 참고하세요. UI 작업은 별도 Demo 환경이나 Phase 8-D Linux 통합 검증을 완료한 것으로 간주하지 않습니다.

## 범위

이 보고서는 배포 자동화와 운영 스크립트의 구현 상태를 기록합니다. Phase 8-B 이후 작업, 실제 Ubuntu 접속/배포, 운영 Docker Collector/Executor 권한 경계, 외부 Adapter/AI/알림 연동은 수행하지 않았습니다.

## 기존 구조 조사

- 루트 `compose.yaml`은 `homepilot-phase3` 개발 project이며 개발/테스트/선택형 Collector profile을 포함합니다. Collector profile은 Docker socket을 읽기 전용 mount하지만 daemon 권한 경계를 해결하지 않으므로 운영 구성에서는 제외했습니다.
- 기존 `compose.production.yaml`은 production environment와 Secure cookie 설정만 더하는 overlay였습니다.
- 앱 시작 시 `/data/homepilot.db`에 Alembic `head` migration을 적용합니다. SQLAlchemy는 SQLite WAL과 30초 busy timeout을 설정합니다.
- README는 관리자를 대화형 `bootstrap-admin` CLI로 설정합니다. 운영용 DB는 `/data`의 전용 named volume에 있어야 합니다.

## 구현

- `deploy/compose.yaml`: project `homepilot`, loopback 8094, 단일 비-root API, 전용 bridge network/volume, read-only rootfs, 제한된 CPU/RAM과 로그, readiness healthcheck. Collector/socket/외부 포트는 포함하지 않습니다.
- `.env.production.example`: 운영 image digest와 port/resource 값 템플릿. credential, 운영 주소, 비밀번호/token은 없습니다.
- 8개 스크립트: read-only preflight, deploy, update, online backup, 별도 파일 restore, 이전 image/config rollback, status, 민감정보를 숨기는 diagnose.
- Linux runner workflow: Bash syntax, ShellCheck, 개발 Compose profile, production Compose config, mock preflight, 임시 local registry 기반 deploy/update/backup/restore/rollback lifecycle 검사.
- 업데이트는 DB 백업 후 새 이미지로 임시 DB 복사본에 migration을 시험합니다. 운영 데이터의 restore/rollback 자동 덮어쓰기는 하지 않습니다.

## 운영 보안 초기값

RULE provider, Codex off, Docker Collector off, executor `DISABLED`, automatic recovery off, external notifications off, Secure cookie on, host bind 127.0.0.1. 실제 배포에는 TLS proxy와 관리자의 interactive bootstrap이 필요합니다. `HOMEPILOT_IMAGE`는 immutable digest를 요구하지만 저장소에 게시된 runtime image workflow가 아직 없으므로 실제 registry digest를 채우지 않았습니다.

수집 모드는 `CONTAINER`로 명시했습니다. 이 상태를 Ubuntu host metrics로 표시하지 않습니다. Host Agent/Collector는 Phase 8-B 권한 검토 후 진행해야 합니다.

## 검증 결과

| 항목 | 실제 결과 |
| --- | --- |
| Backend pytest | `.venv`에서 151 passed, 77.82초. 처음 시스템 Python으로 실행한 시도는 SQLAlchemy/argon2 누락으로 collection 실패했고, 프로젝트 가상환경을 사용해 재실행하여 통과 |
| Ruff | `ruff check backend tests alembic scripts deploy` 통과 |
| Python compileall | `compileall -q backend tests scripts alembic` 통과 |
| Frontend | typecheck, ESLint, Vitest 9개, production build 통과 |
| Bash syntax | WSL Ubuntu에서 8개 운영 shell script 및 lifecycle/test script `bash -n` 통과 |
| Preflight | fake Docker CLI와 격리 임시 경로로 통과. 환경 파일 변경 없음 확인; mutable tag 거부도 확인. 실제 daemon 검사 증거는 아님 |
| 운영 Compose 정책 | 정규화 JSON에서 127.0.0.1:8094, 단일 API, 전용 volume, Codex/Collector/Executor/자동복구/외부 알림 off, socket 미포함 확인 |
| Compose config | 개발 기본, test, docker-collector, 두 profile 조합 및 운영 Compose `config --quiet` 통과. 설정 파싱만 수행 |
| ShellCheck | 로컬 실행 파일 없음. 새 Linux workflow에서 설치·검사하도록 준비했으나 workflow 실행은 아직 안 됨 |
| Docker image build/lifecycle | 미실행. WSL Docker Desktop integration이 꺼져 있어 daemon을 사용할 수 없었음. Linux workflow에서 격리 lifecycle 테스트를 실행하도록 준비 |
| GitHub Actions | workflow 파일만 준비됨. 브랜치를 push하지 않았으므로 실행 결과 없음 |
| 실제 Ubuntu 서버 | 미검증. WSL의 Ubuntu 26.04, x86_64, 12 logical CPU, 약 14.2 GiB available RAM 출력은 개발 PC WSL 관측값이며 운영 서버 결과가 아님 |

pytest는 Phase 6 검증 JSON 두 개를 다시 생성했으며, 시작 당시 clean 상태였던 파일만 기준 커밋으로 복원했습니다. 기존 증거 변경은 남지 않았습니다. Windows Docker daemon이나 기존 서비스 리소스에는 명령을 보내지 않았습니다.

| 항목 | 상태 |
| --- | --- |
| Bash syntax | 완료 |
| ShellCheck | Linux workflow 실행 대기 |
| Compose profile/config | 완료 (설정 파싱만 수행; daemon 기동 아님) |
| Python/backend/frontend 회귀 | 완료, 위 결과 참고 |
| 격리 lifecycle (deploy/update/backup/restore/rollback) | workflow 구현 완료, GitHub-hosted runner 실행 대기 |
| 실제 Ubuntu/운영 서비스 | 미검증, Phase 8-E 이후 |

## 완료 평가와 알려진 한계

Phase 8-A의 코드·문서·검증 workflow 구현과 가능한 Windows/WSL 로컬 검증은 완료했습니다. Linux runner lifecycle 및 ShellCheck 결과는 이 브랜치가 원격에 반영되고 workflow가 실행된 뒤 확인해야 하므로 아직 검증 완료로 간주하지 않습니다. push는 진행하지 않았습니다.

- Linux runner workflow는 스크립트 검사와 격리 runner 안에서만 사용하는 임시 registry, test image, 전용 Compose project/volume 기반 lifecycle을 준비합니다. 실행 전이므로 결과는 아직 없습니다. 성공하더라도 실제 서버 배포 성공을 입증하지 않습니다.
- backup/restore는 같은 호스트의 볼륨 경로를 사용합니다. 원격/암호화 백업은 미구현입니다.
- restore는 새 DB 파일로 생성하고 활성 DB 전환은 자동화하지 않습니다.
- image/config rollback은 schema 하위 호환성을 자동 보증하지 않습니다.
- TLS proxy와 안전한 remote access는 제공되지 않습니다.
- 이미지 registry/publish 절차, 실제 이미지 digest, DB migration upgrade/downgrade 정책은 Linux 통합 검증에서 확정해야 합니다.

# Phase 8-B 보완 결과

## 구현 범위

- 전용 Host Agent 수집 경로를 추가했습니다. Agent는 별도 systemd 사용자로 실행하고 고정 loopback API 주소만 호출합니다. 인증 토큰은 systemd credential 파일에서 읽습니다. 수신 API에는 전용 bearer token 인증, Agent/host 식별자, 관측 시각 검증, sequence 중복 방지, 요청 크기 제한을 적용했습니다.
- Host Agent 메트릭에 CPU load average, disk I/O, Agent 버전/sequence와 관측 UUID를 저장하도록 SQLite migration을 추가했습니다. Alembic head는 `9c4b6a1d2e80`입니다.
- 설정 화면에 Host Agent, Docker Collector, Executor, AI와 외부 알림의 상태를 구분해 표시합니다. 운영 기본 설정에서 Collector와 Executor는 비활성이고 API 컨테이너에 Docker socket을 연결하지 않습니다.
- Trusted Host와 정확한 trusted-proxy IP 검증, HTTPS 요청에서만 동작하는 명시적 HSTS, Host Agent 요청 body 제한, Uvicorn proxy header 기본 비활성화를 적용했습니다.
- Docker Authorization Plugin과 Executor 승인 경계를 문서화했습니다. Executor guard는 정책 검사 코드와 테스트일 뿐, 운영 Executor나 daemon 권한 경계가 아닙니다.

## 실제 수행한 검증

| 검증 | 결과 |
| --- | --- |
| Backend 전체 pytest | 프로젝트 `.venv` Python 3.11에서 157 passed |
| Ruff | `ruff check backend tests alembic deploy/host-agent/homepilot-host-agent.py` 통과 |
| Python compileall | backend, tests, alembic 및 Host Agent 통과 |
| Migration | 단일 head `9c4b6a1d2e80`; migration 테스트는 전체 pytest에 포함 |
| 보안 회귀 | Host Agent 인증/중복/시각/크기 제한과 Executor 서명/replay/별도 승인 범위 검증 포함, 전체 pytest 통과 |
| Frontend | typecheck, ESLint, Vitest 9건, production build 통과 |
| Playwright | 설정 화면 fixture 테스트 desktop/mobile 각 1건 통과. 실제 API 연동 검증은 아님 |
| npm audit | 취약점 0건 |
| pip-audit | runtime 및 dev lock에서 알려진 취약점 없음 |
| Compose | 개발 기본/test/docker-collector/combined profile, 운영 설정 및 임시 테스트 token을 사용한 Host Agent overlay 파싱 통과. 컨테이너 lifecycle은 실행하지 않음 |
| Linux 스크립트 | WSL에서 Bash 구문 및 `tests/deployment_scripts.sh` 통과. preflight는 읽기 전용 |

Phase 6 회귀 테스트가 기존 Phase 6 증거 JSON 두 개를 다시 생성했습니다. 테스트 직전 내용을 보관하고 실행 후 복원했으며, Phase 6 증거는 최종 변경에 포함하지 않았습니다.

## 남은 검증과 운영 경계

- Ubuntu 실서버, systemd sandbox, 재부팅 자동 시작과 실제 호스트 메트릭은 검증하지 않았습니다. Host Agent 요청/저장은 격리 FastAPI TestClient로만 확인했습니다.
- Docker Authorization Plugin 또는 제한 API Proxy를 설치하거나 daemon 설정을 바꾸지 않았습니다. Collector 기본 비활성화를 유지하며 Docker 제어 권한이 제한되었다고 주장하지 않습니다.
- Executor는 실제 명령 실행기와 연결하지 않았습니다. 운영 key 배포, 영속 replay 저장소, 외부 노드 인증과 관리자 승인 연동은 미검증이며 운영 Executor는 비활성입니다.
- HTTPS reverse proxy, 인증서와 외부 접근 통제는 미검증입니다. HSTS 기본값은 꺼져 있습니다.
- GitHub Actions, Linux runner lifecycle, ShellCheck, Gitleaks, Trivy와 이미지 SBOM은 이번 로컬 작업에서 실행하지 않았습니다. 로컬 ShellCheck/Gitleaks 실행 파일도 확인되지 않았으므로 이 검사를 통과로 간주하지 않습니다.
- 실제 Codex CLI/API, Telegram/ntfy, 운영 서비스와 Ubuntu 서버에는 연결하지 않았습니다.

Phase 8-B 로컬 구현 및 회귀 검증은 완료했습니다. 운영 Docker 권한 경계, Linux runner 보안 검사와 실제 Ubuntu/systemd/HTTPS 검증은 남아 있으므로 운영 보안 완료로 판정하지 않습니다. Phase 8-C는 시작하지 않았습니다.

## Phase 8-C 개발 기록

Phase 8-C의 실제 범위와 미완료 경계는 [Phase 8-C 보고서](PHASE_8_C_REPORT.md)에 기록했습니다. BlogPilot/PublicHub/Immich Adapter와 알림 secret-file 지원, durable replay 저장소 primitive를 추가했습니다. 운영 Docker 권한 경계 및 실행 가능한 운영 Executor는 충족하지 못해 기본 비활성 상태를 유지합니다.
