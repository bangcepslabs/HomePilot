# HomePilot Phase 4 최종 검증 보고서

## 기준, push 및 GitHub Actions

- 저장소/브랜치: `bangcepslabs/HomePilot` / `feature/phase-4-virtual-office`
- 검증 및 승인 push 대상: `eafc0a1325bde356e8695ebfe13e89c1d859f4fd`
- 원격 branch는 이번 승인으로 새로 생성했습니다. push 후 `HEAD`, upstream, `git ls-remote` SHA가 모두 `eafc0a1325bde356e8695ebfe13e89c1d859f4fd`로 일치했습니다.
- main 및 이전 Phase 브랜치는 변경하지 않았습니다.
- 기본 [CI run 50969022270](https://github.com/bangcepslabs/HomePilot/actions/runs/50969022270): 성공
- [Docker integration and security run 50969022393](https://github.com/bangcepslabs/HomePilot/actions/runs/50969022393): 성공. `security-audit`, `image-security`, `docker-integration` 모두 성공했습니다. `full-soak-once`는 해당 push가 Soak 1회 승인 trigger가 아니어서 skip됐으며 Phase 2-1의 90분 테스트는 재실행하지 않았습니다.
- 두 run 모두 위 SHA를 대상으로 실행됐습니다.

## 회귀 및 의존성 검사

- 최신 CI backend pytest: **48 passed**, warning 1건
- Ruff: 통과
- runtime `pip-audit`: 알려진 취약점 없음
- dev `pip-audit`: 알려진 취약점 없음
- Compose 기본 및 test profile 검사: 통과; Docker 통합 job에서는 모든 profile 검사 통과
- runtime 이미지 build: 통과
- 격리 Docker daemon 통합: 통과. Health/metrics projection, 실제 목록과 API 값 대조, stop 상태, failure/recovery, 삭제 및 재생성 식별자 확인을 포함했습니다.
- 기존 Phase 3 인증/API 테스트와 character state API는 backend 전체 테스트에서 회귀 통과했습니다. 별도 독립 API 계약 변경은 없었습니다.
- Windows 기본 Python 3.11.9로 실행한 로컬 pytest는 의존성 누락으로 collection에서 실패했습니다. 이후 기존 격리 `homepilot-test:phase3` 이미지(Python 3.13)에서 pytest **47 passed**, Ruff와 compileall을 통과했고, 최신 checkout 기준 최종 CI에서 pytest 48건/Ruff/pip-audit가 다시 통과했습니다. Phase 0/1의 Python 버전이나 runtime 의존성은 변경하지 않았습니다.
- Frontend typecheck, ESLint, Vitest **9 passed**, Playwright **16 passed**, production build, `npm audit --audit-level=high` 취약점 0건: 모두 통과

## Gitleaks 및 보안

CI의 현재 checkout Gitleaks 8.30.1 redacted 결과는 **0건**입니다. workflow checkout은 기본 shallow checkout이므로 이 결과를 전체 Git 이력 검사로 해석하지 않았습니다.

로컬 전체 이력은 공식 Windows release checksum을 검증한 Gitleaks **8.30.1**로 `--log-opts=--all` 검사했습니다. 29개 commit에서 이전 commit `38a76de9dabde930364abce6a812101c18c792da`의 `artifacts/verification/homepilot-phase2-trivy.json` 73행과 221행에서 `generic-api-key` 탐지 2건을 재현했습니다. 두 문자열 모두 Python 3.13 공식 이미지의 공개 서명 검증 fingerprint와 정확히 일치했고, 로컬 공식 Python 이미지의 `GPG_KEY` metadata와도 대조했습니다. Docker Library Python template는 이 fingerprint를 `GPG_KEY`로 설정해 CPython 소스 서명을 검증하는 용도를 명시합니다([공식 upstream template](https://github.com/docker-library/python/blob/master/Dockerfile-linux.template#L980-L1225)). 이 두 과거 탐지는 공개 빌드 metadata이며 HomePilot 인증정보가 아닙니다. 현재 checkout 결과와 과거 이력 결과는 분리해 기록했고 Gitleaks 예외, 검사 기준 완화, 이력 rewrite는 하지 않았습니다.

Trivy workflow는 v0.77.0으로 runtime 및 Collector 이미지를 OS/library, `HIGH,CRITICAL`, `exit-code: 1` 조건에서 검사해 모두 성공했습니다. 따라서 정책 대상 High/Critical 탐지는 **각 이미지 0건**입니다. Trivy DB는 검사 시각 2026-12-22 04:07–04:08 UTC에 `mirror.gcr.io/aquasec/trivy-db:2`에서 내려받았습니다. workflow log에는 immutable DB revision/digest가 별도 기록되지 않아 그 값은 미확인입니다. CycloneDX 1.7 SBOM 두 개가 생성됐고 각각 979개 component를 담았습니다.

Windows 디스크 G:에는 약 319.3 GB free가 있었고 `docker system df`는 images 58.21 GB, containers 13.68 GB, volumes 12.18 GB, build cache 27.87 GB를 표시했습니다. Docker engine의 실제 여유 용량은 CLI로 확인되지 않았습니다. 로컬 Trivy 시도는 `/work/trivy-cache/db/trivy.db` 쓰기에서 `no space left on device`로 종료됐습니다. 기존 서비스, 이미지, 볼륨, 네트워크, 빌드 캐시에는 정리 명령을 실행하지 않았습니다. GitHub-hosted runner에서 최신 이미지 Trivy 검사가 성공했으므로 별도 로컬 공간 정리는 하지 않았습니다.

## 실제 API 연결 및 21.52분 polling

별도 `homepilot-phase4-verification` Compose project의 실제 FastAPI/SQLite와 임시 테스트 관리자 계정으로 로그인, HttpOnly/SameSite 세션 cookie, logout 뒤 401, Origin 부재 요청 거부를 확인했습니다. 테스트 관리자는 확인 후 삭제했고 기존 Phase 임시 인증정보는 사용하지 않았습니다. 운영 Collector는 계속 `NOT_CONFIGURED`였습니다. polling 대상 서비스 record는 그 격리 DB의 합성 disabled fixture이며 운영 서비스가 아닙니다.

기존 실 API polling 증거를 보존했습니다. **21.52분, 요청 466건, 실패 0건**입니다. CPU 평균/p95/최대 2.26/13.84/37.15%, 컨테이너 RAM 평균/최대 약 76.0/100.3 MiB, DB 본체 163,840→163,840 bytes, WAL 395,552→1,042,392 bytes, 컨테이너 restart 0→0이었습니다. 브라우저 JS heap은 86.4→50.4 MB였습니다. 이 값은 Windows Docker Desktop 격리 환경 측정이며 Ubuntu host 수치가 아닙니다. 이 21.52분 실행은 실제 API 연결의 polling 결과이며 Phase 2-1 Full Soak을 대체하지 않습니다.

## 5/10/30 서비스 PixiJS renderer 검사

추가 5초 FPS 표본은 별도 합성 API fixture로 실행했습니다. Playwright Chromium이 `SwiftShader` software renderer임을 확인했으며 hardware GPU 결과로 해석하지 않습니다.

| fixture 서비스 수 | 평균 FPS 표본 | FPS에서 환산한 frame time | 최초 office 진입 | CDP main-thread task CPU* | JS heap 시작→종료 표본 | 예상 캐릭터 texture 수** |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 30 | 33.33 ms | 1,006 ms | 28.63% | 16.54→18.46 MB | 5 |
| 10 | 30 | 33.33 ms | 1,069 ms | 36.25% | 16.99→17.05 MB | 9 |
| 30 | 28 | 36.67 ms | 1,139 ms | 70.78% | 15.84→19.93 MB | 26 |

* CDP `TaskDuration` 5초 표본을 바탕으로 환산한 탭 main-thread busy 비율이며 전체 Chrome process CPU가 아닙니다. 브라우저 process 전체 CPU/RAM은 미측정입니다. FPS는 ticker가 1초 간격으로 반올림해 보고한 5개 표본의 평균이며 독립적인 frame-time profiler 측정이 아닙니다.

** OFFLINE에는 캐릭터를 만들지 않아 service state로 계산한 기대 수입니다. Pixi 내부 texture object 수는 직접 계측하지 않았습니다. JS heap 값은 각 run의 짧은 render 표본 전후 값이고 leak 판정용 장기 추세가 아닙니다. Software renderer의 30-service busy 비율과 간헐적 20 FPS 표본은 낮은 사양/GPU 환경에 대한 추가 검토 필요성을 보여 줍니다.

검증한 lifecycle 항목:

- `document.visibilityState=hidden`에 해당하는 상태 전환에서 ticker가 멈췄고, 다시 visible로 바꾸면 재개했습니다.
- UI `prefers-reduced-motion` 제어 활성화에서 ticker가 멈췄습니다.
- `/office`에서 벗어날 때 canvas DOM 수가 1→0이 됐습니다. `visibilitychange` 1개와 canvas pointer handler별 listener가 모두 add/remove 균형을 이뤘습니다.
- WebGL/WebGPU context 요청을 막았을 때 PixiJS가 CanvasRenderer로 렌더하고 접근 가능한 상태 목록이 남았습니다. 별도 주입한 renderer 초기화 실패도 HTML 목록 fallback을 표시했습니다.
- 실제 WebGL context-lost event 및 renderer 내부 texture release count는 직접 계측하지 않았습니다. offscreen pause는 구현되어 있으나 이 추가 matrix에서 별도 자동 계측하지 않았습니다.
- 저사양/GPU 모드 비교는 software SwiftShader 한 환경만 측정했습니다. 실제 GPU와 Windows 저사양 실물 기기 결과는 없습니다.

## 화면/영상 및 번들 크기

기존 실 API 데스크톱 1920×1080, 1440×900 및 모바일 390×844, 360×800 light/dark 캡처를 유지합니다. fixture에서는 all character states, enabled service의 STALE, 30-service 배치, WebGL-disabled CanvasRenderer 및 renderer error fallback 화면을 만들었습니다. 30-service fixture의 약 16초 WebM 녹화도 만들었습니다. artifacts는 민감정보 없이 `.gitignore` 대상 로컬 검증 자료이며 Git에 추가하지 않았습니다.

- 스크린샷과 영상: `artifacts/verification/phase4/screenshots/`, `artifacts/verification/phase4/video/office-30-services-animation.webm`
- 실 API polling 원본: `artifacts/verification/phase4/actual-api-polling.json` 및 `.md`
- fixture render 측정: `artifacts/verification/phase4/render-audit.json`
- redacted Gitleaks, SBOM, Docker integration 증거: `artifacts/verification/phase4/github-actions/`

Phase 3 기준과 비교한 production bundle은 다음과 같습니다.

| 산출물 | Phase 3 | Phase 4 | 차이 |
|---|---:|---:|---:|
| 초기 main JS | 359.19 kB / gzip 109.91 kB | 360.19 kB / gzip 110.32 kB | +1.00 / +0.41 kB |
| CSS | 31.98 kB / gzip 7.58 kB | 36.14 kB / gzip 8.39 kB | +4.16 / +0.81 kB |
| OfficeCanvas dynamic chunk | 없음 | 287.32 kB / gzip 89.60 kB | lazy route chunk |

추가 Pixi renderer 지원 chunk도 Vite가 분리해 office 진입 때 동적으로 가져옵니다. 초기 dashboard JS 안에 Pixi renderer가 들어가지 않음을 production build output에서 확인했습니다. 원본 게임 에셋/CND 요청은 없고 캐릭터와 가구 texture는 Canvas 코드로 만들어 메모리에서만 씁니다. 로컬 Docker runtime image listing은 Phase 3 약 150 MB, Phase 4 약 151 MB로 약 1 MB 증가했습니다.

## 비용, 제한 및 Phase 5 준비도

두 GitHub Actions run의 합산 job 시간은 약 8.9 runner-minutes입니다. 기존 Phase 3 문서의 Ubuntu 표준 runner 추정 단가 USD 0.006/min을 적용하면 증분 compute 추정은 약 **USD 0.06**입니다. 계정의 무료 사용량이나 실제 청구서는 조회하지 않았습니다. 사용자 설정과 결제는 변경하지 않았습니다. 제한 USD 0.30 안에서 실행됐습니다.

Phase 4의 기능 및 CI 검증은 완료했습니다. 실 API polling, frontend matrix, backend 회귀, 보안 CI, 현재 파일 및 전체 이력 Gitleaks를 구분해 증거를 확보했습니다. Renderer 내부 texture 수, 전체 브라우저 process 자원, context-lost 해제 이벤트, 실제 GPU와 저사양 실물 device 검증은 남아 있습니다. 따라서 Phase 5 개발 준비는 **가능**하지만 이 미측정 graphics 항목은 제품 배포 sign-off로 간주하지 않습니다. Phase 5는 별도 사용자 승인 전 시작하지 않습니다.

기존 운영 서비스/설정, 네트워크/볼륨, Docker daemon, Ubuntu 서버에는 접근하거나 변경하지 않았습니다. Collector 기본 비활성화를 유지했습니다. Phase 2-1 Full Soak은 재실행하지 않았습니다.

## 최신 SHA 최종 CI 확인 (2026-12-22)

검증 대상 `1822f33a2fc1c827beb2b26194d50affe07980fc`에서 실행한 두 workflow가 모두 성공했습니다.

- [기본 CI run 50972803732](https://github.com/bangcepslabs/HomePilot/actions/runs/50972803732): backend pytest 48 passed, Ruff, runtime/dev pip-audit, Compose 기본 및 test profile, runtime 이미지 빌드와 Trivy, frontend typecheck/ESLint/Vitest, production build, Playwright, npm audit 모두 성공.
- [Docker 통합 및 보안 run 50972803905](https://github.com/bangcepslabs/HomePilot/actions/runs/50972803905): Gitleaks 현재 checkout 0건, runtime/dev pip-audit, runtime/Collector 이미지 Trivy, CycloneDX SBOM 생성, Compose 전체 profile, 격리 daemon 통합/부정 테스트 모두 성공. 5/10/30 fixture 테스트에서 상태/metrics projection, stop/recovery/deletion/recreation, 후보 검색 검증이 통과했습니다. Full soak job은 이 push가 1회 soak 승인 trigger가 아니므로 실행되지 않았습니다.
- Trivy 두 이미지 모두 `HIGH,CRITICAL` 검사에서 성공했으며, 해당 기준에서 High/Critical 0건입니다. CycloneDX 1.7 SBOM은 runtime 및 Collector 각각 979 components를 포함합니다.
- 두 workflow의 run head SHA는 모두 위 `1822f33...`와 일치합니다. CI run 링크와 결과는 이 보고서 갱신 커밋보다 한 단계 앞선 검증 대상 SHA의 증거이며, 뒤따르는 보고서 전용 커밋에는 별도 CI가 실행됩니다.

저장소는 private로 확인했습니다. 현재 GitHub 공식 Linux 표준 runner 단가 USD 0.006/분을 적용하고 job별 분 단위 올림을 반영한 이번 검증 workflow 두 쌍의 예상 compute 비용은 누적 약 **USD 0.12**입니다. 계정의 포함 사용량 및 실제 청구 잔액은 확인할 수 없어 실제 청구액은 미확인입니다. 이 산정은 USD 0.30 상한 아래이며 결제 설정은 변경하지 않았습니다.
