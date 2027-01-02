# HomePilot 자율 개발 진행 기록

## 현재 기준

- 브랜치: `feature/phase-8-deployment`
- 작업 시작 HEAD: `031515d7c5979c3d06b93a8cdef84b5280fe75a4`
- 운영 포트: `8094`; 격리 UI Demo 포트: `8095`
- Ubuntu 운영 설치 경로 후보: `/opt/HomePilot`
- 운영 서버와 실제 서비스에는 연결하지 않는다.

## 완료된 기존 검증 증거

- Phase 8 UI 변경의 backend 170개 테스트, Ruff, compileall, frontend typecheck/ESLint/Vitest 10개/production build 및 npm audit 결과는 기존 기록을 재사용한다.
- 기존 Playwright 24개 통과, 계정이 필요한 2개 항목 건너뜀 결과는 새 실제 API 통합 검증으로 간주하지 않는다.
- PixiJS 측정은 SwiftShader software rendering 결과다. 물리 GPU, 브라우저 프로세스 CPU/RAM 및 일부 renderer 해제 지표는 미측정이다.
- 실제 FastAPI/SQLite recovery browser harness를 Linux workflow에 연결했다. 신규 Linux workflow 결과는 아직 확보되지 않았다.

## 이번 작업에서 확인한 사항

- Gitleaks 8.30.1 전체 이력에서 4건이 탐지됐다. Trivy 증거의 공개 Python 이미지 GPG 메타데이터 2건, 과거 테스트 fixture와 문서 SHA 2건이다. 탐지 값은 이 문서에 복사하지 않는다.
- 현재 소스의 테스트 fixture literal과 공개 SHA 문자열을 각각 간접 참조 및 문구로 바꾸었다. 과거 Git 이력과 기존 Trivy 증거 파일은 재작성하거나 삭제하지 않았다.
- 전체 저장소를 `--no-git`로 훑은 별도 실행은 `node_modules` 등 생성 의존 파일까지 들어가 427건을 냈으므로 유효한 checkout scan으로 취급하지 않는다. 최종 추적 파일 검사는 git archive snapshot으로 다시 수행한다.
- Linux integration job은 manual, automatic, circuit 시나리오를 격리 FastAPI/SQLite, loopback fixture와 TEST executor로 실행하도록 구성했다. 결과 artifact에는 인증정보를 포함하지 않도록 harness를 구성했다.
- 격리 Python 3.13 컨테이너에서 전체 backend `pytest` 170개 통과, Ruff와 compileall 통과. Pytest는 read-only checkout을 유지하고 Phase 6 증거 출력만 별도 쓰기 가능한 경로로 overlay했다.
- Frontend typecheck, ESLint, Vitest 10개 및 production build 통과. 로컬 빌드에서 Pixi 가상 사무실 chunk는 293.11 kB (gzip 92.08 kB), 초기 JS chunk는 373.66 kB (gzip 114.05 kB)였다. 이는 현재 변경의 전후 비교가 아니며 이전 Phase 3 비교값으로 해석하지 않는다.
- 현재 추적 파일과 신규 문서/스크립트를 모은 checkout snapshot에서 Gitleaks 8.30.1 탐지 0건이다. 이력 전체 검사는 과거 기록과 분리해 보고한다.
- Windows 호스트의 Python 3.11.9에는 `argon2`가 없어 integration harness를 시작할 수 없었다. 이는 기능 실패 판정이 아니며 Linux CI job 결과가 필요하다. Windows 실행 정책으로 `npm` PowerShell shim도 차단됐으나 `npm.cmd`를 사용한 검사는 모두 통과했다.
- 첫 Linux workflow에서 manual E2E는 실제 API 기반으로 통과하고 JSON/화면 Artifact를 만들었으나, 이어진 시나리오가 같은 API port를 즉시 재사용하면서 `Address already in use`로 종료됐다. 시나리오별 독립 포트를 사용하도록 수정했다.
- 같은 CI 실행의 ShellCheck는 기존 `deployment_lifecycle.sh`에서 `BASH_SOURCE` 배열을 인덱스 없이 확장한 경고와 common.sh 탐색 경로 설정 부족을 찾았다. 경고를 억제하지 않고 소스 인덱스와 include path를 수정하며, unused preflight 변수도 제거했다.
- isolated lifecycle의 추가 진단은 Pydantic Settings가 `HOMEPILOT_ALLOWED_HOSTS` CSV와 빈 `HOMEPILOT_TRUSTED_PROXY_IPS`를 JSON으로 해석하다 실패하는 것을 보였다. 둘을 JSON array로 바꿨고 `.env.production.example`을 직접 읽는 Pydantic test에서 허용 host 2개와 proxy IP 빈 목록을 확인했다. 같은 CI run은 수정 전 값이라 새 SHA 검증이 필요하다.
- ShellCheck의 남은 경고는 `common.sh`가 sourced scripts에 제공하는 `HP_STATE_DIR`였다. shellcheck가 외부 사용을 인식하도록 export했다.
- 새 integration browser job도 Vite proxy가 API port override를 따르지 않는 것을 확인했다. `HOMEPILOT_API_PROXY_TARGET`을 proxy 설정에 연결하고 각 시나리오의 포트를 독립시켰다.

## 미완료 및 차단 항목

- YAML parse, 전체 로컬 회귀 및 tracked checkout Gitleaks는 완료했다. GitHub-hosted workflow의 최신 SHA 실행은 push 후 확인해야 한다.
- Docker 이미지 Trivy 및 CycloneDX와 최신 CI는 최종 커밋을 기준으로 실행한 결과가 아직 없다.
- Linux runner workflow가 통과하기 전 실제 통합 데모 검증 완료로 표시하지 않는다.
- Docker daemon 권한 경계, 운영 Executor, Ubuntu 배포, 외부 서비스/AI/알림 연동은 실제 운영 검증 및 별도 안전 경계가 필요한 상태다.
- 90분 soak은 기존 증거가 같은 구성과 측정 범위를 입증하는지 확인하기 전에는 재실행하거나 완료로 표시하지 않는다.

## 운영 보호

Demo Compose project `homepilot-ui-demo`는 `127.0.0.1:8095`에서 실행 중이고 `/ready`가 ready를 반환했다. 이번 작업에서 생성하지 않은 Docker 리소스는 정리하지 않는다. 운영 서비스, Docker daemon 설정, 기존 인증정보에는 접근하지 않는다.

## 2026-12-29 Phase 8 Linux 사전 검증 종료

- 최신 검증 커밋은 `fc418e86683cc6d34ba38062f2fcbabf344552c9`이며 로컬과 `origin/feature/phase-8-deployment`가 일치한다.
- [기본 CI](https://github.com/bangcepslabs/HomePilot/actions/runs/52538688189), [Docker 통합 및 보안](https://github.com/bangcepslabs/HomePilot/actions/runs/52538688217), [Linux 배포 검증](https://github.com/bangcepslabs/HomePilot/actions/runs/52538688435)이 모두 성공했다.
- Linux workflow에서 Bash syntax, ShellCheck, Host Agent/권한 경계 테스트, Compose profile, 포트 사전 점검, isolated deploy/update/online backup/restore/rollback, 실제 FastAPI/SQLite 브라우저 시나리오가 성공했다. 복원 테스트는 active DB를 건드리지 않고 별도 파일로 복원했다.
- Docker 보안 workflow에서 runtime/dev `pip-audit`, Gitleaks, runtime/Collector OS 및 library Trivy, CycloneDX 이미지 SBOM, pytest/Ruff/Compose 및 Docker daemon 격리 통합 검증이 성공했다. Trivy는 `HIGH,CRITICAL`, `exit-code=1` 조건으로 실행되었으며 두 이미지 모두 해당 취약점으로 실패하지 않았다. Gitleaks 결과는 workflow checkout 범위의 결과이며 전체 이력 검증과 구분한다.
- 복원 실패 원인은 runner 소유 `0600` 백업을 다른 UID의 비루트 컨테이너가 bind mount로 읽을 수 없었던 점이다. stdin으로 전달해 컨테이너 내부에서 권한을 유지하고, 복원 검증 후 unique destination에 기록하도록 수정했다. 사전 점검은 설정 포트를 Docker 소유권 검사보다 먼저 읽도록 수정했다.
- Full Soak은 push workflow에서 실행되지 않았고 90분 검증으로 간주하지 않는다.
- Ubuntu 실서버, TLS/reverse proxy, 실제 Host Agent 및 daemon 권한 경계, 실제 외부 adapter/알림/AI 연동, 운영 안정성은 검증하지 않았다. 운영 배포는 수행하지 않았다.

## 2026-12-30 전체 Goal 지속 작업

이 절의 상태는 이전 절에 남아 있는 “Linux workflow 미확인” 문구를 대체한다.

- 기준 브랜치 `feature/phase-8-deployment`, 시작 SHA `295cb012ac81e5149921fe0e38e6ec36c1bc8c01`, 원격과 동일하고 시작 시 작업 트리는 clean이었다.
- 기존 Linux 배포 사전 검증과 기본/Docker 보안 CI 결과는 변경 없이 재사용한다. CI 링크는 [기본 CI](https://github.com/bangcepslabs/HomePilot/actions/runs/52539910621), [Docker 통합 및 보안](https://github.com/bangcepslabs/HomePilot/actions/runs/52539910684), [Linux 배포 검증](https://github.com/bangcepslabs/HomePilot/actions/runs/52539910685)이다.
- 제품 감사에서 Docker Collector가 daemon socket을 직접 읽고, Recovery transport와 OS 수준 AI sandbox는 운영 연결점이 없으며, service dependency 관계 모델도 없음을 다시 확인했다. 이 경계는 운영 기본 비활성으로 유지한다.
- `deploy/compose.demo.yaml`의 `demo-bridge`를 `internal: true`로 바꾸고 Linux workflow에 설정 검증을 추가했다. 로컬 `docker compose config --format json` 검사에서 internal network, `127.0.0.1` 포트 바인딩, executor disabled 설정이 확인됐다. workflow 결과는 이 변경이 포함된 커밋의 실행 후 기록한다.
- 기존 `homepilot-ui-demo-app-1`은 이 작업 시작 전에 실행 중이었고, 기존 네트워크는 `Internal=false`였다. 컨테이너나 네트워크를 재생성하지 않았으므로 새 egress 제한은 아직 실행 중인 기존 demo에 적용되지 않았다. 격리 Compose 설정과 기존 실행 리소스의 상태를 혼동하지 않는다.
- `/demo/office` 실제 브라우저 baseline을 30개 MOCK 서비스로 데스크톱/모바일, light/dark 네 가지 PNG로 저장했다. 30개 배치와 설정 패널은 보이나 캐릭터는 반복된 기본 도형이며 자유 이동/공간 상호작용은 확인되지 않았다. 모바일은 30개 배치가 축소되어 긴 세로 스크롤을 요구한다. 이 증거는 `artifacts/verification/autonomous/office-baseline/`에 로컬 보존하며 Git에는 넣지 않는다.
- 아직 미완료인 제품 작업에는 Docker daemon 권한 경계, 운영 Executor transport/독립 allowlist/replay 실제 실행 경로, AI OS 격리, 서비스 의존 관계, 캐릭터별 자산과 이동 애니메이션, 사용자 배치 저장·복원, Phase 9 장기 자동화가 포함된다. 구현 및 검증 가능한 범위와 운영 환경 의존 작업을 구분해 계속 진행한다.
- 90분 Full Soak은 아직 실행하지 않았다. Trivy DB revision과 전체 Git 이력 Gitleaks는 미확인이다. Phase 8 운영 배포, 외부 서비스/AI/알림, 실제 Docker 제어도 수행하지 않았다.
- 후속으로 새 원본 픽셀 캐릭터 atlas를 추가했다. 6개 외형을 대기·작업·주의 포즈에 연결했고 사용자 설정에서 외형을 고를 수 있다. 정적인 방과 가구는 Pixi cache-as-texture를 사용한다. 실제 브라우저에서 캐릭터 렌더링과 설정 패널을 확인했고 JS console/page error는 없었다. `artifacts/verification/autonomous/office-v2/desktop-30-cached.png`, `mobile-30-cached.png` 및 performance JSON은 로컬 증거다.
- 동일 headless Chromium SwiftShader 조건(1440×1000, DPR 1, 30 FPS cap, 2초 warm-up 뒤 8×1초 샘플)에서 5/10/30 서비스의 측정 frame mean은 각각 34.02/34.03/35.03ms였다. 10개 구간의 ticker 평균은 28.75 FPS였으며 5/30개는 반올림 ticker 표시에 영향을 받아 약 29 FPS의 frame mean과 함께 해석한다. 이는 GPU 측정이 아니며, 과거 “약 20 FPS” 기록은 같은 샘플링 방법이 아니므로 개선률을 직접 주장하지 않는다. 브라우저 프로세스 CPU/RAM과 JS heap은 아직 미측정이다.
- 새 atlas를 추가한 production build에서 기본 JS entry는 373.66 kB (gzip 114.06 kB), Pixi `OfficeCanvas` lazy chunk는 318.37 kB (gzip 100.35 kB), PNG atlas는 1,270.91 kB였다. 사무실 lazy 경로 외의 초기 화면에 atlas가 포함되지 않는 것을 build output으로 확인했다.
- 604e763 초기 Linux run `52649340115`에서 deployment-scripts의 Compose isolation assertion은 통과했다. 새 demo egress job은 image build와 Compose health 대기까지 성공했으나, host에서 `127.0.0.1:8095` readiness를 확인하는 테스트 코드가 실패했다. 테스트를 app container 내부 readiness 호출로 바꾸고 host port는 구성 JSON에서만 확인하며, container 내부 외부 TCP 차단은 별도 검사한다. 수정 SHA의 재실행 전까지 egress 실증은 미완료다.

## 2026-12-30 최신 egress 및 기본 CI 증거

- 커밋 `0df74dfcb018a9e943558ccdfe6d97f6c0dafe6c` 기준 [기본 CI](https://github.com/bangcepslabs/HomePilot/actions/runs/52649746719), [Docker 통합 및 보안](https://github.com/bangcepslabs/HomePilot/actions/runs/52649746711), [Linux 배포 검증](https://github.com/bangcepslabs/HomePilot/actions/runs/52649746744)이 모두 성공했다.
- Linux workflow의 demo network egress job은 새 project를 만들고 runtime image를 빌드한 뒤 container readiness를 확인했다. 내부 컨테이너에서 `1.1.1.1:443` TCP 연결을 시도했으며 `connect_ex=101`로 실패해 외부 egress가 차단됨을 확인했다. Compose 설정의 localhost-only publish도 검사했다. 이 테스트가 만든 project/volume/network는 job trap에서 정리했다.
- 같은 SHA에서 브라우저 integration demo, deployment lifecycle, backend/frontend job과 security audit/image security/docker integration이 성공했다. Full Soak job은 push 실행에서 skip되었다.
- Gitleaks checkout 검사, runtime/dev pip-audit, runtime/Collector Trivy HIGH/CRITICAL 검사와 CycloneDX SBOM 단계는 workflow에서 성공했다. Gitleaks 전체 Git history와 Trivy DB revision은 별도 증거가 아니다.

## 2026-12-30 원본 사무실 배경 적용

- 원본 character atlas에 더해 낮/밤 사무실 panorama 두 개를 추가했다. control room, meeting room, server room을 이미지로 표현하고 30개 서비스 좌석은 기존 상태 연동 canvas가 계속 그린다. 밤 선택은 별도 원본 야간 배경을 사용한다.
- 실제 browser 30-service MOCK 화면을 desktop/mobile, day/night로 캡처했다: `artifacts/verification/autonomous/office-v2/desktop-day-30.png`, `desktop-night-30.png`, `mobile-day-30.png`, `mobile-night-30.png`. Vite smoke에서 canvas ready, console/page errors 0건을 확인했다.
- headless Chromium SwiftShader 동일 조건에서 5/10/30개 서비스 측정 frame mean은 34.05/33.98/34.05ms, 10개 ticker FPS 평균은 28.75였다. 최대 frame samples은 100/50.1/83.4ms로 나타났으며 샘플 기반 worst sample이지 지속 p95가 아니다. GPU 실측, 브라우저 process CPU/RAM/heap 및 장기 안정성은 미측정이다. 예전 약 20 FPS 스냅샷과 측정법이 달라 전후 개선율을 확정하지 않는다.
- 새 build에서 entry JS는 373.66 kB (gzip 114.06 kB), `OfficeCanvas` chunk는 316.28 kB (gzip 99.45 kB), character PNG는 1,270.91 kB, day/night backdrop은 2,058.28/1,887.20 kB다. 배경 PNG는 캔버스가 mount될 때 theme에 맞춰 CSS 배경으로만 요청된다. 이는 dashboard 초기 entry에서 분리되어 있지만 가상 사무실 진입 시 asset 다운로드가 크므로 압축/해상도 축소를 후속 최적화로 남긴다.


## 2026-12-30 Phase 9 ?? ?? ?? ??

- SQLite online backup ? integrity ??? ???? ?? ??? ???? `scheduled-backup.sh`? ????.
- systemd oneshot/timer ???? ?? 03:30, Persistent ??, 30? randomized delay? ????. unit? ?? ?? ?? ????? ???. Docker socket? ???? root unit? daemon ?? ?? ??? ?? ?? ? ?? ???? ?????.
- `backup-retention.sh`? ??? timestamp ???? ?? ?? ??? ???? ?? ?? dry-run??. ?? ??? ????? ???? systemd ?? ??? `--apply`? ????. ?? ???? ??? ?? 1? ??, ? ?? ??, symlink ??, invalid retention ??? ????? ????.
- Linux workflow? ShellCheck ? retention ??? test? ????. ??/CI ??? ?? commit?? ?? ? ????.

- `update-candidate.sh`? ?? ?? digest? ?? digest-pinned registry ??? manifest read? ???? pull/deploy? ???? ???. Linux mock Docker test? immutable digest, no-change ? ??/?? ?? ??? ????.


## 2026-12-30 ?? ?? ? ??? ??

- ?? ??? scene image ?? commit `d68412d86352e60990f74a363f425d3c180281df`?? ?? CI `52651311327`, Docker integration/security `52651311310`, Linux deployment `52651311265`? ?? ????. Linux egress ??? ?? demo network?? ?? TCP ?? ??? ????.
- Phase 9 ?? ?? commit `5b5012296b5b19c68453663144c0f10a8598ad0d`? ? Linux run `52651956410`? ? shell ??? Git mode `100644`?? `Permission denied`? ????. `daccc35b2575fa4cd56f4117ba2f6385ee34327f`?? ?? ? shell script? executable mode? `100755`? ???? Linux deployment `52652410387` ? ?? CI `52652410428`? ????. ?? SHA? Docker integration/security `52652410401`? ?? ????.
- ???? ?? helper? ???? ??? ?? ?? SHA `24df09fd2954ad2862278461b1d65e6ce935d857`?? ?? CI `52652694062`, Docker integration/security `52652693998`, Linux deployment `52652694160`? ?? ????. Linux deployment job?? ShellCheck, ?? ?? ?? ???, immutable update-candidate no-change ??, egress, lifecycle ? ?? API browser demo? ????.
- ?? SHA? workflow checkout ?? Gitleaks, runtime/dev pip-audit, runtime/Collector Trivy OS ? library scan, CycloneDX SBOM ??, Docker daemon ?? ???? ????. Trivy DB revision? ???? ?? ???? ???. Gitleaks? checkout ?? ???? ?? Git ?? ??? ???.
- push event??? `full-soak-once`? skip??. Phase 2-1 90? soak?? ? ??? soak? ??? ??? ?? ???.
- ?? ?? timer? template? ???? ?? Ubuntu? ????? ????? ???. systemd/Docker ??, ??? ? timer, ?? ?? ?? ?????? Ubuntu ?? ? ?? ???? ???. root service? Docker daemon ??? ?? ???? ???? ???.
- ?? ??? ????. ?? ?? Docker ?? ??, Executor transport ? OS AI sandbox, Ubuntu ?? ??, ?? ??? ?? ??/?? ????, browser CPU/RAM/heap ? ?? GPU ??? ???.

- SQLite ?? ??? page/free-list/WAL autocheckpoint ?? ??? PASSIVE checkpoint? ????. TRUNCATE/VACUUM ??? ??, runner mock ??? DB status/checkpoint SQL ??? ????.


## 2026-12-30 Phase 9 ?? ?? ?? ??

- ?? SHA `25d549b8e6089106836f04b24cb77bb5f11a7be8`?? ?? CI `52654213095`, Linux deployment `52654213097`, Docker integration/security `52654213196`? ?? ????.
- ?? CI? backend pytest/Ruff/compileall ? pip-audit, frontend typecheck/ESLint/Vitest/Playwright/npm audit/build? runtime ??? ??? ??? ????. Docker workflow? Gitleaks checkout scan, runtime/dev pip-audit, runtime/Collector Trivy OS/library scan, CycloneDX SBOM ? daemon ??? ????. Trivy DB revision? ?? ?? ??? ??? ???? ???.
- Linux job?? backup retention, update-candidate ? DB maintenance ??? ????. systemd timer template? static source?? ????? ?? Ubuntu systemd unit ???timer activation? ???? ???.
- `full-soak-once`? push-triggered workflow?? skip??. ??? ??/?? ?? ?? ??? ?? ??? ???.
- ?? local HEAD? `origin/feature/phase-8-deployment`? push ?? ????, ?? ??? clean??.
- ??: Ubuntu ?? ??, ?? ???/credentials ??, Docker daemon ?? ??, Executor transport/OS AI sandbox, ?? ??? ?????? ??, ? GPU ? browser CPU/RAM/heap ??, ?? Git ?? Gitleaks, Trivy DB revision, 90? Full Soak.

## 2026-12-30 서비스 의존 관계 개발

- 영속 서비스 의존 그래프와 관리자 API를 구현했다. 자기 참조, 중복/미존재 ID 및 순환 그래프는 거부한다.
- 서비스 상세 UI에서 선행 관계와 HEALTHY/UNKNOWN/STALE 등 관측 상태를 확인하고 저장할 수 있다.
- 복구 정책은 기존 수동 dependency 확인을 계속 요구하며, 추가로 전이적 선행 서비스가 미관측·비활성·오래됨·비정상/불신 품질이면 자동 작업 생성을 차단한다.
- 서비스 모니터링 및 복구 자동화 테스트 26개, 격리 SQLite 최신 migration 적용, Ruff, frontend typecheck/ESLint/Vitest 11개/production build가 성공했다. 코드 변경은 아직 원격 CI에서 확인하지 않았다.
- 다음 구현 초점: TEST 전용 Recovery transport에 별도 allowlist와 영속 replay claim을 실제 요청 경로에 결합하고, OS 격리 부재 시 AI runner 실행을 닫힌 상태로 유지한다. Docker daemon 권한 경계와 운영 Executor는 여전히 보류다.

## 2026-12-30 TEST Recovery transport와 실행 직전 재검증

- `LoopbackFixtureExecutor`가 실제 127.0.0.1 HTTP endpoint에 HMAC 서명 envelope를 보낸다. endpoint는 fixed path/POST, loopback peer, 4 KiB body 제한, 60초 envelope window, 독립 JSON allowlist, target fingerprint와 durable SQLite replay claim을 확인한다.
- 요청 UUID는 ActionRequest ID에서 결정적으로 생성돼 동일 작업의 재전송을 replay store가 거부한다. replay DB는 HomePilot DB와 별도 파일이며 fixture allowlist도 별도 파일이다.
- ActionRequest에 승인 시점 dependency graph fingerprint를 저장했다. Worker는 호출 직전에 서비스 target, dependency graph fingerprint, 전이적 선행 서비스의 최신 상태/품질을 재검증한다. 관계 변경은 `DEPENDENCY_CONTEXT_CHANGED`, 미관측·비활성·STALE·비정상 dependency는 `DEPENDENCY_NOT_READY`로 실행 전에 차단된다.
- 실행 endpoint는 현재 TEST fixture callback만 받으며 production Compose에는 listener, allowlist, replay volume, Docker 제어 구현을 추가하지 않았다. HMAC key를 보유한 HomePilot controller가 승인 검증 후 요청을 서명하는 trust boundary를 문서화했다. 이는 운영 daemon 권한 경계 승인과 다르다.
- 이전 SHA `8983f80f7bd61b668166935c01b57bc311ee9842`의 Basic CI, Docker/security, Linux workflow는 모두 성공(run `52662201053`, `52662201111`, `52662200979`). 이번 transport 수정은 별도 커밋/CI 대상이다.
- 실제 TEST transport를 사용하는 Recovery Worker, 자동 복구, 재시작 후 불확실 결과, 실행 직전 dependency 차단 및 실제 FastAPI/SQLite 복구 E2E를 새 endpoint에 연결했다. wire-level 테스트에서 정상 POST 1회, replay 거부, 허용 외 method/path 거부를 확인했다.
- 최종 로컬 회귀 검증: backend pytest 176개 통과, Ruff 전체 통과, backend compileall 통과. 테스트는 저장소 `.venv`에서 실행했다. 검증 증거 JSON의 테스트 실행 ID만 갱신되었다.
- 다음 초점은 AI Runner OS sandbox와 Docker Gateway 경계의 기존 구현 검토다. OS 격리가 검증되지 않은 실제 AI 실행과 daemon 권한 경계가 필요한 Docker 제어는 계속 비활성으로 둔다.

## 2026-12-30 Docker Gateway 권한 경계 분리

- Docker Collector의 직접 Socket 접근을 별도 Gateway 프로세스로 분리했다. API와 Collector에는 Socket mount가 없으며 Gateway는 opt-in Compose profile에서만 시작한다.
- Gateway는 고정 bearer token, GET 전용, 정확한 Docker API path/query allowlist, encoding 및 path traversal 차단, request body와 protocol upgrade 거부, 8개 동시 요청 제한, 5초 daemon timeout, 8 MiB 응답 한도를 적용한다. Docker inspect/stats 응답은 allowlist DTO로 다시 만들어 민감한 원본 응답이 Collector에 전달되지 않게 했다. Gateway host port는 publish하지 않는다.
- Gateway와 Collector 테스트 26개, 전체 backend pytest 194개, Ruff, compileall, Compose profile 설정 검증을 통과했다. Windows Docker daemon을 통한 통합 실행은 하지 않고, isolated Linux workflow가 실제 daemon 경로를 검증하도록 갱신했다.
- 이 구조는 Collector와 Socket 보유 프로세스를 나누는 경계다. Gateway 침해 시 daemon-wide 권한이 남으므로 운영 profile은 계속 비활성이다. daemon Authorization Plugin 등 daemon-level enforcement는 미완료다.
- Gateway 구현 커밋 `ea4e78af8a15b5454d410c842a30c82d743cd7bf`는 기본 CI `52668488021`, Linux deployment `52668487941`, Docker integration/security `52668487949` 전체 성공이다. 통합 artifact에서 5/10/30개 후보 누락·중복 0, Gateway 중단 시 STALE, 복구 후 OBSERVED, 민감 응답 projection을 확인했다.
- Docker integration artifact `docker-integration.json`에는 token·원본 inspect 없이 readiness, 상태, 후보 수, API latency와 복구 결과만 저장됐다. 5/10/30개 서비스의 평균 API 응답은 5.843/6.089/6.296ms, p95는 6.895/6.752/7.306ms였다. 단기 격리 관측이며 장시간 soak을 대체하지 않는다.
- Phase 9 scheduled backup에 `flock` 기반 단일 실행 잠금을 추가했다. 격리 fake-Docker/SQLite 테스트에서 동시 실행을 exit 75로 거부하고 DB integrity check가 통과하는 백업 1개만 생성했다. Bash syntax와 test는 통과했고 로컬 ShellCheck는 미설치라 Linux workflow에서 확인한다.
- `a634d44`의 CI 및 Docker integration/security workflow는 성공했다. Linux deployment workflow는 browser integration에서 allowlist fingerprint가 `host_id=None`을 사용해 실제 Service 기본값 `local`과 다르면서 실패했다. Demo fingerprint 계산을 모델 기본값과 일치시켰다.
- 수정한 local 실제 FastAPI/SQLite + Playwright Demo는 manual, automatic, circuit 세 시나리오 모두 통과했다. 각각 Worker action 상태 및 executor call 수를 확인했고 예기치 않은 Worker 오류는 0건이다. 정제 JSON과 desktop/mobile 캡처는 `artifacts/verification/phase8/local-recovery-a634d44/`에 보존했다.
- 다음 검증: 수정된 Demo를 포함하는 Linux workflow를 최신 commit에서 확인한다. `a634d44` Linux 실패는 수정 전 결과이며 성공으로 바꾸어 서술하지 않는다.

## 2026-12-30 사무실 접근성 및 CI 확인

- `usePrefersReducedMotion` 구독 훅을 추가해 OS의 `prefers-reduced-motion` 값 변경이 실제 사무실과 합성 데모에 즉시 반영되도록 했다. 화면에서 직접 선택한 값은 OS 기본값과 구분하고, OS 설정과 같게 선택하면 시스템 추종으로 돌아간다.
- 데스크톱/모바일 Playwright에서 no-preference → reduce → no-preference 전환 검증이 통과했다. 프론트엔드 typecheck, Vitest 11개, ESLint, production build도 통과했다.
- 앞선 `5d08d81529f4f155b0a1821c732144d89d9f0141` 커밋은 기본 CI `52669455323`, Linux 배포 검사 `52669455337`, Docker 통합·보안 `52669455342`가 모두 성공했다. 이번 로컬 UI 수정은 아직 별도 CI 대상이 아니며 변경 커밋에서 검증한다.
- 남은 큰 항목은 30종 고유 캐릭터/실제 이동 애니메이션, 독립 Linux AI 격리와 제한 네트워크, Docker daemon 수준 권한 경계, 운영 Executor 연결, 장기 운영 검증이다. 이 변경은 OS sandbox나 운영 권한 경계를 해결한 것으로 보지 않는다. 운영 AI/Executor/Docker는 계속 비활성 상태다.

## 2026-12-30 AI Runner OS sandbox 구현

- 선택적 Codex CLI 실행을 Linux bubblewrap으로 감싸도록 연결했다. 실행은 새 user/PID/IPC/UTS/network namespace, read-only runtime, 격리된 요청 작업 디렉터리와 별도 임시 HOME을 사용한다. 운영 DB, host `/run`, Docker socket, 전체 filesystem 및 기존 host `CODEX_HOME`은 노출하지 않는다.
- bubblewrap이 없거나 Linux가 아니면 Codex Provider는 `UNAVAILABLE`로 닫힌다. sandbox 안에는 네트워크 장치가 없으므로 외부 AI 호출은 불가능하며 실제 AI 요청을 하지 않는다. 이는 OS 경계 구현이지 provider 외부 연동 완료가 아니다.
- `tests/test_ai_runner_sandbox.py`는 sandbox subprocess가 host 임시 marker를 읽거나 외부 TCP 연결을 하지 못하는지 검사한다. Windows 로컬에서 새 테스트는 OS 차이로 skip됐고, Codex 관련 backend 테스트 24개와 Ruff/compileall은 통과했다. Linux deployment workflow에 bubblewrap 설치 및 강제 실행 단계를 추가해 실제 격리 증거는 그 workflow에서 확보한다.
- 다음 단계는 최신 commit의 Linux sandbox 테스트 결과 확인이다. namespace 생성이 runner 정책에 막히면 성공으로 처리하지 않고 실패 원인에 맞춰 격리 방식을 재검토한다. 실제 Codex 실행, auth credential 전달과 egress proxy는 사용하지 않는다.


- Linux deployment run `52678007487`에서 sandbox 부정 테스트가 실패했다. 로그상 Actions `setup-python`이 제공한 `/opt/hostedtoolcache/.../python3.13` 경로가 의도된 `/usr`, `/bin`, `/lib`, `/lib64` runtime allowlist 밖이어서 거부된 것이다. 정책 완화 대신 probe를 system Python으로 고정하고 결과 파일은 허용된 `/work` bind 안에 쓰도록 수정했다.
- 수정 후 Windows 잠금 의존성 환경에서는 해당 테스트 모듈 2개 통과, Linux 전용 bubblewrap 검사는 환경상 skip, Ruff 통과를 확인했다. 수정된 OS 격리 동작의 Linux 재검증은 아직 필요하다. 이 실패는 테스트 probe의 환경 경로 선택 문제이며 OS namespace 보안 검증 성공으로 간주하지 않는다.
- 수정 커밋의 자동 실행 목록에서 Linux deployment workflow가 빠진 것을 확인했다. `tests/test_ai_runner_sandbox.py`를 push/pull request path filter에 추가해 이후 이 검증 변경이 Linux job을 실제로 트리거하도록 했다.
- 최신 코드 커밋 `23e390ed7ce5cc4cc69ab600897ec58a29b2d27a`에서 Linux deployment run `52679120793`, 기본 CI `52679120815`, Docker integration/security `52679120832`가 모두 성공했다. Linux sandbox 부정 테스트는 host-only 임시 파일 read와 TCP 연결 차단을 실제 bubblewrap subprocess에서 확인했다. Docker workflow의 image security 및 SBOM job도 성공했다. workflow가 아닌 최신 코드 SHA에서 실행했으며 AI provider 요청이나 host credential 전달은 하지 않았다.
- 검증된 범위는 Linux runner 안의 OS namespace 격리다. HomePilot production container 안에서 bubblewrap 사용 가능 여부와 실행은 별도로 확인하지 않았고 provider는 계속 기본 비활성이다. 실제 AI 연동은 시도하지 않았다.
- 후속 코드 검토에서 Codex CLI의 schema/output 경로가 host 임시 디렉터리를 가리키는 반면 bubblewrap 안에서는 해당 디렉터리를 `/work`로 bind하는 불일치를 발견했다. sandbox wrapper가 요청 작업 디렉터리 아래의 절대 path argument만 `/work/...`로 변환하도록 수정했고, 외부 path argument는 바꾸지 않는다. `tests/test_ai_analysis.py`와 `tests/test_ai_runner_sandbox.py` 25개 통과, Linux 전용 1개 skip, Ruff와 compileall 통과. 이 항목의 Linux workflow 결과는 아래에서 기록한다.
- 코드 SHA `7d34f1d83ebd58de2457541393d75456d5c121af`에서 기본 CI `52680902047`, Docker integration/security `52680902009`, Linux deployment `52680902046`이 모두 성공했다. deployment job의 bubblewrap probe가 workdir host path를 `/work`로 매핑한 뒤 host 파일 접근 및 network 접근 차단을 통과했다. Docker workflow의 checkout Gitleaks, runtime/dev pip-audit, Trivy runtime/Collector 및 CycloneDX 단계도 전체 workflow 성공으로 확인했다. 해당 증거는 이 코드 SHA 기준이며 전체 이력 Gitleaks와 Trivy DB revision은 확보되지 않았다.
- 가상 사무실 canvas에서 관측이 STALE인 서비스는 캐릭터 task state를 `UNKNOWN`으로 유지하면서 freshness label은 `STALE`로 표시한다. 접근성 이름에도 stale 항목 수를 포함해 색상만으로 구분하지 않는다. desktop/mobile dashboard Playwright 24개 통과, live disposable API 대상 2개 skip, typecheck/ESLint/Vitest 11개/production build 통과. screenshot fixture 결과를 직접 확인했으며 실제 운영 API 결과로 취급하지 않는다.
- 실제 화면 검토에서 1개 서비스 장면과 30개 마지막 행의 label/status가 기존 scene height 아래로 잘리는 것을 확인했다. `officeSceneHeight`가 1/5/10/30개에 510/510/634/1138 scene pixel을 예약하고, canvas의 `data-ready` 이후 capture하도록 E2E 대기를 강화했다. Vitest 11개, typecheck, ESLint, production build, 전체 dashboard desktop/mobile E2E 26개 통과 및 live API 대상 2개 skip. screenshot은 fixture 상태다.
- 예약 백업의 마지막 결과가 남지 않아 장애 감시에서 성공과 실패를 구분할 수 없던 운영 공백을 확인했다. `scheduled-backup.sh`는 시작/완료/실패 및 lock 충돌을 백업 전용 디렉터리의 mode 0600 JSON으로 원자 기록하고, 성공 시 검증된 백업 파일 크기와 SHA-256을 함께 남긴다. 상태 기록에는 오류 원문, DB 내용, 인증정보 및 절대 경로가 없다.
- `automation-status.sh`는 고정된 schema와 필드만 검증해 출력하고 실패/잠금 충돌이면 non-zero로 끝난다. `status.sh`에서 readiness 뒤 이를 실행한다. 격리 fake-Docker/SQLite 테스트에서 온라인 백업 성공 및 무결성, 실행 중복 거부, 상태 기록, 이후 의도적 Docker 오류의 FAILED 전이와 실패 종료를 확인했다. `bash -n` 및 `tests/scheduled_backup_lock.sh` 통과. Ubuntu systemd 실제 활성화/재부팅은 수행하지 않았다.
- 다음 검증은 Linux deployment workflow에서 ShellCheck와 전체 격리 deployment test를 확인한다. 이번 변경은 기능 공백을 줄였지만 보존 실행 이력, 자동화 UI, Ubuntu 저장소 내구성, report schedule 등 전체 Phase 9 목표를 완료하지 않는다.
- 실행 권한 오류를 고쳐 최신 SHA `c7ef2bc8318c4fbc35bd0a17b1e98ca1d5ab6d2c`에서 Linux deployment, 기본 CI, Docker integration/security workflow 전체 성공을 확인했다. Linux workflow의 Bash syntax, ShellCheck, backup tests, 격리 lifecycle, demo egress가 성공했고 Docker workflow의 Gitleaks checkout/pip-audit, runtime·Collector Trivy, SBOM와 integration도 성공했다. workflow의 Full Soak job은 이 경로에서 skip됐다.
- 후속으로 예약 실행 종료 상태만 `.scheduled-run-history.jsonl`에 최대 30개 보존하고, `automation-status.sh --history`로 최근 성공·실패·잠금 거부를 확인할 수 있게 했다. 격리 테스트는 세 전이와 3줄 기록을 검증한다. 이 후속 변경은 새 커밋에서 다시 CI 확인한다.
- SHA `90de6fa943c7a93984d9c2589fb340fddc01b909`에서 기본 CI `52711529210`, Linux Deployment `52711529248`, Docker integration/security `52711529250`이 모두 성공했다. Linux workflow에서 ShellCheck, 예약 이력 상태 테스트, isolated lifecycle, 실제 FastAPI browser integration, demo egress 차단을 통과했다. Docker workflow에서 checkout Gitleaks, runtime/dev pip-audit, runtime/Collector Trivy, CycloneDX SBOM 및 Docker daemon 통합 검사가 성공했고 Full Soak job은 skip됐다. 앞선 `24dcf33` Linux 실패는 `automation-status.sh` git 실행 비트 누락이었으며 `c7ef2bc`에서 고친 뒤 통과했다. 30건 상한 자체는 반복 생성 단위 검증을 추가로 하지 않았다.

## 2026-12-30 가상 사무실 캐릭터 외형 확장

- 기존 6종 3포즈 atlas를 유지하면서 배경 투명 PNG atlas에 고유 외형 24종을 추가했다. 파일은 `frontend/src/assets/office-characters-v2.png`이며 브라우저 렌더링으로 기존 사무실 배경 위 alpha 합성을 확인했다.
- 서비스 ID를 정렬 후 안정적으로 해시하고 충돌 시 다음 외형을 탐색해, 서비스가 30개 이하일 때 자동 외형이 서로 겹치지 않도록 했다. 30개가 넘으면 외형 재사용이 가능하다. 설정 화면은 자동 배정과 수동 30종 선택을 제공하고 선택값은 기존 브라우저 설정에 저장·복원된다.
- `dashboard.spec.ts` 전체는 데스크톱·모바일 합계 26개 통과, 실제 FastAPI가 필요한 Phase 7 분석 2개 건너뜀이다. 5/10/30 서비스 fixture 렌더링 E2E에서 30개 장면의 외형 수와 수동 선택 저장/새로고침 복원을 확인했다. Vitest 12개, typecheck, ESLint, production build도 통과했다. 스크린샷: `artifacts/verification/product/office-30/desktop.png`, `mobile.png`. 이는 합성 fixture 화면이며 실제 API 통합 증거가 아니다.
- 새 atlas는 `OfficeCanvas` dynamic chunk에서 로드한다. build 산출물의 기본 entry는 376.73 kB (gzip 114.91 kB), Pixi canvas lazy chunk는 316.97 kB (gzip 99.76 kB), 신규 PNG는 2,234.81 kB다. 이미지가 office 화면에 로드되기 전 일반 dashboard entry에는 포함되지 않는다.
- 한계: 신규 24종은 idle/WORKING 2포즈까지만 있고 기존 6종의 ERROR/WARNING 대응 포즈와 동일한 상태별 세분화는 없다. 걷기/경로 탐색, 방 간 이동, 가구·벽 충돌, 역할별 애니메이션, 자유 배치 편집은 미완료다. 실제 GPU 및 브라우저 CPU/RAM/heap은 이번 변경에서 측정하지 않았다.

## 2026-12-30 신규 24종 작업 포즈

- 기존 고유 외형 sheet를 reference로 같은 순서의 6×4 투명 atlas를 추가했다. 24개 캐릭터에 각자의 특징을 유지한 키보드/태블릿 작업 포즈를 넣고, 실제 character state가 `WORKING`일 때에만 해당 atlas frame을 고른다. 일반 대기·장애·완료 상태는 기존 idle frame을 쓰며 업무 상태를 추측하지 않는다.
- fixture E2E에서 실제 `WORKING` 항목의 자동 배정 외형이 신규 sprite 범위이고 작업 포즈 선택 count가 1인지 확인했다. 데스크톱·모바일 2개 targeted test와 전체 dashboard suite 26개가 통과했고, 전체 suite에서 실제 FastAPI 분석 2개는 자격 증명이 없어 skip됐다. 스크린샷은 `artifacts/verification/product/character-work-poses/desktop.png`, `mobile.png`다. 실 API 데이터는 아니다.
- TypeScript, ESLint, Vitest 12개와 production build 통과. 신규 작업 atlas는 2,406.29 kB PNG, `OfficeCanvas` lazy chunk 317.31 kB (gzip 99.84 kB), initial JS 376.73 kB (gzip 114.92 kB)다. 초기 JS 크기는 직전 결과와 사실상 동일하며 atlas들은 office renderer가 dynamic import될 때 사용한다.
- 현재 최종 코드 SHA `6bad999097fa0d3dc082601174747ded80596b80`에서 기본 CI `52715973186`, Docker 통합·보안 `52715973194` 전체 성공(backend/frontend, Docker integration, Gitleaks, runtime/dev pip-audit, runtime/Collector Trivy, CycloneDX 포함)했다. push workflow의 Full Soak job은 skip됐다. CI에는 기존 GitHub Action Node.js 20 deprecation annotation이 있었으나 job 결과는 성공이다.

## 2026-12-30 백그라운드 Worker 생존 상태 가시성

- 관리자 전용 `GET /api/v1/system/status` 응답에 `background_worker_status`를 추가했다. Service monitor, alert engine, recovery worker, statistical analysis, AI analysis의 asyncio task 상태를 `RUNNING`/`FAILED`/`STOPPED`/`NOT_STARTED`/`NOT_CONFIGURED`로 구분한다.
- 설정된 작업 객체가 현재 살아있는지 나타내는 최소한의 생존 정보다. 작업의 처리 성공률, 지연, lease 상태 또는 외부 통합 준비 완료를 나타내지 않는다. UI에도 이 한계를 함께 표시한다.
- 설정에서 복구 Worker를 실행하지 않는 환경에서는 `NOT_CONFIGURED`를 반환한다. 상태 API는 기존 관리자 인증을 그대로 적용한다.
- 검증: backend `tests/test_api_contract.py` 17개 통과, 변경 파일 Ruff 통과, frontend typecheck/ESLint/Vitest 12개/production build 통과.
- 미완료: Worker heartbeat/last-progress 기반 정체 감지, backup 상태 UI·격리 복원 스케줄, 전체 통합 검증 및 90분 Soak. 운영 executor/AI/Docker 권한 경계는 여전히 검증 대상이다.
- Push 이후 CI run `52718622732`에서 새 worker 상태 UI가 기존 Preferences E2E의 `.system-list:last()` 선택자를 바꿔 2개 viewport 테스트가 잘못된 목록을 조회하는 회귀를 확인했다. API/worker 상태 구현 결함은 아니며, 경계 상태 목록을 `Host Agent` 포함으로 특정하고 worker 상태도 E2E fixture에 추가했다. 수정 후 로컬 desktop/mobile 해당 E2E 2개가 통과했다.
- 같은 SHA의 Linux deployment run `52718622736`은 성공했다. Docker 통합·보안 run `52718622610`은 확인 시점에 진행 중이었다. E2E selector 수정 후 새 SHA에서 기본 CI 재검증이 필요하다.

## 2026-12-30 Worker loop 상태 가시성 CI 종료 결과

- 코드 및 E2E 수정 SHA `9cfeca97606bdda8ecec8130aec3acafc490bbfc`에서 기본 CI run `52719229182`와 Docker 통합·보안 run `52719229218`이 전체 성공했다. Linux 배포 사전검증은 선행 코드 SHA `84d57f92e7aa32a065e8f009d54c24989ea71b4b`에서 run `52718622736` 성공이다.
- 기본 CI는 backend pytest, compileall, Ruff, runtime/dev pip-audit, Compose, runtime 이미지 build/Trivy, frontend typecheck/ESLint/Vitest/production build/Playwright를 포함한다. Docker workflow는 Docker 통합 및 negative tests, Gitleaks, runtime/Collector Trivy, CycloneDX SBOM을 포함한다.
- 90분 Full Soak은 push workflow에서 실행되지 않았다. 전체 제품 완성 및 성능 목표는 미완료로 유지한다.
- 코드 변경 뒤 docs-only 상태 기록은 다음에 필요한 경우 성공한 동일 코드 SHA 검증을 참조하고 장시간 검증을 반복하지 않는다.

## 2026-12-30 예약 백업 상태 UI 및 최소 projection

- 기존 systemd 예약 백업 결과를 앱 UI에서 조회할 수 있도록 `GET /api/v1/automation/backup`을 추가했다. 기본은 `NOT_CONFIGURED`이며 운영 환경은 projection 파일이 없으면 `NO_RECORDED_RUN`, 손상/범위 밖 입력이면 `STATUS_INVALID`를 보여 준다. 36시간을 넘은 마지막 성공은 `STALE` 처리한다.
- 예약 백업 스크립트는 기존 private 백업 상태·이력과 별도로 `/opt/HomePilot/automation-status/summary.json`을 atomic write한다. 이 projection에는 실행 상태, UTC 시각, 크기 및 최대 30건의 상태 이력만 있다. 파일명, SHA-256, 절대 경로, 오류 원문과 데이터베이스 내용은 제외한다.
- production Compose는 상태 디렉터리만 read-only로 mount한다. systemd backup unit은 해당 경로에만 별도 쓰기 권한을 받는다. 백업 DB와 private 기록 디렉터리는 앱에 mount하지 않는다.
- 검증: backend 전체 200 passed/1 Linux-only skip, Ruff/compileall, frontend typecheck/ESLint/Vitest 12/build, desktop/mobile Preferences E2E 2, 격리 scheduled backup lock/integrity test, bash syntax, production Compose config가 통과했다. ShellCheck는 로컬에서 사용할 수 없어 Linux workflow로 확인이 필요하다.
- 미검증: 실제 Ubuntu 파일 권한·bind mount, systemd timer 실행 및 재부팅 지속성, 장기 운영/90분 Full Soak. 이 구현은 운영 timer를 설치하거나 활성화하지 않는다.
- 상태 신선도 규칙: 마지막 성공이 36시간을 넘거나 `RUNNING` 기록이 2시간 이상 끝나지 않으면 `STALE`. API contract 테스트로 오래된 성공, 중단된 실행, 잘못된 파일, 인증 차단 및 비밀 필드 제거를 검증한다.

## 2026-12-30 가상 사무실 제한 보행 동작

- frontend/src/components/virtual-office/model.ts에 결정적이고 경계가 제한된 IDLE 보행 경로 프레임 계산을 추가했다. 캐릭터는 각자 배정된 작업 공간 안에서 최대 좌우 28px만 이동하고, 멈춤 구간과 왕복 구간을 가진다.
- OfficeCanvas는 실제 API character state가 IDLE일 때만 이 장식 동작을 그린다. WORKING, SUCCESS, WARNING, ERROR, UNKNOWN/STALE의 작업 및 건강 상태 모델은 변경하지 않는다. 캐릭터 모션 설정과 reduced-motion은 계속 반영된다.
- 모델 테스트 1건 추가. typecheck, ESLint, Vitest 13개, production build와 기존 가상 사무실 desktop/mobile Playwright 6개가 통과했다.
- 실제 브라우저에서 DEMO/MOCK 사무실을 확인하고 걷는 프레임을 캡처했다: artifacts/verification/autonomous/office-motion/demo-walking.png, demo-mobile-walking.png. 모바일 viewport 390px에서 document 가로 넘침은 없었다. 이 화면은 운영 API 증거가 아니다.
- 이 변경은 전체 이동·충돌 해소가 아니다. 방 사이 경로 탐색, 역할별 작업 동작, 가구 충돌, 캐릭터 간 충돌, 배치 편집 및 실제 상태 기반 목적지는 계속 미완료다. 기존 장면의 시각적 일관성과 sprite 보행 프레임도 후속 작업이 필요하다.

## 2026-12-30 AI Runner OS sandbox 경계 강화

- Linux bubblewrap 명령에 explicit user namespace, nested user namespace 차단, `--assert-userns-disabled`, capability 전체 drop을 적용했다. 첫 runner 시도는 `--disable-userns`가 `--unshare-user`를 요구한다는 bubblewrap 오류를 잡았고, 두 번째 시도는 nested namespace probe가 특정 errno만을 성공 조건으로 가정한 테스트 결함을 잡았다. 옵션 검증과 생성 성공 여부 판정으로 고쳤다.
- 최종 코드 SHA `256f875bd67edeab0c91d110b23d1735deb012da`: 기본 CI run `52727650491` 전체 성공, Linux deployment run `52727650508` 전체 성공, Docker 통합·보안 run `52727650526` 전체 성공. Linux deployment에는 bwrap OS 경계 테스트, demo egress, 격리 lifecycle 및 browser integration job이 포함됐다.
- Docker workflow에서 현재 checkout Gitleaks, runtime/dev pip-audit, runtime 및 Collector OS/library Trivy, CycloneDX SBOM, 격리 Docker 통합 테스트가 성공했다. Trivy DB revision 및 전체 Git 이력 Gitleaks는 별도 증거로 확인하지 않았으므로 미확인 상태다. push-triggered Full Soak job은 skip됐다.
- Windows 로컬: `tests/test_ai_runner_sandbox.py` 2 passed, Linux-only 1 skipped; 대상 Ruff, compileall, `git diff --check` 통과. 실제 OS 경계 주장은 Linux runner 결과에 한정한다.
- 외부 AI provider는 호출하지 않았다. 운영 AI·credential 전달과 production container 격리는 여전히 비활성/미검증이다. 전체 Goal 미완료이며 다음 우선순위는 office 이동/애니메이션 상호작용과 Phase 9 운영 감시 잔여 기능이다.

## 2026-12-30 백그라운드 loop heartbeat 상태

- Service monitor, host metrics collector, alert engine, recovery worker, statistical analysis, AI analysis loop가 각 반복 시작 시 in-process UTC heartbeat를 갱신한다. `/api/v1/system/status`는 heartbeat age가 90초를 초과하면 해당 worker를 `STALE`로 반환한다. collector도 worker supervision 목록에 포함했다.
- stale 상태는 진행률/성공률 지표가 아니며, heartbeat는 재시작 시 유지되지 않는다. 긴 단일 작업은 stale로 보일 수 있고 이는 현 상태에서 안전한 경고다. 큐 지연·Worker 외부 health·장기 추세는 미구현이다.
- 검증: backend 전체 pytest 203 passed, Linux-only sandbox 1 skipped; Ruff 전체 backend/tests/alembic/scripts 및 compileall 통과. 후속 변경 후 API/heartbeat pytest 22 passed, frontend typecheck·ESLint·Vitest 13 passed·production build 통과.
- 기존 Phase 6 실행 증거 JSON은 테스트가 다시 생성했으나 해당 변경은 커밋하지 않고 저장소 기준 버전으로 복원했다. 변경 파일은 worker heartbeat 모듈, 루프·시스템 상태 projection, 상태 UI label 및 회귀 테스트다.
- 이 기능은 Phase 9 관측성의 제한된 부분 완료다. 최종 회귀/보안 workflow는 코드 push 후 확인한다. Full Soak은 실시하지 않는다.
### 2026-12-30 office sprite facing-scale regression

- 실제 30개 서비스 DEMO/MOCK 브라우저 녹화에서 보행 방향 전환 시 캐릭터 sprite가 원본 atlas 크기로 확대되고 잘리는 회귀를 확인했다. 원인은 `sprite.width`로 산출된 맞춤 scale을 ticker가 `±1`로 덮어쓰는 것이었다.
- `OfficeCanvas`가 렌더링 시 설정한 가로 scale을 보존하고 facing 부호만 바꾸도록 수정했다. 애니메이션 비활성 및 비-IDLE 상태에서도 원래 scale을 복원한다. 모델 단위 회귀 테스트를 추가했다.
- TypeScript typecheck, ESLint, Vitest 14개, production build가 통과했다. 실제 브라우저에서 12초간 DEMO/MOCK 30-service office를 녹화했고, 4개 이동 캐릭터 수 유지 및 page error 0건을 확인했다. 수정 후 PNG에서 sprite가 책상에 맞는 크기로 보이며 이전 확대/잘림이 재현되지 않았다.
- 증거(로컬 ignored artifact): `artifacts/verification/autonomous/office-motion/desktop-30-latest.png`, `office-demo-30-walking.webm`, `office-demo-30-walking.json`. 이 검사는 합성 데모이며 실제 Backend/GPU 성능 측정이 아니다.
- 이 수정은 sprite facing scale 결함만 해결한다. 고유 외형, 역할별 애니메이션, 충돌/공간 이동, 사무실 편집과 GPU 성능 목표는 여전히 미완료이며 전체 Goal은 계속 진행한다.
### 2026-12-30 DB/WAL 용량 상태 관측

- Phase 9 진행 중 발견한 공백: 시스템 상태 화면은 DB와 WAL 크기를 표시하지만 합산 용량 임계 상태는 제공하지 않았다.
- 환경변수 `HOMEPILOT_DATABASE_SIZE_WARNING_BYTES` / `HOMEPILOT_DATABASE_SIZE_CRITICAL_BYTES`를 추가했다. 기본 경고는 1 GiB, 위험은 2 GiB이며 잘못된 순서를 설정 검증에서 거부한다. 관리자 시스템 API가 파일 두 개를 합산해 `UNKNOWN`/`OK`/`WARNING`/`CRITICAL`을 반환하고 대시보드에 상태와 위험 한도를 표시한다.
- 이 기능은 read-only 감시이며 자동 데이터 정리, WAL checkpoint, VACUUM은 수행하지 않는다. 임계값은 제품 기본값이며 운영 디스크 여유 공간과 맞춘다고 보장하지 않는다.
- 저장소 `.venv`에서 전체 backend pytest 209 passed/1 Linux-only skip, Ruff 전체, compileall 통과. Frontend typecheck, ESLint, Vitest 14개, production build와 development/production/all-profile Compose config 검증도 통과했다. SHA `104ac830eb35cc3f0909b73e653c6a407866d6fd`의 기본 CI, Docker integration/security, Linux deployment workflow가 모두 성공했다. Windows 전역 Python에는 SQLAlchemy/Ruff가 없어 저장소 `.venv`를 사용했다.

### 2026-12-30 가상 사무실 5/10/30 렌더링 재측정

- sprite scale 수정 후 production build를 Vite preview로 서빙해 Chromium headless/SwiftShader, 1440×1000, DPR 1, 시나리오당 8초 조건에서 다시 측정했다. DEMO/MOCK이고 API 요청 0, page error 0이다.
- 5개: 30 FPS, frame mean 34.04 ms, 측정 구간별 p95 최대 49.9 ms, frame max 50.1 ms, Chromium heap 13.4 MB. 10개: 30 FPS, 33.96 ms, p95 최대 33.5 ms, max 50.1 ms, heap 13.4 MB. 30개: 28.75 FPS 평균, 34.08 ms, p95 최대 33.5 ms, max 66.6 ms, heap 13.4 MB.
- 이전 Phase 8 기록은 30개 20 FPS / mean 51.94 ms였고 1440×1000 SwiftShader 조건이지만 Compose 운영형 데모에서 측정했다. 이번에는 로컬 production preview이므로 결과는 유의미한 개선 신호이지 완전히 동일한 호스팅 조건의 비교로 보지 않는다. 30개는 30 FPS 목표에 아직 도달하지 않았고 브라우저 CPU/RAM 및 실제 GPU는 미측정이다.
- 원본 결과는 로컬 ignored artifact `artifacts/verification/autonomous/office-motion/rendering-5-10-30.json`에 보존했다.
### 2026-12-30 Worker heartbeat 시각 노출

- 관리 시스템 API가 기존 in-memory worker heartbeat를 상태별 UTC timestamp projection으로 반환하고 Preferences > Integration boundaries가 상태와 함께 마지막 heartbeat를 표시하도록 연결했다.
- heartbeat가 없거나 NOT_CONFIGURED worker는 `null`과 상태를 구분해 보여준다. 영속 실행 이력이나 장기 trend를 제공하는 것은 아니며 Worker loop health의 한 부분만 보완한다.
- API contract 및 desktop/mobile preferences E2E에 heartbeat 응답/표시를 추가했다. 해당 테스트와 전체 관련 회귀 검증은 이 commit에서 확인한다.


### Worker heartbeat ?? ?? ?? ??

API contract pytest 21?, backend ?? ?? Ruff ? compileall, frontend typecheck?ESLint?Vitest 14?? production build? ????. Preferences desktop/mobile Playwright? 2? ?? ????. ? E2E ??? ?? ?? ??? assertion? heartbeat ?? ??? ??? ???, Worker ? ?? assertion?? ??? ? ????. ?? Backend suite? ?? ???? ????? ???.


## 2026-12-30 Worker ?? ?? ???

- Worker loop liveness? ??? ??? ??? ?? `worker_health_samples` SQLite ?? Alembic migration `5fa90b1c2d34`? ????. ?? 300??? ?? Worker ??? heartbeat ??? ???? 30? ????. ??? ?? ??? ?? ????.
- `GET /api/v1/automation/workers/history?hours=24`? ??? ??? ???? 1~168??, ?? 10,000? ???? ????. ?? ??????credential? projection? ???? ???. Preferences? Worker? ?? ?? ?? ??? ?? ??? ????.
- ?? ??? `(worker_name, sampled_at)` ????? ??? ????, ? ?? ? ??? ?? ?? ???? ?? ????. ?? app/API ??? ?? ??? DB ??? thread? ????.
- ?? SQLite API ? retention ??? 29 passed. migration ?? head ??? ??????? ?? ??. frontend typecheck, ESLint, Vitest 14, production build ? desktop/mobile Preferences Playwright 2 passed.
- ?? ??: in-memory heartbeat? ??? ? ?? ???? ?? ??? 5? ????? ?? ?? ?? ??? ?? ????? ???? ???. ?? UI? ??? uptime/???? ?? ?? ??? ?? ??? ????. ?? Linux full CI? push ? ????.

?? ???: backend ?? pytest 211 passed / Linux bubblewrap ?? 1 skipped, ?? backend/tests/alembic/scripts Ruff ? compileall ??. Frontend typecheck, ESLint, Vitest 14, production build? Preferences desktop/mobile E2E 2 passed. ? ?? backend ???? migration head ???? ?? revision? ??? ?? ?? ???? ??? ?? Alembic head? ???? ????? ????, targeted migration tests ? ?? suite ????? ????.

## 2026-12-30 격리 복원 검증 자동화

- `deploy/scripts/restore-verify.sh`와 주간 systemd unit 템플릿을 추가했다. 스크립트는 최신 형식 적합 백업을 격리 사본으로 복사하고, digest 고정 이미지의 네트워크 차단 컨테이너에서 SQLite integrity check → Alembic head migration → integrity check를 수행한다.
- API 관리자 상태 projection 및 환경설정 UI에 결과 상태를 표시하며, 파일 경로·이름·digest·오류 본문은 노출하지 않는다. Linux 배포 lifecycle workflow에 격리 복원 검증 단계와 상태 JSON 제한 검증을 연결했다.
- 아직 Linux runner에서 신규 workflow 실행 전이므로 런타임 통과를 주장하지 않는다. Ubuntu timer는 설치·활성화하지 않는다. Docker daemon 권한 자체는 제한되지 않으며 운영 적용은 daemon 수준 권한 경계 검증에 종속된다.

### Linux lifecycle 진단 보완

최초 runner 통합에서 임시 restore directory `chown`이 권한 거부로 실패했다. runner의 현재 UID 소유 scratch를 보존하고 컨테이너도 해당 UID/GID로 실행하도록 수정했다. 실패행·제한 상태 projection을 lifecycle 증거에 담는 진단도 추가했다. 수정 커밋의 Linux workflow 재검증은 아직 진행 전이다.
### Isolated restore failure classification

Commit `0b61800` passed the Linux deployment static checks but lifecycle restore verification still failed with `RESTORE_CHECK_FAILED`. The first diagnostic only captured a generic container return and did not preserve a safe stage indicator. The container checks now write an allowlisted phase marker, mount scratch paths at direct container-root locations, and project only the resulting error code. The next Linux run must confirm the stage and the fix before this feature is counted verified.
### 입력 DB 단계 진단 강화

SHA `e4089f4`의 isolated lifecycle은 컨테이너에서 입력 백업 integrity 단계에서 실패했다. 상태 projection만으로는 mount 접근과 SQLite 결과를 구분할 수 없어, read/regular-file 검사와 고정 오류 범주를 추가했다. 다음 Linux 실행에서 해당 상태를 확인한다.
### SQLite 입력 오류 분류

SHA `1dc44a7`의 Linux lifecycle은 백업 사본의 읽기 검사를 통과했지만 SQLite 입력 무결성 구간에서 `INPUT_SQLITE_ERROR`로 종료됐다. 예외 원문 대신 SQLite의 제한된 오류 이름(CANTOPEN, NOTADB, CORRUPT, READONLY, IOERR, BUSY 등)만 runner artifact에 남기도록 구분을 추가했다. 아직 실제 오류 이름 및 수정 결과는 다음 Linux 실행에서 확인한다.
### 복원 사본 WAL 호환 보정

입력 백업은 host `backup.sh` integrity check 및 byte-for-byte copy 비교를 거친다. container에서는 read-only input 파일을 곧바로 SQLite로 열지 않고, 쓰기 가능한 격리 scratch DB에 복사한 뒤 integrity check와 Alembic migration을 수행하도록 보정했다. SQLite WAL sidecar가 필요한 read-only mount 상황을 피하기 위한 변경이며, 실제 Linux runner 검증은 아직이다.
### 2026-12-30 복원 검증 완료 및 Worker 이력 시각화

- 이전 restore lifecycle 대기/실패 기록은 SHA `34aa6315346ec73f69e1d83c7261291d596c60dc`의 Linux Deployment Checks run `52745686234`에서 superseded 됐다. 전체 workflow 성공이며 격리된 백업 입력 검사, disposable scratch DB integrity, Alembic head migration 및 사후 integrity 확인이 통과했다. systemd timer는 Ubuntu에 설치하거나 활성화하지 않았다.
- 같은 SHA의 기본 CI `52745685699`와 Docker integration/security `52745686109`도 전체 성공했다. Docker workflow의 격리 daemon integration, 연결/복구 및 negative tests, runtime/Collector Trivy, Gitleaks checkout, runtime/dev pip-audit 및 CycloneDX SBOM job이 성공했다. Full Soak job은 push workflow 조건에 따라 skip 됐으며 Soak 완료를 뜻하지 않는다.
- Preferences의 기존 Worker 이력 UI는 최신 상태와 표본 개수만 보여주었다. 24시간 API 표본을 30분 48칸으로 축약해 시간 흐름, 상태 변화 및 표본 공백을 표시하도록 보완했다. 빈 구간은 미수집으로 유지하고 상태를 추정하지 않는다.
- 변경 검증: frontend typecheck, ESLint, Vitest 16개, production build, Worker 이력 Preferences Playwright 데스크톱/모바일 2개 통과. Playwright는 fixture API 응답을 사용했다. full backend나 전체 Playwright suite는 이 frontend 변경에서 반복하지 않았다.
- 구현 커밋 `c8bf0b97b3f4dba0d6b1041962907adbf32c089a`는 origin에 push됐고 로컬/원격 SHA가 일치한다. 기본 CI `52747183104`, Docker 통합·보안 `52747183182`, Linux Deployment Checks `52747183180`가 모두 전체 성공했다. push-triggered Full Soak job은 실행되지 않았다.
- 전체 Goal은 미완료다. daemon-level Docker 권한 경계, 운영 Executor transport, production container AI Runner, 사무실 방 이동/충돌/역할 상호작용, Ubuntu 운영 검증 및 90분 Full Soak이 남아 있다.

### 2026-12-30 가상 사무실 배치 편집 및 저장

- 캐릭터를 드래그해 책상 위치를 옮기고 저장하거나 취소하는 배치 편집을 추가했다. 위치는 서비스의 안정적인 ID를 키로 브라우저 설정에 저장되며 새로고침 후 복원된다. 편집 모드에서는 IDLE 보행을 멈춰 입력과 장식 애니메이션이 경합하지 않는다.
- 이동 위치는 바닥 안쪽으로 제한하고 다른 책상/캐릭터와의 여유 간격을 검사한다. 새 서비스는 저장된 배치를 우선 보존하고 비어 있는 기본/대체 위치를 찾는다. OFFLINE 서비스는 평상시 빈 자리 표현을 유지하면서 편집 모드에서만 투명 hit target으로 옮길 수 있다.
- 이 설정은 해당 브라우저의 로컬 UI 설정이다. API 상태 모델과 운영 서비스에는 쓰지 않는다. 극단적으로 빽빽한 사용자 지정 위치에서 대체 좌석을 모두 소진하는 스트레스 검증은 하지 않았다.
- 검증: frontend typecheck, ESLint, Vitest 17개, production build 통과. 가상 사무실 데스크톱/모바일 Playwright 6개 통과(드래그·저장·새로고침, 5/10/30 서비스 장면 및 상태 fixture). 전체 frontend Playwright suite 및 backend 검증은 반복하지 않았다.
- 테스트가 기존 제품 스크린샷 4개를 같은 경로에 재기록했으나, 테스트 시작 전 clean Git baseline 파일로 복원해 기존 증거를 보존했다. 신규 제품 캡처로 주장하지 않는다.
- 남은 항목은 방 간 경로 이동, 역할별 작업 애니메이션, 복잡한 가구 충돌 회피, 장기 자원 및 실제 GPU 측정이다. 전체 Goal은 미완료다.

### 2026-12-30 Docker Gateway 누락 카운터 의미 보존

- Gateway projection에서 Docker stats의 네트워크 인터페이스나 송수신 카운터가 없거나 하나라도 잘못된 경우 aggregate를 0으로 바꾸지 않고 null로 유지한다. 유효한 복수 인터페이스 카운터는 합산한다.
- 이로써 collector/API가 측정 불가를 실제 트래픽 0으로 오인하지 않도록 했다. 신규 Gateway 단위 테스트 2개를 포함해 `tests/test_docker_gateway.py` 20개 통과, 변경 파일 Ruff 통과.
- Docker Gateway가 Unix socket을 보유하는 구조의 daemon-wide 침해 위험은 그대로 남는다. 운영 profile 비활성화와 Docker daemon-level 권한 검증 필요 조건을 유지한다.

### 2026-12-30 가상 사무실 키보드 배치 조작

- 배치 편집 캔버스를 키보드 focus 대상으로 만들고 방향키로 선택된 서비스 자리를 14px, Shift+방향키로 56px 이동하도록 연결했다. 드래그와 같은 바닥 범위·겹침 검사를 적용하고, 이동 후 저장 흐름은 기존 브라우저 설정을 사용한다. 편집 캔버스에 보이는 focus ring을 추가했다.
- 선택 서비스 및 편집을 화면의 기존 접근성 서비스 목록과 결합했다. OFFLINE 자리도 기존 편집 hit target으로 키보드 이동할 수 있고, 그 상태를 캐릭터 작업 상태로 바꾸지 않는다.
- typecheck, ESLint, Vitest 17개, production build와 desktop/mobile E2E에서 드래그·저장·reload·방향키 이동을 통과했다. 전체 dashboard E2E는 이 수정에서 반복하지 않았다.

### 2026-12-30 저장 배치 포화 시 사무실 확장

- 저장된 캐릭터 위치가 새 서비스의 기본 좌석과 겹치고 기존 바닥의 대체 좌석까지 소진되면, 대체 위치 탐색이 장면 높이를 확장하도록 수정했다. 서비스 순서대로 기본 위치를 중복 반환하는 경로를 제거해 새 서비스가 기존 사용자 배치를 덮거나 겹치지 않게 했다.
- Pixi canvas renderer, DOM aspect ratio, 드래그/키보드 경계가 계산된 동적 장면 높이를 사용한다. 실제 `/office` 경로에서 30개 fixture 서비스를 불러오고 브라우저의 16개 저장 위치를 복원하는 데스크톱·모바일 E2E를 추가했다. 합성 `/demo/office`는 저장 배치를 받지 않으므로 이 스트레스 검증에는 사용하지 않았다.
- 검증: crowd-layout Playwright 2개(데스크톱/모바일), typecheck, ESLint, 전체 Vitest 18개, production build 통과. model 단위 테스트는 모든 배정 위치가 서로 겹치지 않고 포화 시 바닥 높이가 늘어나는 것을 확인한다. 캡처는 `artifacts/verification/autonomous/office-placement/crowded-layout-{desktop,mobile}.png`에 있다.
- E2E 실행 중 기존 추적 제품 캡처 2개가 덮였으나 Git HEAD 파일로 되돌려 보존했다. 신규 crowd-layout 캡처는 별도 autonomous evidence 경로에 생성했다.
- 이 결과는 배치 충돌 처리만 다룬다. 가구 polygon 충돌, 방 간 경로 이동, 역할별 작업 애니메이션 및 실제 GPU 자원 측정은 남아 있으며 전체 Goal은 미완료다.

### 2026-12-30 Recovery Executor listener 자원 제한

- loopback TEST Executor의 HTTP listener에 동시 연결 상한 8개, accept backlog 상한 및 5초 socket read timeout을 적용했다. guard의 작업 동시성 1개 제한과 별도로, 인증 전 미완성 요청이 listener thread를 무제한 늘리거나 계속 점유하지 못하게 한다.
- 실제 loopback socket으로 8개 incomplete header를 잡은 상태에서 9번째 연결이 닫히는 것과 짧은 timeout 후 불완전 header가 종료되는 것을 검증했다. 기존 recovery/Executor 관련 4개 파일 62개 테스트 통과, 새 transport 파일과 테스트 Ruff/compileall 통과. 이 코드는 TEST/격리 실행기만 다루며 운영 Executor는 활성화하지 않았다.
- 남은 경계: handler callback 자체가 멈춘 경우에는 실행 중인 action을 강제로 취소하지 않는다. durable replay의 RUNNING 기록은 운영 부팅·복구 정책과 분리 검증이 필요하며 Docker daemon 권한은 여전히 제한되지 않는다.

### 2026-12-30 Executor 서명 형식 엄격 검증

- 서명 비교 전에 정확히 lowercase SHA-256 hex 64자 형식을 검사한다. 비 ASCII 문자열이 `hmac.compare_digest`에 도달해 handler 예외로 빠지는 동작을 제거하고 generic policy rejection으로 끝낸다.
- HTTP wire 테스트가 잘못된 비 ASCII 서명 제출에 대한 403 정책 거부를 확인했다. transport/adapters 테스트 파일 17개, 변경 파일 Ruff와 compileall 통과.
- 바로 이전 listener 제한 SHA `65baf9e52eef3d31015b3a67d8f989538e6bb2b8`에서 기본 CI, Docker 통합·보안, Linux Deployment Checks가 전체 성공했다. 이 새 서명 수정은 별도 commit의 CI가 완료되기 전까지 원격 검증 대기다.

### 2026-12-30 전체 서비스 의존 관계 지도

- 기존 영속 의존 그래프를 재사용하는 관리자 전용 `GET /api/v1/services/dependency-graph` projection을 추가했다. 선행 서비스부터 의존 단계별로 정렬하고, 실제 Health/품질과 복구 차단 조건 개수만 반환하며 URL, credentials, 원본 adapter 응답은 반환하지 않는다.
- 응답은 최대 500 노드로 제한하며 잘림과 저장 데이터 순환 감지 상태를 명시한다. 서비스 목록 화면은 30초 간격으로 전체 지도를 표시하고 좁은 화면에서는 가로 스크롤을 허용한다. 상세 relation editor와 Worker의 실행 전 검증은 그대로 사용한다.
- 신규 구현 검증은 관계 API 회귀 테스트, backend 전체 215 passed/1 Linux 전용 skip, Ruff, compileall, frontend typecheck/ESLint/Vitest 18개, production build, desktop/mobile 서비스 화면 E2E 2개로 확인했다. E2E는 fixture API 결과이며 실제 운영 연동 증거가 아니다. 변경 커밋의 CI/보안 workflow는 아직 실행 전이다.

### AI sandbox 호스트 환경변수 격리 probe

- Linux bubblewrap 통합 probe가 host filesystem, network, capabilities, nested user namespace를 확인하던 범위에 arbitrary host environment variable 제거 검증을 추가했다. probe는 합성 sentinel만 사용하며 AI provider/CLI를 실행하지 않는다.
- Windows 로컬에서는 bwrap OS 통합 검증이 skip됐다. 최신 SHA `35d6d0dbef5c92cbdefb43393a17097e229a207b` CI `52761915629` 전체 성공으로 Linux pytest 포함 회귀를 확인했고 Deployment Linux Checks `52761915576` 및 Docker/security `52761915602`도 성공했다. AI 외부 호출과 운영 provider 활성화는 하지 않았다.

### 가상 사무실 픽셀 아트 배경 정합성

- 기존 캐릭터 atlas의 픽셀 아트와 기존 painterly day/night 배경의 스타일 불일치를 확인해, 같은 카메라/방 배치를 유지하는 새 주간·야간 background asset을 추가했다. 기존 이미지는 삭제하지 않았다. 주간/야간 assets 합계는 3,269,197 bytes이며 기존 쌍 3,945,485 bytes 대비 676,288 bytes 감소했다.
- Pixi의 확장 바닥은 배경의 나무 plank 패턴으로 이어지도록 바꾸고 edge plants만 배치했다. 서비스 가구와 상태는 여전히 별도 overlay이며, 디자인 장면은 데이터베이스/운영 상태를 뜻하지 않는다.
- 실제 browser fixture의 30개 서비스 화면을 desktop/mobile에서 확인하고 낮/밤 PNG를 저장했다: `artifacts/verification/autonomous/office-placement/pixel-office-day-desktop.png`, `pixel-office-night-desktop.png`, `pixel-office-day-mobile.png`, `pixel-office-night-mobile.png`. 이 증거는 fixture 기반 시각 확인이다.
- Frontend typecheck, ESLint, Vitest 18개, production build 및 crowded-layout desktop/mobile E2E 2개가 통과했다. 배경 commit `e1aeb7cd17d23b4e9bfe395a8a3a1501864b46d9`의 기본 CI `52763661469`와 Docker 통합·보안 `52763661475` 전체가 성공했다. 이 프론트엔드 전용 커밋에서는 Linux deployment workflow가 실행되지 않았다.

### 2026-12-30 Executor 비정상 종료 후 단일 실행 잠금 복구

- 기존 durable replay DB의 `executor_lock` row는 프로세스가 강제 종료되면 남아 다음 Executor 인스턴스의 실행을 계속 막을 수 있었다. replay claim 저장과 실행 단일화 잠금을 분리했다.
- Linux에서는 private lock file의 nonblocking `flock`, Windows에서는 경로별 kernel named mutex를 쓴다. OS가 프로세스 종료 시 실행 잠금을 회수한다. Replay claim은 별도 SQLite DB에 유지되므로 이미 `RUNNING`인 request는 잠금이 풀려도 다시 실행되지 않고 불확실 결과로 남는다.
- 이전 `executor_lock` row는 새 잠금 판단에 사용하지 않아 과거 stale row가 실행을 영구 차단하지 않도록 했다. Replay DB는 기존 allowlist된 table 검사에 따라 별도 파일이어야 한다.
- 이전 persistent lock row를 포함한 하위 호환 테스트와 자식 프로세스 강제 종료 후 잠금 회수 테스트를 추가했다. 전체 backend pytest 217개 통과, Linux 전용 bubblewrap 테스트 1개는 Windows 환경에서 의도된 skip이다. Ruff 전체와 backend/tests/scripts/alembic compileall도 통과했다. 최종 코드 commit의 GitHub Actions는 push 후 확인해야 한다.
- 첫 Linux CI는 이전 lock row 하위 호환 fixture가 파일을 0644로 생성해 private replay DB 조건을 위반한 것으로 실패했다. 저장소 자체의 private-file 조건을 바꾸지 않고 fixture를 0600으로 생성하도록 수정했다. 변경 Executor 관련 테스트 19개와 Ruff/compileall이 다시 통과했으며, Linux CI 재실행 결과는 아직 대기 중이다.
- 이 수정은 TEST/격리 Executor 경로의 프로세스 잠금 회복만 다룬다. callback 자체가 hang하면 해당 프로세스 종료 전까지 실행 슬롯이 점유되며, 실제 운영 Executor와 Docker daemon 권한 경계는 여전히 미완료·비활성이다.

### 2026-12-30 격리 Executor callback timeout과 잠금 유지

- TEST loopback Executor callback에 30초 기본 상한(격리 테스트에서만 조정 가능, 최대 120초)을 적용했다. 제한 시간 안에 결과가 없으면 HTTP 응답은 `unknown`이고 durable replay 상태는 `UNKNOWN_OUTCOME`으로 고정되어 동일 request를 다시 실행하지 않는다.
- timeout 응답 이후에도 callback이 실제로 끝날 때까지 단일 실행 잠금을 유지한다. callback 완료 또는 프로세스 종료 전에는 다음 실행을 허용하지 않아 timeout을 중복 실행 허가로 바꾸지 않는다. callback이 영구 정지하면 프로세스 종료 전까지 슬롯이 점유되는 liveness 제한은 남는다.
- Linux의 process-scoped `flock`은 유지한다. Windows에서는 named mutex 소유 전용 thread가 mutex를 acquire/release하도록 바꿔 callback thread와 HTTP handler 사이에서도 안전하게 release하고, 프로세스 강제 종료 시 OS가 잠금을 회수하게 했다. Windows 자식 프로세스 종료 회수 테스트와 callback timeout·잠금 유지·replay 차단 테스트가 통과했다.
- 변경 검증: executor transport 관련 20개 테스트 통과, 전체 backend pytest 218 passed/1 Linux 전용 bubblewrap skip, Ruff 전체 및 `compileall -q backend tests scripts alembic` 통과. 전체 테스트가 만든 Phase 6 JSON 증거의 일시적 차이는 원본 상태로 복원했다. commit `385b9a3fe1b0162426c9e75572c64ffd601f1a02` 기준 기본 CI `52769456586`, Linux Deployment Checks `52769456579`, Docker integration and security `52769456577` 전체 성공. 해당 Docker workflow에서 Gitleaks, runtime/dev pip-audit, runtime/Collector Trivy와 SBOM job도 성공했다.
- 운영 Executor와 운영 자동 복구는 여전히 비활성이다. callback timeout과 로컬 transport 잠금 검증은 운영 daemon 권한 경계 검증을 대체하지 않는다.

### 2026-12-30 Phase 9 일일 운영 보고 스케줄

- app의 기존 SQLite 관측 데이터를 읽어 최근 24시간 호스트 aggregate, enabled 서비스의 최신 Health 분포, incident 수, worker 표본, 예약 백업 상태 및 DB/WAL 크기를 JSON으로 투영하는 CLI를 추가했다. 호스트/서비스명, target URL, incident 본문, backup 이름/digest, 인증정보를 제외하는 부정 테스트가 포함된다.
- `scheduled-report.sh`는 HomePilot 전용 Compose app에만 `exec`하고 `flock`으로 중복을 막는다. 결과 schema와 금지 필드를 검증한 후 mode 0600 파일과 `latest.json`을 원자 배치하며, 정확한 HomePilot timestamp 이름의 90일 초과 보고서만 지운다. 매일 UTC 05:00 systemd timer/service 템플릿을 추가했으며 운영 활성화는 하지 않았다.
- Python 보고서 테스트 3개와 전체 backend pytest 221 passed/1 Linux 전용 bubblewrap skip, Ruff 전체, compileall이 통과했다. fake-Docker 격리 스크립트는 중복 방지, projection 필드 차단, 90일 보존 및 실패 전파를 통과했다. 전체 deployment shell tests 중 `deployment_lifecycle.sh`는 Windows/WSL 로컬에서 `RUNNER_TEMP`가 없고 disposable Linux Docker daemon 전용이므로 로컬에서는 실행되지 않았다. 대신 final code SHA `8b84bcc63fd23873278ef1ab231aaeac2c2f570a`의 기본 CI `52774139231`, Linux Deployment Checks `52774139189`, Docker integration/security `52774139162`가 전체 성공했다. Linux job에서 ShellCheck, 격리 deployment lifecycle, demo egress 검사도 통과했다. 실제 Ubuntu/systemd timer 활성화 및 예약 실행은 미검증이다. Full Soak은 실행하지 않았다.


### 2026-12-31 ?? ??? ?? ?? ?? ??

- IDLE ??? ???? ???? ?? ??? ?? ?? ?? ??? ????? ???? ???? ??? ?? ??? ????. ??? ? ?? ??? ?? ???? ?? ??? ?? ??? ???? ???. 5? ?? ?? ???? 7? ???? ? ?? ? ???? ???? ???? ? ??? ??? ??? ? ?? ???.
- ?? ? ??? ?? ??, ?? ?? ??, ??? ?? ??? ??? ????. ??? ?? ??? ???? ???? ?? ?? ????? ?? ??? ???. ???? ??? ????? ?? OS reduced-motion? ?? ?? ?? ??? ????.
- ?? FastAPI? ?? ?? Demo ??? ???? E2E?? ???? ? ??? ?? ? ???? ?? ?? ?? ???? ?? ???? ??? ?? ??? ????. ??? `artifacts/verification/autonomous/office-movement/meeting-room-desktop.png` ? `meeting-room-mobile.png`? ????. ? ???? ?? ????.
- Frontend Vitest 19?, ESLint, TypeScript typecheck, production build, ?? desktop/mobile Playwright 2?? ????. ? ??? ?? Demo? ?? ???? ???? ?? API ???GPU ????? FPS ??? ???.
- ? ??? ??? ??? ?? ????. ?? polygon ?? ??, ??/?? ?? ?? ??, ??? ?? ?? ??, ?? 30? ?? ??? ????. ?? Goal? ?? ????.


### 2026-12-31 ?? ?? ?? ?? ?? ??

- ??? ??? 5? ??? ???? ?? ???? ???? Canvas ???? ??? ???. ?? API Character ??? `WORKING`? ?? ???? ?? ?? ??, ?? ?? ?? ??? ??? ????. ??? execution ????? ?? ?????? ???? ???.
- ?? ?? ???/??? RUNNING? ?? ?? ??? UNKNOWN? ??? unit test? ????. Frontend Vitest 20?, ESLint, TypeScript typecheck, production build ??.
- ?? role? ?? ?? ????, ?? ???/?? ??? 30? ?? ?????? ?? ????.

### 2026-12-31 캐릭터 이동 pose atlas 연결

- 24종 고유 외형에 대응하는 투명 걷기 pose atlas를 추가했다. IDLE 캐릭터가 회의실 이동 중일 때만 걷기 pose로 바뀌고, 멈추면 기존 정지 외형으로 복귀한다. 첫 6종의 기존 animation atlas와 API 기반 역할 상태 전이는 그대로 둔다.
- 실제 `/demo/office` fixture의 desktop/mobile Playwright에서 걷기 texture 전환과 회의 공간 왕복을 확인했다. 이동 중 PNG는 `artifacts/verification/autonomous/office-movement/walking-pose-desktop.png`, `walking-pose-mobile.png`, 회의실 PNG는 `meeting-room-desktop.png`, `meeting-room-mobile.png`에 보존했다.
- 걷기 atlas는 선택 자산으로 처리한다. 다운로드 실패 부정 테스트에서 기존 canvas와 IDLE 이동이 유지된다.
- Frontend typecheck, ESLint, Vitest 20개, production build, 변경 영향 범위 Playwright 4개가 통과했다. 신규 atlas는 2.46 MB이며 office page chunk에서만 참조한다. 전체 브라우저 회귀는 아직 실행하지 않았다.
- 이 변경은 장식 이동을 더 분명히 하지만 완전한 frame animation은 아니다. 30종 전체 walk/work cycle, furniture collision, 서비스 실제 작업에 따른 공간 이동, GPU/30개 성능은 계속 미완료다.

### 2026-12-31 Linux Docker CI의 stale fixture race

- SHA `697be028e91737a6c7eff07c2cdc53c47b911c1b` 기본 CI `52781772608`은 전체 성공했다. Docker 통합·보안 run `52781772520`은 security-audit와 image-security가 성공했으나 pytest의 `test_stale_event_is_emitted_once_and_recovery_is_recorded`에서 `DATA_STALE` 2건으로 실패했다. Full Soak은 skip됐다.
- 원인은 이 단위 테스트가 `TestClient` lifespan을 시작해 실제 background service monitor의 stale 검사를 켠 상태로 같은 함수를 수동 호출한 것이다. 두 호출이 겹칠 수 있는 fixture에서 이벤트 단일 발생을 검사하고 있어 테스트 자체가 비결정적이었다. 서비스 monitor task가 필요 없는 사례라 DB schema를 직접 준비하고 detector를 순차 호출하도록 테스트를 고쳤다.
- 첫 후속 SHA `a11ccbd`는 test import 위치 오류로 pytest collection이 중단됐다. 기존 repo pattern과 맞게 `Base` import를 고친 `a14889d8fc968c419a857cf7252e3fdc473bf80b`에서 기본 CI `52782973176`과 Docker 통합·보안 `52782973201` 전체가 성공했다. Backend 221 passed/1 skipped이며 격리 Docker workflow의 Gitleaks checkout, runtime/dev pip-audit, Trivy, SBOM 및 daemon integration job도 통과했다. Full Soak은 skip됐다.
- 이번 변경은 제품 이벤트 처리 코드를 변경하지 않는다. Windows 기본 Python에는 `argon2`/Ruff 등 backend 개발 의존성이 없어 해당 테스트를 로컬 실행하지 못했고, Python compileall만 확인했다.

### 모바일 가상 사무실 pinch zoom 및 camera pan 저장

- `OfficeCanvas`가 두 pointer 거리와 중심을 사용해 확대/축소하며 확대 중심 아래 장면 위치를 유지한다. 축척은 65~160%이고 기존 office preferences에 확대율과 camera pan offset을 저장한다. 저장된 pan은 유한값과 ±4096 픽셀 범위로 검증하고, 화면 맞춤 동작은 zoom과 pan을 모두 초기화한다.
- Mobile Chromium CDP touch E2E는 100%에서 160%까지 확대하고 저장 설정을 확인한다. 별도 desktop/mobile browser E2E는 빈 바닥 영역을 끌어 pan한 뒤 localStorage 값과 reload 후 복원을 확인한다. 두 동작 모두 첫 구현에서 실패했으며 연결 뒤 통과했다. 실제 API를 호출하지 않는 데모 장면 캡처는 `artifacts/verification/autonomous/office-movement/camera-pan-desktop.png`와 `camera-pan-mobile.png`에 있다.
- 최종 로컬 검증: typecheck, ESLint(경고 0), Vitest 20개, production build 통과. 기본 `npm run e2e`: 40개 중 37개 통과, 3개 skip(Desktop mobile-only pinch 1개, 격리 FastAPI 미기동으로 live AI E2E 2개). 6 worker에서 WebGL 초기화 실패 2건을 관측해 기본 worker를 2로 제한했고, 이후 전체 suite가 통과했다. 이는 headless renderer 병렬 자원 경합과 일치하나 별도 profiler로 원인을 확정하지는 않았다. fixture suite의 일부 미mock API는 localhost:8094 ECONNREFUSED 로그를 내지만 관련 테스트는 통과했다.
- camera pan과 zoom은 브라우저 로컬 설정에만 저장한다. 실제 iOS Safari/실기기 제스처와 실제 GPU 성능은 검증하지 않았다.
- PWA E2E에서 Desktop/mobile emulation 모두 service worker가 정적 icon만 캐시하고 API probe는 offline 상태에서 network failure를 반환하는 것을 확인했다. API/세션 응답은 cache에 저장되지 않는다. 실기기 설치 prompt와 OS 별 lifecycle은 미검증이다.
- pinch 지원 및 Playwright worker 제한만 포함한 커밋 `c33f821aaa67332ffe744cf20be6ea0b97bb5cfc`는 원격 기본 CI `52786401943`, Docker 통합·보안 `52786402177` 전체 성공했다. camera pan 저장은 그 뒤 추가한 별도 로컬 변경이며, 이 결과는 아직 해당 최신 변경의 원격 검증을 의미하지 않는다.

### 2026-12-31 loopback timeout E2E race 보완

- 카메라 저장 커밋 `e627812465ec50dab30dd4daa0dd797e0e712663`의 기본 CI `52788380973`은 220 passed/1 failed/1 skipped였다. 실패는 `test_loopback_timeout_becomes_unknown_and_is_never_retried`가 50ms HTTP timeout 직후 executor fixture call count를 동기화 없이 읽어 0을 관측한 것이다.
- 이 테스트는 timeout 이후 실제 callback이 시작되었는지를 Event로 확인한 뒤, 재호출이 차단되고 Action이 `UNKNOWN_OUTCOME`으로 남는지 검사하도록 고쳤다. timeout 값이나 운영/제품 실행 동작은 변경하지 않았다. 전체 `tests/test_recovery_worker.py` 23개가 Windows `.venv`에서 통과했다.
- focused worker test 23개와 전체 backend pytest 221개가 통과했고 bubblewrap 전용 1개는 Windows에서 skip됐다. Ruff targeted check와 Python `compileall`도 통과했다. 해당 수정은 테스트 동기화와 증거 기록만 바꾸며 worker/executor 제품 코드는 그대로다.
- e627의 Docker 통합·보안 `52788381224`는 전체 성공했다. 기본 CI의 전체 재실행 결과는 이 race 보완 커밋에서 확인할 예정이다.
- 수정 커밋 `b0679c0a909f977e96349ddefc429c7fcfc91cb4`에서 기본 CI `52789757324`와 Docker 통합·보안 `52789757316`이 모두 전체 성공했다. 기본 CI의 pytest, Ruff, Compose 검사와 Docker workflow의 pytest, Gitleaks checkout, runtime/dev pip-audit, runtime/Collector Trivy, CycloneDX 및 격리 daemon 통합 검증이 성공했다.

### 2026-12-31 업무 역할 애니메이션 보완

- 가상 사무실 `WORKING` 캐릭터의 실제 sprite에 역할별 보조 모션을 연결했다. operator의 빠른 타이핑 리듬, engineer의 점검 기울임, analyst의 느린 시선 이동, archivist의 필기 리듬, coordinator의 제스처 리듬을 분리했다. 움직임 범위는 책상 슬롯 주변의 작은 픽셀 범위로 제한했다.
- 입력 상태는 기존 API 관측 `WORKING`만 사용한다. 서비스가 단지 RUNNING이거나 상태가 UNKNOWN/STALE이면 업무 애니메이션으로 바뀌지 않는다. OS/사용자 reduced-motion 설정과 화면 비활성 시 기존 정지 처리를 그대로 따른다.
- 검증: frontend typecheck, ESLint, Vitest 20개, production build 및 desktop/mobile의 상태 표현 Playwright 2개 통과.
- 제한: 단일 업무 sprite의 위치/기울기 보조 모션이며 캐릭터별 팔·손 프레임 애니메이션이나 GPU 성능 검증은 아니다. 가구 충돌, 공간 간 이동 및 실제 GPU/실기기 성능은 미완료로 유지한다.
- 앞선 SHA `9b8f46d7f721eec7281fa80f08bb002ff3dcfc30`의 기본 CI `52790904088` 및 Docker 통합·보안 `52790903856`은 모두 전체 성공으로 완료됐다. 이번 업무 역할 모션 변경은 그 뒤의 로컬 변경이므로 해당 Actions 결과가 이번 변경을 검증한 것으로 보지 않는다.
- SHA `56b28be28e0cecbec71d98366420c7262b942aef`의 Docker 통합·보안 run `52791872105`에서 `test_executor_callback_timeout_returns_unknown_without_releasing_execution_lock`가 시간 race로 실패했다. 보안 감사와 runtime/Collector 이미지 Trivy·SBOM job은 성공했지만 Docker 통합 전체는 실패로 기록한다. callback의 250ms sleep이 runner 부하 중 응답 처리와 경합해, `unknown` 결과를 읽을 때 callback이 먼저 끝나 lock이 풀릴 수 있었다. 검증 조건을 유지하고 callback 시작/완료를 Event로 제어하도록 테스트만 수정했다. Windows targeted 및 전체 해당 모듈 20개, Ruff, compileall은 통과했고 수정 SHA CI는 아직 확인 전이다.
- SHA `56b28be28e0cecbec71d98366420c7262b942aef` 기본 CI run `52791872233`에서는 `test_aggregate_history_chooses_resolution_and_requires_admin`가 host collector startup과 테스트 fixture의 동일 host INSERT race로 실패했다. 테스트가 실행 흐름을 완화하지 않도록 host fixture를 `TestClient` startup 전에 생성하도록 수정했다. 관련 backend 테스트 23개, Ruff, compileall은 통과했다. 선행 수정 SHA `6045fe2281f4701c4882226fbdd2a36e72bc69fa`의 CI는 실행 중이며, 두 race 수정이 모두 들어간 다음 SHA의 전체 CI 결과를 별도로 확인한다.
- 최종 수정 SHA `78d513e413622c1e5b9bbc192d4cefa3cd951db9`에서 기본 CI run `52792863196` 및 Docker 통합·보안 run `52792863338`이 모두 전체 성공했다. Linux deployment checks run `52792590988`은 직전 코드 변경 SHA `6045fe2281f4701c4882226fbdd2a36e72bc69fa`에서 성공했다. 최종 SHA에서 pytest/Ruff/Compose, Gitleaks checkout, runtime/dev pip-audit, runtime·Collector Trivy, CycloneDX SBOM, 격리 daemon negative/recovery 테스트가 성공했다. 수동 Full Soak job은 push workflow에서 skip이며 이번에 실행하지 않았다. 전체 Git 이력 Gitleaks, Trivy DB revision 확인, Full Soak 및 실제 GPU/실기기 검증은 여전히 미완료다.

### 2026-12-31 고정 장식물 배치 충돌 보완

- 사무실 장면에 고정으로 그리는 식물 두 줄의 위치를 배치 모델에 반영했다. 저장 좌표를 Pixi 캐릭터 발 위치와 맞춰 저장 위치 복원, 신규 서비스 자동 배치, 마우스 드래그 및 키보드 이동에서 식물 주변 여유 공간을 검사한다. 회의실 장식 이동도 좌우 접근 경로를 이용해 식물 줄을 가로지르지 않게 했다. 장식 표시를 끈 화면에는 충돌 제한을 적용하지 않는다.
- 검증: frontend typecheck, ESLint, Vitest 22개, production build, Playwright 데스크톱/모바일 배치 회귀 2개가 통과했다. 테스트는 격리된 fixture 화면을 사용했으며 실제 API나 GPU 성능은 측정하지 않았다.
- 제한: 충돌 대상은 고정 식물 위치다. 전체 가구/벽 geometry, 경로 탐색, 방 간 이동, 캐릭터 간 동적 회피 및 서비스 실제 작업에 따른 이동은 미완료다. 전체 Goal을 계속 진행한다.

### 2026-12-31 고유 캐릭터 걷기 프레임 연결

- 총 30개 캐릭터 identity에 실제 walking pose를 연결했다. 기존 6종은 6×2 legacy walking atlas, 추가 24종은 각자 대응하는 6×4 walking A/B atlas를 사용한다. 보행 프레임은 180ms 간격으로 바뀌고, 실제 장면에서 IDLE 캐릭터가 회의실로 이동할 때만 사용한다. 걷기 종료 시 기존 idle pose로 돌아간다.
- 24종 고유 idle 및 WORKING pose atlas는 새 버전으로 교체해 걷기 atlas와 identity 순서를 맞췄다. 업무 상태의 기존 역할별 보조 모션은 그대로 두었으며, 건강 상태만으로 WORKING을 추론하지 않는다.
- 로컬 검증: typecheck, ESLint, Vitest 23개, production build, 5/10/30 서비스 desktop/mobile layout E2E, 실제 API 상태 fixture E2E, 회의실 이동 및 optional atlas 실패 fallback E2E 통과. 이미지 증거는 `artifacts/verification/product/office-30/`, `artifacts/verification/product/character-work-poses/`, `artifacts/verification/autonomous/office-movement/`에 있다.
- asset 최적화: 다섯 atlas를 lossless WebP로 변환하고 Pillow RGBA decode 픽셀 비교를 실행해 각 변환이 픽셀 단위로 동일함을 확인했다. 합계는 PNG 10,262,788 bytes에서 WebP 5,737,320 bytes로 44.1% 줄었다. production build 뒤 desktop/mobile Chromium에서 5/10/30 서비스 office, API 상태 화면, optional walking atlas 실패 fallback Playwright가 통과해 브라우저 표시를 재확인했다.
- 제한: 두 프레임 걷기는 단순 왕복 보행 cycle이다. 반복 팔/손 업무 프레임 애니메이션, 전체 가구/벽 collision과 경로, 방 간 상태 기반 이동, GPU 성능 및 30개 서비스 목표 FPS는 미완료다. 전체 Goal을 계속 진행한다.

### 2026-12-31 워크스테이션 가구 간격 보정

- 서비스 자리 간 세로 충돌 기준을 실제 procedural desk/chair cluster의 101px footprint에 7px 여유를 더한 108px로 조정했다. 저장 배치, 자동 서비스 배치, 드래그/키보드 편집은 기존 공통 availability 검사를 사용하므로 같은 조건을 적용한다. 수평 기준 128px도 실제 116px desk 폭과 여유를 포함한다.
- 검증: frontend typecheck, ESLint, Vitest 24개, production build, desktop/mobile 편집 저장·복원 및 30서비스 혼잡 배치 E2E 4개 통과. 단위 테스트에서 100px 세로 간격 거부와 108px 간격 허용, 기본 10서비스 layout 유효성을 확인했다.
- 이 검사는 서비스 workstation cluster끼리만 대상으로 한다. 배경 artwork의 모든 소파/벽/회의실 객체, 경로 탐색과 캐릭터 간 동적 충돌은 아직 모델링하지 않았다.

### 2026-12-31 office preview short rendering sample

- On production preview build from source commit `2edb9a55522eba9ef08f7188bd39225a923eacb9`, ran Chromium headless at 1440x1000 / DPR 1 using ANGLE SwiftShader. This was the local synthesized demo (`small`/5, `ten`/10, `thirty`/30 services), with 2-second warmup and eight one-second samples per scenario; API request count and page errors were both zero.
- Recorded ticker average was 30 FPS for each scenario. Average recorded frame-mean was 33.94 ms (5), 33.94 ms (10), and 34.09 ms (30); maximum recorded frame was 50.1 ms, 50.1 ms, and 83.3 ms respectively. These are renderer instrumentation samples, not a physical-GPU benchmark. The ticker is capped at 30 FPS, so 30 is the cap, not evidence of headroom.
- `performance.memory` estimate remained 11.9 MB (5), 14.3 MB (10), and 13.4 MB (30) across the sample window. This Chromium estimate is not browser process RAM and does not establish long-term heap stability. Browser CPU, physical GPU, API-backed service rendering and resource-release behavior remain unmeasured.
- Machine-readable evidence: `artifacts/verification/product/performance/office-rendering-5-10-30.json`. This is a short comparison artifact and does not complete the final performance/soak criteria.

### 2026-12-31 관측된 작업 상태의 책상 복귀 이동

- 가상 사무실 `CharacterState`가 `WORKING` 또는 `SUCCESS`로 전환되고 캐릭터가 장식용 회의 경로에 있을 때, 마지막 위치에서 본인 워크스테이션으로 돌아오도록 렌더 경로를 연결했다. 회의실은 중앙 출입구로 빠져나온 뒤 열린 통로와 책상 접근 경로를 따른다. 도착 뒤 기존 역할별 WORKING 동작 또는 SUCCESS 표시가 적용된다.
- `UNKNOWN`, `WARNING`, `ERROR`, `OFFLINE`을 작업 성공으로 취급하지 않으며 이 새 복귀 동작의 트리거로 쓰지 않는다. API 상태 매핑과 서비스 Health 상태 분리는 그대로 유지된다.
- 검증: model 테스트에서 회의실 출입구·통로 경로 및 책상 도착 확인, Vitest 전체 25개, typecheck, ESLint, production build, desktop/mobile Playwright E2E 2개 통과. 스크린샷: `artifacts/verification/autonomous/office-movement/working-return-desktop.png`, `working-return-mobile.png`.
- 이 E2E는 합성 `/demo/office` fixture 흐름이다. 실제 FastAPI 응답의 실시간 상태 변경은 검증하지 않았다. 전체 가구/벽 충돌, lounge 및 독립 방 navigation, 여러 캐릭터 경로 충돌, 실제 GPU/장기 성능은 여전히 미완료다.

### 2026-12-31 격리 Docker Gateway 통합 결과

- GitHub-hosted Linux ephemeral Docker daemon에서 SHA `a955e84081fbabc3373591f4281b028cdd483fd7` 통합 workflow run `52808238245` 전체가 성공했다. Gateway·Collector 준비, 인증 없는 Collector 요청 거부, RUNNING/HEALTHY 및 STOPPED 투영, 컨테이너 restart count, 중지 후 시작 복구, Collector 연결 중단/복구, Gateway 중단 시 STALE 및 복구, 삭제 후 미발견, 재생성 후 논리 서비스 ID 유지가 통과했다.
- 실제 API 요청 p95: 5 컨테이너 6.250ms, 10 컨테이너 6.247ms, 30 컨테이너 6.550ms. 평균은 각각 5.273ms, 5.528ms, 5.513ms였고 수집 누락·논리 ID 중복은 모두 0이다. 이 값은 GitHub runner 격리 부하의 단기 API 측정이다.
- Collector와 HomePilot API의 안정 projection field가 일치했고 민감 label/environment 값은 API projection에 나타나지 않았다. 동적 CPU/RAM/network/block I/O 숫자 자체를 daemon과 API 간 비교한 검증은 하지 않았다.
- 보안 job에서 Gitleaks checkout, runtime/dev pip-audit, runtime·Collector Trivy, CycloneDX SBOM이 통과했다. 기본 CI의 backend/frontend, Compose, runtime build 및 Playwright 전체도 같은 SHA에서 통과했다.
- 정제된 runner 증거: `artifacts/verification/product/docker-integration/docker-integration.json`. 이는 운영 Docker daemon 권한 경계를 검증하지 않으며 운영 Collector는 계속 비활성이다.

### 2026-12-31 가상 사무실 복귀 경로 시간 보정

- 복귀 경로의 각 구간에 동일한 시간을 배분하던 모델을 구간 길이 비례로 바꿨다. 짧은 출입구 구간과 긴 중앙 통로가 같은 시간을 차지하지 않도록 했다. 상태 해석과 복구 의미는 바꾸지 않았다.
- 기존 waypoint 개수 기반 모델에서 실패하는 회귀 검사를 추가한 뒤 수정 후 통과했다. 전체 Vitest 26개, TypeScript typecheck, ESLint, production build, 데스크톱·모바일 fixture Playwright 2개가 통과했다. 브라우저 캡처: `artifacts/verification/autonomous/office-movement/working-return-desktop.png`, `working-return-mobile.png`.
- 증거는 합성 `/demo/office` 흐름이다. 실제 FastAPI 상태 변경, 전체 가구·벽 충돌 회피, 방 이동 또는 물리 GPU 성능을 입증하지 않는다.

- 추가 단위 검증에서 기본 30개 책상 각각과 회의 좌석 5곳의 복귀 경로를 50ms 간격으로 표본화했다(총 2,100 frame). 현재 모델에 선언된 고정 화분 장애물과 겹치는 표본은 없었다. 이는 임의 가구·벽 geometry의 충돌 회피 증거는 아니다.
- 이 보완 후 전체 Vitest 27개와 ESLint가 통과했다. 앞서 같은 코드 변경에서 typecheck, production build 및 데스크톱·모바일 복귀 E2E 2개도 통과했으며, 이번 단위 테스트 추가는 화면 코드나 API 계약을 변경하지 않았다.

### 2026-12-31 예약 운영 timer의 UTC 고정 및 Linux 정적 검증 추가

- 백업, 운영 보고서, 주간 격리 복원검증 systemd timer의 `OnCalendar`에 UTC를 명시했다. 호스트의 `/etc/localtime` 설정에 따라 예약 시간이 달라지는 모호성을 없앤다.
- Linux Deployment Checks에 `systemd-analyze calendar`를 사용하는 계약 검사를 추가했다. 세 timer 각각에 대응 service, `Persistent=true`, randomized delay, UTC calendar, 저장소 내 실행 스크립트가 존재하는지 검증한다. 정적 계약 검증일 뿐 Ubuntu timer 설치·활성화·재부팅 후 실행을 뜻하지 않는다.
- Windows 개발 환경에는 `systemd-analyze`와 ShellCheck가 없어 로컬 통과로 표시하지 않는다. Linux workflow 결과를 확인한 뒤 완료 매트릭스 상태를 갱신한다.

### 2026-12-31 Worker heartbeat 7일 추세 조회 연결

- 기존 관리자 전용 Worker history API의 1~168시간 범위를 재사용해 Preferences 화면에 24시간/7일 선택을 추가했다. 기본값은 기존 24시간이며, 7일은 48개 구간의 마지막 표본으로 표시한다. 빈 구간은 계속 미수집으로 표시해 정상 상태로 추정하지 않는다.
- 프론트엔드 API 요청, 기간에 맞는 제목 및 구간 설명, 모바일 레이아웃을 연결했다. API 회귀 테스트는 168시간 범위와 인증 요구 및 169시간 거부를 확인한다. fixture E2E는 범위 전환과 48개 timeline 표시를 확인한다.
- 검증: frontend typecheck, ESLint, Vitest 27개, production build, Preferences desktop/mobile Playwright 2개, worker history backend API pytest 1개 통과. PowerShell의 npm shim 차단은 실행 정책 변경 없이 npm.cmd를 사용해 해결했다.
- 제한: 30일 전체 heartbeat 추세, 실운영 표본량과 API 최대 응답, Ubuntu 운영 timer는 검증하지 않았다. 10,000행 응답 상한 및 API의 truncated 표시는 유지된다.

### 2026-12-31 Worker heartbeat 30일 집계 추세

- 기존 30일 SQLite 보관 표본에 관리자 전용 `/api/v1/automation/workers/trend?days=30`을 연결했다. 원시 24시간/7일 endpoint는 유지하고, 장기 endpoint는 Worker별 48개 버킷에 가장 최근 상태만 반환한다. UI에서 30일/15시간 구간 추세로 전환한다.
- 조회 범위는 설정된 Worker health retention을 넘으면 HTTP 422로 거부한다. 원본 DB cursor 순회는 500,000행으로 제한하며 제한 도달을 응답 `truncated`로 명시한다. 빈 bucket은 정상으로 추정하지 않는다.
- 검증: trend service에서 버킷별 최신 상태, Worker 분리, 원본 제한 및 truncated 검증; API에서 관리자 인증, 30일 bucket metadata, 잘못된 기간 및 7일 보관 설정의 30일 요청 거부 검증. Frontend typecheck, ESLint, Vitest 27개, production build와 Preferences desktop/mobile Playwright 2개 통과.
- 제한: 이 테스트는 합성 SQLite 표본 기반이다. 실제 운영 30일 표본 분포, 500,000행 상한에 대한 대형 DB 성능 및 Ubuntu 운영 DB 상태는 검증하지 않았다.

### 2026-12-31 상태 기반 책상 복귀 경로의 가구 충돌 회피

- 실제 API에서 확인된 WORKING/SUCCESS 상태로 캐릭터가 복귀할 때, 16px 격자 경로를 상태 전환 순간에 한 번 계산하도록 연결했다. 경로 탐색은 다른 책상·의자 footprint와 고정 화분 여유 영역을 피하며, 프레임 업데이트에서는 기존 경로만 보간한다. 경로를 찾지 못한 경우 레거시 fallback이 남아 있으므로 모든 사용자 배치에서 충돌 회피가 보장된다는 의미는 아니다.
- 30개 기본 좌석 × 회의 좌석 5곳 경로를 25ms 간격으로 샘플링해 책상/화분 충돌이 없는지 확인했다. Vitest 전체 28개, TypeScript typecheck, ESLint, production build, 데스크톱/모바일 Playwright 복귀 흐름 2개 통과.
- IDLE 회의 방문도 상태별로 캐시된 경로를 사용한다. 책상/의자 아래쪽 이탈 지점에서 회의 좌석까지 이동하고 반대 경로로 복귀한다. 30개 좌석 × 5개 회의 좌석 왕복을 25ms 간격으로 샘플링했고, 전체 Vitest 29개와 데스크톱·모바일 회의 방문 및 상태 복귀 E2E 4개를 통과했다. 사용자 배치·장애물 구성 변경 때 장면이 다시 그려질 때만 경로를 다시 계산한다.
- 이 변경은 가상 사무실의 모든 캐릭터 이동, ambient 회의 동선, 임의 사용자 배치, 벽/가구 전체 geometry, GPU 및 장시간 브라우저 자원 측정을 완성하지 않는다. 전체 제품 Goal은 계속 미완료다.

### 2026-12-31 실제 FastAPI 관측의 가상 사무실 화면 반영

- `phase8_integration_demo.py office` 격리 시나리오를 추가했다. 테스트 프로세스 한정 관측 fixture가 기존 서비스 수집 loop에 `IDLE` → `RUNNING` → `SUCCESS`를 제공하며, 기존 SQLite observation 저장과 `/api/v1/characters/states`를 거쳐 실제 브라우저 polling 화면까지 전달한다. 운영 adapter, production API, 운영 서비스는 바꾸지 않았다.
- 로컬 Playwright 실행에서 임시 관리자 로그인, 서비스 등록, 수집기 관측, 실제 상태 API 전환과 사무실 UI 상태 갱신이 성공했다. 요약 JSON은 `artifacts/verification/autonomous/live-office/phase6e-office-browser.json`, 상태 단계 증거는 `phase8-office-state-flow.json`, 화면은 `phase8-live-office-working.png` 및 `phase8-live-office-success.png`에 저장했다. 화면을 열어 실제 API가 반환한 WORKING/SUCCESS 상태와 서비스 세부 정보를 확인했다.
- 이 브라우저 증거는 loopback 테스트 fixture로 생성한 상태이며 실운영 서비스 데이터가 아니다. 캐릭터의 상태별 위치 이동 자체에 대한 새로운 통과 주장은 하지 않는다. 상태 수집과 API→UI 연동 증거만 추가됐다.
- 같은 SHA `76561caf8aef96f3c304af2f5d4368a54abeb45e`에서 기본 CI [52825929148](https://github.com/bangcepslabs/HomePilot/actions/runs/52825929148), Linux Deployment Checks [52825929331](https://github.com/bangcepslabs/HomePilot/actions/runs/52825929331), Docker integration and security [52825929341](https://github.com/bangcepslabs/HomePilot/actions/runs/52825929341)가 모두 성공했다. Linux workflow의 `browser-integration-demo`도 성공했고 manual/automatic/circuit/office 요약 JSON 및 화면을 `artifacts/verification/autonomous/linux-76561/`에 내려받아 보존했다. Docker workflow의 Full Soak job은 skip 상태로, 이번 단계에서는 장기 Soak을 수행하지 않았다.
- 기존 manual/automatic/circuit 시나리오는 이번 변경 후 재실행하지 않았다. 전체 제품 Goal은 계속 미완료다. 운영 관측, 상태 변화에 따른 실제 이동 animation, 임의 배치·전체 충돌 회피, 물리 GPU 성능 및 Full Soak은 별도 미완료 항목이다.


### 2026-12-31 실제 API 연동 가상 사무실 모바일 증거 보완

- 기존 격리 `phase8_integration_demo.py office` 시나리오를 재사용해 실제 FastAPI, 임시 SQLite, 서비스 수집 loop 및 `/api/v1/characters/states` polling을 검증했다. 브라우저 API 응답 가로채기나 DB 직접 삽입은 사용하지 않았다.
- 데스크톱에서 실제 관측된 `WORKING` 상태를 확인한 다음 390×844 모바일 viewport로 전환했다. 문서 폭이 390px 이하인지 확인하고 실제 수집 loop가 `SUCCESS`로 바뀐 뒤 UI가 갱신되는 것을 확인했다. E2E 2개 중 해당 live API 시나리오 1개 통과, 1개 기존 격리 시나리오 skip; frontend typecheck, ESLint, Vitest 29개 통과.
- 증거: `artifacts/verification/autonomous/live-office/phase8-office-state-flow.json`, 데스크톱 `phase8-live-office-working.png`, 모바일 `phase8-live-office-success-mobile.png`. 화면에는 생성된 테스트 서비스 이름과 상태만 보이며 인증정보는 없다. Worker 예상치 못한 오류 및 Executor 호출은 0건이다.
- 이는 `LOOPBACK_TEST_FIXTURE` 기반 API→UI 연동 증거다. 운영 서비스 관측, 실제 서비스 업무 의미, 캐릭터 이동 애니메이션, 전 화면 모바일 호환 및 Full Soak을 입증하지 않는다. 전체 Goal은 미완료 상태다.
- 후속 workflow 완료 확인: SHA `3fe1b31bd1b15432a2af282035f1149a94b8b0f1`에서 기본 CI [52827575874](https://github.com/bangcepslabs/HomePilot/actions/runs/52827575874), Deployment Linux Checks [52827575964](https://github.com/bangcepslabs/HomePilot/actions/runs/52827575964), Docker integration and security [52827576046](https://github.com/bangcepslabs/HomePilot/actions/runs/52827576046)가 모두 성공했다. 기본 CI backend/frontend/browser integration, Linux deployment-scripts/isolated-lifecycle/demo-network-egress, Docker integration/image-security/security-audit가 통과했다. `full-soak-once`는 수동 장시간 실행 조건에 따라 skip됐으며 이번에 Full Soak은 실행하지 않았다.

### 2026-12-31 경로 부재 시 가상 사무실 모션 fail-closed

- 경로 계산 결과가 없는 경우 IDLE 회의 방문과 WORKING/SUCCESS 책상 복귀에서 legacy 직선 fallback을 사용하지 않도록 변경했다. 안전 경로가 없는 장면에서는 캐릭터가 현재 위치를 유지하고, 완료 시간 경과만으로 목적지에 순간 이동하지 않는다.
- 단위 회귀에서 실패 경로가 경유·도착으로 바뀌지 않는 것을 확인했다. Frontend Vitest 31개, typecheck, ESLint, production build 통과. 기존 desk/meeting 이동 Playwright는 desktop/mobile 4개 통과했다.
- 이는 안전 경로 부재에서의 동작만 고친 것이다. 전체 배경 artwork의 벽/가구 geometry와 임의 저장 배치, 여러 캐릭터 동시 경로 충돌은 여전히 모델링 및 검증이 필요하다.
- 안전 경로 변경의 최신 원격 검증은 SHA `8a3b136b60161d9708f2f67216ff4850bbd67562` 기준이다. 기본 CI [52829317244](https://github.com/bangcepslabs/HomePilot/actions/runs/52829317244) 전체 성공. Docker integration and security [52829317386](https://github.com/bangcepslabs/HomePilot/actions/runs/52829317386) 전체 성공: Gitleaks/runtime·dev pip-audit, runtime·Collector Trivy, CycloneDX, Docker daemon integration negative/recovery tests가 성공했다. `full-soak-once`는 skip됐고 장시간 Full Soak은 수행하지 않았다.
### 2026-12-31 AI Runner 자식 프로세스 자원 상한 연결

- 기존 bubblewrap OS 격리 안쪽에 `prlimit` 실행을 추가했다. AI CLI와 하위 프로세스는 address space 2 GiB, CPU 180초, 파일 크기 32 MiB, open file 64개, core dump 0을 상속한다. 기존 wall-clock timeout 및 출력 제한은 그대로 유지한다. `bwrap` 또는 `prlimit`이 없으면 provider를 unavailable로 닫는다.
- Linux 전용 probe는 실행된 자식 프로세스의 실제 `getrlimit` 값을 비교하도록 확장했고 Deployment Checks가 bubblewrap·ShellCheck·util-linux를 설치하도록 했다. Windows 로컬은 전체 pytest 223 passed/1 Linux-only skipped, Ruff 및 compileall 통과다. Linux deployment job은 같은 SHA에서 sandbox probe, ShellCheck, Bash syntax, isolated lifecycle, demo egress를 통과했다.
- 코드 SHA `7b819cd2fe423fac5a0dd3c76c253974293da38c`에서 기본 CI [52832199734](https://github.com/bangcepslabs/HomePilot/actions/runs/52832199734), Linux Deployment Checks [52832199624](https://github.com/bangcepslabs/HomePilot/actions/runs/52832199624), Docker integration and security [52832199733](https://github.com/bangcepslabs/HomePilot/actions/runs/52832199733)가 모두 전체 성공했다. Docker job의 Gitleaks checkout, runtime/dev pip-audit, runtime·Collector Trivy, CycloneDX SBOM 및 격리 Docker 통합도 성공했다. Push-triggered Full Soak은 skip됐다.
- 외부 AI 호출, token 전달 및 운영 Compose 활성화는 없다. Probe는 자식 프로세스의 실제 resource limits를 검사했으며 provider 호출 자체를 검증하지 않는다.

### 2026-12-31 Docker daemon AuthZ HTTP 경계 prototype 및 격리 검증 추가

- Docker AuthZ plugin protocol을 처리하는 Linux stdlib Unix-socket service prototype을 추가했다. TLS subject `homepilot-collector`에는 고정 API v1.41 container list/inspect/non-stream stats GET만 허용하며, 비-TLS/알 수 없는 identity, write/control/exec, body, query/path 변형 및 Upgrade 요청은 기본 거부한다. `homepilot-admin`은 daemon 전권 identity이므로 해당 인증서 유출 시 daemon-wide 권한이 생긴다. Gateway projection은 계속 민감 inspect 필드를 제거해야 한다.
- systemd, daemon config fragment, plugin spec은 적용 템플릿으로만 저장했다. Ubuntu daemon 설정이나 서비스를 변경하지 않았다. Docker AuthZ가 native gRPC 및 HTTP Upgrade 이후 stream을 보호하지 않는다는 한계 때문에 이를 완성된 운영 권한 경계로 간주하지 않고 운영 Collector 기본 비활성 상태를 유지한다.
- GitHub-hosted Linux runner의 disposable nested daemon에서 TLS identity별 실제 Docker list/inspect/stats, create 거부, unknown identity 거부, encoded path 거부 및 차단 뒤 daemon 상태를 확인하는 독립 workflow job을 추가했다. 기존 Docker integration job과 분리해 AuthZ 실패가 Collector/Gateway 회귀 결과를 가리지 않도록 했다. 새 Linux 검증 job은 아직 실행 전이며 결과는 미확인이다.
- 로컬 결과: AuthZ 정책 단위 테스트 5 passed, Linux Unix-socket wire 테스트 1 skipped(Windows), compileall 및 Compose profile config 통과, `git diff --check` 통과. 전체 pytest는 현재 선택된 Python 3.11 환경에 SQLAlchemy/argon2 등 프로젝트 의존성이 없어 collection 단계에서 18개 모듈 오류로 실행 불가했고, Ruff 모듈도 설치되어 있지 않았다. 운영/개발 의존성은 설치하지 않았다. 전체 CI에서 보완 검증해야 한다.
- 첫 AuthZ daemon workflow `52836935492`는 policy 검증 전 인증서 복사 단계에서 실패했다. 제한 artifact의 오류 코드는 `dind_tls_material_not_ready`였다. 첫 harness는 docker-library `docker:dind`가 실제로 사용하는 `/certs/ca/` 경로 대신 존재하지 않는 경로를 찾았다. 이를 고친 두 번째 workflow `52837514244`는 admin client cert 발급에서 실패했다. 이 실패는 `/certs/server/key.pem`(server leaf private key)을 CA private key로 잘못 사용한 harness 오류다. CA cert/key 경로를 공식 entrypoint와 일치하는 `/certs/ca/cert.pem`, `/certs/ca/key.pem`으로 바로잡았다. daemon policy 결과로 해석하지 않으며 다음 Linux workflow에서 다시 확인한다.
- 수정 후 workflow `52837750662`에서는 인증서 준비가 지나갔지만 TLS daemon readiness가 `ConnectionRefusedError`로 timeout됐다. workflow 내 다른 job과 AuthZ daemon job을 계속 분리했다. nested daemon 자체의 종료 상태 및 error/fatal/plugin 로그 요약을 제한 artifact에 포함하도록 보완했으며, 운영 정보·인증서·요청 응답은 수집하지 않는다. 실제 daemon enforcement는 여전히 미검증이다.
- `d215d18`의 AuthZ runner artifact에서는 nested daemon이 exit code 1로 끝난 사실은 확인됐지만, 진단 필터가 containerd의 정상 plugin-loading 줄을 담아 실제 원인 줄을 놓쳤다. filter를 error/fatal/failed 및 authorization 관련 줄로 좁혀 다시 실행한다. `d215d18`의 AuthZ job은 실패로 남아 있고, 최신 보안/image 검사들은 별도 job 결과로 확인한다.
- `5494b22`의 제한 artifact에서 원인이 확인됐다. nested daemon이 HomePilot spec 파일을 Docker plugin discovery 경로 밖에서 직접 로드하려다 `plugin ... not found`로 종료됐다. spec을 `/etc/docker/plugins/homepilot-authz.spec`에 read-only bind mount하고 dockerd에는 `homepilot-authz` plugin ID를 넘기도록 수정했다. 이는 테스트 harness 로딩 방식 오류이며 AuthZ 정책을 완화하지 않았다. Linux daemon 테스트는 spec discovery 이후 아직 미검증이다.
- `94026e8`의 AuthZ artifact에서는 Docker daemon이 실행 중이었지만 실제 AuthZ callback을 `authorization_request_invalid`로 거부했다. raw callback을 보존하지 않고 필수 field 누락/형식 오류만 구분하도록 fail-closed validation code와 단위 테스트를 추가했다. 다음 run에서 callback schema mismatch 여부를 최소 증거로 식별한다.
- `696d5ad`의 실제 daemon artifact는 `RequestUri` field를 요구한다고 밝혔다. HomePilot handler가 `RequestURI`라고 잘못 가정한 API contract 구현 오류였다. Docker Moby AuthZ wire JSON의 `RequestUri` 및 `RequestHeaders` 이름을 반영하고, header map 누락/비객체를 거부하면서 Upgrade 검사를 유지하도록 수정했다. 이전 daemon 통합 실패는 이 프로토콜 field mismatch로 확정됐으며, 새 SHA에서 실제 list/inspect/stats 및 mutation denial을 재검증한다.
- `48bf8c4`의 daemon callback schema 오류는 해소돼 다음 Docker CLI 단계까지 도달했다. 다만 해당 단계가 `command_failed:docker:1`로 실패했고 기존 artifact에는 stderr가 없어 원인은 미확인이다. test-only Docker CLI 오류 마지막 한 줄을 토큰/비밀값 패턴 제거 후 제한 길이로 evidence에 남기도록 보완한다. daemon 결과를 추정하지 않는다.
- `1d800ae`의 실패 artifact에서 Docker CLI가 `--host https://127.0.0.1:<port>`를 거부한 것이 확인됐다. Python HTTPS probe와 Docker CLI endpoint 문법을 분리해 CLI에는 `tcp://`와 `--tlsverify`를 함께 사용하도록 수정했다. 인증서와 daemon 권한 검증은 변경하지 않았다.
- `04e26b5`의 최신 disposable daemon AuthZ job은 run `52840903285`에서 성공했다. 실제 daemon response 기준 TLS admin identity가 테스트 daemon을 관리했고 `homepilot-collector` identity의 container list/inspect/stats는 허용됐다. Collector create, unknown TLS identity, encoded path는 daemon AuthZ에서 거부됐고 denied create 뒤 probe 외 새 컨테이너는 없었다. 결과 artifact는 `docker-authz-daemon-evidence`이며 inspect response/private keys는 저장하지 않았다.
- 이 결과는 격리 daemon의 Docker HTTP AuthZ 정책 검증이다. gRPC/Upgrade stream 제한, admin certificate 운영 수명주기, 기존 host Docker CLI identity 이관, systemd service의 실제 Ubuntu 호환성 및 운영 daemon 권한 경계는 여전히 미완료다. 운영 Collector/Executor는 계속 비활성이다.
- 기준 SHA `65d499ee45965b2b98a27cbbbfddc5b2c8b36a6a`에서 기본 CI run `52841225084`, Linux Deployment Checks run `52841225086`, Docker integration and security run `52841225261`가 모두 완료/성공했다. Docker job의 기존 integration, Gitleaks 및 runtime/dev pip-audit, runtime·Collector Trivy와 CycloneDX SBOM, disposable daemon AuthZ job이 통과했다. Push-triggered Full Soak은 수동 실행 조건으로 skip됐다.

### 2026-12-31 가상 사무실 5/10/30 렌더링 자원 묶음 및 동일 조건 표본

- 각 서비스마다 별도 cache texture로 만들던 책상 가구 Graphics 30개를 하나의 공유 Graphics로 묶었다. 상태색이 바뀌는 모니터 화면은 별도 Graphics에 배치하여 서비스 상태 표시를 유지했다. 사무실 배경은 기존 cached texture로 유지하며, 캐릭터·상태 API 동작은 변경하지 않았다.
- 브라우저 E2E 계측은 1440×1000 viewport, DPR 1, reduced-motion 해제, 장면당 2초 warmup 및 8개의 1초 표본으로 고정했다. 결과는 `artifacts/verification/product/office-performance/rendering-desktop.json`에 저장했다. renderer는 Windows Chrome headless의 ANGLE SwiftShader였고 5/10/30 모두 ticker FPS 30을 기록했다.
- frame mean은 각각 33.98ms, 33.96ms, 34.06ms였다. 이전 artifact의 33.94ms, 33.94ms, 34.09ms와 사실상 차이가 없다. 현재 표본별 평균 p95는 33.44/33.42/33.40ms이고 최악 표본 frame은 50.1/50/100ms다. ticker가 30FPS로 제한되어 있어 FPS는 실제 처리 여유를 말해주지 않으며 이 측정에서 성능 개선은 입증되지 않았다.
- 검증: frontend typecheck, ESLint, Vitest 31개, production build 및 5/10/30 브라우저 계측 E2E 통과. 계측 첫 시도는 의도한 표본 시간에 비해 Playwright 기본 30초 제한이 짧아 실패했으며, 해당 계측 테스트에 60초 상한을 설정한 뒤 성공했다. 화면 캡처는 같은 경로의 `5-services-desktop.png`, `10-services-desktop.png`, `30-services-desktop.png`다. 측정은 fixture 화면, 단일 데스크톱 viewport, SwiftShader에 한정되며 CPU/RAM, heap 안정성, 물리 GPU, 실제 API 장면 및 장시간 성능을 확인하지 않았다.
- 전체 Goal은 미완료다. 고유 애니메이션의 풍부함, 방/충돌 상호작용, Executor 운영 transport 및 실제 권한 경계, Ubuntu 운영 자동화 검증과 Full Soak 등 기존 매트릭스 항목을 계속 남겨 둔다.
- 렌더 변경 commit `749a2552aeac56a6fc6ec44ad960daca133fc1cd`에서 기본 CI run `52843744443`와 Docker integration and security run `52843744314`가 전체 성공했다. Desktop 5/10/30 계측 E2E를 포함한 frontend Playwright, Backend 테스트, Gitleaks/pip-audit, 이미지 Trivy/SBOM, AuthZ daemon 및 Docker integration이 통과했다. Push 조건상 Full Soak은 skip됐으며 실행하지 않았다.

### 2026-12-31 고유 작업 포즈의 두 번째 프레임

- 기존 고유 캐릭터 24종뿐 아니라 첫 6종 legacy character에도 두 번째 작업 frame을 추가했다. API에서 확인된 `WORKING`에만 2.4초 주기의 느린 A/B 포즈 전환을 적용하고 index별 위상 차이를 둔다. 첫 6종은 서로 다른 책상 작업 동작을 가진 투명 atlas를 사용하고, 추가 24종은 기존 개별 외형을 유지하는 atlas를 사용한다.
- `prefers-reduced-motion`으로 ticker가 중지되거나 캐릭터별 animation 설정이 꺼지면 primary work pose로 고정한다. 단위 테스트는 cadence, stagger, 반복 주기와 `RUNNING`만으로 `WORKING`을 추정하지 않는 기존 상태 규칙을 확인한다. 테스트 전용 data attribute로 실제 ticker가 두 frame을 모두 활성화하는지 검사한다.
- 검증: frontend typecheck, ESLint, Vitest 32개, production build 통과. Desktop/mobile Chromium fixture Playwright는 legacy frame 연결 수정 뒤 통과했고, 추가 24종 경로의 기존 E2E/CI 증거는 재사용한다. 합성 브라우저 fixture이며 실제 FastAPI 연동 검증으로 간주하지 않는다.
- 화면 evidence는 `artifacts/verification/product/character-work-poses/desktop.png`, `mobile.png` 및 legacy primary pose `desktop-work-main.png`, `mobile-work-main.png`다. 24종용 atlas는 RGBA WebP 1,307,484 bytes, 6종 legacy atlas는 정사각 셀 3×2 RGBA WebP 593,862 bytes다. 빌드에서 자산은 JS와 분리되지만 virtual office scene 초기화 때 로드한다. 두 번째 atlas 추가 후 5/10/30 성능, CPU/RAM, heap, 물리 GPU 및 장기 자원은 미측정이다.
- 전체 Goal은 계속 미완료다. 캐릭터별 더 풍부한 전신 움직임, 회의/휴게실 상호작용, 전면 collision 검증과 성능 목표가 남는다. Docker 운영 권한 경계·Executor 및 Ubuntu 운영 검증도 계속 비활성/미완료다.

### 2026-12-31 두 작업 atlas 적용 후 5/10/30 fixture 표본

- 기존 비교 방식(1440×1000, DPR 1, 2초 warmup, 8×1초 표본)을 유지해 신규 6종 legacy working atlas 포함 상태를 확인했다. Browser renderer는 Windows Chrome ANGLE Vulkan SwiftShader다. 별도 물리 GPU 결과가 아니다.
- Desktop 5/10/30 평균 frame은 34.00/33.96/34.10ms, mobile은 34.00/34.69/34.34ms였다. 30FPS ticker cap이 있으므로 모두 처리 여유를 나타내지 않으며 목표 FPS 개선을 입증하지 않는다. 표본 중 일회성 66.6–100ms max frame도 있었고 원인 귀속은 하지 않았다.
- 동시 desktop/mobile 실행은 SwiftShader 경합으로 60초 test timeout을 넘겼다. 같은 테스트를 `--workers=1`로 실행하자 desktop 33.8초와 mobile 38.9초에 각각 통과했다. 기준/timeout은 바꾸지 않았다.
- CI `52849625962`는 renderer test 2건만 60초 상한에서 실패했다(나머지 E2E 39 pass, 3 skip; backend job 성공). 2초 warmup, 장면별 8×1초 표본, FPS assertion은 유지하고 test execution ceiling을 120초로 조정했다. 이후 SHA `da7000398194f5f5fd369cec8fa4c00dca12996d`의 full E2E는 renderer test 2건 통과, 나머지 40개 중 데스크톱 legacy working screenshot이 실패했다. frame 경계(700ms 대체 pose)가 긴 screenshot 구간에서 건너뛸 수 있어 2.4초 주기에서 두 pose가 각 1.2초 유지되도록 바꾸고 경계 단위 테스트를 추가했다. 변경 후 legacy desktop/mobile fixture E2E와 전체 Vitest 32개가 로컬에서 통과했다. Docker integration/security는 run `52851028641` 전체 성공이며 Full Soak은 skip됐다. 새 CI는 다음 commit에서 재검증한다.
- JSON은 `artifacts/verification/product/office-performance/rendering-desktop.json`, `rendering-mobile.json`; 각 5/10/30 화면도 같은 디렉터리에 있다. CPU/RAM, JS heap, 장기 안정성 및 실제 GPU는 미측정이며 전체 성능 목표는 미완료다.

### 2026-12-31 최신 작업 포즈 수정 SHA 통합 workflow 결과

- SHA `5c0f8da12110f62db52822a9be709bcea38709c4`에서 기본 CI run `52852215955`와 Docker 통합·보안 run `52852215843`가 모두 전체 성공했다. 기본 CI의 Backend 테스트와 frontend typecheck, ESLint, Vitest, production build 및 Playwright가 성공했다. Docker 통합, disposable daemon AuthZ, Gitleaks checkout, runtime/dev pip-audit, runtime·Collector Trivy와 CycloneDX SBOM도 성공했다.
- `full-soak-once` job은 수동 실행 조건으로 skip됐으며 실행하지 않았다. 이는 5/10/30 짧은 SwiftShader 계측을 장시간 안정성 검증으로 대체하지 않는다.
- 검증 후 로컬 HEAD와 원격 `feature/phase-8-deployment` SHA가 일치했고 Git 작업 트리는 clean이었다. 전체 Goal은 미완료다.

### 2026-12-31 Executor mTLS transport 및 cross-platform 회귀 검증

- `DockerTLSExecutor`의 실제 HTTPS/mTLS 고정 경로를 테스트 CA로 검증했다. Linux OpenSSL의 엄격한 경로 검증에서 CA 테스트 인증서에 `keyUsage=keyCertSign,cRLSign`가 빠져 실패한 원인을 확인하고, 테스트 인증서 생성만 고쳤다. transport가 TLS 예외를 `unknown`으로 fail-closed 처리하는 동작은 변경하지 않았다.
- Docker Gateway upgrade 거부 테스트는 Windows에서 upgrade 헤더와 불필요한 body를 함께 보낼 때 미소비 body로 인한 TCP RST를 HTTP 응답 실패로 오인했다. upgrade probe를 bodyless로 분리하고 body 차단 케이스는 유지했다. 전체 Windows pytest 238 passed, 2 Linux 전용 skip; Ruff와 compileall 통과.
- SHA `7c2515b09f08ffc56de9cc7e920a5a30e9685f4b`에서 기본 CI [52860740443](https://github.com/bangcepslabs/HomePilot/actions/runs/52860740443) 전체 성공(backend 239 passed, 1 bubblewrap/Linux 전용 skip, frontend 전체 성공). Docker 통합·보안 [52860740493](https://github.com/bangcepslabs/HomePilot/actions/runs/52860740493) 전체 성공: Docker daemon negative/recovery 및 AuthZ, Gitleaks, security audit, image security jobs 성공. `full-soak-once`는 skip되어 장시간 Soak은 실행하지 않았다.
- Windows 전체 pytest의 2 skip은 bubblewrap OS sandbox와 Unix socket AuthZ의 Linux 전용 검사다. 최신 브랜치 SHA는 원격과 일치한다. 운영 Docker 권한 경계/Executor 활성화는 여전히 미승인 및 미검증이며, 실제 daemon 통제는 운영에서 사용하지 않았다. Full Soak, physical GPU 및 Ubuntu 운영 검증도 미완료다.

### 2026-12-31 30개 가상 사무실 작업 pose 교대 검증

- 기존 atlas 구현을 재사용해 새 기능을 추가하지 않고 검증 범위를 넓혔다. 모델 unit test는 자동 appearance index 30개 모두의 main/alternate frame 교대 여부를 확인하고, Playwright desktop/mobile은 WORKING 30개 fixture에서 alternate texture가 30개 모두 준비됐는지와 ticker의 main/alternate frame 출현을 확인한다.
- 증거 화면: `artifacts/verification/autonomous/office-placement/working-layout-30-desktop.png`, `working-layout-30-mobile.png`. 실제 30개 서비스 API가 아니라 fixture 결과다. Mobile test는 canvas viewport 진입 뒤 ticker 동작을 확인한다. 테스트에서 전체 페이지 캡처는 timeout을 일으켜 canvas 단일 캡처로 조정했다. viewport 및 offscreen ticker 중단 정책은 유지했다.
- 검증: frontend typecheck, ESLint, Vitest 32개, production build 통과. 변경 테스트의 desktop/mobile Playwright 2개도 통과. 이는 30개 pose 연결·교대의 fixture 증거이며 실제 API 30개, physical GPU/CPU/RAM 성능, 임의 배치에서의 전체 라벨 충돌 및 장시간 안정성 완료를 뜻하지 않는다.

### 2026-12-31 비정형 저장 배치 이동 경로 표본 검증

- 기존 route planner를 재사용하고 검증 범위만 보완했다. 별도 고정 패턴의 저장 좌표를 사용해 5/10/30개 서비스의 각 책상과 회의 좌석 사이 계획 경로가 다른 책상 footprint 및 고정 화분을 피하는지 outbound/return 프레임을 50ms 간격으로 확인했다.
- `frontend/src/components/virtual-office/model.test.ts` 단일 파일 검증은 26개 통과했다. 이 결과는 해당 결정적 배치 표본에 한정되며 임의 사용자 배치 전체, 배경 가구·벽 polygon, 동시 이동 충돌, 실제 API/GPU 또는 장시간 성능을 입증하지 않는다.

### 2026-12-31 가상 사무실 고정 가구 경로 충돌 반영

- 배경 pixel 좌표를 확인해 control desk/cabinet, conference table, server racks, glass partitions 및 회의실 출입구 벽을 canvas 좌표 AABB로 모델링했다. 같은 장애물 집합을 자동/저장/편집 배치 검증과 IDLE 회의 경로·상태 복귀 계획에 적용한다. 경로 검사는 걷기 pose의 최대 2px 발걸음 흔들림에 여유 4px를 더 둔다.
- 변경 전 테스트가 회의 테이블을 통과하는 기존 경로를 재현했다. planner가 obstacle의 각 half-width/height를 무시하던 불일치를 고치고, 30개 기본 배치 및 결정적 비정형 저장 배치 5/10/30개에서 outbound/return 경로를 50ms 간격으로 표본 검사했다.
- Vitest 34개, typecheck, ESLint, production build 통과. 실제 캔버스 회의 이동 desktop/mobile Playwright 2개 통과. 캡처: `artifacts/verification/autonomous/office-movement/walking-pose-desktop.png`, `walking-pose-mobile.png`.
- 미완료: 이미지 전체 정확 polygon, 모든 가능한 사용자 배치, lounge/다른 방 이동, 여러 캐릭터 동시 경로 교차, 실제 API 기반 고정 가구 행동과 GPU/장기 성능.

### 2026-12-31 가상 사무실 회의 방문 동시성 표본 검증

- 기본 배치 5/10/30 서비스에서 회의 방문 주기 두 회를 100ms 간격으로 표본화했다. 동시에 책상을 떠나 이동하거나 회의 좌석을 방문하는 IDLE 캐릭터는 최대 1명으로 확인했다. 모델 테스트 28개 통과.
- 엄격한 60×60 전체 sprite 겹침 predicate는 실제 desk 앞뒤 depth layering까지 충돌로 계산하고 일부 기존 route 목적지를 불가능하게 만들었다. 그 planner 변경은 유지하지 않았다. 따라서 이번 증거는 방문자 사이 동시 겹침 cadence만 확인하며 이동 sprite와 책상 대기 sprite의 겹침, 임의 경로의 전체 sprite 충돌은 미완료다.

### 2026-12-31 가상 사무실 30서비스 브라우저 애니메이션 영상

- 기준 코드 SHA ce4f54538cd031f862ef1ef366977e53d342a037에서 local Vite /demo/office와 Chromium을 사용했다. 30개 fixture 서비스를 고르고 준비 완료 및 회의 방문 상태를 확인한 뒤 약 15초를 녹화했다. 영상 메타데이터는 18.8초, 1440×1300, 25fps, 오디오 없음이다.
- artifacts/verification/autonomous/office-animations/office-demo-30-services-15s.webm, 메타데이터 JSON과 office-30-meeting-desktop.png를 보존했다. 영상 프레임에서 30개 서비스 화면과 서로 다른 캐릭터 외형, IDLE 캐릭터의 회의실 방문·복귀를 확인했다. 브라우저 화면은 합성 데이터로 표시되며 실제 FastAPI/운영 서비스 결과가 아니다.
- Chromium renderer string은 ANGLE/Vulkan SwiftShader software renderer다. 물리 GPU, CPU/RAM, JS heap, 30개 실 API 서비스의 성능 증거로 해석하지 않는다. 낮/밤 및 모바일 동영상은 확보하지 않았다.

### 2026-12-31 PWA 오프라인 navigation 복구 보완

- 기존 서비스 워커는 정적 아이콘과 asset을 캐시했지만 오프라인에서 SPA 경로를 새로 열 때 navigation fallback이 없어 복구 화면을 표시하지 못했다. Production preview의 Chromium 실험에서는 index HTML 200 응답 후 JavaScript/CSS가 최초 문서 제어 경계에서 실패하여 빈 페이지가 됐다.
- 서비스 워커가 same-origin GET navigation에 네트워크 우선 전략을 적용하고 실패 시 self-contained `offline.html`을 반환하도록 했다. 오프라인 안내에는 실시간 상태를 확인하지 못한다는 내용을 명시하며 API 응답은 캐시하거나 제공하지 않는다. 정적 asset cache namespace를 v2로 바꿔 기존 캐시를 교체한다.
- production build 후 별도 Playwright preview config에서 offline navigation 복구와 API 미캐시를 확인했다. TypeScript, ESLint, Vitest 35개, 기존 개발모드 PWA 검사 desktop/mobile 2개, production preview offline E2E desktop/mobile 2개가 통과했다. 모바일 viewport 수평 넘침은 없었다. 이는 Chromium emulation이며 iOS/Android 실기기, 실제 네트워크 전환, 오프라인 동적 대시보드 asset은 아직 미검증이다.
- CI 기본 frontend workflow에 offline preview E2E를 추가했다. SHA `c29a0f5f96f6ffebd7f5de8e939bad9217249c58`에서 기본 CI run `52871692604`와 Docker integration/security run `52871692476`가 모두 전체 성공했다. frontend production preview 오프라인 desktop/mobile E2E, Backend 회귀, Docker daemon/AuthZ 통합, Gitleaks checkout, runtime/dev pip-audit, image security/Trivy 및 SBOM job이 통과했다. Full Soak은 수동 조건으로 skip됐고 이번에는 실행하지 않았다. 전체 Goal은 미완료이며 다른 기능 작업을 계속한다.

### 2026-12-31 가상 사무실 라운지 장면과 장식 이동

- 투명 pixel-art 라운지 에셋 `frontend/src/assets/office-lounge-v1.png`를 추가하고, desk 작업 영역과 라운지 캔버스 높이를 분리했다. 기존 저장 책상 위치와 배치 편집 범위는 그대로 작업 영역 안에 유지한다. 새 장면은 5/10/30 서비스에서 900/1024/1528px 높이다.
- IDLE 캐릭터만 그룹별 cadence에 따라 회의실과 라운지를 오가며, 방문자를 한 번에 한 명으로 제한한다. 경로는 desk와 고정 라운지 가구의 AABB를 고려한다. API에서 온 서비스/작업 상태는 변경하지 않으며, UI에 회의실·라운지 이동이 장식 애니메이션이라고 표시한다. 프레임 루프에 lounge visitor 계측 속성을 추가했다.
- 모델 테스트 29개 및 전체 Frontend Vitest 36개, TypeScript typecheck, ESLint, production build가 통과했다. targeted Chromium Playwright에서 5/10/30 장면 데스크톱/모바일, 기존 회의 방문, 실제 5개 IDLE fixture의 40초 후 라운지 방문을 확인했다. 관련 브라우저 E2E는 로컬 WebGL context 경쟁으로 실패한 병렬 실행 이후 단일 worker에서 각각 재실행해 통과했다. 로컬 Gitleaks 실행 파일이 PATH에 없어 이 diff의 로컬 secret scan은 실행하지 못했다. 최신 커밋 CI 검사 결과로 확인해야 한다.
- 캡처는 로컬 제외 경로 `artifacts/verification/autonomous/office-lounge/lounge-visit-desktop.png`, `lounge-visit-mobile.png`, `office-30-desktop.png`, `office-30-mobile.png`에 보존했다. 기존 추적 30서비스 캡처는 원본을 복원했다.
- 라운지 추가 뒤 Pixi 성능 5/10/30을 재측정하지 않았다. 이전 SwiftShader 표본을 새 구성 성능으로 재사용하지 않으며, Full Soak은 실행하지 않았다. 기본 CI `52875881980`과 `52876248939`는 backend/frontend 단위와 build가 통과하고 모바일 pinch E2E만 실패했다. 두 실패 run의 checkout에는 보정이 없었다. 원인은 scene 높이 확장 뒤 canvas가 mobile viewport 아래에 있어 CDP touch 좌표가 viewport 밖으로 나간 것이었다. `scrollIntoViewIfNeeded()` 후 좌표를 계산하도록 수정했고, 수정된 코드에서 로컬 mobile 전체 E2E 22개가 통과했다. 코드 SHA `9a48402b49b9f8459378d2bd851415208031a747`에서 기본 CI [52877797676](https://github.com/bangcepslabs/HomePilot/actions/runs/52877797676)와 Docker 통합·보안 [52877797702](https://github.com/bangcepslabs/HomePilot/actions/runs/52877797702)가 전체 성공했다. 독립 방 navigation, 물리 GPU, CPU/RAM 및 장기 안정성, 이미지 전역 정밀 collision은 미완료다. 전체 Goal은 계속 미완료다.

### 2026-12-31 30서비스 가상 사무실 E2E 캡처 비용 보완

- SHA `7d0175551d266ef44a0eb34842c46c885203203f`의 기본 CI [52879238108](https://github.com/bangcepslabs/HomePilot/actions/runs/52879238108) 및 Docker 통합·보안 [52879238119](https://github.com/bangcepslabs/HomePilot/actions/runs/52879238119)가 모두 전체 성공했다. 기본 CI의 backend pytest, Ruff, compileall, frontend typecheck/ESLint/Vitest/build, 전체 Playwright와 offline preview E2E가 통과했다. Docker workflow의 AuthZ daemon, Docker integration, Gitleaks checkout, runtime/dev pip-audit, runtime/Collector Trivy 및 CycloneDX SBOM도 통과했으며 Full Soak은 수동 실행 조건으로 skip됐다.
- 이전 30서비스 장면 E2E는 테스트 상한 30초 안에서 full-page screenshot 처리 중 timeout됐다. assertion과 캡처에 필요한 실제 Pixi canvas는 정상 준비된 것을 확인해 캡처 대상을 canvas로 한정했다. 전체 장면과 30개 서비스 라벨을 담은 데스크톱·모바일 PNG를 갱신했고, 로컬 해당 E2E 2개는 19.5초에 통과했다. timeout 상한이나 검증 assertion은 완화하지 않았다.
- 테스트 변경은 기존 추적 evidence `artifacts/verification/product/office-30/desktop.png`, `mobile.png`만 갱신한다. 이 수정 자체는 `7d01755` CI checkout에 포함되지 않았으므로 다음 수정 SHA CI에서 검증한다. 이 캡처는 fixture 장면이며 실 API, 물리 GPU나 30서비스 장기 성능 증거가 아니다. 전체 Goal은 미완료다.

### 2026-12-31 Worker에서 Docker mTLS transport까지 격리 실행 경로 검증

- `tests/test_recovery_worker.py`에 한 개의 end-to-end 경로를 추가했다. TEST loopback Recovery Worker가 action을 claim하고, signed envelope를 guarded Executor에 전송하며, durable SQLite replay claim 이후 client-certificate를 요구하는 TLS Docker API fixture의 exact restart route가 호출된다. action은 실제 Docker command acceptance 뒤 `VERIFYING`으로 남고, 같은 replay ID를 다시 claim할 수 없으며, Docker route 호출은 1회다.
- 기존 운영 모드, Compose 설정 및 runtime wiring은 변경하지 않았다. 테스트는 임시 SQLite와 테스트 CA/인증서, loopback fixture만 쓰며 운영 Docker daemon과 서비스에 연결하지 않는다. TEST mode에 한정된 통합 증거이고 production Executor 활성화 증거가 아니다.
- 전체 `tests/test_recovery_worker.py` 24개, 해당 파일 Ruff 및 compileall 통과. `openssl`은 이 Windows 테스트 프로세스에 한해 Git for Windows의 binary 경로를 PATH에 추가해 사용했다. 전체 Backend 회귀는 재실행하지 않았고 CI가 최신 커밋에서 확인할 항목이다.

### 2026-12-31 office scene locator CI 회귀 수정

- 기본 CI `52881454712`는 backend job을 통과했지만 desktop Playwright 1건이 실패했다. 5/10/30 장면 및 외형 저장까지 통과한 뒤 `page.reload()` 후 시나리오를 다시 선택하는 단계에서 `getByLabel("시나리오")`가 30초 동안 locator를 찾지 못했다. trace상 실패 위치는 reload 뒤 재선택이었다. 응답 시간 한도나 assertion은 변경하지 않았다.
- 같은 파일의 통과 중인 office E2E가 사용하는 `.demo-scenario select` locator로 통일했다. 수정 테스트 desktop 단독 및 desktop/mobile 2개가 `--workers=1`에서 통과했다. 이는 합성 Demo의 배치 설정 저장/복원 검증이다.
- 테스트가 갱신한 `artifacts/verification/product/office-30/desktop.png` 및 `mobile.png` 증거를 보존한다. 전체 frontend 검사와 수정 SHA CI는 미실행이며 다음 검증 대상으로 남는다. 전체 Goal은 계속 미완료다.

### 2026-12-31 5/10/30 가상 사무실 보행 캐릭터 충돌 수정

- 5/10/30 전체 회의 방문 주기를 표본화하고 움직이는 sprite의 60px footprint와 인접 책상 character의 바운딩 영역을 비교하는 단위 검증을 추가했다. 기존 경로는 desk furniture 여유 검사를 통과하면서도 5-service 첫 출발 구간에서 옆 줄의 character sprite와 겹쳤다.
- 가구 충돌 envelope와 별도로 60px sprite 높이, 최대 3.2px walking bob, 4px 여유를 반영한 대칭 64px character clearance를 route grid에 추가했다. Workstation 방문 출발과 복귀는 4방향 후보 중 stationary sprite와 room furniture에서 분리되는 side exit를 고른다. 안전 출구 또는 route를 찾지 못하면 이전 동작 원칙대로 캐릭터를 순간 이동하지 않고 이동을 생략한다.
- 모델 29개, 전체 Vitest 36개, TypeScript, ESLint 및 production build 통과. desktop/mobile E2E 8개(5/10/30 배치, meeting, lounge, API-confirmed return)도 단일 worker에서 통과했다. 추적된 `artifacts/verification/product/office-30/desktop.png` 및 `mobile.png`를 갱신했다.
- 검증은 고정된 서비스 배치와 결정적 이동 주기에서 한 명의 움직이는 캐릭터와 정지한 desk characters 간 겹침을 확인한다. 두 캐릭터가 동시에 걷는 사용자 정의 경로, 배경 이미지 polygon, 실제 API 30개와 물리 GPU는 검증하지 않았다. 이 범위는 부분 완료이며 전체 Goal도 미완료다.
- 최종 코드 SHA `02af4ebceb3d175f1613b98db7bbfdaeb5805b14`에서 기본 CI [52886055672](https://github.com/bangcepslabs/HomePilot/actions/runs/52886055672) 전체 성공(frontend 전체 및 backend jobs), Docker 통합·보안 [52886055660](https://github.com/bangcepslabs/HomePilot/actions/runs/52886055660) 전체 성공(Docker integration, disposable-daemon AuthZ, security audit, image security). `full-soak-once`는 수동 조건으로 skip되어 실행되지 않았다.
- helper 후보 순회가 포함된 현재 코드 SHA에서 라운지 이동 E2E를 다시 실행했다. Chromium desktop/mobile 각 1건이 42.9/43.2초에 통과했고 `artifacts/verification/autonomous/office-lounge/lounge-visit-desktop.png`, `lounge-visit-mobile.png`를 보존했다. 수정 SHA에서 실행한 CI도 모두 성공했다. 작업 트리는 원격과 SHA가 일치하며 clean이다.

### 2026-12-31 실제 Backend Integration Demo의 Mock AI 경로

- `/demo/office` 통합 검증은 실제 FastAPI와 격리 SQLite, loopback 수집 fixture, 실제 브라우저 polling으로 IDLE → WORKING → SUCCESS 상태를 확인했지만 분석 Provider를 호출하지 않았다. 기존 운영 설정이나 실제 AI Provider는 바꾸지 않고 `frontend/e2e/phase6e-recovery.spec.ts`의 격리 office 시나리오에 test-only `provider=MOCK` 분석 요청을 연결했다.
- 실제 브라우저 세션에서 `/api/v1/ai/jobs`가 202로 수락한 작업을 `/api/v1/ai/jobs/{id}`로 polling하여 `MOCK:SUCCEEDED` 및 결과 존재를 확인하고, `/analysis` UI의 최근 작업에 Provider와 완료 상태가 표시되는지 확인한다. Mock 분석은 환경 `test`의 결정적 `MockProvider` 경로이며 외부 네트워크/AI 호출은 없다.
- `python scripts/phase8_integration_demo.py office`에서 브라우저 E2E 1개 통과(기존 recovery case는 해당 시나리오에서 skip), 테스트 종료 후 action 0건·Executor 호출 0건·예상치 못한 Worker 오류 0건. JSON은 `phase6e-office-browser.json`, `phase8-office-state-flow.json`, 화면은 `phase8-live-office-working.png`, `phase8-live-office-success-mobile.png`로 `artifacts/verification/phase8/integration/`에 보존했다. 계정명은 캡처에서 숨기고 인증정보/token은 파일에 없다. Frontend typecheck와 ESLint도 통과했다.
- 같은 실제 API 시나리오에 두 번째 서비스를 POST 등록하고 `/api/v1/services` 응답을 `{items,...}` 계약대로 확인한 뒤 `/office`에서 2개 서비스 및 고유 appearance 2개를 검증했다. 초기 assertion은 list 응답을 배열로 잘못 처리해 실패했고, API schema 확인 후 실제 response envelope에 맞춰 수정하여 재실행에서 E2E 통과했다. `phase8-live-office-two-services-desktop.png` 및 업데이트된 `phase8-office-state-flow.json`을 보존한다.
- 최종 E2E에서는 `phase8-live-office-two-services-desktop.png` 화면에 두 서비스와 서로 다른 외형의 캐릭터가 동시에 보인다. `phase8-office-state-flow.json`은 service id, service count 2, distinct appearance count 2 및 외부 AI 미호출을 기록한다. 계정·token은 없다.
- 코드 SHA `24510ab556334b7f431f6ebd6764111dfd219943` 기준 기본 CI [52890941740](https://github.com/bangcepslabs/HomePilot/actions/runs/52890941740), Linux Deployment Checks [52890941706](https://github.com/bangcepslabs/HomePilot/actions/runs/52890941706), Docker 통합·보안 [52890941674](https://github.com/bangcepslabs/HomePilot/actions/runs/52890941674)가 전부 성공했다. Linux Browser Integration Demo와 egress/lifecycle/scripts 및 Docker integration/AuthZ/security jobs 성공. Full Soak은 수동 job으로 skip됐다.
- 이 증거는 AI 분석 job과 화면 표시를 실제 API로 연동한 격리 통합 Demo 증거다. 대시보드 캐릭터가 AI 분석 job state를 독립된 실제 상태로 표시하는 계약은 구현/검증하지 않았으며, 운영 AI Provider, 서비스 API, GPU 및 장기 동작을 검증하지 않는다.
- 코드 SHA `67ed540035c1e2be95a58851208388ba0da00719`의 Linux Deployment Checks [52888701090](https://github.com/bangcepslabs/HomePilot/actions/runs/52888701090)에서 `browser-integration-demo`, demo egress, 격리 lifecycle, 배포 스크립트가 모두 성공했다. 같은 SHA의 Docker 통합·보안 [52888701126](https://github.com/bangcepslabs/HomePilot/actions/runs/52888701126) 전체 성공이다.
- `67ed540` 기본 CI [52888701120](https://github.com/bangcepslabs/HomePilot/actions/runs/52888701120)는 42 E2E 통과, 3 skip, 1 실패였다. 실패는 기존 5/10/30 scene E2E가 reload 뒤 `.demo-scenario select` 조작에서 30초 timeout을 냈으며 해당 테스트의 이전 locator flake와 같은 지점이다. 후속 evidence commit `7feef711d447671eefdf5177c56e5202a57953a4`에서 코드 변경 없이 기본 CI [52888863417](https://github.com/bangcepslabs/HomePilot/actions/runs/52888863417) 전체(backend/frontend Playwright 포함) 및 Docker 통합·보안 [52888863405](https://github.com/bangcepslabs/HomePilot/actions/runs/52888863405) 전체가 성공했다. 후속 CI에는 이번 Mock AI integration E2E가 포함됐다. 이전 실패도 기록하며 현재 checkout의 최신 전체 성공 증거를 함께 남긴다.

### 2026-12-31 Playwright renderer contention and browser evidence refresh

- 최신 문서 SHA `e9d7a61bc86f4e1ef45a330929098b86e3d4936c` 기본 CI run [52891700466](https://github.com/bangcepslabs/HomePilot/actions/runs/52891700466)는 backend 전체 테스트, Ruff, compileall, pip-audit, Compose, runtime image build/Trivy까지 성공했다. Frontend typecheck, ESLint, Vitest, build도 성공했으나 전체 Playwright에서 desktop `virtual office keeps the final service labels...` 1건이 30초 timeout됐다. Docker 통합·보안 run `52891700567`은 전체 성공했다.
- CI 로그에서 이 label 테스트와 5/10/30 renderer sampling 테스트가 같은 desktop project에서 겹쳐 실행됐다. renderer sampling은 software renderer로 약 1.7분 실행되며 label 테스트는 reload 뒤 30-service scene을 추가 렌더링한다. 해당 테스트는 로컬 단독 실행 시 7.0초, 전체 suite 단일 worker 실행 시 6.3초에 통과했다. assertion과 timeout을 완화하지 않고 `frontend/playwright.config.ts`를 worker 1로 바꿔 renderer workload와 브라우저 상호작용을 직렬화했다.
- 수정 설정에서 전체 E2E 46개 중 43개 통과, 기존 조건부 3개 skip으로 4.6분에 완료했다. desktop/mobile renderer sampling과 5/10/30 scene label 복원 모두 통과했다. TypeScript, ESLint, Vitest 36개, production build도 통과했다.
- E2E가 추적 evidence를 재생성했다. 5/10/30 scene 캡처, desktop/mobile character work-pose 캡처 및 renderer JSON을 보존했다. renderer 표본은 Windows Chromium + SwiftShader이며 실 GPU 측정이 아니다. 각 scene은 2초 warmup 뒤 1초 표본 8개, DPR 1 조건이다. 30-service desktop은 ticker 표본 평균 25 FPS(20–30), mobile emulation은 평균 30 FPS였고, 측정된 frame mean은 대략 38ms 수준이라 30 FPS 지속 목표를 달성했다고 볼 수 없다. 30-service 최적화는 계속 미완료다.
- 수정 SHA `799687e0897f1f627ea5b1808c7653252805ed2f`의 기본 CI [52893716253](https://github.com/bangcepslabs/HomePilot/actions/runs/52893716253) 및 Docker 통합·보안 [52893716372](https://github.com/bangcepslabs/HomePilot/actions/runs/52893716372)가 전체 성공했다. 기본 CI는 Backend pytest 240 passed/1 OS-sandbox-only skip, Ruff, compileall, runtime/dev pip-audit, Compose 및 runtime image build/Trivy, frontend typecheck/ESLint/Vitest 36/build, Playwright 43 passed/3 conditional skip(5.1분), offline E2E 2 passed를 확인했다. Docker workflow의 AuthZ disposable daemon, Docker negative/recovery, Gitleaks checkout, pip-audit, runtime/Collector Trivy High/Critical gate 및 runtime/Collector CycloneDX SBOM이 모두 성공했다. Full Soak은 의도된 수동 조건으로 skip됐다. Gitleaks는 최신 checkout 검사이며 전체 Git 이력 검사는 아니다. 별도 Linux Deployment Checks의 bubblewrap isolation 증거는 이전 코드 SHA `24510ab` run `52890941706`을 재사용한다. 현재 설정 변경은 backend/AI 코드가 아니며 해당 sandbox probe를 바꾸지 않았다.
- Full Soak, AI Runner OS 격리, 운영 Docker daemon 권한 경계 및 Executor 운영 활성화는 수행하지 않았다. 전체 Goal은 미완료다.

### 2026-12-31 가상 사무실 그래픽 실패 시 Demo 목록 fallback

- 합성 Demo의 `OfficeCanvas` 준비 실패 callback을 연결하고, Pixi 그래픽 초기화가 실패하면 같은 fixture 서비스 상태를 접근 가능한 선택 목록으로 표시하도록 했다. 시나리오를 바꾸면 캔버스를 다시 초기화한다. 실제 가상 사무실 화면의 기존 fallback 동작과 일치하며 API 응답이나 상태를 만들지 않는다.
- Playwright에서 Canvas graphics context와 WebGPU 접근을 막아 실패를 재현했다. Chromium desktop/mobile 모두 fallback, 기본 12개 fixture 항목, 선택 상태 및 선택 서비스 표시를 검증했다. 모바일 문서의 수평 overflow도 없었다. 캡처: `artifacts/verification/product/office-rendering/graphics-fallback-desktop.png`, `graphics-fallback-mobile.png`.
- Frontend TypeScript, ESLint, Vitest 36개, production build 및 해당 desktop/mobile Playwright 2개 통과. 이 검사는 fallback UI 경로만 확인하며 GPU 지원, 실제 API 상태나 renderer 성능을 입증하지 않는다. 전체 통합 CI와 보안 검사는 이 변경 SHA 기준으로 아직 확인하지 않았다. 전체 Goal은 미완료다.

### 2026-12-31 5/10/30 가상 사무실 렌더링 CPU 및 heap 증거

- 기존 동일 viewport 1440×1000, DPR 1, scene당 2초 warmup 및 8회 1초 표본 절차에 Chromium CDP page `ProcessTime`, browser process `cpuTime`, GPU process CPU와 JavaScript heap used/total을 추가했다. Desktop/mobile 모두 Chromium 161 SwiftShader software renderer였다. 프로세스 CPU 값은 한 논리 코어 기준 백분율이므로 100 초과가 가능하며 host 전체 CPU 사용률로 해석하지 않는다.
- Desktop 5/10/30 평균 ticker FPS는 30/28.75/26.25, frame 평균은 34.16/33.98/38.21ms였다. 브라우저 프로세스 평균 CPU는 430.5/530.4/774.2%, GPU process는 415.5/514.3/755.5%/core였고 JS heap 평균은 20.86/19.05/21.53MiB였다. Mobile emulation은 평균 FPS 30/28.75/25, frame 평균 34.14/34.58/39.17ms, browser process CPU 423.2/532.1/753.8%, GPU process 411.6/520.1/740.0%/core, heap 평균 21.35/21.90/17.64MiB다.
- E2E는 desktop/mobile 각각 3개 규모 × 8개 표본을 통과했고 JSON은 `artifacts/verification/product/office-performance/rendering-desktop.json`, `rendering-mobile.json`에 저장했다. OS process RSS, host CPU/RAM, 물리 GPU는 측정하지 않았다. 30서비스 지속 30FPS 목표는 여전히 미달이며 이 결과를 물리 GPU 성능으로 일반화하지 않는다. 30개 scene PNG도 같은 경로에 갱신했다.

### 2026-12-31 공유 label atlas 성능 실험 및 철회

- 30서비스 렌더 병목 가설로 Pixi `Text` name/status 2개를 단일 Canvas-backed shared texture atlas sprite로 합쳤다. 캡처에서 기존 대비 텍스트·캐릭터·장면의 시각 회귀는 확인되지 않았고, desktop/mobile 가상 사무실 회의·라운지 및 5/10/30 E2E 10개가 통과했다.
- 동일 Chromium/viewport/DPR/scene warmup·8×1초 표본의 단일 후속 run에서는 30서비스 desktop 25FPS/frame 40.49ms, mobile 26.25FPS/frame 40.03ms였다. 이전 기준은 desktop 26.25FPS/38.21ms, mobile 25FPS/39.17ms였다. 브라우저/GPU CPU도 desktop 756.2/738.3%/core, mobile 766.8/753.7%/core였으며 이전과 일관된 감소가 없고 모바일 측정은 악화됐다. 표본 변동을 고려해 효과가 입증되지 않은 atlas 렌더 변경은 되돌렸다.
- 실험 원시 JSON은 `artifacts/verification/product/office-performance/experiments/shared-label-atlas-desktop.json`, `shared-label-atlas-mobile.json`에 별도 보존했다. 현재 앱 renderer와 기준 JSON/캡처는 SHA `13c9285`의 버전으로 복원했다. 30FPS 목표는 미달이다. 다음에는 SwiftShader GPU composition 병목을 profiling하거나 하드웨어 가속 환경에서 비교해야 한다.

### 2026-12-31 정적 책상 레이어 cache 실험 철회 및 증거 생성기 보완

- 변경되지 않는 책상·모니터 Graphics를 Pixi cache texture로 합성하는 실험은 첫 표본에서 FPS 향상을 보였지만 반복 실행에서 desktop/mobile 26.25/23.75FPS로 낮아졌고 browser/GPU CPU 이득도 일관되지 않았다. 현재 source에서 cache 변경을 제거했다. 실험 JSON은 `artifacts/verification/product/office-performance/experiments/desk-layer-cache-desktop-repeat.json`, `desk-layer-cache-mobile-repeat.json`으로 보존했다.
- 렌더 E2E가 mobile 실행에서도 `*-desktop.png`를 덮어쓰던 경로를 project 이름 기준으로 분리했다. JSON method에는 실제 DPR이 기록된다. 최신 no-cache 30서비스 표본은 desktop DPR 1에서 28.75FPS/frame 37.01ms, mobile profile DPR 3에서 27.5FPS/frame 38.94ms였다. 두 profile은 같은 viewport지만 DPR은 같지 않아 GPU 작업량의 직접 동등 비교로 보지 않는다.
- Browser process CPU는 795.4/748.1%/core, GPU process CPU 778.0/734.6%/core, JavaScript heap 20.09/20.84MiB였다. 5/10/30 desktop 및 mobile 캡처를 서로 다른 PNG로 저장했고, renderer sample Playwright 2개가 통과했다. 이 수치는 SwiftShader 단일 기계 측정이며 host CPU/RAM/RSS와 실제 GPU는 미측정, 30FPS 지속 목표도 미달이다.

### 2026-12-31 AuthZ integration failure diagnosis

- SHA `081e02b6f1557048b89bd6765c5c5a4b80ec434c` 기본 CI run `52904135850` 및 Docker integration/security run `52904135824` 전체 성공.
- SHA `5a09da3ce4bab36eadf8a00498814f46ee85a5a1` 기본 CI run `52905225782` 전체 성공. Docker run `52905225744`에서 Gitleaks, runtime/dev pip-audit, runtime·Collector Trivy, 이미지 CycloneDX SBOM, 일반 Docker integration은 성공했으나 `docker-authz-daemon-integration` 단계가 실패했다. 격리 runner artifact `artifacts/verification/product/docker-authz-failed-run-52905225744/docker-authz-integration.json`은 Docker exit 125와 generic help line만 기록한다.
- 실패 출력은 실제 Docker error를 버리고 마지막 generic help line만 선택해 원인을 확정할 수 없었다. 다음 최소 수정에서 bounded/redacted Docker command detail을 보존하고 단위 검사를 추가한다. 이건 실패 조건이나 보안 경계를 바꾸지 않는다. 원인을 환경 이슈로 간주하지 않으며 새 Linux runner 검증 전까지 daemon integration은 미완료다.
- 프로젝트 `.venv`에서 Backend pytest 239 passed, Linux/Unix-only 4 skipped, Ruff, compileall이 통과했다. system Python은 backend 의존성이 부족해 전체 pytest 수집이 불가능했다. Frontend typecheck, ESLint, Vitest 36, production build 및 desktop/mobile renderer evidence test 2개가 통과했다.
- SHA `6f203a3b2dae88bcabc94e5b4807ac9f605ccddf`에서 Docker integration/security run `52906461392` 전체 성공했다. AuthZ daemon test 54초 안에 정상 종료했고 collector list/inspect/stats, collector write denial, executor allowlisted lifecycle, unlisted target/create denial, encoded path 및 unknown TLS identity denial이 전부 `true`다. 제한된 JSON은 `artifacts/verification/product/docker-authz-success-run-52906461392/docker-authz-integration.json`에 보존했다.
- 두 runner에서 같은 isolated AuthZ test가 연속 성공/실패해 failure artifact의 exit 125는 재현되지 않았다. 이전 실패의 구체적 Docker daemon 원인은 여전히 알 수 없으므로 일시적인 runner/daemon 시작 실패로만 분류하며, 보안 경계 검증은 후속 성공 run에서 통과했다. 진단 개선은 오류 정보를 마스킹 후 보존하고 generic help 줄을 제거하는 것뿐이다.
- SHA `6f203a3b2dae88bcabc94e5b4807ac9f605ccddf`의 기본 CI run `52906461440` 및 Docker integration/security run `52906461392`가 모두 workflow 전체 성공했다. 기본 CI backend/frontend test, Ruff, compileall, pip-audit, npm audit, Playwright 및 production build가 통과했고, Docker workflow의 Gitleaks checkout, runtime/dev pip-audit, runtime/Collector Trivy, CycloneDX SBOM, 일반 Docker integration 및 AuthZ daemon test도 통과했다. Full Soak은 일반 push에서 skip이며 실행하지 않았다.
- 위 CI는 코드 SHA `6f203a3`을 검증한다. 이 단락과 완료 매트릭스만 갱신하는 후속 commit에는 소스 변경이 포함되지 않는다.

### 2026-12-31 Docker Gateway mTLS/AuthZ 실행 경로 연결

- 기존 Compose의 Docker Gateway는 Unix socket을 마운트해 사용했지만, AuthZ plugin은 TLS 인증 주체만 Collector로 승인한다. 따라서 기존 disposable-daemon 테스트에서 plugin 정책과 Gateway 실제 transport의 조합은 검증되지 않았다.
- Gateway에 HTTPS daemon transport를 추가했다. HTTPS origin, hostname-verified CA, client certificate/key, regular non-symlink files 및 private key mode를 검증하고 mTLS 자료가 불완전하거나 잘못됐으면 fail-closed 한다. opt-in Compose profile에서 Gateway socket bind와 socket GID 권한을 제거하고, 무시되는 `.secrets/docker-daemon` read-only directory에서 TLS 자료만 받도록 바꿨다. Unix socket transport는 GitHub-hosted Docker integration test flag 아래에서만 허용한다.
- mTLS readiness는 허용된 container list가 응답하는 것 외에 Collector identity의 bodyless container-create 요청이 daemon AuthZ에서 403으로 거부되는지 검사한다. image가 없는 이 요청은 Docker container를 만들지 못하며, AuthZ enforcement가 확인되지 않으면 Gateway는 ready가 되지 않는다.
- disposable Docker AuthZ runner가 HomePilot Gateway subprocess를 실제 mTLS로 호출하도록 확장했다. marker container의 inspect DTO에서 environment 및 비 Compose label 제거, Gateway token·쓰기 method 거부도 검증한다. SHA `1fed7f84bf43c2d010b0572fc1e6a4a0ad14e418`의 Docker integration/security workflow `52910792633` 전체 성공으로 mTLS Gateway와 AuthZ plugin 정책 결합을 처음 검증했다. 제한된 JSON evidence는 후속 커밋에서 `artifacts/verification/product/docker-authz-mtls-run-52910792633/docker-authz-integration.json`에 보존했다.
- 로컬 전체 Backend는 248 passed, Linux-only 4 skipped, warning 1개(기존 expired session delete rowcount SAWarning)로 통과했다. 전체 Ruff, compileall, 모든 Compose profile config와 `git diff --check`도 통과했다. Windows에서는 disposable Docker AuthZ/Gateway mTLS 실행을 하지 않았다.
- Docker profile은 운영에서 계속 비활성화한다. daemon TLS endpoint와 AuthZ를 Ubuntu에서 구성·검증하지 않았고 AuthZ native gRPC/Upgrade coverage, admin identity 전권 및 Gateway compromise 잔여 위험도 해결한 것으로 표시하지 않는다.
- Linux Deployment Checks `52910792632`는 Compose 검사에 과거 socket 전제가 남아 실패했다. 이를 Gateway 및 Collector에 socket volume 없음, Gateway에 read-only TLS directory, 내부 네트워크 공유를 확인하도록 바꿨다. 다음 run `52911277861`에서는 Compose env key assertion의 명칭 오류가 드러나 다시 실패했다. 실제 설정 key를 바로잡은 SHA `351d4f3be64d58289ce644597f7a2529bbbb16fd`의 run `52911558448`에서는 Linux Deployment Checks 전체가 성공했다.
- 최종 SHA `351d4f3be64d58289ce644597f7a2529bbbb16fd`의 기본 CI `52911558510` 및 Docker integration/security `52911558446`도 전체 성공했다. Backend/frontend 회귀, Playwright, Docker daemon integration, Gitleaks checkout, runtime/dev pip-audit, runtime/Collector Trivy, CycloneDX SBOM이 각 workflow에서 통과했다. Full Soak job은 수동 실행 조건 때문에 skip되었고, 전체 Git 이력 Gitleaks 및 Ubuntu 운영 AuthZ는 확인하지 않았다.
- Docker AuthZ JSON은 인증서, token, inspect 원문을 저장하지 않는다. collector list/inspect/stats와 실제 Gateway mTLS list/projection, create 및 비 allowlisted operation 거부, 잘못된 Gateway bearer token과 write method 거부를 기록한다. 이 disposable daemon 결과는 Ubuntu 운영 daemon 설정 또는 native gRPC/upgrade, admin TLS identity 권한 축소, Gateway 침해 후 daemon 권한을 증명하지 않는다.

### 2026-12-31 회의실 동시 복귀 캐릭터 충돌 보완

- 고정 회의실 좌석 5개에서 가능한 10개 두 좌석 조합 모두 동시에 API-confirmed 복귀가 시작되는 상황을 model test로 확인했다. 기존 독립 경로는 재현한 한 조합에서 캐릭터가 대기 중인 다른 캐릭터의 60×60 sprite 영역을 통과해 test가 실제 겹침에서 실패했다.
- 전역 순차 queue는 30개 동시 복귀에서 최대 39초까지 대기할 수 있어 제거했다. Canvas는 상태 전환 시 다른 캐릭터의 현재 위치를 60px sprite 폭과 보행 여유를 포함한 obstacle로 복귀 경로 계산에 제공하고, 실제 복귀 궤적이 교차하는 캐릭터만 `stateReturnFrame` 표본으로 예약 시각을 늦춘다. 떨어진 경로는 동시에 이동한다. 회귀는 고정 회의 좌석 10개 쌍의 모든 경로, 교차 궤적 10ms 표본, 독립 궤적 동시 시작 및 서로 분리된 30개 경로의 동시 시작을 검사한다.
- 변경 후 전체 Vitest 38개, TypeScript, ESLint, production build와 합성 office return desktop/mobile E2E 2개 통과. `frontend/e2e/dashboard.spec.ts`의 E2E는 `/demo/office`의 메모리 내 합성 전환(5개 IDLE에서 8개 WORKING)이다. 다중 서비스 API 상태 전이 검증으로 간주하지 않으며 실제 FastAPI 통합 증거와 별개다.
- 격리 model test는 고정 회의 좌석에서 두 캐릭터가 복귀하는 10개 조합과 떨어진 30개 궤적을 다룬다. 임의 사용자 배치, 동시에 움직이는 IDLE 방문자와 상태 복귀자의 교차 경로, 실제 API의 여러 서비스가 같은 polling cycle에서 바뀌는 경우 및 전체 5/10/30 공간 충돌은 미검증이다. 가상 사무실 이동 충돌 항목은 부분 완료로 남긴다.
- 문서 직전 SHA `44d6987775844298fec306a368d66d1a2f76443f`의 기본 CI `52918176143` 및 Docker integration/security `52918176092`는 전체 성공했다. 아래 source/test 변경은 그 다음 로컬 변경이므로 해당 CI run이 검증한 것으로 표시하지 않는다.

### 2026-12-31 Docker AuthZ 관리자 기본 거부

- `docker_authz_plugin.py`의 `homepilot-admin` 기본 관리자 identity를 제거했다. 기본 설정에서 admin처럼 보이는 subject와 미설정 subject는 거부된다. 전체 HTTP API 허용은 `HOMEPILOT_DOCKER_AUTHZ_ADMIN_SUBJECT`를 의도적으로 지정한 경우에만 생기며, 해당 설정은 daemon 전권이므로 운영에는 사용하지 않는다.
- Docker-in-Docker 통합 workflow의 fixture 이미지와 marker container 준비를 위해 CI 프로세스에만 `homepilot-ci-admin` subject를 명시했다. 운영 Compose 및 systemd 설정은 이 변수를 설정하지 않는다. 회귀 테스트는 unconfigured admin denial과 명시적 CI-style opt-in을 확인한다.
- Windows 로컬 focused pytest: 8 passed, 1 Linux Unix-socket test skipped. 전체 Backend pytest 248 passed, 4 Linux/OpenSSL 전용 skipped; Ruff, compileall 및 production env-file을 사용한 Compose 전체 profile config도 통과했다. 테스트가 갱신한 기존 Phase 6 JSON 증거 파일은 원본 tracked 상태로 복원했다. 로컬 Gitleaks 실행 파일은 없으며 최신 커밋 CI 검사가 필요하다. 최신 선행 SHA `d46c6a9003af684db0136ea79aaabadb8961c264`의 기본 CI run `52919869927`과 Docker integration/security run `52919869929`는 전체 성공했으며, 두 run은 본 변경을 포함하지 않는다.
- 운영 Docker 관측과 Executor는 계속 비활성이다. AuthZ plugin의 native gRPC/Upgrade 한계, 운영 Ubuntu 구성 및 daemon 경계는 미검증으로 유지한다.

### 2026-12-31 가상 사무실 ambient 경로 시간 분배

- IDLE 데모 캐릭터의 회의실·라운지 왕복 경로는 이전에 각 경유 구간에 waypoint 개수 기준으로 시간을 배분해, 짧은 구간과 긴 구간에서 속도가 달라지고 중간 정지가 발생할 수 있었다. 경로 총 길이 기준으로 진행 거리를 계산하고 시작·종료에서만 easing을 적용하도록 바꿨다. 서비스 작업 상태와 상태 API는 변경하지 않았다.
- 회귀 단위 테스트는 10px 수평 구간과 90px 수직 구간을 포함한 경로의 중간 진행 위치를 검사한다. 기존 구현은 첫 waypoint에서 멈추지만 새 구현은 10px 구간을 지나 긴 수직 구간의 약 40% 지점에 위치한다.
- 전체 Vitest 39개, TypeScript, ESLint, production build가 통과했다. Playwright 회의실 방문 및 작업 상태 전환 후 책상 복귀는 Chromium desktop/mobile 모두 통과(4/4)했다. 이는 `/demo/office` 합성 장식 이동과 fixture 상태 전이 검증이며 실제 FastAPI 상태에 따른 경로 전이나 물리 이동 애니메이션 품질을 증명하지 않는다.
- 임의 배치 collision, IDLE 방문자와 상태 복귀자의 모든 동시 경로, 방 간 업무 의미 이동 및 실제 GPU 성능은 미완료다. 전체 Goal은 계속 미완료다.

### 2026-12-31 API 확인 상태의 책상 복귀 경로 easing

- 실제 관측값이 `WORKING` 또는 `SUCCESS`로 전환된 캐릭터의 복귀 경로도 경유점마다 easing이 재시작되어 waypoint 수에 따라 속도가 달라질 수 있었다. 총 이동 거리 안에서 전체 시간 진행률에 easing을 적용하고 경유점 내부는 선형 보간하도록 수정했다.
- TDD 회귀는 10px/90px 불균등 경로의 50% 프레임을 확인한다. 이전 계산은 긴 구간의 easing 때문에 약 37.53px에 머물렀고, 수정 결과는 기대한 40px 지점에 도달한다. 기존 경로 거리 배분 테스트도 새 easing에 맞춰 보존했다.
- Vitest 40개, TypeScript, ESLint, production build와 합성 Demo에서 회의실 상태 전환 후 책상 복귀 Chromium desktop/mobile Playwright 2개가 통과했다. 기존 move timing 변경은 실제 FastAPI/API 계약을 바꾸지 않았으며, E2E는 fixture 상태 전환이다.
- 캐릭터 간 모든 동시 경로와 임의 배치 충돌, 실제 API 기반 다중 서비스 이동은 여전히 미검증이다. 전체 Goal은 미완료다.

### 2026-12-31 API 복귀와 IDLE 방문 동선 충돌 방지

- 서로 다른 시작 시각으로 움직이는 IDLE 캐릭터의 회의실 방문 경로와 API 확인 후 복귀 경로가 교차하는 5서비스 조합을 Vitest에서 재현했다. returner 1과 visitor 0은 동시 시작 시 800ms 프레임에서 60×64 sprite bounds가 겹쳤다.
- 복귀 scheduler가 기존 복귀 reservation에 더해 각 IDLE 캐릭터의 현재 elapsed phase, 회의실·라운지 경로를 샘플링하도록 연결했다. 지연 중에는 복귀자가 시작 위치에 정지해 있는 상태도 충돌 검사에 포함한다. 후보 경로의 10ms 표본에서 주변 ambient sprite envelope와 겹치면 시작 시각을 다음 안전 지점으로 미룬다. 고정 furniture와 desk obstacle 검사는 기존대로 유지한다.
- 회귀 테스트는 unscheduled 충돌을 먼저 확인하고 scheduler 적용 후 대기 및 실행 전 구간에서 겹침이 없는지 확인한다. 전체 Vitest 41개, typecheck, ESLint, production build 및 meeting visit/state return Chromium desktop/mobile E2E 4개가 통과했다. E2E는 합성 Demo이며 실제 API 다중 상태전이 테스트가 아니다.
- 이번 충돌 검증은 고정 5/10/30 장면 각각에서 한 복귀 경로와 모든 IDLE ambient 경로의 표본 phase를 검사한다. 10/30개 모든 반환 조합, 사용자 임의 배치, IDLE 간 phase의 전체 조합 및 Full Soak은 검증하지 않았다. 목표 행은 부분 완료로 유지한다.
- 직전 코드 SHA `427ed4fb5a0b4198818b579463ffa0699e13d669`의 기본 CI `52924482959` 및 Docker 통합·보안 `52924482957` 전체 성공을 확인했다. 이 CI는 현재 충돌 scheduler 변경을 포함하지 않는다.

#### 2026-12-31 고정 장면 규모별 ambient/복귀 충돌 표본 보강

- scheduler model test를 5/10/30 서비스 장면으로 확장했다. 각 규모에서 하나의 복귀 경로와 나머지 IDLE 캐릭터들의 실제 계획 경로·독립 elapsed phase를 함께 예약에 넣고, 복귀 대기부터 경로 종료까지 50ms 표본에서 전 캐릭터 envelope 충돌이 없는지 확인한다.
- 5서비스에서는 unscheduled 800ms 충돌 재현 및 scheduler 지연을 요구하고, 10/30서비스에서는 해당 표본의 안전한 시작과 충돌 부재를 확인한다. Vitest 전체 41개 통과. 이 model 표본은 Playwright나 실제 API 상태 전이, 모든 phase 조합 및 임의 사용자 배치의 증거가 아니다.
### 2026-12-31 IDLE 캐릭터 공통 시간표 및 늦은 합류 충돌 보완

- 독립된 IDLE 시작 시각을 각 캐릭터의 ambient animation 기준으로 사용하면 같은 회의 동선에서 방문 구간이 겹치는 결함을 재현했다. 기존 시작 위상 분리 방식은 전체적으로 안전하지 않았다.
- 가상 사무실 인스턴스별 단일 epoch를 사용해 회의실·라운지 슬롯을 정렬했다. 뒤늦게 IDLE 상태가 되거나 목록에 추가된 서비스는 다음 자신의 전역 슬롯에서만 방문을 시작하고, 그 전까지는 책상 위치에 머문다. 합류 대기 중 정지 위치와 방문 궤적 모두 진행 중인 API 확인 복귀 경로와 겹치지 않는지 검사한다.
- 5/10/30 서비스 고정 배치에서 늦은 합류자가 공통 시간표를 따르는지 모델 테스트를 추가했다. 전체 Vitest 42개, TypeScript typecheck, ESLint, production build 통과. 합성 Demo의 회의 방문 desktop/mobile 2개와 회의 방문 후 WORKING 전환·책상 복귀 desktop/mobile 2개 Playwright 통과.
- 이번 테스트는 브라우저 fixture 기반 Demo 동작이다. 실제 FastAPI 다중 서비스 동시 상태 전이, 임의 사용자 배치, 전체 동적 장애물 충돌, 실제 GPU 및 5/10/30 FPS 재측정은 확인하지 않았다. 전체 제품 Goal은 미완료다.
#### 캐릭터별 모션 재활성화 슬롯 검증

- 캐릭터별 모션 설정을 끄면 desk에 정지하고, 다시 켤 때 현재 ambient 구간 중간에 튀어들지 않도록 다음 공통 방문 슬롯을 계산한다. 설정 변경으로 인한 방문도 진행 중인 상태 복귀 동선과 교차하지 않도록 같은 return reservation 검사를 사용한다.
- 5-service 합성 Demo에서 두 번째 IDLE 캐릭터의 모션을 저장 후 비활성/재활성하고, 이후 9초간 desktop/mobile 프레임 계측값을 표본화했다. 걷기·회의·라운지 동시 인원 합계는 모든 표본에서 1 이하였고 실제 이동 표본이 존재했다. 해당 Playwright 2개, Vitest 42개, typecheck, ESLint, production build 통과.
- fixture Demo 검증이며 실제 FastAPI 다중 서비스 전이, 임의 사용자 배치, 장시간 부하와 GPU는 미측정이다. 전체 Goal은 미완료다.
-
#### 최신 CI의 ambient E2E 표본 동기화 오류 수정

- SHA `0671aaee606716cee0a5968507a4e1957b246736`의 기본 CI에서 신규 Playwright가 walking/meeting/lounge 계측값을 서로 다른 CDP 요청으로 읽었다. ticker가 각 요청 사이에 갱신될 수 있어 조합된 표본에 `walking=1, meeting=1`이 함께 나타났다. 같은 코드 SHA에서 Docker 통합·보안 workflow는 통과했다.
- E2E를 단일 `page.evaluate`로 세 값을 동시에 읽도록 바꿨다. 이동/방문 충돌 판정 기준은 그대로 유지했다. 로컬 desktop/mobile 2개 통과, Vitest 42, typecheck, ESLint 통과.
- Linux runner에서 최신 후속 commit을 다시 검사해야 한다. 실제 API multi-service transition, arbitrary layout collision 및 전체 Goal은 여전히 미검증/미완료다.

### 2027-01-01 캐릭터 외형 설정 복구 안전성

- 브라우저 저장값에서 캐릭터 팔레트가 누락되거나 숫자가 아닌 값이면 기존 정규화가 `0`으로 바꿔 첫 외형을 임의 선택했다. 범위 밖 정수는 저장 경로 계약대로 0–29에 제한하고, 누락/비유한 값은 `-1` 자동 배정으로 복원하도록 이름·역할·팔레트·말풍선·모션 정규화를 한 함수로 모았다.
- 설정 정규화 회귀 2개와 전체 Vitest 44개, TypeScript, ESLint, production build가 통과했다. 5/10/30 서비스 설정 화면에서 30번째 외형을 저장하고 reload 뒤 복원하는 Chromium desktop E2E도 통과했다.
- 기준 커밋 `7d7f4ea7f0fe549c3d4cefc3221867c05baf5381`은 기본 CI run `53095944571`과 Docker 통합·보안 run `53095944575`가 모두 전체 성공했다.
- 이 변경은 UI의 로컬 저장 복원만 다룬다. 서비스 식별·관측 상태 및 운영 API에는 영향이 없다. 전체 Goal은 계속 미완료다.

### 2027-01-01 ambient 재합류 CI 계측 timeout 수정

- SHA `55140e4bdbaa2e973aa56d1d322afbac0c5d6e23`의 Docker 통합·보안 run `53096686870`은 전체 성공했으며, 기본 CI run `53096686877`은 frontend Playwright 46 passed/3 skipped였지만 desktop의 90표본 ambient overlap 테스트가 60초를 넘었다. `page.waitForTimeout(100)`과 90회 개별 CDP read의 원격 왕복·renderer 부하가 원인이었다. 이동 충돌 assertion 실패는 아니었고 mobile 동일 검사는 13.1초에 통과했다.
- 90개 표본/약 9초 조건과 같은-frame 동시성 assertion은 유지하고 browser-context 내부 `setInterval`에서 표본을 수집하도록 바꿨다. 로컬 desktop/mobile은 11.0/10.7초에 통과했고 Vitest 44, typecheck, ESLint, production build도 통과했다.
- 수정 코드 SHA `1ea680a8c2c90f29abdae711ba7bf5ddaa66256d`의 기본 CI [53097877829](https://github.com/bangcepslabs/HomePilot/actions/runs/53097877829)와 Docker 통합·보안 [53097877809](https://github.com/bangcepslabs/HomePilot/actions/runs/53097877809)가 전체 성공했다. 기본 CI backend, frontend 전체 Playwright 47 passed/3 conditional skip, production build, audit, Trivy runtime 검사 통과. Docker integration, AuthZ daemon, Gitleaks, runtime/dev pip-audit, runtime/Collector Trivy 및 SBOM도 통과했다. Full Soak은 수동 trigger라 skip됐다.

### 2027-01-01 예약 백업 최신성 UI

- 예약 백업 API가 계산하는 최근 실행 경과(`age_seconds`)를 환경 설정 화면에 표시한다. 값이 없거나 유효하지 않으면 `확인 불가`로 남기며 백업/복원 동작이나 freshness 임계값은 변경하지 않았다.
- 운영 자동화 화면 desktop/mobile E2E에서 경과 60초가 `1분`으로 나타나는지 확인했다. Vitest 44, TypeScript, ESLint, production build 통과. 실제 Ubuntu timer·백업 저장소 및 장기 실행은 미검증이다.
- 해당 UI 변경 SHA의 원격 CI는 push 후 확인한다.

### 2027-01-01 복원 검증 시각 노출

- Preferences의 예약 백업 카드가 기존 복원 검증 상태만 보여 주던 것을 완료 시각까지 표시하도록 보완했다. UI는 이미 API가 제공하는 안전한 UTC 완료 시각을 사용하며 백업 실행·복원·보존 정책이나 운영 일정을 변경하지 않는다.
- fixture E2E에 완료 시각을 포함하고 desktop/mobile 두 브라우저 프로젝트에서 표시를 확인했다. TypeScript typecheck, ESLint, Vitest 44개, production build도 통과했다. Vitest/정적 검사/빌드는 변경 후 실행했고, 날짜 assertion은 화면 포맷에 맞춰 수정한 뒤 E2E 2개를 재실행해 통과했다.
- 최신 이전 커밋 `4203c1cdd8a250100b789b95372d25ab7e9eabb4`의 Docker 통합·보안 workflow `53098930441`은 전체 성공했다. 기본 CI `53098930450`은 frontend Playwright 단계가 실행 중이며 아직 전체 결과가 확정되지 않았다.
- 이 작업은 Phase 9 상태 표시의 일부 보완이다. 실제 Ubuntu systemd 및 저장소, 실제 백업 복원, AI Runner 격리, 운영 Docker 권한 경계, 전 캐릭터 공간 상호작용과 Full Soak은 미완료다.

### 2027-01-01 정기 운영 보고서 상태 감시 연결

- `scheduled-report.sh`가 보고서를 생성할 때 `/automation-status/report.json`에 `RUNNING` 및 최종 `SUCCEEDED`/`FAILED` 상태를 원자 기록한다. projection은 schema, 상태, UTC 시작·완료 시각, 결과 크기뿐이며 보고서 본문·경로·digest·실패 원문을 쓰지 않는다. 상태 디렉터리는 기존 Compose에서 read-only로 공유된다.
- 관리자 전용 `GET /api/v1/automation/report`가 projection을 no-follow regular-file 읽기, 크기 제한, timestamp/type 검증 후 반환한다. 36시간 지난 성공 및 2시간 넘은 실행은 `STALE`; 미구성/미기록/손상 기록은 별도 상태다. Preferences에 상태·시각·경과·크기를 표시한다.
- 검증: API 계약 25개, 변경 Python Ruff, compileall 통과. fake-Docker scheduled report 격리 테스트에서 성공/실패 전이, mode 0644, 허용된 필드만 기록, lock 경쟁, report projection 검증과 90일 정리가 통과했다. Bash syntax와 Compose config도 통과했다. Frontend typecheck, ESLint, Vitest 44개, production build 및 desktop/mobile Preferences E2E 2개 통과. pytest에서 기존 만료 세션 fixture 관련 SQLAlchemy `SAWarning` 1건이 관찰됐고 이 작업에서 무관한 경고는 바꾸지 않았다.
- 코드 SHA `479e778acb6fa0b1dc85bfab0b337f1cba9b91bf`의 기본 CI [53101054090](https://github.com/bangcepslabs/HomePilot/actions/runs/53101054090), Linux Deployment Checks [53101054094](https://github.com/bangcepslabs/HomePilot/actions/runs/53101054094), Docker integration/security [53101054060](https://github.com/bangcepslabs/HomePilot/actions/runs/53101054060)가 모두 전체 성공했다. 전체 backend/frontend E2E, report lifecycle, network egress, Docker integration/AuthZ, Gitleaks, runtime/dev pip-audit, Trivy 및 SBOM job이 성공했고 Full Soak은 수동 조건으로 skip됐다.
- Windows에서는 ShellCheck를 실행하지 않았지만 Linux deployment workflow의 ShellCheck 및 격리 lifecycle 검증이 통과했다. systemd timer 실제 설치·실행, Ubuntu 권한/저장소 내구성 및 운영 보고서 스케줄은 미검증이다. 전체 Goal은 계속 진행한다.

### 2027-01-01 캐릭터 상태 모션 및 제품 감사 정합성

- 제품 감사표가 추가 캐릭터 24종의 보행 atlas 연결과 작업 보조 frame을 누락하고 있어 실제 `OfficeCanvas` atlas 사용과 E2E 근거에 맞춰 수정했다. 좌석 이동 저장/복원 기능도 기존 편집 UI와 desktop/mobile E2E 근거에 맞춰 기술했다.
- WARNING 캐릭터 상태에는 캐릭터별 위상이 다른 저진폭 지속 자세 움직임을, ERROR 캐릭터 상태에는 상태 진입 시 감쇠하는 짧은 반응을 연결했다. 서비스 Health와 Character task 상태 모델은 변경하지 않았고 reduced-motion/편집 상태에서는 기존처럼 Pixi ticker를 멈춘다.
- 변경 후 Vitest 전체 46개, TypeScript typecheck, ESLint, production build 및 fixture 기반 API character-state E2E desktop/mobile 2개가 통과했다. E2E에서 WARNING만 animating 상태로 고정하고 두 캔버스 frame을 비교해 변화가 확인됐다. 화면 증거 `artifacts/verification/product/character-status-motions/desktop-warning.png` 및 `mobile-warning.png`를 저장했다. 해당 E2E는 응답을 fixture로 제공하므로 실제 운영 API 검증으로 해석하지 않는다. 기존 작업 pose 스크린샷은 테스트 재생성 과정의 바이트 차이를 되돌려 보존했다.
- 전체 Goal은 미완료다. 신규 캐릭터의 별도 WARNING/ERROR 그림, 실제 API 기반 다중 서비스 상태 전이, 업무 의미에 따른 방 이동, 전면 동적 충돌, 실제 GPU 30FPS와 장기 측정은 남아 있다.


### 2027-01-01 가상 사무실 복구 상태 시각화 보완

- API가 제공하는 복구 workflow 상태를 서비스 Health 및 일반 작업 상태와 별도로 매핑했다. 승인 대기·실행·검증·성공·실패·차단·미확정·모의 실행 표식을 캔버스에 표시하고 접근성 서비스 목록에도 원본 복구 상태를 노출한다. RUNNING/VERIFYING 복구는 작업 pose를 사용하지만 서비스 상태 값을 덮어쓰지 않는다.
- 상태 매핑 Vitest, frontend Vitest 47개, TypeScript typecheck, ESLint, production build가 통과했다. 데스크톱·모바일 Playwright fixture E2E 2개에서 실행 중 복구와 승인 대기 표식, ERROR/UNHEALTHY 상태의 독립 표현을 확인했다. 화면 증거: artifacts/verification/product/recovery-visual-states/.
- 이는 fixture 기반 UI 계약 검증이며 실제 복구 backend/browser 흐름 또는 운영 executor 검증이 아니다. AI Runner OS 격리, Docker daemon 권한 경계, 운영 Executor, 실제 GPU/30FPS 및 Phase 9의 실제 Ubuntu 스케줄·복원 검증 등 전체 Goal 잔여 항목은 계속 미완료다. Full Soak을 실행하지 않았다.

### 2027-01-01 커스텀 사무실 배치 복귀 경로 검증

- 완료 매트릭스에서 커스텀 저장 배치의 복귀 동선 검증이 비어 있는 것을 확인했다. 5/10/30 서비스 커스텀 배치 각각에서 한 IDLE 방문 캐릭터의 복귀 궤적과 나머지 캐릭터의 고정 위치 사이 충돌 조건을 model test로 추가했다. 이는 API 상태 전이 자체를 실행하는 검증은 아니다.
- 25ms 표본으로 전체 복귀 구간의 sprite bounds 분리를 검사했고 model Vitest 39개가 통과했다. 이 테스트는 모델 수준 격리 검증이며 실제 FastAPI 다중 서비스 browser 전이 또는 전체 저장 배치 공간을 증명하지 않는다.
- 모든 캐릭터가 회의실 좌석에 동시에 대기하는 인위적 fixture는 현재 ambient 방문 스케줄에서 만들 수 없는 상태였고 경로 계획도 실패했다. 그 상태를 실제 동시 전이로 오인하지 않도록 테스트에서 제외했다. 전체 Goal은 미완료이며, 실제 API 기반 다중 서비스 움직임과 모든 사용자 배치 충돌은 계속 확인 대상이다.

### 2027-01-01 격리 Backend 기반 사무실 다중 상태 흐름

- 기존 `phase6e-recovery` Chromium 검증 하네스에 두 번째 독립 loopback fixture 서비스를 추가했다. 실제 FastAPI와 격리 SQLite 수집기를 통해 주 서비스가 IDLE → WORKING → SUCCESS로 바뀌는 동안 다른 서비스가 IDLE을 유지하는 것을 CharacterState API에서 확인했다.
- 브라우저 화면에서 주 서비스를 명시적으로 선택한 뒤 WORKING/SUCCESS를 확인했다. 첫 시도는 기본 선택된 다른 IDLE 서비스의 상세 패널을 검사해 실패했고, 테스트가 주 서비스 버튼을 선택하도록 고친 뒤 통과했다. 상태 API 자체는 첫 시도에서도 의도대로 두 서비스 값을 반환했다.
- 별도의 세 번째 서비스를 API로 등록하고 사무실 요약이 3개 서비스 및 3개 외형을 보고하는지 확인했다. 데스크톱과 390px 모바일 캡처/가로 넘침 검사도 확보했다. 최초 통과 증거와 최신 재실행 증거는 각각 `artifacts/verification/phase8/integration/office-multistate-20270101-final/`, `...-final-rerun/`에 저장했다. 첫 디버그 시도의 선택 UI 불일치 증거는 `.../office-multistate-20270101/`에 보존하고 성공 근거에는 포함하지 않았다.
- 최신 재실행에서 Chromium E2E 1개 통과, 시나리오에 해당하지 않는 복구 테스트 1개 skip, browser exit code 0, Action 0건, Executor 호출 0건, 예상 밖 Worker 오류 0건이었다. Vitest 48개, TypeScript, ESLint, production build, Ruff, compileall 및 `git diff --check`도 통과했다. 로컬 Gitleaks 실행 파일을 찾지 못해 이 변경의 Gitleaks는 CI 결과가 필요하다.
- 후속 브라우저 재실행에서는 주 캐릭터를 WORKING으로 둔 동안 동료 캐릭터를 선택해 UI가 `휴식 중`을 표시하고, 주 캐릭터로 돌아오면 `작업 중`을 유지하는지도 통과했다. 이 보완 JSON/PNG는 `artifacts/verification/phase8/integration/office-multistate-20270101-ui-rerun/`에 보존했다.
- 이번 검증은 실제 격리 Backend 및 loopback fixture 기반이며 운영 서비스·Docker·외부 AI를 사용하지 않았다. 두 서비스의 서로 다른 작업 상태 전이를 확인했지만 실제 운영 작업 상태 공급자, 다수 캐릭터의 동시 이동/임의 배치 충돌, 실제 GPU 및 30FPS는 검증하지 않았다. 최신 CI는 이 변경 이후 아직 재실행하지 않았다. 전체 Goal은 미완료다.


### 2027-01-01 Pixi renderer steady-size resize ?? ? ???

- OfficeCanvas? React ?? ??? ?? scene redraw?? renderer? ?? ???? `renderer.resize()`? ???? aspect ratio ? ?? ???? ????? ??? ???. Pixi ticker? sprite animation? ???? draw? ? ticker frame?? ???? ???. ?? renderer ??? ?? ?? resize??, canvas ??? theme ???? ? ?? ?? ????. redraw? resize ??? ???? `data-draw-count` ? `data-renderer-resize-count` ??? ????.
- 5/10/30 ??? renderer E2E?? zoom ???? ?? redraw? ??? ?? `data-draw-count` ??? ????, canvas ??? ???? resize count? ??? ???? assertion? ????. ?? ?? ?? ?? ???? resize? ???? ??? ????. ?? ?? ???? ?? attribute? ?? ?? assertion? ????, ?? ? desktop/mobile ?? ????. ? ????? ??? 2? warmup? 8?1? ??? ????.
- Windows Chromium SwiftShader ???: desktop DPR 1?? 5/10/30 ?? FPS 30.00/28.75/28.75, ?? frame 34.06/34.05/35.83ms; mobile profile DPR 3?? 30.00/30.00/30.00 FPS, 34.10/34.00/36.11ms. ?? ??? desktop 28.75/30.00/28.75, mobile 28.75/30.00/27.50 FPS??. mobile 30? ??? ?? 27.50?? ?? 30.00 FPS? ????? ????/GPU ???? CPU? ?? ???? desktop 30?? 28.75 FPS? ????? ???? ?? ???? ?? ??? ???. ? ??? 30??? browser/GPU process CPU? desktop 911.53/891.80% per core, mobile 902.18/887.71% per core?. SwiftShader ???? ?? GPU ?? ?? ???? ?? ??? ???. ?? JSON? ??? `artifacts/verification/product/office-performance/rendering-desktop.json`, `rendering-mobile.json` ? ?? ??? 5/10/30 PNG? ????.
- `npm run typecheck`, `npm run lint`, Vitest 48?, production build, desktop/mobile renderer E2E? ????. Full frontend Playwright suite, backend, Linux CI ? ?? ??? ? ???? ???? ???. ?? Goal? ????? ?? GPU 30FPS, ?? ??, ?? ?? ??, Phase 9 ?? ?? ?? ?? ?? ?? ??.

### 2027-01-01 저장된 사무실 배치 변경 후 장식 경로 재계산

- `OfficeCanvas`가 해석된 서비스 ID, workstation 좌표, scene 높이 및 장식 설정의 layout signature를 추적하도록 했다. 첫 렌더링 이후 signature가 바뀌면 위치에 의존하는 ambient/return 경로 캐시만 폐기하고 새 layout 기준으로 다시 계획한다. 서비스 상태는 API projection에서 계속 가져오므로 위치 편집이 IDLE/WORKING 등의 실제 상태를 바꾸지 않는다.
- `virtual office replans decorative routes after saving a moved workstation` Playwright fixture E2E를 추가했다. 배치를 이동·저장한 뒤 replan count 증가와 선택된 캐릭터의 IDLE 상태 보존을 확인한다. 전체 frontend Vitest 48개, TypeScript typecheck, ESLint, production build가 통과했다. 가상 사무실 desktop/mobile Playwright 18개 중 17개 통과, 기존 조건부 mobile pinch zoom skip 1개로 종료했다(2분 36초).
- 이번 검증은 fixture 상태와 브라우저 layout 동작 검증이다. 실제 FastAPI 다중 서비스 상태, 모든 캐릭터 간 동적 충돌, 실제 GPU 성능은 입증하지 않는다. 전체 Goal은 계속 미완료다.

### 2027-01-01 layout 경로 재계획과 실제 상태 전환 보존

- 새 layout이 서비스 수 변경을 동반할 때 기존 stateJourneys를 초기화하던 문제를 CI에서 확인했다. 5개 IDLE 서비스의 회의 경로 중 8개 WORKING 서비스로 전환하면 layout signature 변경이 상태 전환·복귀 기록까지 지워 두 desktop/mobile E2E가 실패했다. 원인을 환경 flake로 처리하지 않았다.
- 수정은 현재 journey 상태와 sprite 위치를 보존하고 desk 기반 meeting/lounge/return 경로만 새 layout에 맞춰 재계산한다. 기존 IDLE visitor가 새 workstation에서 벗어나 있으면 우선 새 책상으로 복귀시키고 다음 ambient visit을 지연한다.
- 실패를 재현했던 상태 전환 E2E와 저장 배치 replan E2E를 desktop/mobile에서 다시 실행해 4개 모두 통과했다. Vitest 48개, typecheck, ESLint, production build도 통과. 수정 커밋 3e48ea08290cb650a1083bc9d8fcf0d036e8b972의 기본 CI와 Docker 통합·보안 workflow가 모두 성공했다. 기본 CI: pytest 253 passed/1 skip, Ruff, compileall, runtime/dev pip-audit, Compose 및 runtime image build, frontend typecheck/ESLint/Vitest/build, Playwright 49 passed/3 conditional skip와 offline E2E 2 passed. Docker workflow: Gitleaks 8.30.1 checkout scan 1 commit/약 4.02 MB/누출 없음, runtime/dev pip-audit, runtime·Collector Trivy gate 및 SBOM, Docker integration/AuthZ 전체 성공. Full Soak은 수동 workflow 조건으로 skip했다.

### 최신 원격 상태

- 코드 커밋 3e48ea08290cb650a1083bc9d8fcf0d036e8b972 기본 CI [53117776931](https://github.com/bangcepslabs/HomePilot/actions/runs/53117776931) 및 Docker 통합·보안 [53117776932](https://github.com/bangcepslabs/HomePilot/actions/runs/53117776932) 전체 성공을 확인했다. 문서 정정 커밋이 뒤따랐으므로 해당 CI는 코드가 포함된 3e48ea0 SHA 결과로 구분한다.
- 완료 매트릭스의 layout 경로 항목은 fixture E2E 확인 완료로 기록한다. 전체 Goal은 미완료이며 실제 GPU·Ubuntu 운영·Docker 권한 사용·Full Soak은 완료로 표시하지 않는다.

### 2027-01-01 hosted mobile renderer test budget

- 문서 전용 SHA de787b486d9427477a7cfe61f3b73e306dcd8b2e의 기본 CI는 최초 실행 및 frontend job 단독 재실행 모두 모바일 5/10/30 renderer sampling E2E가 120초 상한을 넘어 실패했다. 동일 소스 SHA 3e48ea0에서는 전체 CI가 성공했고 desktop renderer E2E도 통과했다. 실패는 code assertion이 아니라 bounded test wall-clock 초과였다.
- 5/10/30 각각의 8회 1초 sample, DPR, zoom redraw, resize invariant 및 JSON 측정 방식은 유지하고 해당 E2E의 최대 시간만 120초에서 180초로 늘렸다. 로컬 desktop/mobile renderer E2E 2개가 1분 54초에 통과했다.
- 이 수정은 30개 서비스 30FPS 달성을 주장하지 않는다. Windows SwiftShader의 실제 sample 결과만 수집하며 Linux/GPU 성능 증거와 구분한다. 수정 SHA 7829342835e31940918a27481d62bb176e7b7c0의 기본 CI [53122043248](https://github.com/bangcepslabs/HomePilot/actions/runs/53122043248)와 Docker 통합·보안 [53122043300](https://github.com/bangcepslabs/HomePilot/actions/runs/53122043300)이 전체 성공했다. 기본 CI는 frontend Playwright 49 passed/3 conditional skip, offline E2E 2 passed와 backend·Ruff·compileall·pip-audit·Compose 및 build를 통과했다. Docker workflow의 Gitleaks 8.30.1 checkout, runtime/dev pip-audit, runtime·Collector Trivy gates, CycloneDX SBOM, Docker integration/AuthZ가 모두 성공했다. Full Soak은 수동 조건으로 skip됐다.

### 2027-01-01 180초 bounded renderer E2E 완료

- 5/10/30 renderer 측정의 기존 8개 1초 표본 방식은 그대로 유지했다. hosted mobile SwiftShader에서 종전 120초 전체 테스트 시간이 두 번 초과되어 해당 E2E 제한만 180초로 늘렸고, 로컬 desktop/mobile sample E2E 2개 및 최종 hosted 전체 CI에서 통과했다.
- 코드/테스트 SHA 7829342835e31940918a27481d62bb176e7b7c0의 기본 CI와 Docker/security workflow 전체 성공. 이 수치는 실제 30 FPS 달성이나 GPU 성능을 뜻하지 않는다. Full Soak과 Ubuntu 운영 확인은 미완료다.

### 2027-01-01 ?? ?? ?? ?? ??? ?? ? ?? ??

- `scheduleOfficeReturn`? ?? ??? ?? ?? ??? ?? ???, ??? ?? ?? ??? ?? ??? ?? ???? ??? ????. ?? ?? ???? ?? ??? ??? ?? ???? ?? ??? ???? ?? ?? `0`? ????.
- ?? ??? ?? ??? ?? ??? `undefined`? ????. ???? ?? ???? ?? ??? ?? ?? ??? ??? ? ?? ???? ?? ??? ???? ???. ?? ?? ?? ?? ??? ???? ????, ? ??? ?? ????? ??? ???? ??? ?? ???.
- ??: virtual-office model 40?, frontend Vitest ?? 49?, TypeScript typecheck, ESLint, production build ??. ?? 5?8 IDLE?WORKING ??? ?? ???? E2E? desktop/mobile 2? ?? ????. ? ?? SHA? ?? CI ??? ?? ??.
- ?? ??? ?? ??? ?? FastAPI ?? ??? ?? ??? ?? ??, ??? ?? UX, ?? GPU/30FPS, Full Soak? ??? ????.

### 2027-01-01 ?? ??? ?? Demo ????? ??

- ?? Chromium?? `/demo/office`? ?? ?? ?? ??? 15? ???? ?? ?? PNG? ????. ???? `artifacts/verification/product/office-animation-video/virtual-office-mixed-demo.webm` (7,413,774 bytes) ? `virtual-office-mixed-demo.png` (807,372 bytes)?.
- PNG? ?? ?? ??? ????. ???? `DEMO ? ?? ???`, API/?? ??? ??? ??? ?? fixture ???? ????. ? ??? ?? Backend ??, ?? ??, ?? ?? GPU ?? ??? ???.
- ??? ??? 5/10/30 ??? ??? ?? API integration evidence? ?? ?? ??? ????. ?? Goal? ????.

### 2027-01-01 production renderer 진단 계측 제거

- `OfficeCanvas`의 FPS/frame-time 표본 수집, draw/layout/resize 카운터, 캐릭터 상태 카운터는 UI 기능이 아니라 개발·E2E 검증 계측이다. 이 DOM 쓰기와 매 프레임 표본 배열 작업을 Vite development build에서만 실행하도록 제한했다. production build에서는 진단 속성 및 배열 표본 처리가 번들에서 제거되는 것을 검색으로 확인했다. 사용자 상태·애니메이션 계산과 개발 E2E 계측 경로는 유지했다.
- frontend Vitest 49개, ESLint, TypeScript typecheck, production build 통과. 기존 5/10/30 renderer Playwright 2개(desktop/mobile) 통과, 실행 시간 1.6분. 새 수치 JSON은 `artifacts/verification/product/office-performance/production-diagnostics-gate/`에 보존했다. 기존에 있던 캡처와 JSON은 그대로 복원해 덮어쓰지 않았다.
- 새 표본은 Vite development server에서 수집했고 SwiftShader를 사용했다. DPR 1 desktop의 5/10/30 frame mean은 34.16/34.05/35.31ms, DPR 3 mobile은 34.12/34.03/35.62ms였다. ticker가 30FPS로 제한되고 보고 FPS가 30으로 반올림되므로 이 결과는 지속적인 30FPS 달성 또는 production 성능 향상을 입증하지 않는다. 실제 GPU, production browser 측정과 30-service 30FPS는 미완료다.
- 이 검증 기록은 기준 SHA `fad738fd06b572fbcf515bea6b1673f9533a99fa`의 작업 디렉터리에서 생성한 것이다. 여기 기록한 frontend 검사와 renderer E2E는 로컬 결과이며 GitHub CI 결과를 대체하지 않는다. 전체 Goal은 미완료다.

### 2027-01-01 실제 API 다중 서비스 사무실 상태 흐름

- 기존 실제 Backend Integration Demo는 임시 FastAPI/SQLite와 loopback fixture를 사용했지만 두 번째·세 번째 서비스가 함께 서로 다른 확인 상태를 갖는 화면 증거는 없었다. 테스트 fixture에 서비스별 작업 상태를 제어하는 로컬 전용 경로를 추가하고, 실제 관측 저장 및 CharacterState API가 세 서비스를 각각 `SUCCESS`, `WORKING`, `UNKNOWN`으로 projection하도록 브라우저 E2E를 확장했다. DB 직접 삽입과 API 응답 가로채기는 사용하지 않는다.
- desktop/mobile 접근성 서비스 목록에서 세 상태를 확인하고 고유 외형 배치를 증거로 캡처한다. 임시 SQLite/관리자와 loopback fixture만 사용하며 외부 AI 호출은 하지 않는다. 신규 캡처는 Linux workflow Artifact의 run별 격리 폴더에 저장한다.
- 로컬 Python 3.14 환경에는 SQLAlchemy가 없어 실제 FastAPI harness와 전체 backend pytest를 실행할 수 없었다. Python compileall, frontend ESLint, Playwright test discovery는 통과했다. 전체 통합 검증은 push-triggered Linux Deployment Checks에서 확인한다. 이 기능은 workflow 성공 전까지 검증 미완료다.
- 최초 Linux Deployment run `53130313861`에서는 API가 세 상태를 반환했지만 사무실 화면의 기존 React Query 캐시가 자동 갱신되기 전에 테스트가 옛 `IDLE` 텍스트를 확인해 실패했다. polling timeout은 늘리지 않고, API 상태를 먼저 확인한 뒤 E2E가 페이지를 다시 불러 최신 API 상태를 렌더하도록 수정했다.

### 2027-01-01 실제 API 다중 상태 E2E 원격 검증 완료

- 수정 SHA `3684f65be26fc028d3e59c35b740bf7bf5600156`에서 기본 CI [53130934656](https://github.com/bangcepslabs/HomePilot/actions/runs/53130934656), Docker 통합·보안 [53130934589](https://github.com/bangcepslabs/HomePilot/actions/runs/53130934589), Linux 배포 사전 검증 [53130934720](https://github.com/bangcepslabs/HomePilot/actions/runs/53130934720)이 전부 성공했다.
- 기본 CI: pytest 253 passed/1 skipped, compileall/Ruff/runtime·dev pip-audit/Compose/runtime 이미지 검사 성공. Frontend npm audit, typecheck, ESLint, Vitest 49개, production build 성공. Playwright 49 passed/3 conditional skip, offline E2E 2 passed.
- Linux `browser-integration-demo`: 실제 FastAPI·격리 SQLite·수집기·loopback fixture 사용, `office` 시나리오 1 passed와 해당 없는 recovery 시나리오 1 skipped, browser exit code 0. API에서 세 서비스 `SUCCESS`, `WORKING`, `UNKNOWN`을 확인하고 최신 페이지 재조회 후 desktop/mobile 화면을 확인했다. Executor 호출 0, Worker 예상 밖 오류 0. 증거는 GitHub Actions run `53130934720` artifact에 저장됐다.
- Docker/security workflow는 daemon AuthZ, Docker integration의 collector 중단·복구 및 재생성 테스트, Gitleaks checkout 1 commit/약 4.06 MB/leak 0, runtime/dev pip-audit, runtime·Collector Trivy(High/Critical 0), CycloneDX image SBOM 두 건을 성공했다. Full Soak은 수동 실행 조건으로 skip됐으며 Trivy DB revision 값은 이 결과에서 별도 기록하지 않았다.
- 제한: 이 E2E는 운영 서비스의 실제 작업 상태나 장애/복구 전이가 아닌 격리된 다중 서비스 상태 표시를 검증한다. 전체 Git 이력 Gitleaks, GPU/30FPS, Ubuntu 운영 환경, Phase 9 장기 검증 및 Full Soak은 미완료다. 전체 Goal은 계속 진행한다.

### 2027-01-01 실제 관측 상태에서 작업 pose 렌더링 단언 추가

- 실제 API 상태 변경 후 접근성 텍스트뿐 아니라 `office-canvas` 개발 계측의 `data-working-main-frame-count`가 양수인지 확인하도록 integration E2E를 보완했다. 이 값은 Pixi ticker가 WORKING character frame을 실제로 그린 경우에만 증가한다. 목적은 SQLite-backed task state와 화면 pose 사이의 연결을 증거화하는 것이며, 운영 GPU 성능 수치로 취급하지 않는다.
- frontend ESLint, TypeScript typecheck, Playwright test discovery 통과. 실제 backend/SQLite browser harness는 로컬 Python에 SQLAlchemy가 없어 실행하지 않았고, isolated Linux Deployment Checks에서 실행하도록 남겼다. 운영 서비스, API interception 및 DB 직접 삽입은 사용하지 않았다.


### 2027-01-01 SwiftShader 렌더러 픽셀 상한 최적화

- 동일한 Windows Chromium SwiftShader 장치와 8×1초 표본 방식으로 renderer 내부 픽셀 면적 상한을 1,000,000px로 적용했다. 5/10/30개 서비스의 resolution은 desktop 및 DPR 3 mobile에서 각각 1.0/0.9785/0.8010이었다. viewport와 scene layout은 기준 측정과 같다.
- 30개 서비스 평균 frame time은 desktop 35.36→34.03ms, mobile 36.21→34.53ms였다. 브라우저 전체 프로세스 CPU는 desktop 912.4→604.7%, mobile 884.0→604.7%였다(논리 CPU 한 코어 기준 합계이며 100%를 넘을 수 있음). 5/10개 결과는 큰 개선이 없었다. 최대 관측 frame 지연은 이번 표본에서도 100ms였다. 30FPS 목표인 33.3ms에는 아직 미달한다.
- 기준 JSON은 `artifacts/verification/product/office-performance/experiments/idle-transform-baseline-12fc42e-desktop.json` 및 mobile 파일이다. 최신 측정 JSON과 5/10/30개 desktop/mobile 캡처는 같은 office-performance 디렉터리에 보존했다. 30개 서비스 캡처를 직접 확인했고, pixelated canvas에서 캐릭터와 가구는 식별 가능했다. 1,000,000px 정책이 작은 장면에도 적용되는 점은 E2E에서 resolution 값으로 검증했다.
- renderer sample Playwright desktop/mobile 2개, Vitest 49개, TypeScript typecheck, ESLint, production build가 통과했다. 측정은 Windows SwiftShader 개발 환경 결과이며 실제 GPU, production runtime, OS process RSS 또는 전체 브라우저 RAM의 증거가 아니다. 안정적인 30FPS 달성으로 판정하지 않는다. 전체 Goal은 미완료이고 실제 GPU 및 저사양 기기 검증이 남아 있다.


### 2027-01-01 실제 API 기반 STALE 통합 검증

- office integration harness에서 루프백 fixture의 지정 서비스 수집만 중단하고, 서비스 모니터의 실제 freshness 만료와 DATA_STALE event를 통해 FastAPI/SQLite API의 STALE 상태를 확인했다. 데이터베이스에 상태를 직접 삽입하지 않았다.
- 실제 호스트 STALE, 캐릭터 activity UNKNOWN, 미관측 서비스 activity UNKNOWN를 확인했고 SERVICE_RECOVERED/HEALTHY 회복 이벤트는 생성되지 않았다. Desktop/mobile 스크린샷과 JSON 증거는 artifacts/verification/phase8/integration/에 저장했다.
- Chromium E2E 1 passed, 1 조건부 skip(회복 시나리오 미해당), executor calls 0, unexpected worker errors 0. 진짜 60초 freshness expiry를 기다리는 검증이며 타임아웃 기준을 늦추지 않았다.
- 이 검증은 격리 테스트 실행이며 운영 서비스, Docker daemon, GPU 및 Ubuntu 운영 환경을 검증하지 않았다. 전체 Goal은 미완료이다.


### 2027-01-01 TEST-only Executor process transport

- Connected the guarded Executor transport to a separate TEST-only process entrypoint. It accepts TEST mode only and binds loopback. HMAC key, Executor target allowlist, Docker target/container allowlist, replay SQLite and Docker mTLS material are loaded independently.
- Added a Linux integration test that uses a real process boundary to call the fixed restart route and reject replay after process restart. Windows lacks the OpenSSL certificate generator, so Linux CI evidence is required.
- Local backend pytest: 251 passed, 4 skipped; Ruff and compileall passed. Restored the tracked Phase 6c verification JSON regenerated by pytest. Preserved the other Phase 6 artifact that was already locally modified before this check.
- No connection to production Compose/API or daemon was made. OS sandbox, independent human approval and the production permission boundary are not verified. Production Executor and automatic recovery remain disabled. The overall goal is incomplete.


### 2027-01-01 Executor process negative tests and final CI

- Added process-level negative checks for a signed but unlisted service and a stale target fingerprint. Both must be rejected before the fake Docker mTLS endpoint sees another request; durable replay after Executor restart remains checked.
- Commit `fea003911407c30947a3cf33d9eeeaa3eb625be6`: base CI [53146808131](https://github.com/bangcepslabs/HomePilot/actions/runs/53146808131) and Docker integration/security [53146808129](https://github.com/bangcepslabs/HomePilot/actions/runs/53146808129) both passed. Docker integration pytest reported 254 passed, 1 skipped. Gitleaks, runtime/dev pip-audit, runtime/Collector Trivy, image SBOM and disposable Docker AuthZ/integration jobs passed. Full Soak remained skipped by manual condition.
- This only proves the TEST transport boundary on an isolated Linux runner. Production Docker daemon authorization, OS sandbox for the Executor, independent human approval and Ubuntu operations remain unverified.

### 2027-01-01 안정적인 서비스 자동 배치

- 가상 사무실은 서비스 목록 인덱스로 기본 좌석을 계산해, 서비스가 추가되거나 정렬 순서가 바뀌면 저장되지 않은 기존 캐릭터 좌석이 이동할 수 있었다. 기존 사용자 지정 순서를 유지하면서 신규 서비스 ID를 뒤에 추가해 기존 서비스의 배치를 안정화했다. 좌석은 계속 현재 열 수 설정으로 계산하며, 사용자가 직접 저장한 좌표는 그대로 우선 적용한다.
- Vitest 50개, TypeScript typecheck, ESLint, production build가 통과했다. 데스크톱/모바일 Chromium fixture E2E에서 초기 서비스 순서 저장, 수동 좌석 이동 후 재로드, API 목록의 앞쪽에 신규 서비스 삽입, 기존 ID 순서와 좌석 유지 및 새 서비스의 뒤쪽 배치를 확인했다. 이는 fixture 검증이며 실제 서비스 추가 API 호출은 포함하지 않는다.
- 전체 Goal은 미완료다. 임의 사용자 배치의 전체 이동 충돌, 업무 기반 방 이동, 실제 GPU/안정적인 30FPS, 운영 Docker 권한 경계, Ubuntu 운영 검증, Full Soak은 남아 있다.

### 2027-01-01 SwiftShader 30서비스 픽셀 예산 실험

- 기존 1,000,000px 프로파일과 30서비스 장면만 850,000px로 제한한 프로파일을 같은 Windows Chromium SwiftShader에서 비교했다. 각 viewport에서 5/10/30서비스를 측정하고 장면별 8회 × 1초 표본을 수집했다. 기존 증거를 덮어쓰지 않고 `artifacts/verification/experiments/office-render-pixel-850k/`에 JSON과 desktop/mobile PNG를 저장했다.
- 30서비스 renderer resolution은 0.8010→0.7385였다. 평균 frame time은 desktop 34.0288→33.9950ms, mobile 34.5313→34.4450ms로 사실상 차이가 없었고 두 설정 모두 최대 표본 100ms였다. 브라우저 전체 프로세스 CPU 표본 평균은 604.7→530.0%(desktop), 604.7→533.4%(mobile)로 낮았지만 단일 측정이며 SwiftShader 결과라 성능 이득의 안정성을 입증하지 못한다.
- 화질 밀도 손실에 비해 30FPS 달성에 필요한 frame time 개선이 없어 850,000px 설정은 적용하지 않고 기존 1,000,000px 상한을 유지한다. 실제 GPU와 저사양 기기 검증은 남는다.

### 2027-01-01 격리 실제 API 서비스 추가 및 자동 배치 검증

- Linux Deployment Checks run [53151199864](https://github.com/bangcepslabs/HomePilot/actions/runs/53151199864)에서 격리 FastAPI, SQLite, 실제 서비스 수집기와 loopback fixture를 사용한 `office` 브라우저 시나리오가 통과했다. DB 직접 상태 삽입이나 API 응답 가로채기는 사용하지 않았다.
- 기존 두 서비스가 사무실 설정에 저장된 순서로 표시되는지 확인한 뒤 실제 `/api/v1/services` 등록 API로 세 번째 서비스를 추가했다. 새 ID가 기존 순서 뒤에 추가되고 기존 두 ID 순서가 유지되는 assertion을 desktop Chromium에서 통과했다. 서비스 3개 요약, 3개 캐릭터 외형, 동시 SUCCESS/WORKING/UNKNOWN과 STALE/UNKNOWN 분리 표시도 같은 격리 실제 API 흐름에서 확인했다.
- 결과 JSON, 정제된 화면 캡처 및 배포 lifecycle evidence를 `artifacts/verification/phase8/integration-run-53151199864/`에 저장했다. 스크린샷에는 사용자 chip을 숨겼고 실제 운영 서비스·외부 AI·외부 알림을 사용하지 않았다.
- 변경 SHA `c5a6528b7b73906a5449ea384604e8685ba5e1cc`의 기본 CI [53151199869](https://github.com/bangcepslabs/HomePilot/actions/runs/53151199869), Docker integration/security [53151199963](https://github.com/bangcepslabs/HomePilot/actions/runs/53151199963) 및 Deployment Linux Checks [53151199864](https://github.com/bangcepslabs/HomePilot/actions/runs/53151199864)가 모두 전체 성공했다. 기본 CI의 frontend audit/typecheck/lint/Vitest/build/Playwright/offline E2E, backend pytest/Ruff/compileall/runtime-dev pip-audit/Compose/runtime image 및 Trivy 검사가 통과했다. Docker workflow의 Docker 통합/권한, Gitleaks checkout, runtime/dev pip-audit, runtime/Collector Trivy, CycloneDX SBOM이 통과했다. Linux workflow의 실제 API browser integration, deployment lifecycle, egress 차단 및 Host Agent/AI sandbox 검사도 통과했다. Full Soak은 수동 실행 조건으로 건너뛰었다.
- Windows 로컬에서는 SQLAlchemy backend 의존성이 없어 이 실제 FastAPI/SQLite 시나리오를 실행하지 않았다. Linux runner 결과를 실제 backend 통합 증거로 사용한다. 전체 Goal은 미완료이며 GPU 30FPS, 공간 이동 및 임의 배치 충돌, 운영 권한 경계, Ubuntu 운영, Full Soak이 남아 있다.

### 2027-01-02 가상 사무실 경로 보간 최적화

- 진행 중인 회의실 이동 및 복구 후 책상 복귀 경로의 구간 길이와 전체 거리를 캐시한다. 경로 좌표를 사용할 때마다 확인하므로 좌표를 제자리에서 수정하면 캐시를 무효화하고 올바른 이동을 유지한다. 이 변경을 확인하는 회귀 테스트를 추가했다.
- 가상 사무실 모델 테스트 42개, 전체 frontend Vitest 51개, TypeScript typecheck, ESLint, production build가 통과했다. 전체 가상 사무실 desktop/mobile E2E는 17개 통과, 기존 조건부 pinch-zoom 항목 1개 skip이었다. 기존 8회×1초 표본 조건의 desktop/mobile 5/10/30 렌더러 E2E도 각각 통과했다. JSON과 스크린샷은 `artifacts/verification/experiments/route-geometry-cache/`에 있다.
- 동일 viewport/profile의 기존 production-diagnostics SwiftShader 기준과 비교해 30서비스 평균 frame time은 desktop 35.31→34.01ms, mobile 35.62→34.53ms였다. p95 평균은 desktop 50→33.4ms, mobile 50→41.72ms였다. 브라우저 전체 프로세스 CPU는 desktop 902.9→602.7%, mobile 903.8→607.4%(논리 코어 한 개 기준)로 낮아졌다. 단일 로컬 비교이며 실제 GPU 증거가 아니다. 평균 frame time이 33.3ms를 넘어 30FPS 목표는 아직 미달성이다.
- 30서비스 desktop 캡처를 직접 확인했다. 기존 에셋과 렌더 픽셀 예산은 변경하지 않았다. Backend, 운영 서비스, Docker daemon은 사용하지 않았다. 전체 Goal은 미완료다.
- `/demo/office` fixture E2E 동안 Vite가 선택적 `/api/v1/system/status`, Docker, AI 요청에 대해 loopback backend 연결 거부 로그를 남겼다. 해당 mock/demo 검증은 통과했지만 이 로그는 실제 API 통합 증거가 아니며 별도 backend 통합 검증으로 간주하지 않는다.

### 2027-01-02 Worker 상태 감시 자기 상태 노출

- 기존 Phase 9 Worker monitor는 service monitor, collector, alert, recovery, analysis, AI worker의 heartbeat를 저장했지만 Worker monitor 자신은 감시 목록에서 빠져 있었다. 자신의 task와 loop heartbeat를 상태 projection 및 SQLite history에 포함하고 설정 화면에서 한국어 이름으로 표시한다. 모니터 task 종료는 `FAILED`, 주기 heartbeat가 오래된 경우 `STALE`로 같은 기준에 따라 표현된다.
- `tests/test_worker_heartbeat.py`는 2개 통과(자기 상태 RUNNING 및 task 종료 FAILED 포함), compileall와 frontend typecheck/ESLint 통과. Windows Python에 SQLAlchemy 및 Ruff가 없어 `test_worker_monitor.py`와 Ruff는 로컬 실행하지 못했다. CI 결과가 확보되면 기록한다.
- 배포 환경의 systemd Worker, 장기 heartbeat 적체, SQLite 장기 유지 및 Ubuntu는 여전히 미검증이다. Executor 및 자동 복구 운영 활성화와 무관하게 관측 상태만 추가했다.

### 2027-01-02 Worker 표시명 E2E 및 최신 CI 재검증

- SHA `70b5b0029e38ecc234ee712b5cffea596fff3808`의 Linux Deployment Checks [53157755541](https://github.com/bangcepslabs/HomePilot/actions/runs/53157755541)와 Docker 통합·보안 [53157755596](https://github.com/bangcepslabs/HomePilot/actions/runs/53157755596)은 전체 성공했다. Docker workflow의 Gitleaks checkout, runtime/dev pip-audit, runtime·Collector Trivy 및 CycloneDX SBOM, Docker integration/AuthZ job이 통과했고 Full Soak은 수동 조건으로 skip됐다.
- 같은 SHA의 기본 CI [53157755618](https://github.com/bangcepslabs/HomePilot/actions/runs/53157755618)은 backend pytest, Ruff, compileall, pip-audit, Compose 및 runtime Trivy를 통과했지만 frontend Playwright 2개가 실패했다. Worker 상태 화면은 `service_monitor`를 `서비스 상태 수집기`로 표시하는데 E2E 선택자와 timeline 접근성 이름은 이전 `Service monitor` 표시명을 찾았다. 제품 동작 오류가 아닌 테스트 contract 불일치임을 로그에서 확인했다.
- E2E locator와 24시간/7일/30일 접근성 이름을 한국어 표시명에 맞췄다. RUNNING, heartbeat, 48개 구간, 유일 RUNNING 표본 및 누락 구간 assertion은 유지했다. Windows Chromium desktop/mobile 두 targeted Playwright 테스트가 통과했다. 최신 수정 SHA의 원격 전체 CI는 아직 실행 전이다.
- 전체 Git 이력 Gitleaks, Trivy DB revision, 물리 GPU/30FPS, Ubuntu 운영 환경, 운영 Docker 권한 경계, Full Soak은 여전히 미완료다. 기존 사용자 작업 파일 및 검증 artifact는 보존했다. 전체 Goal은 미완료다.

### 2027-01-02 Worker 표시명 수정 SHA 전체 CI 결과

- 수정 SHA `071ebc791e8e62efb908deaa5f9f8fdbe423b8a5`의 기본 CI [53159190942](https://github.com/bangcepslabs/HomePilot/actions/runs/53159190942)와 Docker 통합·보안 [53159190886](https://github.com/bangcepslabs/HomePilot/actions/runs/53159190886)이 모두 전체 성공했다. Linux Deployment Checks는 코드 범위가 아니어서 실행되지 않았다.
- 기본 CI frontend 전체 Playwright와 offline E2E, typecheck, ESLint, Vitest, production build, npm audit가 통과했다. Backend pytest, Ruff, compileall, runtime/dev pip-audit, Compose와 runtime image/Trivy도 성공했다. Docker workflow는 Gitleaks checkout, runtime/dev pip-audit, runtime·Collector Trivy, CycloneDX SBOM, Docker daemon integration 및 AuthZ 통합이 성공했고 manual-only Full Soak은 skip됐다.
- 새 코드 SHA에서 Gitleaks는 현재 checkout scan 성공이며 전체 Git 이력 scan 증거는 아니다. Trivy gate는 성공했고 DB revision은 별도 기록에서 확인되지 않았다. 운영 Docker 권한 경계, 운영 Executor/AI, Ubuntu, 실제 GPU/30FPS 및 Full Soak은 미완료다.
- 최종 코드 SHA의 원격 동기화는 확인했으며, 이 후속 문서 커밋은 결과 기록만 포함한다. 전체 Goal은 계속 미완료다.

### 2027-01-02 사무실 레이아웃 변경 중 복귀 경로 충돌 방지

- 사용자 배치를 바꿀 때 진행 중인 캐릭터 복귀 경로를 새 책상 위치로 재계획하는 코드가 일반 복귀 경로의 충돌 스케줄러를 우회했다. 둘 이상의 복귀 경로가 교차하면 같은 시각에 겹칠 수 있어, 레이아웃 변경으로 재계획하는 경로를 일괄 예약하고 이미 진행 중인 복귀 경로와 충돌하지 않도록 했다. 안전한 경로를 계산할 수 없으면 해당 캐릭터를 현재 위치에 멈춰 두며 검증되지 않은 경로로 진행시키지 않는다. 같은 상태인 기존 여정만 재계획해 동시 API 상태 변경은 기존 상태 전이 흐름이 처리한다.
- 배치 예약 단위 테스트는 구현 전 실패(`scheduleOfficeReturnBatch` 미구현), 구현 후 43개 모델 테스트 전체 통과했다. 전체 frontend Vitest 52개, TypeScript typecheck, ESLint, production build 및 기존 재배치 Playwright desktop/mobile 2개가 통과했다. Playwright fixture 실행 중 선택적 backend endpoint loopback 연결 거부가 로그에 있었으며 이 검증은 mock UI 흐름이다.
- 검증 중 별도로 추가한 “항상 복귀 보행자가 있어야 한다”는 E2E assertion은 이 시나리오가 그런 상태를 보장하지 않아 제거했다. 통과하지 않은 가정을 성공 근거로 사용하지 않았다. Backend/운영 서비스/Docker daemon은 사용하지 않았다. 전체 Goal은 미완료이며 임의 배치 전반의 충돌 검증, 업무에 따른 회의실/휴게실 이동, 실제 GPU/30FPS, 운영 권한 경계 및 장기 검증이 남아 있다.

### 2027-01-02 30서비스 정적 책상 그래픽 캐시 A/B 및 원격 CI

- SHA `2f0d4a58e706798d0597f96b28cfe7ba6b48a49b`의 기본 CI [53163282743](https://github.com/bangcepslabs/HomePilot/actions/runs/53163282743)와 Docker 통합·보안 [53163282709](https://github.com/bangcepslabs/HomePilot/actions/runs/53163282709)이 전체 성공했다. 기본 CI의 Backend pytest/Ruff/compileall/runtime·dev pip-audit/Compose/runtime Trivy 및 frontend typecheck/ESLint/Vitest/build/전체 Playwright/offline E2E가 성공했다. Docker workflow의 Gitleaks checkout, pip-audit, runtime·Collector Trivy, 두 CycloneDX 이미지 SBOM, Docker 통합/AuthZ도 성공했다. Trivy DB revision 및 전체 Git 이력 Gitleaks는 이 실행에서 별도로 확인한 증거가 아니다.
- 30서비스 SwiftShader 목표를 위해 desk furniture와 health screen `Graphics`를 texture-cache로 바꾸는 실험을 동일 Playwright harness로 전후 측정했다. 5/10/30개별 2초 warmup 후 각 8×1초, desktop DPR 1과 mobile-emulation DPR 3, viewport 1440×1000을 사용했다. renderer는 두 조건 모두 SwiftShader였다. 원본·실험 JSON과 5/10/30 desktop/mobile PNG는 `artifacts/verification/experiments/office-static-cache/{before,after}/`에 보존했다.
- 30서비스 평균 frame time은 desktop 34.01→34.13ms, mobile 34.43→34.20ms였다. 평균 sample p95는 desktop 33.41→41.71ms, mobile 41.76→43.75ms로 악화됐고, Chromium 전체 process CPU 평균은 desktop 602.3→676.9%, mobile 602.3→680.7%(논리 코어 한 개 기준)로 증가했다. 5·10서비스도 유의미한 frame-time 개선이 없었다. 따라서 캐시 실험은 폐기했고 현행 un-cached desk `Graphics` batching을 유지한다. 단일 호스트 측정이며 물리 GPU 성능을 뜻하지 않는다.
- 현재 HEAD와 원격은 `2f0d4a58e706798d0597f96b28cfe7ba6b48a49b`로 일치한다. 이 실험은 최종 source diff를 남기지 않았다. 사용자 기존 작업 파일은 계속 보존한다. 전체 Goal은 미완료다.

### 2027-01-02 정지 IDLE 캐릭터 호흡 모션

- 책상 등에서 대기하는 IDLE 캐릭터에 5.2초 주기의 낮은 진폭 호흡 모션을 적용하고 캐릭터별 위상을 분산했다. 걷는 중에는 호흡 변형을 적용하지 않으며 서버/업무 상태는 바꾸지 않는다. 기존 reduced-motion 경로는 ticker를 중지하므로 이 동작도 함께 멈추고, 캐릭터별 애니메이션 설정의 기존 정지 동작도 유지한다.
- Vitest 53개, TypeScript typecheck, ESLint, production build가 통과했다. 가상 사무실 Playwright 18개 중 17개 통과, 기존 조건부 pinch-zoom 1개 skip. desktop/mobile 5·10·30 서비스 장면과 상태 표현 시나리오를 포함했다. 선택적 backend API 연결은 이 fixture E2E의 범위가 아니다.
- 이번 브라우저 회귀 테스트가 기존 추적 PNG/JSON 증거를 갱신했으나 해당 산출물은 테스트 전 clean 상태였음을 확인하고 원래 버전으로 복원했다. 새 기능 증거 캡처는 만들지 않았다. GPU/저사양 장치 및 이 변경의 장기 frame-time 영향은 측정하지 않았다. 전체 Goal은 미완료다.

### 2027-01-02 IDLE 호흡 canvas 브라우저 검증

- SHA `163ce59fcd288772a2a82eab14ee74dca64f7ddb`의 기본 CI [53166691762](https://github.com/bangcepslabs/HomePilot/actions/runs/53166691762)와 Docker 통합·보안 [53166691680](https://github.com/bangcepslabs/HomePilot/actions/runs/53166691680)이 전체 성공했다. 기본 CI backend pytest/Ruff/compileall/audit/Compose/runtime Trivy, frontend typecheck/ESLint/Vitest/build/전체 Playwright/offline E2E가 성공했다. Docker workflow의 Gitleaks checkout, runtime/dev pip-audit, runtime/Collector Trivy, 두 이미지 SBOM 및 Docker/AuthZ 통합도 성공했다. Full Soak은 manual-only skip이며, 전체 Git 이력 Gitleaks와 Trivy DB revision은 확인하지 않았다.
- 추가 Playwright는 격리 fixture 서비스 1개로 desktop/mobile Chromium canvas를 비교한다. 캐릭터가 실제 `IDLE` 서비스 상태를 유지하면서 회의실에서 멈춰 있는 동안 픽셀이 변하는 것을 확인하고, OS reduced-motion 전환 후 같은 canvas 이미지가 유지되는지 확인했다. 두 browser test가 통과했다. 이는 합성 fixture 검증이며 실제 API·GPU·운영 서비스 결과가 아니다.
- 테스트 전 추적 산출물은 복원했으며 테스트로 만든 transient 리소스는 남기지 않았다. 전체 Goal은 미완료다.


### 2027-01-02 운영 업데이트 migration 사본 격리 보완 및 Linux 검증

- `deploy/scripts/update.sh`의 호스트 임시 디렉터리 `0777` 및 DB 사본 `0666` 처리를 제거했다. UUID 기반 HomePilot 전용 Docker 임시 volume에서 후보 migration을 검사하고, 네트워크 차단·read-only root filesystem·비루트 런타임 UID·`0600` DB 파일을 적용한다. label을 확인한 작업 전용 volume을 EXIT 시 제거한다.
- Python 격리 계약 테스트 1개, Bash syntax, ShellCheck, Linux isolated deployment lifecycle이 통과했다. 코드 SHA `03c6db44e223a3d1df1f76f5778bb550d75e0b4d`에서 기본 CI [53170358765](https://github.com/bangcepslabs/HomePilot/actions/runs/53170358765), Deployment Linux Checks [53170358752](https://github.com/bangcepslabs/HomePilot/actions/runs/53170358752), Docker integration and security [53170358760](https://github.com/bangcepslabs/HomePilot/actions/runs/53170358760)가 전체 성공했다. Windows 전체 pytest/Ruff는 설치된 Python 의존성 부족으로 실행할 수 없어 Linux 결과를 사용했다.
- Docker workflow는 Gitleaks checkout, runtime/dev pip-audit, runtime/Collector Trivy, SBOM 및 daemon/AuthZ 통합에서 성공했다. Full Soak은 수동 workflow라 skip됐다. 전체 Git 이력 Gitleaks와 Trivy DB revision은 미검증이다. Ubuntu 운영 배포는 하지 않았다.
- 이후 SHA `eea4b53b553b2c3a2f157cb7ec70704c2b937c3b`는 위 검증 결과를 문서에만 기록했고, 기본 CI와 Docker workflow도 전체 성공했다. 기존 사용자 검증 산출물은 보존했다. 전체 Goal은 계속 미완료다.
### 2027-01-02 실제 관리자 서비스 등록 및 가상 사무실 자동 배치 E2E

- Phase 8 Integration Demo의 office 시나리오에서 서비스 목록 등록 폼을 사용해 격리 HTTP fixture 서비스를 실제 FastAPI/SQLite에 추가했다. POST 201, SQLite registry, 기존 2개 서비스 순서 보존, 3번째 캐릭터 자동 배치, 새로고침 후 서비스 order 유지 및 실제 observation 상태를 확인했다. API 응답 가로채기는 사용하지 않았다.
- Linux Deployment Checks [53173970745](https://github.com/bangcepslabs/HomePilot/actions/runs/53173970745), 코드 SHA `6509ca99c1421522fa42ffe7e22c4d2be4e8da26`: deployment-scripts, demo egress, isolated lifecycle, browser-integration-demo 전체 성공. office Playwright는 `1 passed, 1 skipped`(다른 시나리오용 conditional skip)였고 안전한 증거 artifact가 workflow에 업로드됐다.
- 로컬 변경 영향 검사는 TypeScript typecheck, ESLint, Vitest 53개 통과. 서비스 추가와 안정적 자동 배치 항목은 이 범위의 실제 UI/API 검증 완료로 갱신했다. canvas 자체에 별도 등록 폼은 없으며 서비스 목록 화면을 사용한다. 전체 제품 Goal은 미완료다.

### 2027-01-02 가상 사무실 상태 이벤트 문구 현지화

- 선택 서비스의 최근 이벤트 목록에서 `SERVICE_RECOVERED`, `DATA_STALE`, `INCIDENT_OPENED` 등 알려진 유형을 한국어로 읽을 수 있게 했다. 미등록 유형은 원문을 유지하고, 이벤트 payload는 화면에 추가하지 않는다.
- 이벤트 formatter 단위 테스트 4개, 전체 Vitest 54개, TypeScript typecheck, ESLint 및 production build가 로컬에서 통과했다. 이 변경의 Linux CI는 실행 중이어서 완료 근거로 사용하지 않는다.
- 말풍선은 기존 상태/복구 요약으로 유지된다. 작업 이력 전체 말풍선 요약과 업무 기반 공간 이동은 미완료다. 전체 Goal은 계속 진행한다.

### 2027-01-02 비-IDLE 및 복구 상태에서 사무실 복귀 경로 보완

- 기존에는 IDLE 캐릭터가 장식 방문 중 WARNING/ERROR/UNKNOWN 등으로 바뀌어도 API-confirmed WORKING/SUCCESS가 아니면 경로 예약을 만들지 않아 책상으로 즉시 이동했다. recovery 상태 변화도 journey 전환에 포함되지 않았다.
- 이제 관측된 non-IDLE 상태 또는 어떤 복구 상태가 새로 확인되면 현재 위치에서 해당 책상으로 복귀 경로를 계획하고 기존 충돌 회피 스케줄러를 사용한다. service/task/recovery 상태를 바꾸거나 의미를 추정하지 않는다.
- 모델 테스트에서 WARNING, ERROR, UNKNOWN, PENDING, RUNNING 상태의 복귀 결정과 desk에 있을 때의 no-op를 확인했다. IDLE + recovery 상태에서 장식 이동이 거부되는 회귀도 추가했다. 전체 Vitest 56개, typecheck, ESLint, production build가 로컬 통과했다. 이 수정의 Linux browser integration 및 CI는 아직 실행되지 않았다.
- 후속 코드 추적에서 PENDING/SUCCEEDED 등 IDLE 서비스의 복구 상태는 복귀 경로를 계산해도 ticker가 IDLE ambient 방문을 우선할 수 있음을 확인했다. 렌더 분기를 `IDLE && recoveryState 없음`으로 한정해 복구 상태가 있는 동안 회의실·라운지 이동을 막고 복귀/작업 표시 분기로 보낸다. Vitest 회귀에서 IDLE만 ambient를 허용하고 모든 recovery visual 상태는 거부하는 것을 확인했다. 전체 Goal은 계속 진행한다.
- Linux 실제 FastAPI/SQLite office integration에 수동 복구 성공 후 관측 상태가 IDLE이고 recovery projection은 SUCCEEDED인 조건을 추가했다. 브라우저에서 recovery 상태가 있는 1개 서비스가 3.2초 동안 회의실·라운지 방문자로 나타나지 않는지 확인하고 reload 뒤 recovery projection도 유지하는 시나리오다. 일반 fixture E2E 목록 54개와 전용 recovery integration 설정의 2개 시나리오 등록을 확인했다. 실제 API 시나리오 실행은 다음 Deployment Linux Checks 결과를 기다린다.
- 첫 실제 Linux run `53178361007`은 화면 단계 전에 `task state unavailable`을 반환해 실패했다. 기존 manual recovery harness는 실제 loopback health adapter를 쓰지만 task-state API를 제공하지 않으므로 IDLE 기대가 유효하지 않았다. fixture의 controlled task-state만 실제 health adapter observation에 덧붙이도록 TEST harness를 수정했으며 production/backend 코드는 변경하지 않았다. `py_compile`과 전용 E2E 목록은 통과했지만 로컬 Ruff 모듈은 설치되지 않아 실행 불가다. 수정 run으로 실제 결과를 재확인한다.
- 수정 SHA `0061df8f224596b52dbe52bb184638dc91618eaa`의 Linux Deployment Checks [53178856391](https://github.com/bangcepslabs/HomePilot/actions/runs/53178856391)가 전체 성공했다. 격리 실제 API 브라우저 job에서 manual recovery 흐름과 별도 office state flow가 각각 통과했고, task-state projection은 기존 실제 health adapter 관측 위에 격리 fixture 제어값으로 연결했다. 테스트는 실제 FastAPI/SQLite/Worker 및 loopback service를 사용했고 API 응답 가로채기나 DB 직접 상태 삽입을 사용하지 않았다. 복구 완료 IDLE 캐릭터는 ambient 회의실·라운지 이동을 하지 않았고 reload 뒤 `SUCCEEDED` 복구 표시가 유지됐다. Worker unexpected error는 0건이었다.
- 같은 SHA의 Docker 통합·보안 workflow [53178856410](https://github.com/bangcepslabs/HomePilot/actions/runs/53178856410) 전체 성공: security audit, daemon integration/AuthZ, image-security 및 Docker integration job이 성공했고 수동 Full Soak은 정책대로 skip됐다. 기본 CI [53178856504]는 backend 전체 테스트와 감사/Compose/runtime Trivy를 통과했고 frontend Playwright 단계까지 실행 중이었다. workflow가 terminal success로 끝나기 전에는 기본 CI 전체 성공으로 기록하지 않는다.
- 이 결과는 복구 상태가 있는 캐릭터의 실제 API 기반 이동 회귀를 닫지만 전체 Goal은 미완료다. 임의 배치 충돌, 업무 의미 기반 방 이동, 실제 GPU/안정적 30FPS, 운영 Docker 권한·Executor, Ubuntu 운영 및 Full Soak은 계속 남는다.

### 2027-01-02 실제 API 서비스 의존 관계 편집 검증

- 실제 FastAPI/SQLite office integration에 서비스 상세 화면 의존 관계 편집 흐름을 추가했다. 브라우저에서 새 fixture 서비스의 선행 서비스를 선택해 실제 `PUT /api/v1/services/{id}/dependencies`를 호출하고, 새로고침 후 실제 GET 응답과 UI 표시를 확인한다. DB 직접 삽입이나 응답 가로채기는 사용하지 않았다.
- 테스트 fixture의 health quality는 `TEST_FIXTURE`다. 따라서 저장 응답의 `dependencies_ready=false`와 blocker `untrusted_quality`가 기대 결과이며 운영 관측으로 오인하지 않는 fail-closed 동작이다. 실제 서비스 목록은 표시 이름과 상태를 보여 주고 ID는 API에서 확인한다.
- 초기 검증의 첫 실패는 fixture quality를 무시하고 준비 상태를 `true`로 가정한 테스트 오류였다. 이를 고친 뒤 다음 실행은 화면이 내부 ID를 표시한다고 가정한 locator만 실패했다. 두 실행 모두 구현의 저장은 성공했고, 테스트를 실제 API/UI 계약에 맞게 수정했다.
- 최종 코드 SHA `6998b046f143d5e2fcff83fa1ed31e9628abf706`에서 Linux Deployment Checks [53182519015](https://github.com/bangcepslabs/HomePilot/actions/runs/53182519015), 기본 CI [53182519037](https://github.com/bangcepslabs/HomePilot/actions/runs/53182519037), Docker 통합·보안 [53182519000](https://github.com/bangcepslabs/HomePilot/actions/runs/53182519000)가 모두 전체 성공했다. 실제 API office scenario는 `1 passed, 1 skipped`(manual-only conditional scenario)였고 예상하지 못한 Worker 오류는 0건이다. Docker workflow의 전체 Full Soak job은 수동 실행 조건에 따라 skip됐다.
- 로컬 Python에는 SQLAlchemy가 없어 실제 FastAPI/SQLite E2E는 실행하지 못했다. 최신 Linux runner가 이를 실행했다. 로컬 Playwright test listing은 두 전용 시나리오를 확인했다. 전체 Goal은 미완료다.


### 2027-01-02 SQLite 예약 백업 crash-durability 보완

- 기존 온라인 백업은 SQLite backup() API와 PRAGMA integrity_check를 통과했지만, 성공을 반환하기 전에 백업 파일 데이터 및 디렉터리 이름을 명시적으로 동기화하지 않았다.
- deploy/scripts/backup.sh는 검증과 0600 설정 뒤 파일 descriptor를 fsync한다. 최종 hard link 생성 후 부모 디렉터리를 동기화하고 임시 이름 제거 후 다시 동기화한다. 기존 no-overwrite 동작과 WAL-safe 온라인 백업 방식은 유지한다.
- 격리 tests/scheduled_backup_lock.sh에서 동시 실행 거부, 실제 SQLite fixture 백업/무결성, 파일 mode 0600, 잔류 임시 파일 없음, 성공/실패 상태 기록을 확인했다. bash -n과 git diff --check도 통과했다.
- 로컬 Windows 환경에서 실제 ext4/systemd 전원 장애 내구성을 측정한 것은 아니다. Linux workflow 검증과 실제 Ubuntu storage behavior는 계속 별도 검증 대상으로 유지한다. 전체 Goal은 미완료다.


### 2027-01-02 예약 백업 임시 파일 보호

- backup.sh의 PID 기반 임시 경로를 같은 대상 디렉터리에서 권한 0600으로 생성하는 mktemp 경로로 교체했다. final backup 생성 전 임시 파일이 예측되거나 기본 umask로 노출되는 창을 줄였다.
- 격리 scheduled backup test는 실행 중 임시 파일이 정확히 하나 있고 symlink가 아니며 mode 0600인지 확인한 뒤, 종료 후 임시 경로가 남지 않는 것도 검증한다. 전체 격리 테스트와 bash syntax check가 통과했다.
- 기존 운영 파일은 대상으로 하지 않았다. 파일시스템 구현 및 Ubuntu에서의 실제 내구성은 여전히 미검증이다.


### 2027-01-02 예약 백업 지속성 수정 Linux 검증 완료

- 코드 SHA 8d356ae3827852e23ada2dcd68c381acd6ba22c1 기준 기본 CI [53186049323](https://github.com/bangcepslabs/HomePilot/actions/runs/53186049323), Docker 통합·보안 [53186049259](https://github.com/bangcepslabs/HomePilot/actions/runs/53186049259), Linux Deployment Checks [53186049230](https://github.com/bangcepslabs/HomePilot/actions/runs/53186049230)가 모두 전체 성공했다.
- 기본 CI의 Backend pytest/Ruff/compile, audit, Compose, runtime image scan과 frontend typecheck/lint/Vitest/build/Playwright가 성공했다. Docker workflow의 Gitleaks checkout, runtime/dev pip-audit, runtime/Collector Trivy, CycloneDX SBOM, daemon AuthZ와 Docker integration이 성공했다. Linux workflow의 ShellCheck, 배포 script, isolated lifecycle, egress 차단 및 실제 API browser integration도 성공했다.
- Windows 격리 fixture와 Linux CI가 검증한 것은 코드/호출 흐름이다. 실제 Ubuntu 디스크의 crash behavior와 systemd timer 설치·운영은 확인하지 않았다. 이전 사용자 작업 및 검증 artifact는 계속 보존한다. 전체 Goal은 미완료다.


### 2027-01-02 Executor Allowlist 파일 교체 경쟁 차단

- 독립 Executor Allowlist는 기존에 lstat 후 경로를 다시 열어 검사와 사용 사이 파일 교체를 탐지하지 못했다. 로드 시 O_NOFOLLOW/O_NONBLOCK으로 descriptor를 열고 fstat의 regular-file, device, inode를 lstat 결과와 대조한 뒤 같은 descriptor에서 JSON을 읽도록 변경했다. 파일 교체 및 symlink 경계에서 fail closed 한다.
- 부정 테스트가 lstat 직후 실제 파일을 다른 inode로 교체하는 경쟁을 주입했고 loader가 거부했다. Executor Allowlist/replay 및 Docker transport 타깃 pytest 28개 통과, compileall과 git diff --check 통과.
- Windows Python에는 Ruff와 SQLAlchemy가 없어 Ruff 및 recovery-worker 결합 테스트는 미실행이다. OpenSSL 부재로 mTLS 인증서 생성 test 1개도 로컬 skip됐다. Linux CI에서 전체 검증한다. 운영 Executor는 계속 비활성이고, 전체 Goal은 미완료다.


### 2027-01-02 Docker Executor 및 Gateway TLS 파일 경계

- DockerTLSExecutor와 Docker Gateway의 allowlist, CA, 인증서, private-key 로더는 lstat 결과와 열린 파일 descriptor의 device/inode를 대조한다. symlink·비정규 파일, 1 MiB 초과 파일, 공유 쓰기 가능 파일 및 권한이 과도한 private key를 거부한다. Linux에서는 같은 열린 descriptor를 /proc/self/fd로 TLS context에 전달하며, 이 경로를 쓸 수 없으면 fail-closed 한다.
- lstat 직후 파일 교체 부정 테스트와 symlink 거부 테스트를 추가했다. Windows pytest는 38 passed, OpenSSL 인증서 생성 E2E 1 skipped다. OpenSSL 테스트를 포함한 Linux 검증은 아래 코드 SHA의 Actions에서 통과했다.
- Windows SSL API의 경로 재오픈 제약은 남아 있으며, 이 변경은 운영 Executor 활성화나 daemon 권한 경계 완료를 의미하지 않는다.

### 2027-01-02 TLS 파일 경계 Linux 검증

- 코드 SHA cce4f1d068e5edc44a6fff31f5da0a5f8820088b의 기본 CI [53190052277](https://github.com/bangcepslabs/HomePilot/actions/runs/53190052277), Linux 배포 검증 [53190052292](https://github.com/bangcepslabs/HomePilot/actions/runs/53190052292), Docker 통합·보안 [53190052300](https://github.com/bangcepslabs/HomePilot/actions/runs/53190052300)이 전체 성공했다. Backend pytest/Ruff/compile/audit, frontend E2E, Docker integration/AuthZ, 배포 스크립트, 격리 lifecycle 및 egress 차단 검증이 통과했다. Full Soak은 manual-only 정책에 따라 skip됐다.
- Gitleaks checkout 검사는 1 commit, 약 4.22 MB에서 leak 0건이었다. 전체 Git 이력 검사는 아니다. Runtime 및 Collector Trivy HIGH/CRITICAL 게이트와 CycloneDX runtime/Collector SBOM 생성이 통과했다. Trivy DB revision은 로그에서 확인하지 못했다.
- 중간 SHA 407c74a, 361701a, e571d80의 Ruff 또는 테스트 기대값 실패는 후속 수정으로 해결했다. 중복 이전 SHA run은 취소했다. Goal은 계속 진행하며 운영 Ubuntu, 운영 Docker 권한/Executor, 실제 AI/알림, 실제 GPU 성능 및 90분 Soak은 미완료다.

### 2027-01-02 책상 출발 경로의 장애물 스윕 검사

- `planOfficeDepartureRoute`가 책상 출구 후보의 끝점만 검사하고 home→exit 이동 구간은 검사하지 않아, 양 끝은 비어 있어도 직선 구간 중간의 좁은 가구 collider를 통과하는 사례를 새 회귀 테스트로 재현했다. 테스트는 수정 전 east exit가 선택되는 실패를 확인했다.
- 출구 구간을 4 px 간격으로 샘플하고, 다른 책상·고정 가구의 캐릭터 clearance를 모두 만족한 후보만 route planner에 전달하도록 수정했다. 테스트는 장애물에 걸리는 east exit를 건너뛰고 안전한 west exit를 고르는 것을 확인한다.
- frontend 전체 Vitest 57개, typecheck, ESLint, production build 통과. UI 코드와 API는 변경하지 않아 브라우저 E2E는 반복하지 않았다. 모든 배치·전체 polygon 충돌, 실서비스 이동, 실제 GPU 성능은 여전히 미완료다.
- 코드 SHA `499df25a1bbbc29e073b60beb4fe9e55e1195459`에서 [기본 CI](https://github.com/bangcepslabs/HomePilot/actions/runs/53192329345) 및 [Docker 통합·보안](https://github.com/bangcepslabs/HomePilot/actions/runs/53192329471)이 모두 전체 성공했다. Frontend Playwright E2E 포함 기본 CI, backend/security/Docker 통합 검증이 통과했다.


### 2027-01-02 경로 waypoint 사이와 끝점 연결부 충돌 검사
- 격자 waypoint가 각각 장애물에서 떨어져 있어도 그 사이의 짧은 이동 선분이 좁은 가구 collider를 가로지를 수 있음을 추가 회귀 테스트로 재현했다. 시작점에서 첫 waypoint로 연결되는 구간도 같은 결함이 있었다.
- 경로 탐색은 격자 간 선분을 4 px 간격으로 검사하고, 유효한 경로 끝점과 첫/마지막 waypoint 사이도 충돌 검사를 적용한다. 의도적으로 가구 안에 놓인 회의 좌석·책상 목적지는 기존 예약 목적지 동작을 유지한다.
- Frontend 전체 Vitest 60개, typecheck, ESLint 및 production build 통과. 실물 브라우저 E2E와 GPU 성능은 UI/API 계약 변경이 없어 재실행하지 않았으며, 이 변경만으로 임의 저장 배치 전체나 다중 이동 캐릭터 충돌이 입증되지는 않는다. 전체 Goal은 미완료다.


### 2027-01-02 책상 복귀 마지막 구간 충돌 검사
- 기존 planOfficeReturnRoute는 경로 탐색이 끝난 뒤 exit→home 선분을 별도 확인 없이 붙였다. 좁은 가구 collider를 통과하는 회귀 테스트를 재현하고, 출발 경로와 같은 4 px swept 검사로 안전하지 않은 책상 출구를 제외했다.
- Frontend 전체 Vitest 60개, typecheck, ESLint, production build가 통과했다. 이 변경은 반환 구간에 한정되며 사용자 임의 배치 전수 및 이동 캐릭터 상호 충돌을 증명하지 않는다. Goal은 미완료다.

### 2027-01-02 공유 그림자 텍스처 성능 실험 (채택 안 함)

- 30개 캐릭터에 개별 Pixi Graphics 타원 그림자를 그리는 대신, 하나의 생성 텍스처를 공유하는 Sprite 그림자로 교체한 실험 빌드를 측정했다. 증거는 `artifacts/verification/experiments/office-shadow-sprite/`에 JSON 두 개와 5/10/30 데스크톱·모바일 PNG 여섯 개로 보존했다.
- 기존 8×1초 renderer 측정기를 그대로 사용했다. Windows Chromium ANGLE SwiftShader, 1440×1000, desktop DPR 1/mobile DPR 3, 2초 warmup, 장면마다 8개 표본 조건이다. 물리 GPU가 아닌 소프트웨어 렌더러 결과다.
- 30서비스 desktop 평균 frame time은 기존 34.03ms에서 34.05ms, mobile은 34.53ms에서 34.48ms였다. 평균 ticker FPS는 desktop 28.75, mobile 30.00이었다. 변화가 작고 일관된 이득이 없어 그림자 교체는 소스에 채택하지 않았다. 초기 렌더 영역 제한 외에 30FPS 목표를 달성한 것으로 보지 않는다.
- 실험 중 dashboard Playwright 전체는 51 passed, 3 conditional skipped로 끝났다. Vitest 60, TypeScript typecheck, ESLint도 통과했다. 전체 E2E가 기존 제품 캡처 경로 일부를 다시 썼으나, 시작 전 상태와 대조해 해당 추적 캡처 10개를 기준 커밋 상태로 복원했다. 이전 사용자 수정·미추적 파일은 건드리지 않았다.
- 다음 성능 작업은 더 작은 효과의 개별 primitive 교체를 반복하지 않고, SwiftShader GPU-process 부하가 높은 점을 바탕으로 draw-call/texture upload 프로파일링 또는 하드웨어 GPU가 있는 별도 측정 환경을 마련해야 한다. 현재 하드웨어에서 안정적인 30FPS 및 실제 GPU 수치는 미검증이다.
### 2027-01-02 30개 서비스 레이아웃 재배치 중 캐릭터 간격 회귀 수정

- 30개 서비스의 5열 배치에서 6열 배치로 재구성되는 복귀 경로를 시간축으로 표본 검사하는 회귀 테스트를 추가했다. 수정 전에는 실행 800ms 지점에서 두 캐릭터의 수평 간격이 실제 충돌 여유보다 좁아지는 실패가 재현됐다.
- 원인은 route planner에 전달하던 정지 캐릭터 장애물의 `halfWidth: 30`이 런타임 충돌 판정의 60px 수평 여유보다 작았던 점이다. 두 실제 경로 계획 지점과 대응 테스트 fixture를 60px로 맞췄다. 새 검증은 25ms 간격으로 경로 전체 동안 30개 캐릭터 쌍을 검사한다.
- Frontend Vitest 5개 파일 61개 테스트, TypeScript typecheck, ESLint, production build가 통과했다. 실제 브라우저 저장 배치 재계획 Playwright는 desktop/mobile 2개 모두 통과했다. 해당 브라우저 테스트가 fixture 기반이어서 화면 동작 검증으로 한정한다. 미실행 개발 API의 proxy 연결 거부 로그는 있었지만 두 테스트 결과는 성공이다.
- 이는 현재 30서비스 기본 재배치 모델의 캐릭터 간격 회귀를 고친 것이며, 사용자 임의 배치 전수, 비정형 polygon, 모든 동시 이동 전이의 무충돌을 입증하지 않는다. 실제 GPU 성능 및 전체 Goal은 미완료다.

### 2027-01-02 30서비스 충돌 수정 SHA CI 결과

- 코드 SHA `fe1c03c56e170323450e34992ea9456e4eceb985`의 [기본 CI 53199105665](https://github.com/bangcepslabs/HomePilot/actions/runs/53199105665)가 전체 성공했다. Backend pytest/Ruff/compileall, runtime/dev pip-audit, Compose, runtime Trivy와 frontend typecheck/lint/Vitest/build/전체 Playwright 및 offline E2E가 통과했다.
- 같은 SHA의 [Docker 통합·보안 53199105671](https://github.com/bangcepslabs/HomePilot/actions/runs/53199105671)도 전체 성공했다. Docker 통합, daemon AuthZ, Gitleaks checkout, pip-audit, runtime/Collector Trivy 및 CycloneDX SBOM 단계가 통과했고 Full Soak job은 manual-only 조건으로 skip됐다.
- Gitleaks는 workflow의 checkout 범위 검사이며 전체 Git 이력 검사는 아니다. Trivy DB revision은 이 결과에서 별도 확인하지 않았다. workflow 성공은 운영 Docker 권한 경계, 실제 GPU 성능 또는 전체 Goal 완료를 의미하지 않는다.

### 2027-01-02 라운지 방문 중 캐릭터 캡션 위치 수정

- 라운지 경로 frame은 `inLoungeRoom=true`를 반환했지만 캔버스 이름/상태 텍스트의 away-from-desk 판정이 걷기와 회의실 방문만 포함해, 쉬는 캐릭터의 캡션이 책상 위치에 남을 수 있었다.
- 공통 `officeCharacterIsAwayFromDesk` 판정을 추가해 걷기·회의실·라운지 상태에서 이름과 서비스 상태 텍스트가 캐릭터 위치를 따르도록 했다. 이는 장식 이동의 표시 위치만 바꾸며 서비스/작업 관측 상태는 수정하지 않는다.
- 라운지에서 멈춘 frame과 책상에 있는 frame의 판정 Vitest를 추가했다. Frontend 전체 5개 파일 62개, typecheck, ESLint, production build 통과. 브라우저 E2E는 이 캡션 앵커 변경만을 위해 아직 별도로 실행하지 않았다.

### 2027-01-02 라운지 캡션 실제 브라우저 시각 검증

- 기존 30초 Playwright 기본 timeout은 40초에 시작하는 라운지 장식 방문보다 짧아 첫 시도에서 캡션 assertion 전 timeout됐다. 검증 함수나 기대값을 약화하지 않고 이 시나리오 timeout을 90초로 조정했다.
- 개발 build에서 라운지 방문 캐릭터의 실제 Pixi 이름 Text와 상태 Text 좌표가 frame anchor `(x, y+4)` / `(x, y+17)`에 맞는지 ticker에서 계측한다. `idle demo characters visit separate meeting seats without changing their API state`는 라운지 visitor와 정렬 count가 모두 양수인지 desktop/mobile에서 확인했다. 합성 데모 fixture 결과이며 실제 Backend나 운영 서비스 결과는 아니다.
- Chromium desktop/mobile 테스트는 각각 43.5초, 총 2개 통과했다. 화면 증거는 `artifacts/verification/autonomous/office-movement/lounge-caption-desktop.png`, `lounge-caption-mobile.png`에 저장했다. 개발 전용 캡션 계측 속성은 production build에서 제거된다.
- Vitest 62개, TypeScript typecheck, ESLint, production build가 통과했다. 이 변경 SHA의 CI 결과는 push 후 확인한다.

### 2027-01-02 AI Runner 자식 프로세스 한도 추가

- Linux `prlimit` 경계에 자식 프로세스 상한 `RLIMIT_NPROC=32`를 추가했다. 기존 address-space, CPU 시간, 파일 크기, 열린 파일, core dump 한도와 함께 bubblewrap 안에서 적용되도록 연결했다.
- 격리 Linux probe가 `/proc`의 커널 제한값을 직접 읽어 프로세스 한도도 검증하도록 보강했다. 이 경계는 AI Runner의 선택 실행 경로에만 적용되고 실제 AI 호출은 하지 않는다.
- 코드 SHA `5a22916874ec7f204b19e4cd5ba1fd593a276b8b`의 Linux Deployment Checks [53203140162](https://github.com/bangcepslabs/HomePilot/actions/runs/53203140162), 기본 CI [53203140210](https://github.com/bangcepslabs/HomePilot/actions/runs/53203140210), Docker integration/security [53203140220](https://github.com/bangcepslabs/HomePilot/actions/runs/53203140220)가 모두 전체 성공했다. Linux bubblewrap probe가 `RLIMIT_NPROC=32`를 포함한 제한값을 확인했고, pytest/Ruff/compileall/audit/Compose/Trivy, frontend 전체 Playwright, Docker/AuthZ 및 SBOM 단계가 통과했다. Docker workflow의 full-soak job은 수동 실행 전용이라 skip 상태이며 이번에 실행하지 않았다.
- 운영 AI Runner는 계속 비활성이다. 전체 Goal은 미완료다.


### 2027-01-02 Executor dispatch 직전 재검증

- Recovery Worker가 Action을 `RUNNING`으로 커밋한 뒤 실제 Executor transport를 호출하기 직전에 대상 fingerprint, 현재 의존 fingerprint, 선행 서비스 상태, 승인 유효성 및 정책을 다시 확인하도록 보강했다. 검증 실패 시 transport 호출 없이 Action과 Attempt를 `BLOCKED`로 기록하고 감사 로그를 남긴다.
- 수동 승인 검증은 이미 소비된 승인 토큰을 재검증 단계에서 정상적으로 허용하되 만료와 action fingerprint 검사는 유지한다. 자동 실행 한도/cooldown 평가에서 현재 Worker가 만든 Attempt를 제외하여 자기 자신을 중복으로 세지 않도록 했다.
- claim 커밋과 Executor dispatch 사이에 대상 URL 또는 의존 관계가 변경되는 경합을 각각 재현했다. 두 경우 모두 실제 fixture transport 호출 0건, Action/Attempt `BLOCKED`, 각 변경에 맞는 사유 코드를 확인했다. Worker suite 25 passed, 1 Windows OpenSSL 조건부 skip; 관련 recovery suite 36 passed, 1 skip; Ruff 및 compileall 통과. 최종 코드 기준 전체 backend pytest 258 passed, 4 platform-dependent skips.
- 이 검사도 DB 재검증과 네트워크 dispatch 사이의 완전한 원자성을 제공하지 않는다. 독립 Executor의 자체 allowlist/fingerprint, 승인 및 replay 방어는 계속 필수이며 운영 Executor는 비활성 상태다.


### 2027-01-02 예약 운영 보고서 실행 이력

- 스케줄러 상태 파일에 최근 완료된 보고서 실행 30건을 상태, UTC 시각, 파일 크기만 보관하도록 보강했다. 보고서 내용과 경로는 저장하거나 API로 노출하지 않는다. 실행 중 상태 기록은 이미 완료된 이력을 유지한다.
- API는 허용된 필드만 포징하고 UI는 최근 5건을 표시한다. 실패 이력 표시와 재실행 후 이력 유지를 검증했다.
- 검증: `tests/scheduled_report.sh`, backend API 계약 테스트 25개, Ruff, compileall, frontend typecheck/ESLint/Vitest 62개/production build, Preferences desktop/mobile Playwright 2개 통과.
- 이 결과는 로컬 fixture 검증이다. 전체 Linux CI, 전체 Git 이력 Gitleaks, Trivy DB revision 확인 및 Full Soak을 대체하지 않는다. 전체 Goal은 계속 미완료이며 운영 권한 경계, Ubuntu 확인 및 기존 장기 Soak 잔여 항목은 유지한다.

### 2027-01-02 가상 사무실 WebGL 런타임 장애 대체 화면

- Pixi canvas가 초기화된 뒤 `webglcontextlost` 이벤트를 받으면 ticker를 멈추고 기존 접근 가능한 서비스 목록 대체 화면으로 전환하도록 연결했다. component unmount 때 context-loss listener도 제거한다.
- 데스크톱과 모바일 Chromium에서 실제 office 페이지를 연 뒤 canvas context-loss 이벤트를 발생시켜 사무실 canvas가 빠지고 서비스 목록 대체 화면이 나타나는 것을 확인했다. 이 검증은 fixture API 및 브라우저 이벤트 시뮬레이션이며 GPU 드라이버 장애나 실제 장치 context 복원 능력을 입증하지 않는다.
- 변경 전 Playwright 검사는 fallback 부재로 실패했고, 수정 후 두 viewport에서 통과했다. Frontend TypeScript typecheck, ESLint, Vitest 62개 및 production build도 통과했다.
- 전체 제품 Goal은 미완료다. 실제 GPU, 장기 성능, 운영 서비스 데이터 및 Linux/CI의 이번 변경 SHA 검증은 아직 확인하지 않았다.

### 2027-01-02 Docker AuthZ URI 원문 제어 문자 차단

- `urllib.parse.urlsplit()`은 경로 검사 전에 ASCII 탭, CR, LF를 제거한다. Collector와 Executor URI에 이 문자가 있어도 허용 경로로 정규화될 수 있음을 회귀 테스트로 재현했다. 실제 허용 동작은 고정 method/path allowlist에 한정되지만, 비정규 원문 URI를 받아들이는 것은 fail-closed 경계를 약화한다.
- 두 identity의 원문 URI를 파싱 전에 검사하여 모든 C0 제어 문자와 DEL을 거부하는 공통 검사를 추가했다. 허용 Docker 경로와 운영 활성화 설정은 바꾸지 않았다.
- 두 identity 경로에서 32개 ASCII 제어 문자 전체를 검사했다. 전체 backend suite는 259 passed, Windows/환경 조건부 skip 4개였고 저장소 Ruff와 Python compileall도 통과했다. 코드 SHA `04c28e1e9a10149bcf87d46df7c5a3262e24bfac`의 [기본 CI](https://github.com/bangcepslabs/HomePilot/actions/runs/53217943807), [Docker 통합·보안](https://github.com/bangcepslabs/HomePilot/actions/runs/53217943979), [Linux Deployment Checks](https://github.com/bangcepslabs/HomePilot/actions/runs/53217943926)가 모두 성공했다. Linux daemon AuthZ negative/recovery job, Gitleaks checkout, runtime/dev pip-audit, runtime/Collector Trivy 및 CycloneDX SBOM 단계도 성공했다. Full Soak은 manual-only라 skip됐다.
- 전체 제품 Goal은 미완료다.

### 2027-01-02 전체 화면 API fallback E2E

- Fullscreen API가 없는 Chromium 환경을 Playwright 초기화 단계에서 구성하고, 전체 화면 버튼이 desktop 및 모바일 project에서 focus mode를 열고 다시 닫는 동작을 검증했다. Playwright 2개 통과.
- 제품 감사표의 전체 화면 항목을 실제 데스크톱/모바일 Chromium fallback 증거로 갱신했다. 실제 iOS/Android 기기와 제조사 브라우저별 동작은 미검증으로 유지한다.
- 기존 Fullscreen API E2E는 유지했다. 전체 제품 Goal은 계속 미완료다.

### 2027-01-02 전체 Git 이력 Gitleaks 결과

- 커밋 `b7d1338339e15e1e9c7c09a0730db88a43a34ec3`에서 CI checkout 범위를 전체 이력으로 확장해 run [53221751768](https://github.com/bangcepslabs/HomePilot/actions/runs/53221751768)을 실행했다. Gitleaks 8.30.1은 과거 커밋에서 4건을 보고해 `security-audit` 및 Docker 통합·보안 workflow가 실패했다. 탐지된 문자열은 이 문서에 복사하지 않았다.
- redacted artifact `artifacts/verification/security/full-history-gitleaks-run-53221751768/gitleaks-redacted.json`을 확인했다. 두 항목은 공식 Python 이미지의 공개 GPG 검증 메타데이터(`GPG_KEY` 및 Docker build metadata)이며, 나머지 둘은 과거 문서/테스트 fixture의 generic-api-key 규칙 탐지로 분류했다. 확인 범위에서 실제 인증정보라는 근거는 없었다. Gitleaks 자체 결과는 여전히 실패이며 이를 통과로 재분류하지 않는다.
- 예외 규칙, allowlist, 검사 기준 변경 및 Git 이력 재작성은 하지 않았다. 기존 Gitleaks checkout 검사는 현재 checkout 범위 결과로만 구분한다.
- 같은 run의 Docker image-security, daemon AuthZ 통합, Docker integration, runtime/dev pip-audit, Trivy 및 CycloneDX SBOM job은 성공했고 `full-soak-once`는 manual-only로 skip됐다. 기본 CI run [53221751769](https://github.com/bangcepslabs/HomePilot/actions/runs/53221751769)는 프론트엔드 E2E가 실행 중인 시점에 기록했으므로 최종 상태는 별도 확인한다.
- 전체 제품 Goal은 계속 미완료다. 전체 이력 Gitleaks의 엄격한 job 성공, 물리 GPU 성능, 운영 daemon 권한 경계, 운영 Executor/AI, Trivy DB revision 및 90분 Full Soak은 미완료 또는 운영 이관 항목이다.
### 2027-01-02 Full Soak 실행 경로 및 격리

- `workflow_dispatch` 요청은 workflow가 기본 `main`에 없다는 GitHub API 404로 등록되지 않았다. GitHub Actions 공식 문서는 push 이벤트가 default branch에 병합되지 않은 workflow도 실행할 수 있다고 명시한다. WSL Ubuntu의 Docker client는 Docker Desktop daemon을 사용하며, 확인 당시 공유 daemon에 기존 컨테이너 34개가 있어 로컬 soak은 실행하지 않는다.
- 이를 위해 `feature/phase-8-deployment`와 workflow/script/guide 경로로 제한된 push trigger를 추가했다. pusher가 `bangcepslabs`이고 commit subject가 `[run-full-soak]`로 시작할 때만 full job을 시작한다. 일반 push는 장시간 job을 실행하지 않는다.
- 저장소는 Public이며 표준 GitHub-hosted Linux runner를 사용한다. GitHub 공식 billing 문서에 따라 public repository의 표준 runner compute는 무료다. 작은 14일 검증 artifact를 생성하고, 현재 저장소의 총 artifact 저장량은 별도로 조회하지 못했다.
- Soak script는 매 실행 무작위 project/container ID와 임시 SQLite를 만들고, 정리 시 자신이 생성한 container 이름만 제거한다. 운영 daemon·서비스에는 연결하지 않는다.
### 2027-01-02 Full Soak 최초 실행 실패 분석

- 격리 runner Full Soak run [53223729503](https://github.com/bangcepslabs/HomePilot/actions/runs/53223729503), SHA `a8c615313ceb49c00918f1affaec66285894b7ea`는 5/10/30 단계에 진입하기 전에 실패했다. 로그의 예외는 Docker Collector readiness timeout이다. script가 Docker socket 경로만 설정하고 Docker Gateway 프로세스는 시작하지 않아, Collector가 기본 Gateway token 없는 주소에 연결한 것이 근본 원인이다. 측정 시간은 90분에 미치지 못했고 성능·저장량 결과는 없다.
- 실패 artifact는 `artifacts/` 전체를 올려 54,963,426 bytes였다. 실패 시 startup JSON도 작성하지 않는 제어 흐름을 확인했다.
- 수정: Gateway를 별도 임시 token으로 먼저 시작하고 `/ready` 확인 후 Collector에 주소·token을 전달한다. readiness startup 오류면 두 프로세스를 모두 종료하고 stage/type/계획 단계만 포함한 JSON 및 Markdown 결과를 남긴다. artifact 경로를 결과 JSON/Markdown으로 제한한다.
- 전체 pytest는 이 script 수정 직전 259 passed, 4 Windows/환경 조건 skip으로 통과했다. script 최종 수정 후 Ruff/compileall과 새 GitHub-hosted Docker 통합/Soak 실행 결과를 다시 확인해야 한다.
### 2027-01-02 Full Soak startup 수정 로컬 회귀

- Gateway를 명시적으로 먼저 올린 변경 후 Windows 전체 backend pytest를 다시 실행해 259 passed, 4 Linux/OpenSSL/bubblewrap 조건부 skip을 확인했다. `.venv` Ruff 전체 backend/tests/alembic/scripts 검사와 `compileall`도 통과했다.
- Windows Docker Desktop은 BlogPilot 등 기존 리소스와 공유하므로 Soak을 로컬에서 실행하지 않았다. 결과 path 제한, Gateway+Collector startup, 실패 JSON 기록의 실제 Linux 증거는 다음 owner-only guarded GitHub run에서 확인한다.
### 2027-01-02 실제 NVIDIA GPU 가상 사무실 비교 및 이름 가독성 보완

- 이 Windows PC의 장치 조회에서 NVIDIA GeForce RTX 2060과 driver `32.0.16.1088`을 확인했다. Chromium WebGL context는 `ANGLE (NVIDIA, NVIDIA GeForce RTX 2060 (0x00001F08) Direct3D11 vs_5_0 ps_5_0, D3D11)`을 반환했다. 이 측정은 SwiftShader와 구분되는 하드웨어 경로다.
- 기존 5/10/30 서비스 Playwright 측정 방식을 사용해 desktop DPR 1 및 mobile-emulated DPR 3에서 각각 장면별 8회 1초 sample을 수집했다. desktop 평균 FPS는 5/10/30에서 28.75/30/30, mobile은 30/30/30이었다. frame mean 평균은 desktop 34.11/33.94/34.06ms, mobile 34.00/33.94/34.10ms였다. sampling 간헐성 및 30 FPS ticker 제한을 고려해 단기 ticker 결과로만 해석하며 지속 30 FPS 보증으로 보지 않는다.
- Chromium GPU process CPU 평균은 장면에 따라 약 6.1–6.7% of one logical core였다. JS heap은 sample에 기록했으며 OS process RSS와 물리 GPU memory는 이 테스트에서 측정하지 않았다. 실측 JSON과 desktop/mobile 5/10/30 PNG는 `artifacts/verification/experiments/office-hardware-gpu-20270102/`에 있다. 화면은 DEMO/MOCK fixture다.
- 실제 GPU Chromium에서 DEMO/MOCK 사무실의 15초 캐릭터 이동 영상을 녹화했다. `office-characters-15s-desktop.webm`은 metadata 기준 17.8초, 1440×1000, 25 FPS, 오디오 없음이다. 재생 프레임에서 초기 화면 준비 후 캐릭터의 회의실 방문 및 책상 복귀가 보인다. 이 영상은 운영 API 데이터나 실제 서비스 작업을 나타내지 않는다.
- 30서비스 화면에서 갈색 바닥 위 이름/상태 글자의 대비가 낮아 Pixi text에 밝고 어두운 테마별 outline, 미세 shadow 및 읽기 쉬운 굵기를 적용했다. TypeScript, ESLint, Vitest 62개 및 production build, 실제 NVIDIA D3D11 renderer로 desktop/mobile 5/10/30 비교 E2E 2개가 통과했다. 화면을 육안 확인했으며 전체 배치 밀도, 가구 polygon과 캐릭터 충돌은 여전히 미완료다.
- 전체 Goal은 미완료다. 실물 GPU 단기 비교는 확보했지만 저사양 기기, 장기 안정성, 전체 UI 개선과 90분 backend Soak은 별도 증거로 관리한다.

### 2027-01-02 GPU 보완 커밋 CI와 Full Soak 진행 상태

- 커밋 `f58a421010fb8276fda139904d6c2eb383414a3a`의 기본 CI [53226756225](https://github.com/bangcepslabs/HomePilot/actions/runs/53226756225)는 Backend, frontend typecheck/lint/Vitest/build 및 전체 Playwright를 포함해 성공했다.
- 같은 SHA의 Docker 통합·보안 workflow [53226756255](https://github.com/bangcepslabs/HomePilot/actions/runs/53226756255)는 Docker integration, daemon AuthZ, runtime/Collector Trivy, CycloneDX SBOM, runtime/dev pip-audit가 성공했다. `security-audit`의 Gitleaks는 전체 이력에서 앞서 확인한 4건으로 실패했다. workflow가 올린 최신 redacted report에도 같은 4건뿐이며 추가 탐지는 없다. workflow 전체는 실패로 유지한다.
- backend Gateway startup 보완 커밋 `5cb9d680b0556febdc2e2e19e815fdb33fb3dcf8`의 Linux Full Soak [53224971380](https://github.com/bangcepslabs/HomePilot/actions/runs/53224971380)은 측정 workflow에서 아직 실행 중이다. 결과는 완료 후 별도로 기록하며 GPU/UI SHA와 동일 commit으로 표현하지 않는다.
- 현재 원격은 `f58a421010fb8276fda139904d6c2eb383414a3a`와 일치한다. 작업 트리에는 이 작업과 무관한 기존 수정/미추적 artifact가 있으므로 이를 정리하지 않았다.


### 2027-01-02 Collector 부분 관측 원인 수정 진행

- Docker 통합 run [53246262631](https://github.com/bangcepslabs/HomePilot/actions/runs/53246262631), SHA `6e43ea447adcaa8b4e1bc462021f1c42072554f9`는 30개 scale 단계에서 실패했다. 마지막 API 응답에는 대상 30개 중 28개만 있었지만 `OBSERVED`로 노출되어 기존 검증이 이를 거부했다. 같은 run에서 AuthZ 및 이미지 보안 job은 성공했고 Gitleaks는 기존 공개 이력 finding 4건 때문에 실패했다.
- Collector projection worker를 8에서 6으로 줄이고, 컨테이너별 projection 실패가 하나라도 있으면 부분 snapshot을 새 관측값으로 게시하지 않고 전체 refresh를 실패시키도록 했다. 이렇게 하면 불완전한 목록은 정상 관측으로 위장되지 않고 마지막 성공 snapshot의 age에 따라 `STALE`로 전환된다.
- 안전한 진단값인 전체 container count와 collector refresh duration만 API에 추가 전달한다. 환경변수, 원본 inspect, 경로 및 임의 label은 계속 노출하지 않는다. 격리 Docker 통합에서 30개 전체 목록과 freshness window를 확인하도록 assertion을 보강했다.
- 로컬 대상 회귀 검증: pytest 37 passed, Ruff 통과, compileall 통과. 실제 Docker 통합은 Windows 공유 daemon을 사용하지 않으며, 이 변경의 Linux runner 결과는 push 후 확인한다. 이전 기본 CI run [53246262476](https://github.com/bangcepslabs/HomePilot/actions/runs/53246262476)는 아직 실행 중이었다.
- Full Soak run [53236035124](https://github.com/bangcepslabs/HomePilot/actions/runs/53236035124)은 첫 실행에서 91분 22초 후 assertion 실패로 종료되었다. restart metric-state assertion은 `OBSERVED` 계약에 맞게 고쳐졌으나, 30개 서비스 구간에서 기록된 38회의 STALE 관측은 별도 freshness 문제이며 성공으로 취급하지 않는다. DB/WAL/checkpoint/persistence 결과는 해당 run에서 완성되지 않았다.
- 이 수정은 완료 전이다. 다음 단계는 diff 검토, scope 내 commit/push, Linux Docker integration 결과 확인이다. Full Soak 재실행은 30개 freshness 검증 통과 전에는 시작하지 않는다.

### 2027-01-02 Collector scale 성공 및 제거 전이 테스트 수정

- 보완 SHA `3793a2a6e2b823d7414c04297314765b071af68d`의 Docker workflow [53247359177](https://github.com/bangcepslabs/HomePilot/actions/runs/53247359177)에서 5/10/30 scale과 120초 freshness window가 통과했다. 30개 전부가 24회 관측됐고 candidate 누락 및 stale sample은 0이었다. 수집 refresh는 약 10.06–10.07초, API 평균/p95/최대는 5.896/7.127/9.291ms였다.
- 같은 workflow는 이후 테스트 전용 컨테이너 삭제 시점에 실패했다. Docker가 목록에는 컨테이너를 잠깐 남긴 동안 inspect가 이미 404를 반환하여 Collector가 전체 projection을 fail-closed로 거부했고, 테스트의 polling predicate가 해당 예상 전이 오류를 재시도하지 않았다. 이는 scale/freshness 실패가 아니다.
- `projection_by_name` 테스트 helper에서 정확히 `docker_projection_incomplete`만 재시도 가능한 전이 상태로 취급하고, 다른 RuntimeError는 계속 전파하도록 보완 중이다. Collector의 fail-closed 동작은 유지한다. 같은 SHA의 Docker security-audit은 Gitleaks 기존 이력 finding 때문에 실패했고 AuthZ/Image security 성공 여부는 workflow job evidence와 함께 별도로 기록한다.

### 2027-01-02 Collector 통합 최종 보완 결과

- SHA `e4f87592e5a8fc764f4fcfa1ee7426ec243a6719` 기본 CI [53248175259](https://github.com/bangcepslabs/HomePilot/actions/runs/53248175259) 전체 성공. Docker 통합·보안 workflow [53248175270](https://github.com/bangcepslabs/HomePilot/actions/runs/53248175270)의 Docker integration, AuthZ daemon integration, runtime/Collector Trivy, CycloneDX SBOM job은 성공했다. 전체 workflow는 Gitleaks에서 실패로 유지한다.
- Linux 격리 Docker 통합 evidence `artifacts/verification/phase8/docker-integration-run-53248175270/docker-integration.json`에서 실제 Docker daemon 목록/Health/메트릭, stop/start, Collector 중단 및 복구, Gateway 중단 시 STALE, Gateway 복구, 삭제 및 재생성 logical ID 보존이 통과했다. 5/10/30 scale의 API 평균/p95/최대는 각각 6.021/7.621/7.621ms, 6.458/7.495/9.601ms, 6.659/7.473/11.621ms였다. 30개 120.17초 관찰은 24 sample, stale 0, candidate miss 0, 최대 관측 age 10.067초다. Collector refresh 측정은 직전 SHA의 동일 코드에서 약 10.06초였다.
- Gitleaks redacted report는 4개 `generic-api-key` 탐지를 보고했다. 두 건은 과거 test/report commit, 두 건은 2025년 Phase 2 Trivy evidence의 과거 commit에 있다. 이 기록만으로 실제 credential 여부를 단정하지 않으며, 검사 예외/allowlist를 추가하거나 이력을 다시 쓰지 않았다.
- Full Soak은 이 push에서 `full-soak-once`가 skip됐다. 90분 soak은 30개 freshness 통과와 별개로 아직 미완료이며, 앞 run 53236035124의 실패 결과는 성공으로 소급 변경하지 않는다.
### 2027-01-02 Docker Collector 응답 형식 fail-closed 검증

- `/api/v1/docker/containers`는 내부 Collector 응답이 JSON object가 아니라 array이거나 item이 object가 아닌 경우, 또는 refresh duration이 NaN/무한대인 경우 예외가 API 500으로 전파되지 않도록 검증한다. 설정 오류 형식으로 처리해 collector projection을 `UNAVAILABLE/NOT_CONFIGURED`로 반환한다.
- 영향 범위 단위 테스트 13개 통과, Ruff 및 compileall 통과. full CI와 Docker security/integration은 다음 커밋에서 다시 확인한다.
### 2027-01-02 Collector fail-closed 최신 SHA 통합 검증

- 최종 코드 SHA `6648acc5615011d7c36385a020547f55ab84dc7f`: 기본 CI [53249940782](https://github.com/bangcepslabs/HomePilot/actions/runs/53249940782) 전체 성공, Linux 배포 checks [53249940793](https://github.com/bangcepslabs/HomePilot/actions/runs/53249940793) 전체 성공. Docker integration/security [53249940798](https://github.com/bangcepslabs/HomePilot/actions/runs/53249940798)는 Docker 통합, AuthZ, image-security가 모두 성공했고 Gitleaks에서 실패했다.
- Docker daemon evidence `artifacts/verification/phase8/docker-integration-run-53249940798/docker-integration.json`: 5/10/30 service API 평균/p95/최대 latency 6.021/7.022/7.022, 6.190/7.145/7.358, 6.339/7.314/10.461ms. 30개 120.163초 신선도 구간, 24 sample, stale 0, 후보 누락 0, 최대 관측 age 10.049초. Stop/start, Collector/Gateway 연결 중단 및 복구, 제거 후 미발견, 재생성 후 logical ID 보존 모두 통과.
- 최신 redacted Gitleaks report의 4건은 과거 탐지다. test/report의 2건은 테스트용 `target_key` incident grouping 식별자이고, Phase 2 Trivy JSON의 2건은 Python 공식 이미지 `GPG_KEY` 공개 서명 fingerprint다. 이전 Phase 보고서의 검토 증거와 일치하며 운영 인증정보가 아니다. 현재 checkout 변경은 이 값을 추가하지 않았다. 검사 예외 및 이력 재작성은 하지 않았다.
- `full-soak-once`는 `6648acc` push에서 skip됐다. 90분 Full Soak은 미완료이며, 앞선 실패 결과를 성공으로 대체하지 않는다. 안전/운영 비활성 정책과 기타 전체 Goal 미완료 항목은 유지한다.
### 2027-01-02 Collector count/duration 경계 검증 보완

- Collector API가 반환한 `container_count`와 item 수가 다르면 projection 전체를 unavailable로 처리한다. item 원소가 object가 아닌 응답도 거부한다.
- duration 검증은 NaN/무한대와 float 변환 overflow를 fail-closed로 처리한다. 대량 정수, 배열 shape, count 불일치 응답 회귀 검증 포함.
- 영향 범위 pytest 13 passed, Ruff 및 compileall 통과. 코드 수정이므로 push 후 전체 CI 및 격리 Docker 통합을 확인한다.

### 2027-01-02 Docker API projection allowlist

- HomePilot API가 Collector container item을 그대로 반환하던 경로를 고쳤다. 화면에 필요한 제한된 scalar field만 허용하고, 비인가 field 및 nested inspect/environment 값은 응답에서 제거한다. 허용 field의 비정상 type, 음수 또는 비유한 metric은 전체 관측을 `UNAVAILABLE`로 fail-closed 처리한다.
- 회귀 테스트에서 민감 fixture 필드 제거와 bool metric 거부를 확인했다. Docker collector/API targeted pytest 13 passed, Ruff 통과. Linux workflow의 최신 SHA 검증은 진행 중이다.
- 이 검증은 Collector 응답 projection을 보강한 것이며 Docker daemon 운영 권한 경계나 production Collector 활성화 승인이 아니다. 전체 Goal은 미완료다.

### 2027-01-02 Docker projection Linux CI 후속

- SHA `f021784f3f65a262e9914cd7dc86733d544ce38c` 기본 CI [53252355229](https://github.com/bangcepslabs/HomePilot/actions/runs/53252355229)와 Linux deployment [53252355160](https://github.com/bangcepslabs/HomePilot/actions/runs/53252355160)은 성공했다. Docker integration/security [53252355194](https://github.com/bangcepslabs/HomePilot/actions/runs/53252355194)는 security job의 기존 Gitleaks 4건과 컨테이너 재생성 조건 timeout으로 실패했다. AuthZ, Trivy, SBOM 및 30개 120초 freshness 단계는 성공했다.
- Docker evidence `artifacts/verification/phase8/docker-integration-run-53252355194/docker-integration.json`에서 freshness sample 24건, stale 0, 누락 0, max age 10.019초를 확인했다. 삭제 후 컨테이너 재생성은 완료됐으나 새 컨테이너가 projection에 나타나지 않았다. 다음 격리 검증에는 daemon 상태와 projection 결과를 제한된 진단값으로 기록한다.
- 로컬 전체 backend pytest 265 passed, 4 skipped. Skip은 Linux-only bubblewrap/Docker AuthZ 및 OpenSSL 조건에 따른다. 전체 Goal과 Full Soak은 미완료다.

### 2027-01-02 Docker API allowlist 격리 통합 재검증

- 진단 보강 SHA `fb0af19b76d72e196fcac1b1c239b72189b4a8a9` 기본 CI [53253381676](https://github.com/bangcepslabs/HomePilot/actions/runs/53253381676) 전체 성공. Backend tests, Ruff, compileall, runtime/dev pip-audit, frontend typecheck/ESLint/Vitest/build/Playwright 및 offline E2E가 성공했다.
- Docker integration/security run [53253381640](https://github.com/bangcepslabs/HomePilot/actions/runs/53253381640)에서 Docker daemon integration, AuthZ integration, runtime/Collector Trivy 및 CycloneDX SBOM job은 성공했다. 통합 script의 5/10/30 API p95는 6.036/6.423/6.393ms이며 30개 컨테이너 120.157초 측정에서 stale 0, 누락 0, 최대 관측 age 10.025초였다. 제거·재생성 뒤 논리 ID 유지도 통과했다.
- Docker workflow 전체 conclusion은 Gitleaks가 기존 4개 과거 finding을 검출해 failure다. 검사 예외/allowlist/history rewrite는 하지 않았다. 90분 Full Soak은 skip 상태로 미완료다. 이 통합 증거는 GitHub-hosted 격리 Docker daemon 대상이며 운영 daemon 권한 경계 해결을 뜻하지 않는다.
# 2027-01-02 Worker heartbeat 주기 보정

- 공통 90초 worker 기준이 설정 가능한 저빈도 loop와 맞지 않았다. collection_interval_seconds와 analysis_interval_seconds는 최대 3,600초이고 worker history sampling도 최대 3,600초라서, 정상 heartbeat가 90초 뒤 STALE로 표시될 수 있었다.
- 첫 보정은 stale grace를 늘렸지만, 정체 감지 민감도를 유지하도록 이를 교체했다. Collector, statistical analysis, worker health monitor의 의도된 긴 idle wait는 30초 단위로 heartbeat를 갱신하고 공통 90초 stale 기준을 유지한다. 실제 작업 중 loop가 멈추면 감지 지연은 늘지 않는다.
- 새 heartbeat sleep 테스트 및 tests/test_api_contract.py, tests/test_worker_monitor.py, tests/test_worker_heartbeat.py 30개가 통과했다. 최종 heartbeat sleep 통합 기준 전체 backend pytest는 266 passed, 4 platform-dependent skipped; 전체 Ruff 및 compileall도 통과했다.
- HEAD 92ff822 기본 CI [53254718594](https://github.com/bangcepslabs/HomePilot/actions/runs/53254718594)는 전체 성공했다. Docker integration/security [53254718580](https://github.com/bangcepslabs/HomePilot/actions/runs/53254718580)는 실패했다. AuthZ daemon integration 및 runtime/Collector Trivy·SBOM은 통과했고 Full Soak은 skip됐다. 제한 evidence의 30개 container collector refresh는 약 10.08초였다. recreate test는 poll마다 전체 daemon projection을 다시 계산해 30초 경계에서 timeout됐고, timeout 직후 제한 진단에서는 daemon running 및 대상 projection 포함을 확인했다.
- 수정: 재생성 상태는 실제 HomePilot API의 asynchronous projection cache로 poll하고, 발견 뒤 daemon inspect의 ID prefix와 API ID를 한 번 대조한다. 성공 계약은 유지하고 전체 30개 대상 재수집 반복만 제거했다. 이 수정은 아직 Linux workflow에서 검증되지 않았다. 기존 Gitleaks 이력 탐지도 별도 실패로 남아 있다.

### 2027-01-02 운영 자동화 대기열 관측 보완

- 관리자 전용 `GET /api/v1/automation/queues`를 추가했다. 복구 요청(QUEUED), 알림 전송(PENDING/FAILED), AI 분석(PENDING)의 대기 건수와 가장 오래된 생성 시점 기준 대기 시간을 집계한다.
- 응답은 큐 종류와 집계값만 포함하며 작업 ID, 대상 서비스, AI 입력·결과, 알림 본문 및 인증 정보를 반환하지 않는다. 무인증 요청은 기존 API 관리자 인증에서 401로 차단된다.
- 설정 화면에 15초 자동 갱신되는 대기 작업 요약을 연결했다. 개별 큐 데이터가 없을 때도 0건으로 표시된다.
- 검증: backend 전체 pytest 진행 중(이 기록 시점), API 계약 테스트 26 passed, Ruff, compileall, frontend typecheck/ESLint/Vitest 62 passed 및 production build 통과. 운영 데이터베이스 및 외부 채널에는 연결하지 않았다.
- 이 기능은 운영 큐 적체의 집계 가시성을 보완할 뿐, 실제 Ubuntu 운영 timer·Worker 감시나 Docker 권한 경계를 검증하지 않는다. 전체 Goal은 계속 미완료다.

### 2027-01-02 운영 자동화 큐 가시성 최종 로컬 검증

- 전체 backend pytest: 267 passed, 4 skipped(Windows에서 bubblewrap, Unix socket AuthZ, OpenSSL mTLS fixture를 수행할 수 없어 Linux 전용 검증으로 skip).
- 전체 Ruff, backend/tests compileall 및 diff whitespace 검사 통과.
- Frontend typecheck, ESLint, Vitest 62 passed, production build 통과.
- 이 변경 SHA에 대한 원격 CI는 아직 실행하지 않았다. 앞선 원격 Docker integration/security workflow에는 Docker 재생성 검증 실패와 Gitleaks 전체 이력 finding이 남아 있으므로 원격 검증 성공 및 push 완료로 표시하지 않는다.

### 2027-01-02 알림 대기열 집계 경계 보완

- 알림 outbox 대기 건수 집계가 재시도 한도를 소진해 영구 종료된 FAILED delivery까지 포함하던 경계를 수정했다. 실제 worker가 사용하는 `MAX_DELIVERY_ATTEMPTS` 상수를 재사용해 정책 불일치를 막는다.
- API 계약 fixture에서 재시도 가능한 FAILED 항목은 집계하고 attempts 한도에 도달한 FAILED 항목은 제외됨을 확인했다.
- 변경 후 전체 backend pytest 267 passed, 4 Linux/OpenSSL 조건 skip, Ruff, compileall 통과. 이전 프론트 변경은 typecheck, ESLint, Vitest 62 passed 및 production build로 검증했다.

### 2027-01-02 저장 사무실 배치 충돌 회귀 확대

- 1/5/10/30개 서비스, 3/4/5열, 장식 표시 조합에서 저장 위치가 중복·가구·decorative obstacle과 충돌할 때 layout resolver가 모든 캐릭터를 scene bounds 안의 서로 겹치지 않는 위치로 정리하는 결정론적 테스트 36개 조합을 추가했다.
- 모델 테스트 53개, 전체 Vitest 63개, frontend typecheck, ESLint 및 production build 통과.
- 이는 고정 fixture 공간의 충돌 회귀 보강이다. 임의 배치의 전체 픽셀 polygon 충돌, 캐릭터 간 실시간 이동 충돌 및 업무 기반 방 이동을 증명하지 않으며 전체 Goal은 미완료다.

### 2027-01-02 사무실 편집 중 현재 캐릭터 위치 충돌 방지

- 편집 모드 진입 때 canvas 재구성이 캐릭터를 저장된 책상 좌표로 되돌리던 동작을 수정했다. 마지막으로 렌더한 현재 좌표를 보존해 회의실 위치가 유지된다.
- pointer drag와 화살표 키 이동은 다른 캐릭터의 실제 현재 Pixi sprite 좌표를 blocker로 사용한다. 포인터 grab offset과 키 입력도 현재 sprite 좌표를 기준으로 삼고 선택한 본인은 blocker 목록에서 제외한다.
- 회의실 현재 위치와 책상 위치가 blocker로 사용되는지, 겹치는 배치가 거부되고 간격을 둔 배치가 허용되는지 모델 회귀 테스트를 추가했다.
- 전체 Vitest 64개, frontend typecheck, ESLint, production build 통과. 저장·편집·30개 캐릭터 및 회의실 위치 보존 데스크톱·모바일 Playwright 6개 통과. 새 브라우저 검증은 fixture API이며 다른 캐릭터의 현재 회의 좌석을 직접 겨냥해 이동을 막는 E2E는 아니다.
- 추가로 두 명의 WORKING fixture 캐릭터를 실제 Pixi canvas에 표시하고, desktop/mobile에서 첫 캐릭터를 두 번째 캐릭터의 현재 좌석으로 drag했을 때 저장된 위치가 충돌 clearance를 침범하지 않는 Playwright 검증을 통과했다. 이는 fixture 브라우저 동작이며 실제 운영 API 연동 증거는 아니다.
- 전체 픽셀 polygon, 움직이는 캐릭터 사이의 실시간 충돌 및 역할에 따른 방 이동은 여전히 미완료다. 전체 Goal은 미완료다.

### 2027-01-02 캐릭터 이동 경로의 동적 충돌 회피

- ambient meeting/lounge 이동과 상태 전이 후 책상 복귀의 각 Pixi 이동 tick에서 다른 캐릭터의 현재 sprite 좌표를 blocker로 검사한다. 선분과 clearance 사각형의 교차를 정확히 확인해 양 끝만 안전한 경로가 한 tick에서 blocker를 통과하는 상황을 막는다. 보행 frame과 큰 시간 경과로 인한 종착 위치 이동도 검사하고 막히면 현재 위치를 유지한다.
- 사무실 저장 배치에 사용하는 128×108 clearance는 그대로 유지한다. 실제 60×60 sprite와 60px 간격으로 설계된 회의 좌석이 지나치게 막히지 않도록 이동 중 캐릭터 clearance는 별도 56px로 적용했다.
- endpoint가 모두 blocker와 멀어도 이동 선분이 통과하면 거부되는 모델 테스트를 추가했다. 두 IDLE fixture 캐릭터가 7초 offset을 두고 각각 인접 회의 좌석에 도착하는 브라우저 테스트를 desktop/mobile에서 확인했다.
- Vitest 65개, frontend typecheck, ESLint, production build 통과. 관련 사무실 이동·편집·충돌·5/10/30 scene Playwright 12개 통과.
- 충돌은 정적 blocker를 기준으로 tick 순서에 따라 검사한다. 픽셀 단위 sprite mask 충돌, 다수 캐릭터의 동시 경로 최적화, 모든 방 배치와 장시간 성능은 증명하지 않는다. fixture 브라우저 검증이며 실제 backend·운영 상태 연동 검증이 아니다.
- 전체 Goal은 미완료다.

### 2027-01-02 Collector 재시작 실패 진단 보강

- SHA `8a49b7a250698e74f68f9006e2a6221c7604f2b1` Docker integration run `53274926483`은 5/10/30 단기 관측 및 120.158초 30개 freshness window(24 samples, stale/miss 0, p95 8.135ms)를 통과한 뒤 Collector 재시작 복구 대기에서 timeout됐다. 해당 실패 artifact에는 restart 당시 Collector readiness/process 상태와 최신 API projection이 없어 원인을 확정할 수 없다.
- timeout이나 성공 조건은 바꾸지 않고 실패 시 process alive/exit code, Collector `/ready` 결과, 인증된 projection의 status/quality/count, 제한된 API status/quality/count/latency를 artifact에 남기도록 verifier를 보강했다. 원본 응답과 인증정보는 기록하지 않는다.
- 같은 SHA의 Linux Deployment Checks는 전체 성공했다. 기본 CI와 Docker 통합 workflow의 전체 상태는 실행 중이며, Docker workflow의 보안 job은 전체 이력 Gitleaks 및 Trivy DB freshness gate 때문에 실패했다. Full Soak은 skip됐다.
- 해당 Trivy artifact는 runtime/Collector 각각 High 0, Critical 0을 보고했지만 DB `UpdatedAt`은 2026-12-31, `NextUpdate`는 2027-01-01이고 검사 시각은 2027-01-02여서 신선한 취약점 DB 검증으로 인정하지 않는다. CycloneDX runtime 및 Collector SBOM은 생성됐으며 각 979 components다. Gitleaks는 8개 historical finding을 보고했다: Python image public GPG metadata copies와 기존 test/report 식별자 문맥이다. 허용 목록은 추가하지 않았다.
- 전체 Goal은 미완료다.

### 2027-01-02 동적 이동 충돌 변경 후 렌더링 재측정

- 최신 동적 이동 충돌 변경 후 동일한 Playwright 계측으로 5/10/30개 장면을 다시 측정했다. Desktop은 Chromium SwiftShader DPR 1, mobile emulation은 DPR 3이며 각 장면은 2초 warmup 뒤 1초 표본 8개를 사용했다. 실제 GPU 측정이 아니다.
- Desktop 평균 FPS는 30/30/28.75, 평균 frame time은 34.09/34.01/34.03ms였다. Mobile 평균 FPS는 30/30/30, 평균 frame time은 34.14/34.05/34.05ms였다. 30개 장면 Chromium renderer process CPU 평균은 desktop 8.0%, mobile 7.4%(한 논리 CPU 기준), JS heap 평균은 21.7/23.6MiB였다. OS process RSS는 측정하지 않았다. 표본 최대 frame time은 각 scene에서 100ms로 기록됐다.
- JSON과 PNG 증거는 `artifacts/verification/experiments/office-post-collision-20270102/`에 보존했다. 측정 결과는 충돌 검사 변경 뒤 대략 기존 frame-time 범위에 머물렀지만 30개 장면의 안정적인 30FPS, 물리 GPU 또는 장기 성능을 입증하지 않는다. 전체 Goal은 계속 미완료다.

### 2027-01-02 예약 백업 상태 기록 검증 강화

- 관리자용 백업 상태 reader가 `FAILED`/`SKIPPED_LOCKED` terminal 기록에서 start/finish 시각을 요구하지 않고, finish가 start보다 이른 기록도 projection할 수 있던 경계를 고쳤다. 잘못된 기록은 전체 요약을 `STATUS_INVALID`로 실패 폐쇄 처리한다.
- API 계약 검증에서 역전된 시각의 FAILED 상태가 이력 없이 `STATUS_INVALID`가 되는 것을 확인했다. `.venv`의 `tests/test_api_contract.py` 27개 및 Ruff가 통과했고, Python compileall도 통과했다. 전역 Python에는 SQLAlchemy/Ruff가 없어 첫 검증 시도는 수집/도구 부재로 실패했으며 `.venv`로 재실행해 결과를 얻었다.
- Ubuntu systemd timer 실제 실행 및 운영 상태 파일 내구성은 여전히 미검증이다. 이 변경은 읽기 경계의 데이터 유효성만 강화하며 전체 Goal은 미완료다.

### 2027-01-02 실제 GPU 사무실 렌더링 측정 및 Trivy 증거 보강

- headed Chromium이 `ANGLE (NVIDIA, NVIDIA GeForce RTX 2060, Direct3D11)` WebGL renderer를 사용함을 확인했다. SwiftShader 표본과 별도인 실 GPU 경로 측정이다. desktop DPR 1 및 mobile-emulated DPR 3에서 각 5/10/30개 장면을 2초 warmup 후 1초 표본 8회 측정했다.
- frame mean은 desktop 34.07/33.88/33.99ms, mobile-emulated 34.16/33.87/34.04ms였다. 평균 frame-p95는 약 36.1ms이며 100ms 최대 표본이 있어 안정적인 30FPS 달성으로 판단하지 않는다. ticker FPS 평균은 일부 표본에서 frame time과 일관되지 않아 성능 합격 지표로 사용하지 않는다. Chromium renderer CPU 평균은 desktop 4.17/4.09/5.44%, mobile-emulated 4.50/4.07/4.20%; browser process CPU 평균은 21.38/21.14/25.17% 및 17.75/16.94/19.76%(각 한 논리 코어 기준)다. JS heap 평균은 desktop 22.54/20.71/23.08MiB, mobile-emulated 20.93/21.29/25.26MiB. OS RSS와 실제 모바일 기기는 측정하지 않았다.
- JSON/PNG 증거는 `artifacts/verification/experiments/office-hardware-post-collision-20270102/`에 보존했다. mobile viewport는 iPhone 계열 에뮬레이션이며 별도 GPU가 아니다.
- Docker 통합 workflow의 Trivy 설정은 기존 버전, HIGH/CRITICAL gate, `os,library` scope 및 exit code를 유지하면서 JSON 결과와 DB metadata를 artifact로 남긴다. SHA `5de8a4e` run `53265565400`에서 runtime/Collector JSON은 각각 High 0, Critical 0이었지만, `UpdatedAt=2026-12-31` 및 `NextUpdate=2027-01-01`인 오래된 DB metadata가 기록됐다. 해당 finding을 최신 취약점 검사 성공으로 처리하지 않는다. 후속 변경은 DB `trivy.db` SHA-256과 `NextUpdate` freshness를 기록하고, 만료 상태면 image-security job을 실패시키도록 한다. 후속 Linux Actions 확인은 아직 대기 중이다.
- run `53265565400`의 image-security, Docker integration 및 AuthZ integration job은 성공했고, Gitleaks 전체 이력 job은 기존 4건 finding으로 실패했다. 이 run의 Trivy/SBOM/Gitleaks redacted artifact는 `artifacts/verification/security/trivy-metadata-run-53265565400/` 및 `artifacts/verification/security/gitleaks-run-53265565400/`에 보존했다. Full Soak은 skip됐다.
- Windows/WSL 혼합 환경에서 freshness gate의 shell-level synthetic 실행은 경로 접근 문제로 유효한 결과를 내지 못했다. Python `TemporaryDirectory` 자동 cleanup이 CreatorTemp 권한에서 차단되어 남은 임시 경로는 정책에 따라 재시도·변경하지 않았다. 이 검증은 미완료로 남기고, 후속 확인은 workspace 안의 명시적 격리 경로에서 진행한다.
- 현재 checkout에는 이전 실험 artifact 등 사용자 소유 변경이 다수 남아 있으므로 이번 검증에서는 해당 항목을 건드리거나 정리하지 않았다. 전체 HomePilot Goal은 미완료다.

### 2027-01-02 운영실 GPU 화면 가독성 및 최신 CI 후속 확인

- 실제 RTX 2060 화면에서 제어실·회의실·서버실 제목이 배경 타일과 겹쳐 대비가 낮은 점을 확인했다. `OfficeCanvas`에 고대비 제목 배지를 추가하고 scene 위쪽 layer에 배치했다. 수정 화면은 `artifacts/verification/experiments/office-room-labels-20270102/30-services-day-desktop-final.png`에 보존했다. 30개 서비스 배치의 밀집도와 label 겹침은 여전히 남아 있어 가상 사무실 시각 완성으로 간주하지 않는다.
- 프론트엔드 typecheck, ESLint, Vitest 65개, production build가 통과했다. 수동 실제 브라우저 렌더링 확인은 했으나 이번 배지 수정에 대한 Playwright 회귀는 실행하지 않았다.
- `92e8e53` 기본 CI [run 53266530257](https://github.com/bangcepslabs/HomePilot/actions/runs/53266530257)는 전체 성공했다. Docker 통합/보안 [run 53266530272](https://github.com/bangcepslabs/HomePilot/actions/runs/53266530272)는 Gitleaks 전체 이력 8개 탐지, Trivy DB 만료 gate, Docker integration freshness assertion으로 전체 실패했다. image-security는 Trivy 스캔/SBOM 생성 뒤 metadata freshness에서 실패했으며 DB NextUpdate는 검사 시각보다 과거였다. 취약점 0건 결과만으로 최신 보안 통과라 하지 않는다.
- Gitleaks 8개 중 새로 더해진 4개는 저장된 Trivy JSON의 공식 Python 이미지 공개 GPG_KEY build metadata 탐지다. 기존 history 탐지 4개도 남아 있다. 값은 보고서에 싣지 않고 allowlist나 검사 예외를 추가하지 않았다.
- Docker 통합은 5/10/30 수집 후보와 API latency 확인 후, 30개 신선도 구간에서 cache 관측이 15초를 넘겨 `STALE`로 바뀌며 실패했다. 안전한 freshness 기준이 동작한 것으로 보고 기준을 완화하지 않는다. 테스트 harness는 이후 실패 시에도 이미 수집한 정제 freshness 표본을 artifact에 남기도록 보강했지만, 이 보강 자체의 Linux runner 검증은 아직 없다. 현재 실패 artifact에는 원인 분해에 필요한 freshness 표본이 없어 수집 refresh가 늦어진 구체 원인은 미확인이다.
- 같은 CI에서 Docker AuthZ disposable daemon 통합과 기본 CI는 통과했다. Full Soak은 skip됐고 운영 Docker 권한 경계는 검증 완료가 아니다. 전체 Goal은 미완료다.

### 2027-01-02 Docker freshness 증거 수집 및 Linux 재확인

- 보강 harness가 포함된 SHA `e779d6081d26c86e113e20251396e792f31a2085`의 Docker 통합 run [53267851527](https://github.com/bangcepslabs/HomePilot/actions/runs/53267851527)에서 실제 격리 daemon 통합 단계가 성공했다. Artifact는 `artifacts/verification/phase8/docker-integration-run-53267851527/docker-integration.json`에 보존했다.
- 5/10/30개 단계 API p95는 6.784/6.710/5.958ms, 누락 후보와 중복 logical ID는 0이었다. 30개 대상 freshness 120.163초 동안 표본 24개, stale 0, 누락 0, 최대 관측 나이 10.041초, Collector refresh duration 약 10.059–10.068초였다. 이전 실패에서 stale가 된 구체 원인은 artifact 부재로 확정할 수 없지만, 이번 반복에서는 현 5초 refresh/15초 stale 설계 안에서 fresh observation이 계속 유지됐다.
- Collector 연결 중단 후 복구, Gateway 중단 시 STALE 전환과 재연결 복구, Docker stop/start, 삭제 후 재생성 및 논리 식별자 유지 검증이 통과했다. 이 격리 환경 결과는 운영 daemon 권한 경계 검증을 대체하지 않는다.
- run `53267851527`의 AuthZ job은 성공했고, image-security는 Trivy DB freshness에서 실패, security-audit는 전체 이력 Gitleaks 8건으로 실패했다. Full Soak은 skip이다. 동일 SHA 기본 CI run `53267851534`는 frontend Playwright 완료를 기다리는 중이다.

### 2027-01-02 30개 서비스 캔버스 이름표 대비 보완

- 서비스명과 상태를 각각 배경 없는 텍스트로 표시하던 캔버스에 어두운 반투명 name/status 배지를 추가했다. ambient 이동과 책상 복귀 중에도 배경이 이름표 위치를 함께 추적한다. 상태 색과 텍스트 의미는 유지한다.
- desktop 1440×1000 및 mobile 390×844 Chromium에서 `/demo/office` 실제 페이지의 30개 MOCK fixture 화면을 직접 렌더링했다. 캔버스 ready를 확인했고 mobile 문서 가로 overflow는 없었다. 스크린샷은 `artifacts/verification/experiments/office-room-labels-20270102/30-services-label-badges-desktop.png` 및 `30-services-label-badges-mobile.png`에 보존했다.
- 이름·상태 대비는 좋아졌지만 작은 모바일 viewport의 30개 서비스 라벨은 축소로 읽기 어렵고, desktop에서도 배지와 모니터가 가까워 장면 밀도가 높다. 시각 완성으로 처리하지 않는다.
- 이 수정 이후 typecheck, ESLint, Vitest 65개, production build 통과. 이번 변경의 full Playwright suite와 최신 Linux CI는 아직 실행 결과 대기 중이다. 전체 Goal은 미완료다.

### 2027-01-02 이름표 UI 변경의 최신 CI 및 freshness 실패 기록

- SHA `80d3f744a7d1c157b059d3d8311d864d363648e8`의 기본 CI [run 53270158743](https://github.com/bangcepslabs/HomePilot/actions/runs/53270158743)는 backend와 frontend job 전체 성공했다.
- 최신 Docker 통합·보안 [run 53270158868](https://github.com/bangcepslabs/HomePilot/actions/runs/53270158868)은 Docker integration freshness assertion, Trivy DB stale gate 및 전체 이력 Gitleaks 때문에 실패했다. AuthZ daemon job은 성공했다. Full Soak은 skip됐다.
- Docker freshness 실패 표본은 `artifacts/verification/phase8/docker-integration-run-53270158868/docker-integration.json`에 보존했다. 30개 대상에서 23개 표본 중 마지막 1개가 `STALE`, 최대 관측 나이 19.678초, refresh duration 표시는 약 10.06초였다. 앞선 run 53267851527 및 53268671136의 freshness 구간은 성공했다. 이 차이를 runner 변동으로 단정하지 않고 실제 간헐 freshness 공백으로 유지한다.
- 기존 코드 경로가 전체 refresh 실패를 fail-closed 처리하고 stale을 반환하는 동작은 바꾸지 않았다. 15초 stale 기준 또는 120초 무-stale 검증 조건을 완화하지 않았다. refresh 지연의 특정 Docker 요청 및 원인은 아직 로그로 계측되지 않아 미확인이다. 전체 Goal은 미완료다.

### 2027-01-02 Collector refresh 오류의 안전한 진단 추가

- Docker Collector refresh 실패를 조용히 삼키던 경로에 누계, 연속 실패 수와 제한된 분류(`TIMEOUT`, `TRANSPORT_ERROR`, `PROJECTION_ERROR`, `INTERNAL_ERROR`)를 추가했다. 성공한 refresh는 연속 실패 수와 최근 오류 분류를 초기화한다.
- 원 예외 메시지, URL, container inspect 응답은 보관하거나 전달하지 않는다. HomePilot 관리자 Docker 관측 응답에는 검증된 정수 카운터와 허용 분류만 통과시키고, 알 수 없는 오류 문자열은 fail-closed 처리한다.
- 영향 범위 pytest 53개 통과, 전체 backend pytest 269 passed/4 skipped, Python compileall 및 대상 Ruff lint 통과. 4개 skip은 Linux bubblewrap, Unix socket Docker AuthZ, OpenSSL 기반 mTLS 검증으로 Windows 로컬에서 실행할 수 없는 테스트다. formatter check에는 기존 파일의 무관한 미정렬 줄이 있어 전체 파일 포맷은 변경하지 않았다.
- 이번 변경 전 최신 원격 SHA `7a9b51f43a02cbbef70c1b596662c14becb8a905` 기본 CI [53271275077](https://github.com/bangcepslabs/HomePilot/actions/runs/53271275077) 확인 시 backend, runtime/Collector 검사 및 SBOM은 성공했고 frontend E2E는 진행 중이었다. Docker/security [53271275052](https://github.com/bangcepslabs/HomePilot/actions/runs/53271275052)에서는 Docker integration과 AuthZ 성공, Gitleaks 및 Trivy DB freshness 실패, Full Soak skip을 확인했다. 본 Collector 변경의 Linux CI 결과는 별도 확인 전이며, 이전 통합의 간헐 stale, Gitleaks 전체 이력 finding, 만료된 Trivy DB 문제는 해결된 것으로 간주하지 않는다.
- 전체 Goal은 계속 미완료다.

### 2027-01-02 최신 SHA Linux 배포와 Docker 결과

- `d08d7061c314b6bd6d82617cb1434dea8b24fb4f`의 Linux 배포 workflow [53272158744](https://github.com/bangcepslabs/HomePilot/actions/runs/53272158744)는 전체 성공했다. Host Agent/Docker 경계, AI Runner bubblewrap OS 격리, egress 제한 Demo, Compose, 배포 스크립트 lifecycle 검증 job이 성공했다.
- Docker workflow [53272158705](https://github.com/bangcepslabs/HomePilot/actions/runs/53272158705)의 docker-integration 및 disposable daemon AuthZ job은 성공했다. 통합 JSON을 `artifacts/verification/phase8/docker-integration-run-53272158705/docker-integration.json`에 보존했다. 30개 freshness window는 120.137초/24 samples/stale 0/candidate miss 0/max observation age 10.021초, API p95 5/10/30개 5.611/5.663/7.713ms다.
- Docker workflow 전체는 성공하지 않았다. 전체 이력 Gitleaks 단계와 Trivy DB metadata freshness 단계가 실패했고 Full Soak은 skip됐다. CycloneDX SBOM 생성 및 이미지 scan 단계 자체는 성공했지만 Trivy DB freshness를 통과한 최신 보안 검증으로 보지 않는다.
- 기본 CI [53272158752](https://github.com/bangcepslabs/HomePilot/actions/runs/53272158752)는 전체 성공으로 종료했다. Backend pytest, compileall, Ruff, runtime/dev pip-audit, Compose, runtime image/Trivy 및 frontend npm audit/typecheck/ESLint/Vitest/build/Playwright가 완료됐다.
- 이전 `53272158705` artifact에는 오류 카운터가 없었다. 후속 `c725beb` verifier에서 단절 시 카운터/분류 증가와 복구 후 reset을 추가하고 [run 53273205608](https://github.com/bangcepslabs/HomePilot/actions/runs/53273205608)에서 통과했다.
- 전체 Goal은 미완료다.

### 2027-01-02 Collector 오류 진단의 실제 Linux 및 UI 확인

- `c725bebf1bb8e8eff32c850997ec958b04096df3`의 Docker integration run [53273205608](https://github.com/bangcepslabs/HomePilot/actions/runs/53273205608)에서 verifier가 성공했다. 단절 중 실제 HomePilot API가 `TRANSPORT_ERROR`, 전체 5회 및 연속 4회를 보고했고, Gateway 복구 뒤 연속 실패 0 및 오류 분류 초기화를 확인했다. 증거는 `artifacts/verification/phase8/docker-integration-run-53273205608/docker-integration.json`에 보존했다.
- 같은 run 30-container freshness 120.158초, 24 samples, stale 0, miss 0, 최대 age 10.036초였다. Docker daemon/AuthZ 개별 job은 성공했다. workflow 전체는 기존 전체 이력 Gitleaks와 stale Trivy DB gate 때문에 실패했으며 Full Soak은 skip이다.
- Docker 발견 UI에 refresh 실패 총계, 연속 실패 및 제한된 오류 분류를 표시한다. `frontend/e2e/dashboard.spec.ts`의 데스크톱·모바일 fixture E2E 2개, typecheck, ESLint, Vitest 65개, production build가 로컬에서 통과했다. 화면 표시 테스트는 fixture 기반이며, 수치의 실제 runtime 근거는 위 격리 Linux integration artifact다.
- 변경 상태는 로컬 검증 완료, 원격 기본 CI 대기다. 전체 Goal은 미완료다.
### 2027-01-02 예약 백업 이력 상한 회귀 검증

- `tests/scheduled_backup_lock.sh`에 종료 이력 30건 상한 회귀를 추가했다. 이미 30건이 있는 격리 백업 설치에 새 성공 이벤트를 추가하고 private/public projection 모두 최신 30건만 유지하며 공개 projection 필드가 제한되는지 실제 스크립트 실행으로 확인한다.
- `bash tests/scheduled_backup_lock.sh` 및 `bash -n tests/scheduled_backup_lock.sh` 통과. Windows 개발 환경에는 ShellCheck이 없어 로컬 ShellCheck는 미실행이며, Linux deployment workflow에서 확인한다.
- 경로 필터에서 이 스크립트가 누락된 것을 확인해 `.github/workflows/deployment-linux.yml`의 push/PR 경로에 추가했다. `actionlint`는 로컬에 없어 실행하지 못했으며 workflow 실행 결과로 확인한다.
- 전체 Goal은 미완료다.

### 2027-01-02 Collector 복구 및 예약 백업 stale 상태 CLI 보완

- SHA `a817950de0234cbe277b7dbc2ac5df50405eba6c`의 기본 CI [run 53276072762](https://github.com/bangcepslabs/HomePilot/actions/runs/53276072762)가 전체 성공했다. Backend pytest, compileall, Ruff, runtime/dev pip-audit, Compose profile, runtime image/Trivy 및 frontend audit/typecheck/ESLint/Vitest/build/Playwright job이 완료됐다.
- 동일 SHA Docker integration/security [run 53276072753](https://github.com/bangcepslabs/HomePilot/actions/runs/53276072753)의 Docker integration과 disposable AuthZ daemon job은 성공했다. 수집기 restart 뒤 process alive, Collector `/ready`, HomePilot `DOCKER_COLLECTOR` projection을 모두 확인하도록 verifier 조건을 보강한 결과다. 5/10/30개 API p95는 6.894/6.983/7.171ms, 누락 후보/중복 ID 0건. 30개 120.17초 freshness window는 24 samples, stale/miss 0, max observation age 10.045초다. restart/recovery 및 daemon state 전이 결과 JSON은 `artifacts/verification/phase8/docker-integration-run-53276072753/docker-integration-evidence/docker-integration.json`에 보존했다. 동적 metric 값 자체는 daemon과 수치 대조하지 않았다.
- 이 Docker workflow 전체는 실패 상태다. Gitleaks 8.30.1 full-history 검사에서 기존 8건을 계속 탐지했고, report에는 이전 Trivy JSON 4건과 오래된 test/report context 2건 등이 포함된다. 실제 credential이라고 단정할 증거는 없지만 strict job은 성공하지 않았으며 allowlist/예외를 추가하지 않았다. Trivy 0.77.0 scans와 SBOM 생성은 실행됐고 이미지별 결과는 High 0/Critical 0을 표시했으나, DB `UpdatedAt=2026-12-31`, `NextUpdate=2027-01-01`, downloaded 2027-01-02라 freshness gate에서 실패했다. 이를 최신 보안 성공으로 취급하지 않는다. CycloneDX runtime/Collector SBOM은 각각 979 components로 생성됐다. Full Soak은 skip됐다.
- 격리 lifecycle에서 `automation-status.sh`는 API와 동일하게 성공 백업 36시간 초과와 실행 상태 2시간 초과를 `STALE`로 출력하고 exit 1을 반환하도록 보완했다. 기록의 구조 검증은 stale 판정 전에 수행한다. 오래된 성공과 RUNNING fixture 각각이 stale/비정상 결과를 내는지, 동시 예약 실행 차단·SQLite 무결성·private/public 이력 상한을 함께 `bash tests/scheduled_backup_lock.sh`로 통과 확인했다. `bash -n`과 `git diff --check`도 통과했다. 최신 Linux deployment workflow에서 이 마지막 CLI 수정은 아직 재검증하지 않았다.
- 전체 Goal은 미완료다. Gitleaks full-history, Trivy의 fresh DB, Full Soak, 가상 사무실 동시 이동/시각 완성 및 운영 권한 검증은 계속 남아 있다.

### 2027-01-02 최신 예약 백업 CLI와 Docker 통합 CI 결과

- `d55c84dee7c64657c166da165e4707a42dff338f` 기본 CI [run 53277323279](https://github.com/bangcepslabs/HomePilot/actions/runs/53277323279) 전체 성공: pytest, compileall, Ruff, runtime/dev pip-audit, Compose, 이미지 검사, frontend audit/typecheck/ESLint/Vitest/build 및 Playwright.
- 같은 SHA Linux deployment [run 53277323243](https://github.com/bangcepslabs/HomePilot/actions/runs/53277323243) 전체 성공. Linux ShellCheck, deployment/lifecycle, AI runner OS isolation, Compose 경계와 demo egress 검증이 포함된다. isolated lifecycle에서 예약 백업 locking, integrity, retention 및 상태 검증도 성공했다.
- Docker 통합 job [run 53277323267](https://github.com/bangcepslabs/HomePilot/actions/runs/53277323267)은 pytest/Ruff/Compose와 disposable daemon integration 전체가 성공했다. 5/10/30개 API p95 7.763/7.856/8.400ms, 30개 freshness 120.201초 동안 24 samples, stale/miss 0, 최대 observation age 10.043초. Collector 중단/복구, restart, 삭제/재생성 식별 검증 성공. 동적 metric 원시 수치의 daemon 비교는 미측정이다. evidence는 `artifacts/verification/phase8/docker-integration-run-53277323267/`에 보존했다.
- Docker workflow 전체는 실패했다. Gitleaks full-history는 394 commits에서 기존 8개 finding을 보고했다. Trivy 0.77.0 결과에 High/Critical finding은 없었지만 DB SHA-256이 직전 run과 같고 `NextUpdate=2027-01-01`인 stale DB를 가져와 freshness gate가 실패했다. runtime/Collector SBOM은 생성됐다. Full Soak은 skip됐다.
- 예약 백업 CLI는 API와 동일한 stale 임계값으로 동작한다. 오래된 성공과 정체된 RUNNING을 `STALE`과 exit 1로 표시하고 별도의 freshness 사유를 출력한다. 마지막 사유 문구 조정은 local `bash tests/scheduled_backup_lock.sh`, `bash -n`, `git diff --check`에서 확인했으며 해당 문구만 바뀐 뒤의 Linux job은 미실행이다.
- 전체 Goal은 미완료다. Gitleaks 전체 이력 및 Trivy DB freshness 해결, 90분 soak, virtual office 잔여 동작/시각 작업과 운영 검증이 남아 있다.

### 2027-01-02 예약 백업 CLI 최신 SHA 최종 workflow 확인

- SHA `4ef589b5a846b21ad058f4187e07cae31299e1bb`의 기본 CI [run 53278493959](https://github.com/bangcepslabs/HomePilot/actions/runs/53278493959)가 전체 성공했다. Backend pytest, Ruff, compileall, runtime/dev pip-audit, Compose, runtime 이미지 검사와 frontend audit, typecheck, ESLint, Vitest, build, Playwright 및 offline E2E가 모두 끝났다.
- 같은 SHA Linux deployment [run 53278493876](https://github.com/bangcepslabs/HomePilot/actions/runs/53278493876)는 전체 성공했다. 배포/lifecycle, Linux ShellCheck, 격리 권한 및 egress 검증이 포함된다.
- Docker integration/security [run 53278493895](https://github.com/bangcepslabs/HomePilot/actions/runs/53278493895)에서 Docker daemon 통합과 disposable AuthZ daemon job은 성공했다. workflow 전체는 Gitleaks full-history와 Trivy DB freshness gate에서 실패했으며 Full Soak은 skip됐다. Gitleaks는 기존 8개 finding을 유지했고 검사 예외는 추가하지 않았다. Trivy가 보고한 High/Critical 수치만으로 만료된 DB를 최신 보안 검증으로 취급하지 않는다.
- 이 결과는 최신 기본 및 Linux deployment workflow 통과 증거다. 전체 Docker/security gate와 Full Soak은 미완료이며 전체 Goal은 계속 미완료다.
- 문서 결과 커밋 `41e020c2c0a46a142448f163227b618fd289a787`의 Docker workflow [run 53279979282](https://github.com/bangcepslabs/HomePilot/actions/runs/53279979282)에서 Docker 통합 및 disposable AuthZ job은 성공했다. 전체 workflow는 Gitleaks full-history와 stale Trivy DB gate로 실패했고 Full Soak은 skip됐다. Linux deployment [run 53279979387](https://github.com/bangcepslabs/HomePilot/actions/runs/53279979387)도 E2E를 포함해 전체 성공했다.
- 반복된 Trivy DB stale 원인에 대응해 workflow DB source를 공식 지원 Aqua 공개 ECR mirror(`public.ecr.aws/aquasecurity/trivy-db:2`)로 전환했지만 새 SHA [Docker workflow run 53280803993](https://github.com/bangcepslabs/HomePilot/actions/runs/53280803993)에서 해결되지 않았다. DB SHA-256은 이전 GHCR snapshot과 같은 `8fc6aee6ac06632189d18e6b1a30ded7aec23b5baca0c7223c8a9976ed11a135`, `UpdatedAt=2026-12-31`, `NextUpdate=2027-01-01`, 검사 시각은 2027-01-02였다. Runtime/Collector 각각 High 0/Critical 0을 출력했지만 freshness gate는 stale로 실패했고 SBOM 979 components씩 생성됐다. Gitleaks full-history는 기존 8개를 다시 탐지했다. Full Soak은 skip됐다. 검사 기준은 유지한다.
- 위 Docker run의 daemon integration과 disposable AuthZ job은 성공했다. 5/10/30 대상 API p95는 5.573/5.256/6.170ms, 30개 freshness 120.131초 동안 24 samples, stale/miss 0, 최대 observation age 10.056초였다. projection field 검증은 통과했지만 dynamic metric 숫자를 daemon 값과 비교하지 않았다. ECR mirror도 같은 stale digest를 제공했으므로 원인은 대체 mirror로 풀리지 않는 upstream snapshot freshness 문제로 남는다. 참고: [Trivy DB 설정 문서](https://trivy.dev/docs/latest/configuration/db/).
- 최신 SHA `05686a16e95348d0300c551125caa2776856f894` 기본 CI [run 53280803994](https://github.com/bangcepslabs/HomePilot/actions/runs/53280803994)는 전체 성공했다. Backend pytest, Ruff, compileall, runtime/dev pip-audit, Compose, runtime image 검사 및 frontend npm audit/typecheck/ESLint/Vitest/build/Playwright/offline E2E가 모두 통과했다. Linux deployment run `53279979387`도 직전 기준 코드 SHA에서 전체 성공했다.

### 2027-01-02 intermittent Docker freshness failure 계측 보강

- 최신 pushed SHA `7d62af2ebfd13944a331b5da8cb7da8e323895c4`의 Docker integration run [53282005458](https://github.com/bangcepslabs/HomePilot/actions/runs/53282005458)에서 30-container freshness 표본 21번째 시점에 관측 나이 19.778초로 `STALE`이 확인되어 통합 job이 실패했다. API latency는 5.698ms, 대상 후보 30개였고 freshness gate는 그대로 유지됐다. 이전 SHA에서 같은 120초 구간을 통과한 run `53280803993`의 10.056초 최대 age와 달라 간헐적 수집 간격 초과가 실제로 확인된다.
- 실패 artifact 표본에는 refresh duration 약 10.07초가 있었지만 refresh failure counters와 제한된 오류 분류가 빠져 있어 근본 원인은 아직 특정할 수 없다. 다음 통합 실행에서 `refresh_failures_total`, `consecutive_refresh_failures`, `last_refresh_error`의 제한된 값만 각 표본에 추가한다. 원 예외 문자열, Docker inspect 응답 및 민감정보는 저장하지 않는다. 대상 파일의 pytest 13개, Ruff, compileall은 로컬에서 통과했다.
- 같은 SHA Docker workflow의 disposable AuthZ job은 성공했고, 전체 workflow는 full-history Gitleaks 기존 8개 탐지와 Trivy DB freshness stale로 실패했다. 이미지 Scan 출력의 High/Critical 0은 DB가 만료되어 최신 보안 성공이 아니다. Full Soak은 skip됐다.
- 같은 SHA 기본 CI의 backend job은 성공했다. Frontend E2E가 확인 당시 진행 중이어서 전체 기본 CI 결론은 미확정이다.
- 다음 목표는 instrumented harness를 격리 Linux runner에서 실행하여 stale 시점에 실제 Collector 실패 카운터가 증가했는지 확인하는 것이다. 원인 확인 전 concurrency 또는 freshness 기준은 바꾸지 않는다. 전체 Goal은 계속 미완료다.

### 2027-01-02 instrumented Docker freshness 재검증 및 frontend audit 보완

- 진단 harness SHA `207b6b9a87b0692bceca062cfc4e4ede9747fcfd`의 기본 CI [run 53282989789](https://github.com/bangcepslabs/HomePilot/actions/runs/53282989789)가 전체 성공했다. Backend pytest 272 passed/1 Linux-only skip, Ruff, compileall, runtime/dev pip-audit, Compose/runtime build, TypeScript, ESLint, Vitest 65개, production build, Playwright 61 passed/3 conditional skip 및 offline E2E 2 passed였다.
- 같은 SHA Docker workflow [run 53282989791](https://github.com/bangcepslabs/HomePilot/actions/runs/53282989791)에서 격리 Docker integration과 disposable AuthZ job은 성공했다. Freshness 120.150초, 표본 24, stale 0, 누락 0, 최대 age 10.059초. 5/10/30 p95는 6.543/6.654/8.452ms, refresh 약 10.07–10.09초, 총/연속 실패 카운터는 0이었다. Collector/Gateway 단절 복구와 컨테이너 상태 전이도 통과했다. 새 증거는 `artifacts/verification/phase8/docker-integration-run-53282989791/`에 저장했다.
- 이전 SHA에서 확인한 19.778초 stale 공백은 이번 run에서 재현되지 않았다. 따라서 계측으로 이전 run의 수집 실패 유무를 소급 판정할 수 없고 원인은 미확인으로 남긴다. freshness 기준이나 worker 수를 바꾸지 않는다.
- Docker workflow 전체는 Gitleaks full-history 8건과 Trivy DB stale gate로 실패했다. Trivy의 `NextUpdate`는 2027-01-01이고 DB SHA는 기존 mirror와 동일했다. SBOM은 생성됐고 Full Soak은 skip됐다.
- 기본 CI가 통과한 frontend audit는 threshold가 HIGH였으며 log에는 moderate 2건이 남았다. 둘 다 ESLint 개발 의존성의 `minimatch` 및 `@isaacs/nonrecursive-glob-match`였고, 상위 범위를 바꾸지 않고 lockfile의 수정 patch 버전으로 올렸다. 새 lockfile `npm ci`, `npm audit`(0 vulnerabilities), typecheck, ESLint, Vitest 65개 및 production build가 로컬 통과했다. SHA `d21a24985c02dd4a13ca941f4a98f0d515a58f0f` 기본 CI [run 53284367605](https://github.com/bangcepslabs/HomePilot/actions/runs/53284367605)는 Playwright 61 passed/3 conditional skip 및 offline E2E 2 passed를 포함해 전체 성공했다.
- 전체 Goal은 미완료다. 최신 lockfile CI와 Gitleaks/Trivy 해소, 제품 잔여 기능, 최종 Linux 검증과 90분 Full Soak이 남아 있다.

### 2027-01-02 최종 lockfile SHA CI 확인

- SHA `d21a24985c02dd4a13ca941f4a98f0d515a58f0f` 기본 CI [run 53284367605](https://github.com/bangcepslabs/HomePilot/actions/runs/53284367605)가 전체 성공했다. Backend pytest 272 passed/1 skip, Ruff, compileall, runtime/dev pip-audit, Compose 및 runtime image scan이 통과했다. Frontend npm audit은 0 vulnerabilities, Vitest 65 passed, Playwright 61 passed/3 conditional skip, offline E2E 2 passed였다.
- 같은 SHA Docker integration/security [run 53284367638](https://github.com/bangcepslabs/HomePilot/actions/runs/53284367638)의 Docker integration과 disposable AuthZ job은 성공했다. Freshness 120.157초 동안 24 samples, stale/miss 0, maximum age 10.062초, refresh failure 0이었다. 5/10/30 API p95는 21.009/6.682/6.995ms. Gitleaks의 기존 8건 및 stale Trivy DB로 전체 workflow는 실패했고 Full Soak은 skip됐다.
- 증거 디렉터리 `artifacts/verification/phase8/docker-integration-run-53284367638/`. 로컬 HEAD에는 이 결과를 반영한 문서 commit이 있으며 remote push는 docs-only CI 반복을 피하려고 다음 기능 변경과 묶어 진행한다.
- 전체 Goal은 미완료다. Docker freshness intermittent failure의 root cause, Gitleaks/Trivy 상태, 제품 매트릭스 잔여 기능과 최종 Full Soak이 남아 있다.


### 2027-01-02 Docker Collector freshness 진단 보강

- 기존 30-container 통합 실행에서는 이전 STALE 재현이 없었고, 성공 실행의 refresh 실패 카운터도 0이었다. 이는 과거 실패 원인을 해명하지 못한다.
- Collector projection에 제한된 진단값 `refresh_in_progress`, `refresh_attempt_duration_ms`를 추가했다. API는 두 값을 타입과 유한한 비음수 duration으로 검증하고, 통합 harness는 freshness sample마다 기록한다. 원본 daemon 응답과 예외 문자열은 저장하지 않는다.
- Windows 로컬 검증: Collector/API targeted pytest 41 passed, Ruff 통과, compileall 통과, frontend typecheck 통과. Linux daemon 통합에서 freshness가 다시 관측될 때 인과관계를 확인할 수 있도록 한 보강이며, 실제 Linux 통합 실행 전에는 원인 해결로 간주하지 않는다.
- 기존 사용자/검증 artifact와 임시 PNG는 보존했다. 전체 Goal은 계속 미완료다.

### 2027-01-02 최신 Linux 검증과 가상 사무실 hot-path 최적화

- SHA `9e1eaa26d55bd7c0588fb9be1781db8373c9f7b7`에서 기본 CI [53286682768](https://github.com/bangcepslabs/HomePilot/actions/runs/53286682768)와 Linux Deployment Checks [53286682781](https://github.com/bangcepslabs/HomePilot/actions/runs/53286682781)가 전체 성공했다. Docker integration/security [53286682761](https://github.com/bangcepslabs/HomePilot/actions/runs/53286682761)는 Docker/AuthZ 통합 job과 SBOM 생성은 성공했지만 Gitleaks 전체 이력 및 stale Trivy DB metadata gate 때문에 전체 실패했고 Full Soak은 skip됐다.
- 새 Docker integration artifact는 30서비스 freshness를 120.168초 동안 24회 표본화했다. stale 0, candidate miss 0, 최대 관측 age 10.052초, refresh 실패 0이다. refresh는 표본 내내 진행 중으로 관측됐고 성공 주기 duration은 약 10.062–10.071초였다. 과거 19.778초 STALE 원인은 이 실행에서도 재현되지 않아 미확인이다. Artifact는 `artifacts/verification/phase8/docker-integration-run-53286682761/`에 받았다.
- Trivy `0.77.0` DB의 `NextUpdate`는 2027-01-01이고 검사 시각은 2027-01-02라 stale gate가 실패했다. runtime/Collector CycloneDX SBOM은 생성됐다. 이 결과를 최신 보안 통과로 처리하지 않는다.
- 가상 사무실 이동 충돌의 animation hot path가 캐릭터마다 blocker projection과 axis interval 배열을 만들던 것을 live sprite를 직접 조회하는 무할당 segment test로 변경했다. 동일 데스크톱 SwiftShader 조건(Chrome, 1440x1000, DPR 1, 8×1초 표본)의 30서비스 renderer CPU 평균은 기존 8.05%에서 6.51%로 낮아졌고, 평균 frame time은 34.03ms로 사실상 같았다. 5/10서비스 CPU는 각각 6.94→6.44%, 6.34→6.53%였다. 이는 GPU 성능 결과가 아니며 renderer ticker의 30 FPS cap에 가까운 결과다. 5/10/30 결과와 화면은 `artifacts/verification/experiments/office-allocation-optimizer-20270102/`에 보존했다.
- 로컬 검증: 전체 backend 270 passed/4 Windows 조건부 skip, TypeScript, ESLint, Vitest 66, production build, renderer 5/10/30 Playwright benchmark 1 passed. 전체 Playwright와 Docker Linux 통합은 최신 push workflow에서 각각 확인했다.
- 기능 목표는 여전히 미완료다. 전체 Git 이력 Gitleaks findings, fresh Trivy DB, intermittent stale root cause, Full Soak, OS별/GPU 성능 차이, 가상 사무실 전체 collision·공간 상호작용, 운영 Docker/Executor 권한 경계가 남아 있다.

### 2027-01-02 30종 캐릭터 atlas 시각 통일

- 기존 24종의 고유 idle/working/walking atlas를 사무실 배경과 어울리는 신규 16-bit 픽셀 아트로 교체했다. idle, working A/B, walking A/B 각각 6×4 셀, 1536×1024, transparent RGBA 원본이며, 프로젝트용 WebP lossless로 변환했다. 기존 6종 atlas와 동일한 cell crop/render 경로를 사용한다.
- 새 시트를 직접 시각 검토했고, 30서비스 desktop/mobile 장면 캡처에서 캐릭터·모니터·책상 합성을 확인했다. 새 증거는 `artifacts/verification/experiments/office-pixel-atlas-20270102/`에 저장하고 기존 추적 성능 PNG/JSON은 원본으로 복구했다.
- TypeScript typecheck, ESLint, Vitest 66개, production build, 30서비스 포함 desktop/mobile Playwright 8개 통과. Build는 OfficeCanvas lazy chunk에 atlas를 포함하며 일반 초기 JS bundle에는 추가하지 않는다. Atlas 합계는 약 5.9 MB다.
- 추가 시각 검토에서 working A/B가 키보드와 노트북을 번갈아 보여 소품이 튀는 문제를 확인했다. working B를 같은 keyboard/seated pose에서 손 위치만 바뀌는 프레임으로 교체했고, 두 포즈 30종 렌더 전환 desktop/mobile Playwright 2개를 통과했다. obsolete working-alt v1 atlas는 제거했다.
- 같은 조건의 SwiftShader 측정은 5/10/30 desktop FPS 30.0/30.0/30.0, 30서비스 renderer CPU 평균 7.36%; mobile FPS도 5/10/30 모두 30.0이었다. 비교 baseline에서는 일부 장면이 28.8 FPS였고 CPU 변화는 장면별로 혼재한다. 이는 30FPS 경계에 고정된 소프트웨어 렌더링 표본이며 실제 GPU나 안정적인 하드웨어 성능 증거는 아니다.
- SHA `9b96ea9` 기본 CI [53288327485](https://github.com/bangcepslabs/HomePilot/actions/runs/53288327485) 전체 성공. Docker integration [53288327502](https://github.com/bangcepslabs/HomePilot/actions/runs/53288327502)는 Docker integration/AuthZ 통과, image-security는 Trivy DB freshness metadata 실패, security-audit는 full-history Gitleaks 기존 탐지로 실패, Full Soak은 skip. 전체 Docker workflow는 성공이 아니다.
- 전체 Goal은 미완료다. 역할별 더 풍부한 반복 frame, 전체 동시 경로 조합, 물리 GPU·실기기 성능 및 Full Soak은 남아 있다.

### 2027-01-02 캐릭터 작업 atlas 보조 포즈 보정 및 CI 회귀 수정

- 첫 atlas 변경 SHA `a41d002e57e39fae3c39dac3a8f0cf7204397be6`의 기본 CI [53290615624](https://github.com/bangcepslabs/HomePilot/actions/runs/53290615624)는 frontend E2E에서 desktop/mobile 2건 실패했다. 상세 로그상 optional walking atlas 실패 fixture가 이전 atlas URL만 차단해 관찰된 unique walking pose 5개를 0으로 기대한 테스트 계약 오류였다. 제품 runtime 오류는 아니었다.
- fixture 경로를 실제 신규 `office-characters-pixel-walking-v1/alt-v1` asset URL로 갱신했고 해당 desktop/mobile 테스트 2개가 로컬에서 통과했다. 30종 working frame switching도 desktop/mobile 2개 통과했다.
- working alternate atlas를 keyboard typing의 작은 손 위치 변화로 교체했다. 앞 v1 보조 atlas는 제거했다. typecheck, ESLint, Vitest 66, production build 통과. 새 SHA의 전체 원격 CI는 push 후 재확인한다.
- 같은 SHA Docker workflow [53290615870](https://github.com/bangcepslabs/HomePilot/actions/runs/53290615870)는 Docker integration 및 AuthZ job 성공, Gitleaks full-history와 Trivy DB freshness 실패, Full Soak skip으로 전체 실패했다. 보안 검사 조건은 변경하지 않았다.
- 전체 Goal은 계속 미완료이며 이번 캐릭터 작업 범위를 넘는 구현은 아직 진행 중이다.
