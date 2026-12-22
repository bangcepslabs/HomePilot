# HomePilot Phase 4 검증 보고서

## 기준 및 범위

- 기준 브랜치/커밋: `feature/phase-3-dashboard` / `e81b08e9e59dd171d710e20cc59db450a3fca8bb`
- 작업 브랜치: `feature/phase-4-virtual-office`
- 개발 API: `127.0.0.1:8094`
- 실제 FastAPI/SQLite 검사 환경은 별도 Compose 프로젝트 `homepilot-phase4-verification`으로 격리했습니다. Docker Collector는 `NOT_CONFIGURED`로 유지했습니다.
- 운영 Ubuntu, 기존 서비스, 기존 네트워크와 볼륨을 변경하지 않았습니다. Phase 2-1 Full Soak도 재실행하지 않았습니다.

## 구현 결과

- PixiJS `8.24.0`으로 2D 가상 사무실, 등록 서비스별 상태 캐릭터, 키보드/스크린리더용 서비스 상태 목록, 서비스 상세 및 최근 이벤트를 연결했습니다.
- 캐릭터 작업은 `/api/v1/characters/states` 응답에서만 가져옵니다. Health의 `STALE`은 별도로 나타내며 예전 `WORKING`을 현재 작업으로 유지하지 않습니다. 확인되지 않은 서비스 상태는 `UNKNOWN`으로 표시합니다.
- 서비스 ID에 따른 안정적인 역할 표시, 30 FPS 제한, reduced motion, 탭 숨김 및 canvas offscreen 시 일시 정지, canvas 실패 시 HTML 목록 유지를 구현했습니다. Docker 발견 항목은 동의 없이 등록하지 않으며 Collector 비활성 상태를 그대로 표시합니다.
- 기존 dashboard bundle에서 Pixi/Office canvas를 분리해 `/office` 진입 때만 lazy load 합니다. API 계약과 백엔드 코드는 변경하지 않았습니다.
- Vite 개발 proxy가 Origin을 loopback API origin으로 전달하도록 수정했습니다. 실제 로그인에서 backend same-origin 검사가 개발 서버의 5173 Origin을 거절하던 문제를 해결했고 backend 보안 검사는 완화하지 않았습니다.

## 실제 API 및 화면 확인

격리된 실제 FastAPI와 SQLite를 사용해 브라우저 로그인, HttpOnly/SameSite 세션 쿠키, 로그아웃 후 401, Origin 부재 요청 거부를 확인했습니다. 테스트 관리자 및 세션은 정리했고, 로그인 비밀값은 파일이나 로그에 남기지 않았습니다. 서비스 데이터는 이 테스트 전용 DB에 만든 합성 disabled 기록입니다. 운영 서비스 데이터가 아닙니다.

실제 API polling은 요구된 15분을 넘겨 **21.52분** 실행했습니다.

| 항목 | 실측 |
|---|---:|
| API 요청 / 실패 | 466 / 0 |
| API 평균 / p95 / 최대 | 28.09 / 39 / 3402 ms |
| HomePilot 컨테이너 CPU 평균 / p95 / 최대 | 2.26 / 13.84 / 37.15% |
| HomePilot 컨테이너 RAM 평균 / 최대 | 79,687,756 / 105,172,173 bytes (약 76.0 / 100.3 MiB) |
| SQLite DB 시작 / 종료 | 163,840 / 163,840 bytes |
| WAL 시작 / 종료 | 395,552 / 1,042,392 bytes |
| 기록된 host metrics 행 | 32 (초기 행 수를 기록하지 않아 증가 건수는 비교 불가) |
| 브라우저 JS heap 시작 / 마지막 | 86.4 / 50.4 MB |
| 컨테이너 restart count 시작 / 종료 | 0 / 0 |
| Collector | `NOT_CONFIGURED` |

API 최대 3402ms는 일반 polling 평균과 p95보다 큰 초기 화면/캡처 요청을 포함합니다. 측정 중 API 오류는 없었습니다. JS heap만 표본 측정했으며 브라우저 전체 RAM/CPU는 측정하지 않았습니다. DB 본체 크기는 그대로였고 WAL은 약 646,840 bytes 늘었습니다. 이는 Windows Docker Desktop 안의 격리 컨테이너 측정이지 Ubuntu 실제 호스트의 수치가 아닙니다.

초기 서비스 수 렌더 표본은 5/10/30개 기준 **628/222/314ms**였습니다. 별도 캡처 확인 실행에서는 **936/230/225ms**였습니다. 캐시 상태가 다른 개발 측정이므로 서로 합산하거나 고정 성능 보장값으로 해석하지 않습니다. 두 번째 실행에서 1920x1080, 1440x900, 390x844, 360x800의 light/dark 캡처를 만들었고 각 viewport에서 문서 가로 overflow가 없음을 확인했습니다. fixture 화면에서 상태 종류와 STALE 표기도 확인했으며 이는 실제 API 데이터와 구분되는 합성 fixture입니다.

PNG 경로(무시 규칙에 따라 로컬 증거이며 Git에는 포함하지 않음):

- `artifacts/verification/phase4/screenshots/office-realapi-1920x1080-light.png`
- `artifacts/verification/phase4/screenshots/office-realapi-1920x1080-dark.png`
- `artifacts/verification/phase4/screenshots/office-realapi-1440x900-light.png`
- `artifacts/verification/phase4/screenshots/office-realapi-1440x900-dark.png`
- `artifacts/verification/phase4/screenshots/office-realapi-390x844-light.png`
- `artifacts/verification/phase4/screenshots/office-realapi-390x844-dark.png`
- `artifacts/verification/phase4/screenshots/office-realapi-360x800-light.png`
- `artifacts/verification/phase4/screenshots/office-realapi-360x800-dark.png`
- 상세 실측 JSON/Markdown: `artifacts/verification/phase4/actual-api-polling.json`, `artifacts/verification/phase4/actual-api-polling.md`

## Frontend 빌드 및 검사

- `npm run typecheck`: 통과
- `npm run lint`: 통과
- `npm test`: 3개 파일, 9개 테스트 통과
- `npm run e2e`: 데스크톱/모바일 16개 테스트 통과
- `npm run build`: 통과
- `npm audit --audit-level=high`: 취약점 0건
- `docker compose --profile '*' config --quiet`: 통과

최종 production build 결과: main JS 360.19 kB (gzip 110.32 kB), CSS 36.14 kB (gzip 8.39 kB), 가상 사무실 renderer 동적 chunk 287.32 kB (gzip 89.60 kB). Phase 3 보고서 기록치와 비교하면 main JS는 +1.00 kB (+0.41 kB gzip), CSS는 +4.16 kB (+0.81 kB gzip)입니다. 가상 사무실 chunk는 초기 main bundle에 포함되지 않습니다. Vite 빌드 산출물의 초기 총합 수치는 chart chunk 포함 여부가 달라 단일 초기 다운로드 크기로 합산하지 않았습니다.

## Backend 및 보안 검증 한계

- 현재 Windows 기본 Python은 3.11.9이며 저장소 CI 고정 버전은 Python 3.13.18입니다. 로컬 `pytest` 수집은 `argon2` 및 `sqlalchemy` 등 의존성이 없는 상태라 테스트 실행 전 실패했습니다. 해당 환경에서 backend pytest 성공을 주장하지 않습니다. 같은 로컬 환경에서 Ruff 및 `pip-audit`도 실행하지 못했습니다. `python -m compileall -q backend tests alembic scripts`는 통과했습니다.
- `docker compose` runtime 이미지(`homepilot:phase4-verification-local`)는 로컬 빌드했습니다. 로컬 image listing 기준 약 151 MB이며 `homepilot:phase3`는 약 150 MB입니다. 이것은 Docker 로컬 image size 표기이며 압축 전송 크기와 다를 수 있습니다.
- Trivy `0.77.0`로 OS/라이브러리 HIGH,CRITICAL 스캔을 시도했으나 vulnerability DB 기록 도중 `no space left on device`로 종료했습니다. 따라서 취약점 수, DB revision 및 High/Critical 0건은 확인되지 않았습니다. 검사 예외나 기준 완화는 하지 않았습니다.
- 로컬 Gitleaks 및 Syft 실행 파일/이미지를 사용할 수 없어 현재 변경 파일 Gitleaks 결과와 CycloneDX SBOM을 확보하지 못했습니다. 이 환경에서 Git 이력 전체 탐지도 미검증입니다.
- push 전이라 GitHub Actions 결과가 없습니다. Phase 4 브랜치 workflow 필터는 설정 파일에서 확인했지만 실제 runner 성공으로 간주하지 않습니다.
- Playwright E2E에는 인증, API 오류/빈 상태 일부, Docker 비활성, fixture 기반 상태와 STALE, desktop/mobile 목록을 포함합니다. 실제 backend에서 세션 만료 시간 만료 자체, 모든 사용자 설정 조작, 임의 WebGL 실패 주입은 별도 확인하지 않았습니다. 일반 브라우저 renderer와 접근 가능한 HTML 상태 목록은 확인했습니다.

## 결론

Phase 4 프런트엔드 개발 범위의 실제 API 연결, 데스크톱/모바일 화면 및 기본 frontend 회귀 검사는 완료했습니다. Backend Python 테스트 환경과 최신 보안 검사 및 GitHub Actions가 미완료이므로 **Phase 4 전체 최종 검증은 미완료**입니다. Phase 5 진입 여부는 최신 backend/보안 CI 결과 확인 후 다시 판단해야 합니다.

현재 작업은 `feature/phase-4-virtual-office`의 로컬 변경입니다. push는 승인되지 않아 원격 브랜치에 전송하지 않았습니다. main, 이전 Phase 브랜치, 기존 운영 서비스 및 Ubuntu 서버는 변경하지 않았습니다.
