# HomePilot Phase 5 최종 검증 보고서

## 범위와 검증 대상

- 브랜치: `feature/phase-5-alerting`
- 요청된 구현 커밋: `3124dc7facb8aa27600e4e7fa9656ce7a510563d`, `edcf2759b46a5a8cfde7ae3b6e7681b6bae2f6a9`
- CI에서 확인한 SHA: `aac4f8a34428e8c309c63c0d846891ff3d8ebeb3`
- 기본 CI: [run 51006305562](https://github.com/bangcepslabs/HomePilot/actions/runs/51006305562)
- Docker 통합/보안: [run 51006305519](https://github.com/bangcepslabs/HomePilot/actions/runs/51006305519)
- 기존 900초 Soak 증거를 재사용했다. 15분 및 Phase 2-1의 90분 Soak은 재실행하지 않았다.

이 검증은 Windows 로컬 격리 환경과 GitHub-hosted Linux runner에서 수행했다. Ubuntu 운영 서버, 운영 서비스, 운영 Docker Collector 및 실제 Telegram/ntfy 전송에는 접근하지 않았다.

## GitHub Actions 및 보안 검사

두 workflow는 SHA `aac4f8a34428e8c309c63c0d846891ff3d8ebeb3`에서 성공했다.

- 기본 CI: backend pytest, compileall, Ruff, runtime/dev pip-audit, Compose 기본/test profile, runtime 이미지 build/Trivy, frontend typecheck, ESLint, Vitest, production build, fixture Playwright, npm audit 통과.
- Docker 통합/보안 CI: pytest/Ruff/Compose, 격리 Docker daemon 통합·부정·복구 테스트, Gitleaks, runtime/Collector tag Trivy, CycloneDX SBOM 생성 통과.
- `full-soak-once` job은 커밋 메시지에 일회 실행 표식이 없어서 건너뛰었다. 장시간 Soak은 재실행하지 않았다.
- Gitleaks 8.30.1은 checkout 스냅샷에서 약 1.29 MB, 1개 checkout commit을 검사해 `no leaks found`를 보고했다. checkout은 shallow 방식이므로 전체 Git 이력 검사로 해석하지 않는다. 과거 Phase 2 증거의 GPG_KEY 2건은 공식 Python 이미지의 공개 GPG fingerprint로 분류된 기존 탐지이며 현재 변경 검사와 구분한다. 이력 재작성 및 Gitleaks 예외는 없었다.
- runtime/dev pip-audit와 high 기준 npm audit 통과.
- Trivy v0.77.0 OS/library 검사에서 runtime 및 Collector tag 모두 `severity=HIGH,CRITICAL`, `exit-code=1` 조건으로 성공했다. 따라서 두 검사 모두 High 0, Critical 0이다. DB 다운로드 시작은 2026-12-22 08:03:56 UTC 로그에서 확인했다. DB revision은 로그/Artifact에서 확인하지 못해 미기록이다.
- 전체 이미지 SBOM은 `artifacts/verification/phase5/github-image-sbom/runtime.cdx.json` 및 `collector.cdx.json`에 보존했다. CycloneDX JSON 각각 979 components다. CI는 runtime 이미지를 빌드해 두 tag를 붙였으므로 두 SBOM은 별도 runtime/Collector 이미지 빌드가 아니라 동일 이미지에 대한 결과다. `runtime-python-sbom.json` 및 `dev-python-sbom.json`은 Python lock 의존성 SBOM으로 구분한다.
- 두 workflow의 Linux runner 사용 시간은 job 로그상 대략 8 runner-minutes다. 저장소 계정 무료 사용량과 실제 청구액은 조회할 수 없어 비용은 미확인이다. 추가 workflow 재실행은 하지 않았다.

## 전체 테스트 결과

CI에서 backend pytest, Ruff, compileall, frontend typecheck/ESLint/Vitest/Playwright fixture suite/production build, npm audit, runtime/dev pip-audit, Compose 검사, runtime 이미지 보안 검사와 격리 Docker 통합 검증이 모두 통과했다. 아래 실제 API 연결 브라우저 검증은 Windows 로컬에서 별도로 수행했다.

## 실제 브라우저와 FastAPI/SQLite E2E

`.venv-phase5` 격리 Python 환경에서 실제 FastAPI와 임시 SQLite를 `127.0.0.1:8094`에 실행했다. 임시 관리자 비밀번호는 프로세스 메모리에서 만들었고 파일/로그/증거에 기록하지 않았다. `MOCK` 수집 모드, 외부 알림 비활성화였다. 테스트가 끝난 뒤 서버와 임시 DB를 닫았다.

실제 백엔드 연결 Playwright suite: 데스크톱 1건, 모바일 1건 통과.

- 실제 관리자 로그인 및 세션 쿠키.
- 별도 무인증 HTTP context의 상세 API 401.
- 인증 쿠키를 포함한 다른 Origin 요청 403 (CSRF 차단).
- 실제 규칙 API에서 생성, 임계값 변경 및 비활성화, UI 표시 확인.
- Telegram 및 ntfy 설정을 외부 전송 없이 disabled로 생성하고 UI 표시 확인.
- API 응답에 Telegram secret이 없고 ntfy topic 원문이 노출되지 않음을 확인.
- 실제 API 로그아웃 뒤 로그인 화면으로 이동, `/auth/me` 및 보호 API 401.
- 실제 API 화면 PNG를 데스크톱/모바일로 저장했다.

화면 증거:

- `artifacts/verification/phase5/screenshots/live-alert-rules-desktop.png`
- `artifacts/verification/phase5/screenshots/live-alert-rules-mobile.png`
- `artifacts/verification/phase5/screenshots/live-notification-channels-desktop.png`
- `artifacts/verification/phase5/screenshots/live-notification-channels-mobile.png`
- 기존 fixture 화면: `artifacts/verification/phase5/alerts-desktop.png`, `alerts-mobile.png`

다음은 실제 브라우저 E2E에서 미검증이다: 세션 만료 시간 경과, 테스트 서비스의 실제 장애 생성/중복 억제/사용자 확인/복구/지속시간 전체, 장애 및 복구 알림 상태 흐름, 알림 읽음 상태 유지, 가상 사무실의 실제 incident 상세 연결, 실제 enabled 서비스 STALE 화면. backend의 `test_duration_deduplication_acknowledgement_and_recovery`, outbox recovery/secret 비저장, Telegram 429/Retry-After 및 loopback mock HTTP, ntfy exact allowlist, 폭주 제한 테스트는 기존 pytest/CI에서 통과했지만 브라우저 사건 흐름 자체를 대체하지 않는다.

## 알림 시스템 안전성 근거

- 사건 중복 억제, ack와 실제 복구 분리: backend 회귀 테스트 통과.
- 프로세스 재시작 시 in-flight outbox 복구: 단위 테스트 통과. 외부 전송 exactly-once를 보장하지 않는다.
- HTTP 429/Retry-After, 제한 재시도, 채널·전역 전송 제한: mock transport/queue 테스트 통과.
- Telegram secret 비저장 및 로그 비노출, ntfy allowlist와 loopback 거부: 테스트 통과.
- 외부 채널은 기본 비활성으로 유지했다. 실제 Telegram/ntfy 계정 및 외부 발송 성공 여부는 미검증이다.

## 기존 900초 Soak 결과 (재사용)

원본: `artifacts/verification/phase5/phase5-soak.json`, `phase5-soak.md`. Windows 로컬 격리 FastAPI/SQLite 및 합성 관측 데이터 결과다.

| 측정 | 결과 |
|---|---:|
| 실제 실행 | 900.0초 |
| API 요청 / 실패 | 1,800 / 0 (HTTP 200 1,800건) |
| API 평균 / p95 / p99 / 최대 | 5.891 / 9.894 / 21.291 / 40.561 ms |
| 규칙 평가 평균 / p95 / 최대 | 45.276 / 101.211 / 203.015 ms |
| 활성 중복 사건 그룹 / pending delivery | 0 / 0 |
| HostMetric / ServiceObservation | 180 / 2,725 |
| Incident / Notification / Delivery | 16 / 32 / 32 |
| SQLite DB before / after / 증가 | 4,096 / 917,504 / +913,408 bytes |
| SQLite WAL before / after / 증가 | 630,392 / 4,284,832 / +3,654,440 bytes |

CPU 최대 121.9%는 Windows 프로세스 CPU값이다. 다중 논리 코어 합산은 100%를 넘을 수 있다. 원본에서 최대 발생 시각/원인은 기록하지 않아 원인을 특정하지 않는다. 평균은 5.921%, p95는 8.6%이며 순간 최대만으로 성능 장애를 판정하지 않는다.

DB/WAL 크기는 Soak 전후 파일값이다. 마지막 값이 checkpoint 후인지, WAL 파일 공간이 checkpoint 뒤 재사용됐는지는 측정하지 않아 미확인이다. 코드의 WAL/busy timeout 구성 사실과 실제 checkpoint 측정은 구별한다. 사건/알림/전달 보존은 설정으로 관리하지만 이번 Soak에서 만료 삭제 시나리오를 별도로 실행하지 않았다.

## Docker 및 리소스 정리

Docker daemon 통합 검증은 격리된 GitHub-hosted Linux runner에서 실행됐다. 기존 로컬 Windows Docker 리소스는 사용하거나 변경하지 않았다. CI runner는 job 종료 후 폐기된다. 실제 API E2E는 Docker 리소스를 만들지 않았다. Phase 4 리소스, BlogPilot, PublicHub, Immich, MSSQL, 공유 캐시/볼륨/네트워크는 변경하지 않았다.

## 완료/미완료 및 Phase 6 평가

**완료:** 승인된 Phase 5 커밋과 CI 브랜치 필터 연결 push, 원격 동기화, 두 CI 성공, High/Critical 0, pip/npm audit 통과, CycloneDX 이미지 SBOM 생성/보존, 기존 900초 Soak 증거 보존, 실제 browser login/rule/disabled channel/CSRF/logout 검사, 운영 서비스 미접촉.

**미완료/미검증:** 실제 브라우저에서 incident 발생-중복-ack-복구-복구 알림 전체 흐름, 알림 읽음/상세 연결, session expiry, enabled 서비스 STALE 화면, 전체 Git 이력 Gitleaks, Trivy DB revision, 실제 청구액, 운영 Ubuntu/Collector/권한 경계 및 실제 외부 알림. Phase 2-1 90분 Full Soak도 이번에 실행하지 않았다.

Phase 5 CI 및 보안 검사는 통과했지만 요청된 브라우저 incident 흐름 전체는 부분 검증이다. Phase 6 진입은 전체 최종 결과를 검토할 사용자 판단에 둔다. 이 보고서는 Phase 6 시작을 승인하지 않으며 운영 배포, Collector 활성화 또는 외부 알림 허용 근거가 아니다.
