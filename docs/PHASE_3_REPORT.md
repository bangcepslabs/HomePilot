# HomePilot Phase 3 구현 및 검증 보고서

## 범위와 기준

- 기준 브랜치: `feature/phase-2-1-docker-integration`
- 기준 커밋: `b44200dc6fae50a0e919aed66c09dd9f96737585`
- 작업 브랜치: `feature/phase-3-dashboard`
- 개발 바인딩: `127.0.0.1:8094` (Vite 개발 서버는 `127.0.0.1:5173`)
- Phase 4, Ubuntu 배포, 운영 Docker Collector 활성화와 컨테이너 제어는 범위에 포함하지 않았습니다.

## 구현 결과

- React/TypeScript 반응형 UI에 로그인, 종합 현황, 호스트, 서비스 목록 및 상세, Docker 발견 후보, 이벤트, 환경 설정 화면을 추가했습니다.
- 화면은 기존 same-origin API를 사용합니다. 상태 값과 수집 범위는 API 응답을 따르며 `null`, `UNKNOWN`, `STALE`, `NOT_CONFIGURED`, `UNAVAILABLE`을 임의의 정상 값이나 0으로 바꾸지 않습니다.
- 기본 polling 간격은 호스트 10초, 서비스와 Docker 15초, 이벤트 30초입니다. 브라우저 비활성 시 TanStack Query 기본 동작으로 백그라운드 polling을 줄입니다.
- Node.js 24.19.0 Alpine 이미지를 digest로 고정한 빌드 stage에서 정적 파일을 만들고, Node 런타임은 포함하지 않았습니다. 기존 Python 3.13.18 Alpine 베이스 digest를 유지했습니다.
- FastAPI가 SPA 정적 파일을 같은 origin에서 제공합니다. 운영 CSP와 보안 헤더, API 경로 우선 처리 및 정적 경로 안전성을 적용하고 회귀 테스트를 추가했습니다.
- 관리자 인증은 기존 HttpOnly 쿠키 흐름을 사용하며 인증 정보를 localStorage에 저장하지 않습니다. 실제 운영 계정으로 로그인하거나 Ubuntu 서버에 연결하지 않았습니다.
- Docker Collector는 기본 비활성화 상태를 유지했습니다. UI는 실제 컨테이너가 없을 때 가짜 행을 만들지 않습니다.
- 데스크톱 및 모바일 fixture 화면 캡처를 저장했습니다: `artifacts/verification/phase3/dashboard-desktop.png`, `dashboard-mobile.png`.

## 검증 결과

| 검사 | 실제 결과 |
| --- | --- |
| 백엔드 pytest | 격리된 Python 3.13.18 테스트 컨테이너에서 47 passed |
| Ruff | `backend`, `tests`, `alembic`, `scripts` 검사 통과 |
| Frontend 설치 및 정적 검사 | `npm ci`, typecheck, ESLint 통과 |
| Vitest 및 빌드 | 5 tests passed, Vite production build 성공 |
| Playwright 데스크톱/모바일 | 12 tests passed. API fixture를 사용하며 실제 계정이나 운영 서비스에 연결하지 않음 |
| npm audit | High 이상 취약점 0건 |
| pip-audit | runtime 및 dev lock 각각 `No known vulnerabilities found` |
| Docker/Compose | runtime 및 테스트 이미지 빌드 성공. 기본, `test`, `docker-collector` profile 설정 검사 통과 |
| 로컬 컨테이너 smoke | `/health`, `/ready`, `/`, `/host` 200; 미인증 `/api/v1/host/info` 401. 컨테이너는 검증 후 정지 |
| Docker runtime 설정 | `10001:10001`, read-only rootfs, capabilities 전체 제거, restart count 0; 8094는 loopback에만 게시 |
| 소스맵 | runtime 정적 자산에서 `.map` 파일을 찾지 못함 |
| Trivy | v0.77.0, OS 및 Python 라이브러리 High/Critical 0건. DB schema revision 2, DB 갱신 `2026-12-21T11:02:03Z`, 다운로드 `2026-12-21T12:28:15Z` |
| CycloneDX SBOM | Syft v1.58.0으로 runtime image SBOM 생성, 로컬 검증 파일 `artifacts/verification/phase3/runtime.cdx.json` |
| Gitleaks | 종료 코드 1, 기존 Phase 2 Trivy 증거 JSON에서 2건 탐지. 두 항목 모두 `GPG_KEY` 필드가 현재 digest 고정 Python 베이스 이미지의 공개 GPG 키 환경값과 일치함을 로컬 비교로 확인했습니다. 자격 증명은 아니지만 검사 결과는 통과로 표시하지 않았고 예외도 추가하지 않았습니다. |
| GitHub Actions | 아직 실행하지 않음. 브랜치를 push하지 않았으므로 기본 CI 및 Docker integration workflow 결과는 미확인 |

Trivy 결과 JSON과 SBOM, 브라우저 캡처는 로컬 검토 자료로 보관합니다. Gitleaks의 2건은 Phase 2 커밋 이력의 기존 증거 파일에 남아 있어, 현재 브랜치에서 `gitleaks detect` 전체 이력 검사는 계속 비정상 종료합니다. 이를 숨기거나 기준을 완화하지 않았습니다.

## 15분 polling 관측

별도 `npm run e2e:soak` 명령은 15.5분 걸렸고, 브라우저 실제 측정 구간은 900.328초(15분 0.3초)였습니다. 테스트 fixture가 API 응답을 제공했으며 운영 API, 관리자 계정, 데이터베이스, 실제 Collector는 사용하지 않았습니다.

| 항목 | 결과 |
| --- | ---: |
| API fixture 요청 | 258건, 실패 0건 |
| 평균 / p95 / 최대 응답 시간 | 4.2 / 7 / 63 ms |
| host current 요청 | 90건 (10초 기본 polling과 일치) |
| dashboard summary / system status | 각각 60건 |
| 브라우저 JS heap | 시작 10.50 MB, 최대 10.78 MB, 종료 9.96 MB |
| Playwright 프로세스 RSS | 시작 127.2 MB, 종료 238.9 MB |
| Playwright 프로세스 CPU 시간 | user 18.812초, system 32.172초 |
| fixture 수집 오류 | 0건 |

이 수치는 브라우저와 fixture 요청의 관측값입니다. 실제 백엔드 CPU/RAM, SQLite/WAL 증가량, 운영 Collector 성능으로 해석할 수 없습니다. 원자료는 `artifacts/verification/phase3/polling-soak.json`과 `.md`에 저장했습니다.

## 미검증 및 잔여 위험

- GitHub Actions 결과는 push 전이라 확보하지 않았습니다. push 후 Gitleaks 전체 이력 검사에서 기존 2건이 다시 보고될 수 있습니다.
- 실제 관리자 계정으로 로그인하여 전체 화면이 실제 백엔드 데이터와 연결되는 검증은 하지 않았습니다. E2E 및 15분 polling은 fixture 기반입니다.
- Ubuntu CLI 호스트 관측, HTTPS reverse proxy, 운영 세션 cookie 설정, 실제 Docker daemon 권한 경계는 미검증입니다. 운영 Collector는 비활성 상태를 유지합니다.
- 15분 검증은 브라우저 fixture 안정성 확인이며 실제 서비스 5/10/30개 장시간 부하 테스트를 대체하지 않습니다.
- runtime 이미지 크기는 Docker daemon 기준 35,129,005 bytes입니다. 이 수치는 로컬 빌드 결과이며 배포 서버 이미지 크기나 성능 보증이 아닙니다.

## 파일과 Git 상태

Phase 3 UI, API 정적 제공, 보안 헤더 테스트, CI branch filter, 개발 및 설계 문서를 갱신했습니다. 상세 파일은 커밋 전 Git 상태와 최종 커밋에서 확인할 수 있습니다.

작업 브랜치는 `feature/phase-3-dashboard`입니다. 로컬 커밋은 사용자 승인 범위에 따라 진행하고, 원격 push는 별도 승인 전까지 하지 않습니다. Phase 4는 시작하지 않았습니다.
