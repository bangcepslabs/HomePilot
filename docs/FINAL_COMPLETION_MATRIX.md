# HomePilot 제품 완료 매트릭스

상태는 현재까지 확인한 증거 기준이다. 코드 존재만으로 운영 완료라고 판단하지 않는다.

| # | 영역 | 현재 평가 | 다음 확인 |
| ---: | --- | --- | --- |
| 1 | 가상 사무실과 기본 캐릭터 상태 | 원본 6종 3포즈와 추가 24종 고유 외형으로 총 30종 구성, 최대 30개 서비스 자동 배정, 수동 선택 저장/복원. 30종 모두 두 가지 작업 frame을 느리게 전환하고, 추가 24종도 idle·working·walking atlas를 갖는다. WARNING에는 약한 지속 자세 움직임, ERROR에는 상태 진입 시 감쇠하는 흔들림을 추가했다. reduced-motion는 OS 실시간 변경과 사용자 override를 구분한다. run `53151199864`의 격리 실제 FastAPI/SQLite 브라우저 E2E에서 WORKING frame, IDLE·SUCCESS·UNKNOWN 동시 표시, STALE과 UNKNOWN 구분, 세 번째 서비스 실제 API 등록 후 저장된 기존 order 유지 및 신규 ID 뒤 추가를 확인했다. 최신 SHA `0061df8`의 Linux browser integration run [53178856391](https://github.com/bangcepslabs/HomePilot/actions/runs/53178856391)에서는 실제 수동 복구 성공 후 IDLE+SUCCEEDED projection이 사무실에 유지되고 회의실·라운지 방문으로 덮이지 않으며 reload 후에도 보존되는 것을 확인했다. JSON/PNG는 `artifacts/verification/phase8/integration-run-53151199864/phase-8-integration-demo/`에 있다. 부분 완료 | 전신 역할 애니메이션 품질, 업무 기반 방 이동, 임의 배치 동시 충돌 및 실제 GPU와 장기 자원 측정 |
| 2 | 사무실 구역·배치·장면 | 픽셀 아트 day/night 배경과 작업/회의/서버실/라운지 장면, 사용자 배치 편집·브라우저 저장/복원, 모바일 pinch zoom을 제공한다. 5개 IDLE fixture의 회의실 왕복 및 라운지 이동을 desktop/mobile 실제 Chromium 캔버스에서 확인했다. 라운지 이동은 시각 장식으로 명시되며 API 상태는 유지된다. 고정 가구·책상 동선은 AABB와 5/10/30개 model 표본 테스트로 확인. 복귀 scheduler가 겹치는 궤적만 지연하고 분리된 경로를 동시에 시작하는지 좌석 10쌍, 교차 경로, 분리된 30개 경로, 커스텀 5/10/30 배치에서 방문 캐릭터 1명의 복귀와 나머지 캐릭터 대기를 단위 검증했다. 최신 Linux browser integration run `53178856391`에서는 실제 복구 완료 투영 중 ambient 이동이 억제됨을 확인했다. 부분 완료 | 독립 방 navigation, 실제 업무 의미에 따른 공간 상호작용, 이미지 전역 정확 polygon, 임의 저장 배치의 전체 충돌 검증 |
| 3 | 캐릭터 서비스 상태 연동 | 구현, 실제 운영 미검증 | 운영 adapter 상태 품질 확인 |
| 4 | 작업 상태와 서비스 상태 분리 | 구현 | 신규 실제 adapter 계약에서 회귀 검증 |
| 5 | UNKNOWN/STALE와 빈 상태 | UNKNOWN 작업 상태와 STALE 관측 freshness를 canvas 및 상세 패널에서 분리 표시. 1/5/10/30개 장면 높이를 마지막 행 텍스트까지 포함하고 fixture desktop/mobile E2E 통과 | enabled 서비스 실제 API 기반 상태 화면 확인, 장기 stale 전이 검증 |
| 6 | 호스트 메트릭 및 이력 | 구현, Ubuntu 미검증 | Ubuntu host agent 측정 비교 |
| 7 | Docker 관제 | API/Collector/Gateway에 Docker Socket 미마운트. opt-in Compose profile의 Gateway가 hostname-verified mTLS와 daemon AuthZ deny readiness probe를 사용한다. 격리 Docker AuthZ integration test는 fixture 생성에만 명시적 admin subject를 준다. 기본 설정에서 unknown/admin subject는 거부된다. Collector와 Executor 모두 원문 URI의 C0/DEL 제어 문자를 파서 정규화 전에 거부하며, 32개 ASCII 제어 문자 값 전체를 테스트한다. | Gateway compromise 이후 허용 권한, AuthZ native gRPC/Upgrade stream, 명시적 admin subject의 daemon HTTP API 전권, Ubuntu 운영 검증 |
| 8 | 서비스 발견 | 격리 검증 범위 | 운영 목록 정확도·민감정보 검증 |
| 9 | 서비스 adapter·의존 관계 | 구조·격리 검증. 최신 SHA `6998b04` Linux Deployment Checks [53182519015](https://github.com/bangcepslabs/HomePilot/actions/runs/53182519015) 실제 FastAPI/SQLite 브라우저 E2E에서 서비스 상세 의존 관계 편집, API 저장, 새로고침 후 DB 조회 및 UI 복원을 확인했다. `TEST_FIXTURE` 선행 관측은 `untrusted_quality` blocker로 자동 복구 준비가 false를 유지한다. | BlogPilot/PublicHub/Immich 실제 계약·credentials 검증, 운영 관측 품질 검증 |
| 10 | 이벤트·incident | 구현 | 실제 운영 관측 품질 검증 |
| 11 | 규칙 기반 알림 | 구현, 격리 검증 | 외부 채널 계정 검증은 운영 보류 |
| 12 | Telegram/ntfy 채널 | 비활성 및 Mock 범위 | 실제 계정 연동 별도 승인 |
| 13 | 자동 복구 Worker | TEST Worker의 실제 loopback HTTP transport가 guard에서 signature, independent allowlist, target/dependency fingerprint 및 durable replay를 검사하고 주입된 `DockerTLSExecutor`가 격리 HTTPS/mTLS daemon에 fixed lifecycle request를 보낸다. 이를 함께 검증하는 `test_worker_executes_through_guard_and_mutual_tls_docker_transport`는 Linux CI `52912738025`의 전체 pytest에서 통과했다. | Production Worker/Executor mode는 계속 비활성. 영구 정지 callback은 프로세스 종료 전까지 슬롯 점유하며, 운영 daemon 권한 경계·Ubuntu 검증은 미완료 |
| 14 | 재인증·승인·감사 | 구현·격리 검증 | 운영 절차와 계정 정책 확인 |
| 15 | Circuit breaker | 구현·격리 검증 | 실제 운영 incident 패턴 미검증 |
| 16 | AI provider 추상화 | Rule/Mock provider 경로 구현, test-only Mock AI job을 실제 Backend Integration Demo에서 UI까지 검증 | 실제 Codex CLI/provider 연동, 외부 provider 및 비용 설정 미검증. Demo 증거 `artifacts/verification/phase8/integration/phase8-office-state-flow.json`은 별도 캐릭터 AI 상태 계약을 뜻하지 않음 |
| 17 | Codex CLI provider | Linux bubblewrap에서 host 경로·network·environment·runtime write 차단, capability 0, nested user namespace 차단 및 자식 프로세스 CPU/address-space/file-size/open-file/core limit 실값을 deployment run `52832199624`에서 통과. 최신 코드 SHA `fa0b313730901aa029272d3b662c69b4c1e86398`의 Linux deployment run [53110642900](https://github.com/bangcepslabs/HomePilot/actions/runs/53110642900)에서도 OS 격리 검증 step 및 전체 workflow 성공 | 실제 provider 연결 및 credential 전달은 Goal 범위 밖, production container 실행과 production 활성화는 미검증·비활성 |
| 18 | 통계 이상징후 | Phase 7 구현 보고 대상 | 장기 실제 운영 데이터로 품질 검증 |
| 19 | 반응형 대시보드 | 구현, UI 검증 일부 | 화면별 실 API 상태 증거 보완 |
| 20 | PixiJS 렌더링 성능 | 동일 Windows Chromium SwiftShader 결과는 `artifacts/verification/experiments/office-post-collision-20270102/`에 보존했다. 추가로 headed Chromium에서 NVIDIA GeForce RTX 2060 Direct3D11 WebGL을 실제 확인하고, desktop DPR 1과 mobile-emulated DPR 3에서 5/10/30개 장면을 8×1초 표본으로 측정했다. 평균 frame time은 desktop 34.07/33.88/33.99ms, mobile 34.16/33.87/34.04ms, frame p95 표본 평균은 약 36.1ms, 최대 표본은 72.1–100ms다. JSON 및 PNG는 `artifacts/verification/experiments/office-hardware-post-collision-20270102/`에 있다. 부분 완료 | ticker FPS 표본이 frame time과 일관되지 않아 평균 FPS를 성능 합격 근거로 사용하지 않는다. 안정적인 30FPS 미입증, mobile은 에뮬레이션, OS RSS 및 실제 모바일 GPU/기기 미측정이다. |
| 21 | PWA·모바일 | manifest·설치 안내·정적 asset 캐시 구현. Production preview desktop/mobile Chromium 오프라인 재진입 E2E에서 offline 안내 페이지 복구, API 비캐시 및 모바일 가로 넘침 없음 확인 | 실제 iOS/Android 설치 UX, 실기기 네트워크 전환, 오프라인 시 동적 대시보드 asset 지원 미검증 |
| 22 | 인증·세션·CSRF | 구현·테스트 | HTTPS reverse proxy 운영 검증 |
| 23 | 데이터베이스·migration | SQLite 경로 검증 | 장기 운영·backup target 실증 |
| 24 | 백업·복원·롤백·운영 보고 | Linux 격리 lifecycle, online backup, 단일 실행 lock, UTC 명시 백업/보고/복원검증 timer template, 제한된 보존 정리, 예약 작업 성공/실패 기록, 최근 30건 상태 CLI, 24시간 집계·서비스·incident·worker·backup 요약 보고. Linux runner calendar/service contract run `52813138548` 통과. 관리자 설정에서 Worker heartbeat SQLite 이력을 24시간·7일 원시 표본 또는 30일 48개 집계 버킷으로 조회·시각화 | Ubuntu systemd 활성화, 실제 저장소 내구성과 복원 훈련, 30일 실운영 데이터 추세 및 실제 timer 예약 실행 검증 |
| 25 | Linux 배포 자동화 | 배포 스크립트, update candidate read-only check, systemd backup timer 준비 | Ubuntu 설치 경로·권한·timer/reboot 검증 |
| 26 | 장기 soak 및 운영 진단 | 기존 phase별 evidence 일부 | 동일 최신 구성의 Linux soak 및 운영 관측 |
| 27 | 보안·SBOM·공급망 | 코드 SHA `6998b046f143d5e2fcff83fa1ed31e9628abf706`의 Docker 통합·보안 [53182519000](https://github.com/bangcepslabs/HomePilot/actions/runs/53182519000) 전체 성공: checkout Gitleaks, runtime/dev pip-audit, runtime/Collector Trivy, CycloneDX SBOM, 일반 Docker integration 및 격리 Docker AuthZ daemon 검증 통과. 기본 CI [53182519037](https://github.com/bangcepslabs/HomePilot/actions/runs/53182519037)와 Linux deployment checks [53182519015](https://github.com/bangcepslabs/HomePilot/actions/runs/53182519015)도 전체 성공 | 전체 Git 이력 Gitleaks, run 53265565400 Trivy DB freshness (metadata stale; corrected gate pending) 및 Full Soak 미완료 |

### 2027-01-01 production renderer 계측 비용

- #20의 PixiJS 진단용 per-frame DOM 속성 쓰기와 프레임 sample sorting은 `import.meta.env.DEV` 조건으로 제한했다. production build의 `OfficeCanvas` chunk에서 `data-frame-p95-ms`, `data-draw-count`, `data-walking-count` 계측 문자열이 사라졌으며 개발/E2E build에는 남는다.
- Vitest 49, TypeScript, ESLint, production build 및 5/10/30 desktop/mobile renderer Playwright 2개가 통과했다. 측정 JSON은 `artifacts/verification/product/office-performance/production-diagnostics-gate/`에 있다. 동일한 30FPS cap과 8×1초 표본 기준 SwiftShader dev sample에서 30-service mean frame time은 desktop 35.31ms, mobile 35.62ms였다. 30FPS 목표 달성이나 실제 GPU 성능으로 판단할 근거가 아니다.
- renderer 최적화의 안정적 성능 향상은 아직 미입증이다. 실기기/GPU, production runtime의 CPU/RAM 및 지속 30FPS 검증은 남는다.

### 2026-12-30 AI Runner OS sandbox 증거

- bubblewrap 실행은 user namespace를 명시 생성한 뒤 nested user namespace를 비활성화하고, sandbox capability를 모두 drop한다. 실행 시 `--assert-userns-disabled`로 차단 설정을 검사한다.
- 격리 Linux runner는 host marker 읽기·쓰기, host loopback listener 접속, runtime 경로 쓰기, `/tmp` 격리, `CapEff=0`, nested `CLONE_NEWUSER` 시도를 확인했다. Windows 로컬의 OS 통합 테스트는 의도된 skip이며 성공으로 세지 않는다.
- 이 검증은 Linux Actions runner에서 실행한 system Python probe의 경계 증거다. 실제 Codex provider 호출, production container 동작 및 운영 credential 접근은 수행하지 않았고 비활성 상태다.

### 2026-12-31 AI Runner 자식 프로세스 자원 상한

- bubblewrap 내부에서 `/usr`의 `prlimit`으로 AI CLI와 모든 자식 프로세스에 address space 2 GiB, CPU 180 seconds, file size 32 MiB, open files 64, core dump 0을 설정한다. 이는 기존 120초 wall timeout/output cap에 추가되는 kernel resource limit이며, bubblewrap 또는 `prlimit`이 없으면 provider는 fail-closed 상태다.
- 격리 Linux probe는 해당 프로세스가 `getrlimit`으로 확인한 실제 값을 정확히 비교한다. Windows에서는 Linux probe를 실행할 수 없지만 SHA `7b819cd2fe423fac5a0dd3c76c253974293da38c`의 Linux deployment run `52832199624`에서 이 probe와 전체 workflow가 성공했다.
- 실제 Codex CLI/provider와 credential을 실행하거나 전달하지 않는다. Production Compose에서 provider는 계속 비활성이다.

### 2026-12-30 Worker loop freshness

- Service monitor, host metrics collector, alert, recovery, statistical analysis 및 AI worker가 매 iteration 시작 시 in-process UTC heartbeat를 기록한다. 관리자 시스템 상태는 90초보다 오래된 heartbeat를 `STALE`로 표시하며 예외 본문이나 내부 경로는 반환하지 않는다.
- 이는 loop가 다음 iteration에 진입했는지의 휘발성 상태만 제공한다. 진행률, 성공률, queue depth, heartbeat의 재시작 간 보존 및 외부 collector/worker 관측을 완료한 것으로 보지 않는다.

## 현재 작업 게이트

## 2026-12-30 서비스 의존 관계 구현

- `service_dependencies` migration으로 서비스가 필요로 하는 선행 서비스를 영속화하고, 서비스 상세 API/UI에서 관계를 편집하고 상태를 확인할 수 있게 했다.
- 요청 검증은 자기 참조, 중복·미존재 ID, 50개 초과, 전체 그래프 순환을 거부한다. dependency readiness는 전이적 선행 서비스의 활성 상태, 관측 신선도, 관측 품질 및 HEALTHY 상태를 사용한다.
- TEST 자동 복구 정책 평가에서 `automatic_dependencies_verified` 수동 확인을 유지하면서 실제 그래프의 미관측 dependency가 있으면 작업 생성을 차단하는 회귀 테스트가 통과했다.
- 이 구현은 개발·격리 환경 기준이다. daemon 권한 경계, 운영 Executor transport/allowlist/replay, AI OS sandbox 및 실제 운영 안전성은 해결된 것으로 표시하지 않는다.
- Recovery Worker는 수동 승인 reference와 ActionRequest UUID 기반 idempotency를 포함한 서명 envelope를 loopback HTTP로 전송한다. 별도 Executor endpoint는 크기·path·peer·method를 제한하고 독립 allowlist/fingerprint/expiry/HMAC를 재검증한 뒤 별도 SQLite replay DB에 상태를 기록한다.
- 승인 이후 서비스 target 설정 또는 의존 graph가 바뀌면 실행 전 차단한다. 관계가 유지돼도 선행 서비스가 latest OBSERVED/HEALTHY가 아니거나 STALE/비활성이라면 fixture 호출 전에 차단한다.
- Listener와 callback은 격리 TEST fixture에만 연결했다. 운영 Compose에 Executor를 넣거나 Docker/외부 서비스를 제어하지 않았다.
- 신규 wire-level 검증은 정상 실행, 동일 envelope replay 거부, 미허용 HTTP method/path 거부를 실제 loopback HTTP 요청으로 확인한다. 이 변경 상태에서 backend pytest 176개, Ruff 전체, backend compileall이 통과했다.
- Phase 8 browser Integration Demo를 새 transport로 연결하고 allowlist fingerprint를 `Service.host_id` 기본값에 맞췄다. 수동/자동 복구와 circuit 시나리오가 실제 API/Worker 경로에서 모두 통과했으며 desktop/mobile 정제 증거가 저장돼 있다. workflow SHA `a634d44`의 Linux job은 수정 전 실패이므로 최신 SHA workflow 재확인이 필요하다.

- 실제 FastAPI/SQLite recovery 통합 데모 및 Linux 배포 사전 검증은 run `52539910685`에서 성공했다. 이는 격리 runner 검증이며 운영 배포 성공을 뜻하지 않는다.
- 과거 Gitleaks 전체 이력 탐지는 공개 이미지 GPG 메타데이터 및 과거 fixture/문서 문자열을 포함한다. 현재 checkout 결과와 이력 결과를 분리한다.
- 운영 Docker control, 운영 Executor, Ubuntu 배포, 외부 연동은 개발 완료 매트릭스와 별도로 운영 승인 및 실환경 검증을 요구한다.
- 데모 Compose 정의는 `internal: true` egress 차단과 Linux workflow 검사 단계를 포함한다. 최신 workflow 결과는 push 후 확인한다. 실행 중이던 로컬 demo network는 재생성하지 않아 기존 네트워크 설정을 유지한다.

## 2026-12-30 추가 증거

- 새 캐릭터 atlas 및 demo egress 설정은 `AUTONOMOUS_PROGRESS.md` 최신 절과 `PHASE_8_REPORT.md`에 조건/한계를 포함해 기록했다.
- egress Compose 설정은 로컬 JSON 검사에 통과했다. 기존 실행 demo network는 바꾸지 않았으며 egress 차단은 아직 미적용이다.
- 가상 사무실은 6개 raster 외형과 IDLE/WORKING/alert 포즈를 갖췄지만 30개 서비스마다 독립된 고유 캐릭터를 제공하지 않고, 걷기·경로·방 상호작용과 사용자 자유 배치는 미완료다.
- 성능 수치는 headless SwiftShader 단기 관측으로 한정한다. 실물 GPU, 브라우저 CPU/RAM/heap, 90분 Full Soak 증거는 없다.

### 2026-12-30 추가 진행 기록

- Phase 9 관측성: 백엔드 background loop task 생존 상태를 관리자 시스템 상태 API와 환경설정의 Integration boundaries 화면에서 확인하도록 추가했다. 현재 상태는 task alive/done 정보만 제공하며 heartbeat, 진행 정체, 큐 지연 및 백업 자동화 상태는 미구현이다. 실제 operation monitoring 완료로 간주하지 않는다.
- 이번 변경 검증: backend API contract 17 passed, Ruff 통과, frontend typecheck/ESLint/Vitest 12 passed/production build 통과. 실제 Ubuntu 환경 및 장시간 soak 검증은 수행하지 않았다.

### 2026-12-30 서비스 의존 관계 지도

- 영속 그래프를 사용한 관리자 전용 전체 관계 조회 API와 서비스 화면의 단계별 지도를 추가했다. 서비스 상세에서 개별 관계를 편집하는 기존 기능 및 복구 Worker의 실행 직전 의존성 검증과 같은 저장 데이터를 사용한다.
- API projection은 관측 상태/품질과 blocker 개수만 노출한다. credential, adapter 원본 및 target URL은 포함하지 않는다. 최대 500 node cap, truncation 표시, cycle 진단과 30초 UI 갱신을 적용했다.
- 관계 API 테스트, frontend typecheck/ESLint/Vitest 18개, production build, fixture desktop/mobile E2E 2개가 통과했다. backend 전체 pytest는 실행 중이고, 새 변경 SHA에 대한 원격 CI/보안 결과는 아직 없다.
- 제품의 서비스 관계/복구 안전성은 구현 범위가 늘었으나 Ubuntu 운영 의존성 관측과 운영 Executor 권한 경계는 미검증이므로 전체 제품/운영 완료로 격상하지 않는다.

### 2026-12-30 가상 사무실 픽셀 아트 배경

- 새 주간/야간 배경을 기존 30 character atlas의 pixel-art 렌더링과 맞췄다. source asset 2개를 유지하면서 새 versioned image를 추가했고 30-service browser fixture의 desktop/mobile day/night 화면을 직접 검사했다.
- 배경 자체는 실제 관측 상태가 아니며 fixture screenshot도 production API evidence가 아니다. 방 간 이동, collision navigation, 역할별 상호작용 및 실제 GPU/장기 성능은 여전히 남아 있다.
- CI 후속: worker status UI 추가로 Preferences Playwright가 목록 위치에 결합된 기존 선택자 회귀를 보였다. semantic content 기반 selector로 수정했고 desktop/mobile 2개 대상 E2E는 통과. 최신 후속 커밋 CI에서 전체 재확인 예정.- 최신 검증 결과: SHA `9cfeca97606bdda8ecec8130aec3acafc490bbfc`의 기본 CI run `52719229182` 및 Docker 통합·보안 run `52719229218` 전체 성공. Linux 배포 사전검증 run `52718622736`은 직전 기능 코드 SHA에서 성공. Full Soak은 push에서 skip 됐고 미실행이다.

### 2026-12-30 Phase 9 예약 백업 상태 조회

- 예약 백업 상태를 관리자 환경설정 UI/API에서 확인할 수 있고 운영 Compose에서는 전용 summary projection만 read-only mount한다. private backup DB 및 digest/이름은 app에 전달하지 않는다.
- Linux runner에서 ShellCheck, deployment workflow, public repository scans를 최신 커밋으로 검증해야 한다. Ubuntu 운영 timer/restore와 장기 실행은 검증되지 않았으며 전체 Phase 9 완료가 아니다.
- 예약 백업 UI는 마지막 성공 36시간 초과 또는 2시간 넘은 RUNNING 기록을 STALE로 표시한다. 최근 이력은 읽기 전용이며 UI에서 백업을 시작하거나 복원하지 않는다.

### 2026-12-30 가상 사무실 보행 진행

IDLE 캐릭터에만 제한된 왕복 작업공간 보행과 짧은 정지 구간을 추가했다. 실제 상태 라벨은 그대로 두며 WORKING/장애/UNKNOWN 상태로 보행을 추론하지 않는다. TypeScript, ESLint, Vitest, build, desktop/mobile virtual office E2E가 통과했다. DEMO/MOCK 브라우저 증거는 artifacts/verification/autonomous/office-motion/에 있다. 전면 이동, 방 간 이동, 충돌 회피 및 시각 품질 목표는 여전히 미완료이므로 기능 #1은 부분 완료 상태다.
### 2026-12-30 가상 사무실 sprite 방향 전환 scale 수정

보행 방향 변경이 기존 맞춤 크기를 덮어쓰던 결함을 수정하고 단위 테스트와 30개 서비스 DEMO/MOCK 브라우저 화면으로 확인했다. 이 결함 항목은 완료됐지만 가상 사무실 전체 기능은 부분 완료이며 고유 외형·충돌·공간 이동·실제 GPU 성능은 미완료다.

### 2026-12-30 DB/WAL 용량 상태 관측

관리자 시스템 API와 대시보드가 DB 본 파일 및 WAL 합산 용량을 설정된 warning/critical 한도와 비교한다. 자동 정리나 DB 유지보수 동작은 수행하지 않는다. Phase 9 장기 운영 자동화는 아직 부분 완료다.

### 2026-12-30 가상 사무실 성능 재측정

Production preview를 사용한 SwiftShader 측정에서 5/10/30개 시나리오 평균 FPS는 30/30/28.75였다. 30개는 이전 기록의 20 FPS보다 개선됐으나 30 FPS 목표 미달이며 old/new 호스팅 방식 차이가 있어 직접 동등 비교로 단정하지 않는다. 실제 GPU 및 브라우저 프로세스 CPU/RAM은 미측정이다.

### 2026-12-30 Worker heartbeat UI

백그라운드 worker 상태와 마지막 in-process heartbeat UTC 시각을 관리자 API 및 Preferences 화면에 함께 노출하고 desktop/mobile fixture E2E로 확인한다. 영속 history, uptime trend, queue/progress 지표는 여전히 미완료다.


Worker heartbeat ?? ??? API contract 21?, backend Ruff/compileall, frontend typecheck/ESLint/Vitest 14?, production build, Preferences desktop/mobile Playwright 2?? ????. ?? assertion? Worker ? ??? ????. ?? ??????? ???? ????.


### 2026-12-30 Worker ?? ??

Worker health snapshot? 5? ?? ???? 30? ?? ???? SQLite? ????, ??? ?? ?? ?? API ? Preferences ?? ??? ????. ??? ?? ??? ?? ?? ??? ?????. ??? ?? ????? ??? uptime/SLO ??? ???, Worker ????? ????? ??? ?? ?? ????.

Worker history ?? ??? ?? Backend ??? 211 passed, 1 Linux-only skipped?? frontend typecheck/ESLint/Vitest 14/build ? desktop/mobile E2E 2? ????. Alembic full upgrade? ?? ??? ??? ????.

### 2026-12-31 걷기 pose 연결 결과

| 항목 | 상태 | 근거 및 남은 조건 |
|---|---|---|
| 24종 캐릭터 IDLE 걷기 pose | 부분 완료 | 투명 walking atlas를 이동 중에만 적용하고 정지 시 기존 외형으로 복귀. atlas 요청 실패 시 기존 canvas가 유지되는 부정 테스트 포함, `/demo/office` desktop/mobile E2E 통과. |
| 30종 전체 고유 걷기·작업 frame animation | 부분 완료 | 이번 변경에서 30종 모두 고유 idle/working 외형과 2프레임 걷기 pose를 연결했다. 첫 6종은 legacy walking sheet, 나머지 24종은 고유 walking A/B atlas를 쓴다. 역할별 working 보조 동작은 기존 기능이다. 팔·손의 반복 working frame animation, 전 캐릭터의 더 풍부한 동작, GPU/실기기 성능 측정은 미완료다. |
| 가구 충돌 및 공간 상호작용 | 부분 완료 | 고정 plant, control desk, conference table, server racks, room partitions 및 procedural service workstation 충돌 영역을 자동·저장·편집 배치와 경로에 공통 적용한다. 5/10/30 model route와 5서비스 desktop/mobile browser에서 회의 방문 및 장식용 lounge 방문을 확인했다. lounge도 고정 가구 AABB를 경로에 반영한다. 배경 이미지의 정확한 polygon, 임의 저장 배치 전체 및 이동 캐릭터 간 충돌은 미검증이다. |
| 실제 관측 상태 기반 작업 이동 | 부분 증거 | `CharacterState`가 `WORKING` 또는 `SUCCESS`로 바뀌면 캐릭터가 책상으로 복귀한다. 기본 30개×5개 좌석과 결정적 비정형 5/10/30 배치에서 회의·복귀 경로를 검사하며 고정 room furniture AABB와 이동 흔들림 여유를 적용했다. 실제 FastAPI 기반 상태 변동은 기존 격리 증거에서 확인했다. `UNKNOWN`/`STALE`은 이동이나 복구 성공으로 해석하지 않는다. 전체 사용자 배치 polygon, 동시 경로 충돌 및 실제 운영 관측은 미검증이다. 격리 FastAPI/SQLite browser evidence는 collector → persisted observation → `/api/v1/characters/states` → office UI에서 IDLE/WORKING/SUCCESS 반영을 확인했다. Linux run 52825929331 Artifact와 `artifacts/verification/autonomous/live-office/`에 증거가 있다. 상태는 loopback 테스트 fixture이며 운영 관측 데이터가 아니다. |
| 성능 / GPU | 미완료 | 이 asset 변경 후 5/10/30 동등 조건 성능과 실제 GPU 검증을 수행하지 않음. |

## 2026-12-30 Phase 9 격리 복원 검증

- `restore-verify.sh`, 관리자 전용 상태 projection 및 UI 표시, 주간 systemd unit 템플릿, Linux deployment lifecycle 검증 단계를 추가했다.
- 구현은 운영 DB와 분리된 scratch DB에서 수행하며, network-none / read-only / scratch-owner UID / capability-drop 컨테이너를 사용하도록 설계했다. 실제 Linux runner 결과는 아직 확보 전이다.
- 운영 timer 비활성 상태를 유지한다. Docker daemon 권한 경계가 별도 검증되기 전까지 운영 자동 적용은 보류한다.

- Linux deployment lifecycle 첫 실행은 `chown`이 비루트 runner에서 거부되어 실패했다. 스크립트가 scratch owner UID/GID로 검증 컨테이너를 실행하도록 고쳤고, 재검증 결과 대기 중이다.
- SHA `0b61800`의 Linux lifecycle은 `RESTORE_CHECK_FAILED`로 실패했고, 당시 컨테이너 내부 단계는 미확인이다. 다음 수정에서 scratch owner 실행 유지, mount target 단순화 및 단계별 allowlisted 진단 코드를 추가했다. 재검증이 필요하다.
- SHA `e4089f4`에서 임시 복사 성공 후 container input DB integrity 단계가 실패했다. mount 접근 오류와 integrity 결과를 구분하는 제한 코드 추가 후 Linux 재검증이 대기 중이다.
- SHA `1dc44a7`에서 input file 접근 검사는 통과했고 SQLite 예외가 발생했다. path/error message는 보존하지 않고 SQLite 오류 이름을 좁힌 범주로 매핑하는 진단을 추가해 재검증한다.
- 읽기 전용 bind backup을 SQLite로 직접 열 때 WAL 지원 파일 제한이 있을 수 있어, verified byte copy를 writable scratch DB로 복제한 뒤 integrity check/migration하도록 수정했다. 근거는 host backup integrity check 및 byte 비교이며 runner 확인 대기다.

### 2026-12-30 Worker 상태 이력 타임라인

- Preferences의 기존 24시간 Worker history API를 30분 구간 48칸 타임라인으로 시각화했다. 각 구간은 그 구간의 가장 최근 저장 표본 상태를 표시하고 표본이 없는 구간은 별도 빈 패턴으로 남긴다. 빈 구간을 HEALTHY로 보간하지 않는다.
- 최근 상태 Badge와 원래 표본 수는 유지한다. 이는 loop 상태 표본의 시각화이며 작업 진행률, 성공률 또는 외부 collector의 독립 health 신호를 의미하지 않는다.
- 새 bucket 계산 단위 테스트 2개, frontend Vitest 전체 16개, typecheck, ESLint, production build 및 기존 Preferences desktop/mobile Playwright 2개가 통과했다. Playwright 응답은 fixture를 사용했으며 실제 백엔드 데이터 검증으로 간주하지 않는다.


### 2026-12-31 matrix update

?? ??? ?? 1/2? ?? ?? ??? IDLE ???? ??? ? ?? ??, ??? ?? ??, ??/??? ? ????? ?? ???? ????. Demo desktop/mobile ???? ??? 19 Vitest, typecheck, ESLint, production build, 2 Playwright E2E? ????. ?? ?? ??? ??? ?????, ?? ?? ?? ??, GPU/???? ?? ??? ??? ????.


?? ?? ??: ??? ?? ??(operator/engineer/analyst/archivist/coordinator)? API ?? `WORKING` ????? ?? ?? ?? ?? ??? ????. ?? ?? walk/work pose ??? ???? ??? ?? ?? ?? ?? ???.

### 2026-12-31 보완 근거

`WORKING` 캐릭터에 저장 역할별 타이핑·점검·분석·필기·제스처 리듬을 실제 Pixi sprite 변환으로 연결했다. 타입 검사, ESLint, Vitest 20개, production build 및 desktop/mobile 상태 화면 E2E 2개를 로컬 실행해 통과했다. 이는 역할별 보조 모션 완료 근거이며 팔/손 sprite-frame 애니메이션, 가구 충돌, 공간 간 상태 기반 이동 또는 실제 GPU 성능 완료를 뜻하지 않는다.

### 2026-12-31 고정 장식물 충돌 결과

저장 좌표와 Pixi 캐릭터 발 좌표를 일치시켜 저장·자동·수동 배치에서 고정 식물 주변 최소 간격을 검사하고, 회의실 장식 이동은 좌우 plant row를 피하는 접근 경로를 사용한다. typecheck, ESLint, Vitest 22개, production build 및 데스크톱/모바일 배치 회귀 E2E 2개가 통과했다. 전체 가구 충돌, 경로 탐색, 방 간 이동과 실제 상태 기반 작업 이동은 미완료다. 실제 GPU/30개 서비스 성능은 이번 변경에서 검증하지 않았다.

### 2026-12-31 고유 캐릭터 걷기 프레임 결과

기존 24개 고유 캐릭터 atlas에 대응하는 idle, WORKING, 걷기 A/B 투명 atlas를 추가하고, 원본 6종에도 기존 외형 순서에 맞춘 2프레임 걷기 atlas를 연결했다. 걷기 pose는 실제 장면의 IDLE 회의실 이동에만 쓰고 정지 시 idle로 돌아간다. 서비스 상태 의미는 변경하지 않았다. Vitest 23개, typecheck, ESLint, production build, 5/10/30 서비스 desktop/mobile 배치 E2E, 실제 API 상태 fixture E2E, 이동 및 optional walking-atlas fallback E2E가 통과했다. 캡처는 `artifacts/verification/product/office-30/`, `artifacts/verification/product/character-work-poses/`, `artifacts/verification/autonomous/office-movement/`에 저장했다.

다섯 캐릭터 atlas는 RGBA 픽셀 일치 확인을 거쳐 lossless WebP로 변환했다. 변환 전 합계 10,262,788 bytes에서 5,737,320 bytes로 44.1% 줄었다. production build, desktop/mobile Chromium 5/10/30 service office E2E, API 상태 fixture E2E 및 optional walking atlas 실패 fallback E2E가 통과했다. 자산은 별도 파일이라 초기 JS 번들 외부에 있지만 scene 초기화 시 요청한다. lazy loading과 실제 GPU/실기기 성능은 측정하지 않았다. 이는 30종 고유 idle·작업·걷기 pose 및 2-frame walk 연결의 진전이며 팔/손 반복 애니메이션, 전체 가구·벽 충돌, 방 간 경로, 상태 기반 업무 목적지와 성능 목표 완료를 뜻하지 않는다.

### 2026-12-31 slow unique working pose alternation

| Item | Status | Evidence / limitation |
|---|---|---|
| 30종 고유 캐릭터 WORKING 두 포즈 교대 | 부분 완료 | legacy 6종 및 unique 24종 alternate atlas를 모두 연결했다. Unit test가 30 index 각각에서 두 프레임 상태를 확인하고, desktop/mobile Playwright fixture가 30개 전체 alternate texture 연결과 실제 main/alternate frame 출현을 검증했다. 캡처: `artifacts/verification/autonomous/office-placement/working-layout-30-desktop.png`, `working-layout-30-mobile.png`. Fixture 렌더링 증거이며 실제 관측 30개 API, 물리 GPU/저사양 성능 또는 전체 애니메이션 품질을 입증하지 않는다. |

### 2026-12-31 short office rendering sample

| Item | Status | Evidence / limitation |
|---|---|---|
| Synthesized office ticker sample, 5/10/30 services | Partial evidence | `artifacts/verification/product/performance/office-rendering-5-10-30.json`; production preview, Chromium headless, SwiftShader, 2s warmup + 8s per size, all recorded 30 FPS with zero page errors/API requests. The ticker ceiling is 30 FPS; not physical GPU or API-backed evidence. |
| Browser process CPU/RAM, physical GPU, long-run stability | Not verified | Chromium heap estimate alone is not process RAM; no process CPU/RAM capture or physical GPU run was performed. |

### 2026-12-31 observed WORKING/SUCCESS return movement

| Item | Status | Evidence / limitation |
|---|---|---|
| State-based return to assigned workstation | Partial evidence | `WORKING`/`SUCCESS` characters return to their desk; IDLE characters use cached round-trip paths from desk aisle to meeting seats. Default 30 desks × five seats and deterministic custom 5/10/30 layouts are sampled for furniture, partitions, desk and plant clearance, including walking bob margin. Vitest (27 model tests), typecheck, ESLint, production build and desktop/mobile movement fixture E2E passed. Arbitrary saved layouts, exact full-image polygon collision, concurrent character collision and independent room navigation remain unverified. `UNKNOWN`/`STALE` are not treated as recovery. |

### 2026-12-31 isolated Docker integration evidence

| Item | Status | Evidence / limitation |
|---|---|---|
| Isolated Linux Docker Gateway/Collector integration | Passed in CI | Run `52808238245`, source SHA `a955e84081fbabc3373591f4281b028cdd483fd7`: auth denial, running/healthy/stopped, restart count, collector and gateway interruption/recovery, STALE, removal, recreation identity, sensitive projection all passed. API p95 at 5/10/30 targets: 6.250/6.247/6.550ms; missing and duplicate IDs 0. Dynamic metric numeric equality against daemon was not tested. Evidence: `artifacts/verification/product/docker-integration/docker-integration.json`. This is ephemeral runner evidence, not production daemon authorization proof. |

### 상태 기반 복귀 경로 충돌 회피 (2026-12-31)

범위: API 확인 WORKING/SUCCESS 상태 복귀 경로. 30개 기본 책상과 5개 회의 좌석 조합의 경로를 25ms 간격으로 검사해 다른 책상/의자 footprint 및 화분 여유 영역 충돌이 없음을 확인했다. 데스크톱/모바일 브라우저 복귀 E2E, Vitest 28개, TypeScript, ESLint, production build 통과. 경로 계산은 상태 전환에서만 수행한다.

제한: 경로 계산 실패 시 레거시 fallback이 사용되며, 임의 저장 배치, IDLE 회의 동선, 전체 방 navigation 및 전체 polygon 충돌 회피를 보장하지 않는다. 해당 기능은 부분 완료 상태로 유지한다.

### 2026-12-31 실제 API 기반 모바일 가상 사무실 상태 확인

| 항목 | 상태 | 증거 / 제한 |
|---|---|---|
| 실제 FastAPI 관측 기반 모바일 UI 갱신 | 부분 증거 | 격리 FastAPI/SQLite와 loopback fixture에서 desktop WORKING 후 390×844 mobile SUCCESS polling을 확인. `artifacts/verification/autonomous/live-office/phase8-office-state-flow.json`, `phase8-live-office-working.png`, `phase8-live-office-success-mobile.png`. `documentElement.scrollWidth <= 390`. E2E live scenario 통과, typecheck/ESLint/Vitest 29 통과. 운영 데이터/서비스가 아니며 실제 이동 animation, 모든 화면의 모바일 품질, 전체 통합/장기 검증을 뜻하지 않는다. |

### 2026-12-31 모바일 실제 API 검증 커밋 CI 완료

| 커밋 | 기본 CI | Linux deployment | Docker 통합·보안 | 비고 |
|---|---|---|---|---|
| `3fe1b31bd1b15432a2af282035f1149a94b8b0f1` | [52827575874 성공](https://github.com/bangcepslabs/HomePilot/actions/runs/52827575874) | [52827575964 성공](https://github.com/bangcepslabs/HomePilot/actions/runs/52827575964) | [52827576046 성공](https://github.com/bangcepslabs/HomePilot/actions/runs/52827576046) | Backend/frontend/browser integration, Linux deployment lifecycle/egress, Docker integration/image-security/security-audit 성공. `full-soak-once` skip; 장시간 soak을 수행한 것은 아님. |

### 계획 경로가 없는 사무실 모션 처리

| 항목 | 상태 | 증거 / 제한 |
|---|---|---|
| 경로 탐색 실패 시 회의 방문·업무 복귀 | 부분 완료 | 명시적 no-route 결과에서 legacy 직선 fallback을 막고 캐릭터 현재 위치를 유지한다. 완료 시각이 지나도 목적지로 teleport하지 않는 단위 검증. Vitest 31, typecheck, ESLint, production build, 기존 desktop/mobile 이동 E2E 4 통과. 전체 art geometry, 사용자 임의 배치 및 동시 경로 충돌 검증은 미완료다. |

### 안전 경로 변경 커밋의 Linux 및 보안 workflow

| 커밋 | 기본 CI | Docker 통합·보안 | 상세 |
|---|---|---|---|
| `8a3b136b60161d9708f2f67216ff4850bbd67562` | [52829317244 성공](https://github.com/bangcepslabs/HomePilot/actions/runs/52829317244) | [52829317386 성공](https://github.com/bangcepslabs/HomePilot/actions/runs/52829317386) | Docker 부정/복구 통합, Gitleaks, runtime/dev pip-audit, runtime/Collector Trivy, CycloneDX 성공. `full-soak-once` skip; 장기 soak 미실행. |

### 2026-12-31 Executor mTLS transport 및 검증 상태

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 고정 Docker Engine HTTPS/mTLS transport 및 독립 target allowlist | 격리 테스트 완료 | `DockerTLSExecutor`는 hostname 검증 TLS, client certificate, 별도 exact target allowlist, 고정 v1.41 lifecycle/inspect 경로, bounded response/timeout을 적용한다. durable replay, HMAC guard, allowlist 및 transport를 묶은 loopback integration test와 Linux Docker AuthZ negative/positive 통합 job이 성공했다. 운영 Worker wiring이나 운영 daemon 권한 경계의 증거는 아니다. |
| 최신 기본 CI 및 Docker 통합·보안 | 성공 | SHA `7c2515b09f08ffc56de9cc7e920a5a30e9685f4b`; 기본 CI run `52860740443`, Docker integration/security run `52860740493` 전체 성공. Backend 239 passed/1 Linux 전용 skip, frontend 전체 통과, Gitleaks/security audit/image security 및 Docker 통합 성공. |
| Full Soak 및 운영 적용 | 미완료 | `full-soak-once`는 skip. 운영 Docker Authorization Plugin/Executor, Ubuntu daemon 권한, 실제 운영 서비스 제어는 비활성·미검증 상태다. |
| Windows 회귀 범위 | 통과 | 전체 backend pytest 238 passed/2 Linux 전용 skip, Ruff 및 compileall 통과. upgrade 거부 probe와 request body 거부를 분리해 Windows TCP RST 민감도를 없앴다. |

### 2026-12-31 30서비스 장면 screenshot timeout 수정

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 30서비스 desktop/mobile 장면 evidence 캡처 | 검증됨 | 30초 내 full-page screenshot 처리 timeout을 실제 Pixi canvas 단독 캡처로 줄였다. 관련 E2E desktop/mobile 2개가 로컬 19.5초에 통과했고 PNG를 `artifacts/verification/product/office-30/`에 갱신했다. 변경은 assertion이나 시간 상한을 완화하지 않았다. SHA `7d01755`의 기본 CI [52879238108](https://github.com/bangcepslabs/HomePilot/actions/runs/52879238108)와 Docker/security [52879238119](https://github.com/bangcepslabs/HomePilot/actions/runs/52879238119)는 전체 성공했으나 canvas 캡처 수정은 해당 SHA 이후 변경이므로 다음 SHA CI가 필요하다. Fixture-only evidence이며 실 API/실 GPU/장시간 성능은 입증하지 않는다. |
| 전체 Goal 완료 상태 | 미완료 | 고유 캐릭터 애니메이션과 이동 상호작용, AI Runner OS 격리, Docker daemon 권한경계 및 운영 Executor, Phase 9 장기 검증 등이 남아 있다. |

### 2026-12-31 Recovery Worker → guarded Executor → Docker mTLS fixture

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| TEST Worker에서 durable replay 및 Docker mTLS route 통합 | 통과 | `tests/test_recovery_worker.py`의 새 격리 통합 테스트에서 Worker action claim → signed loopback envelope → SQLite replay guard → mTLS Docker API fixture exact restart route를 검증했다. Worker는 command acceptance 뒤 `VERIFYING`이며, replay 거부와 단일 daemon 요청을 확인했다. 테스트 모듈 24개/Ruff/compileall 통과. 운영 설정/runtime wiring/daemon 권한이 활성화된다는 증거는 아니다. |
| 운영 Executor 및 자동 복구 | 미완료/비활성 | 통합 검증은 test-only loopback settings와 임시 fixture를 사용했다. Production mode는 계속 `DISABLED`; 실제 운영 Docker 권한경계와 daemon-side authorization은 별도 검증 전까지 보류한다. |

### 2026-12-31 office scene reload locator 회귀

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 5/10/30 office scene 저장 후 복원 E2E | 수정 및 로컬 검증 | CI `52881454712`에서 reload 뒤 accessible-label locator가 대기 만료된 원인을 trace로 확인했다. 같은 페이지 E2E에서 통과한 `.demo-scenario select` locator를 사용하도록 통일했으며, desktop 및 mobile 테스트 2개가 단일 worker에서 통과했다. 수정 SHA의 전체 CI는 아직 실행하지 않았다. Fixture 전용이다. |

### 2026-12-31 가상 사무실 desk departure sprite clearance

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| IDLE meeting/lounge 이동과 API-confirmed desk return의 정지 캐릭터 간격 | 결정적 5/10/30 배치 검증 통과 | 60px sprite와 walking bob 여유를 포함한 64px symmetric route clearance를 적용하고 desk side exit를 선택한다. 전체 model test 29개 및 desktop/mobile meeting·lounge·return E2E 8개 통과. 동시 이동 캐릭터, 임의 사용자 polygon 배치와 실제 30개 API 상태는 미검증이다. |
| desk 출구 경로 helper 후속 회귀 | 통과 | SHA `02af4ebceb3d175f1613b98db7bbfdaeb5805b14`의 기본 CI [52886055672](https://github.com/bangcepslabs/HomePilot/actions/runs/52886055672) 및 Docker·보안 workflow [52886055660](https://github.com/bangcepslabs/HomePilot/actions/runs/52886055660) 전체 성공. 수정 후 lounge desktop/mobile E2E 각 1건도 통과. Full Soak은 skip. |

### 2026-12-31 office Integration Demo의 test-only Mock AI

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| FastAPI/SQLite browser Demo에서 Mock AI job, UI 및 서비스 자동 배치 | 통과 | 실제 브라우저 API에서 `MOCK:SUCCEEDED`, 두 번째 service 등록 및 `/office` 서비스 수 2/고유 캐릭터 외형 2개를 확인했다. Linux Browser Integration, 기본 CI, Docker integration·security가 코드 SHA `24510ab`에서 모두 성공(run `52890941706`, `52890941740`, `52890941674`). action/Executor/error 0, Full Soak skip. JSON 및 desktop/mobile PNG를 `artifacts/verification/phase8/integration/`에 보존. Mock Provider 전용이며 외부 AI 호출 없음. |

### 2026-12-31 Playwright 직렬화 및 renderer evidence 갱신

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 기존 CI E2E 실패 원인 | 분석됨 | run `52891700466`: desktop label test가 5/10/30 renderer sampling(`~1.7m`)과 겹친 때 reload 후 30-service scene 선택이 30초 내 완료되지 않았다. 단독 실행은 7.0초 통과. |
| E2E 실행 동시성 | 수정 및 로컬 검증 | Playwright workers를 1로 고정해 긴 software-renderer sampling과 다른 scene interaction을 직렬화했다. 전체 46개 중 43 passed, 3 conditional skip; 4.6분. timeout/assertion 완화 없음. |
| Frontend 정적 및 unit 검사 | 통과 | typecheck, ESLint, Vitest 36, production build. |
| 30서비스 성능 목표 | 미완료 | SwiftShader 표본: desktop ticker FPS 평균 25(20–30), mobile emulation 평균 30. desktop 30 FPS 목표 미달이며 물리 GPU, 브라우저 CPU/RAM은 측정하지 않음. 새 evidence JSON은 `artifacts/verification/product/office-performance/`에 보존. |
| 수정 SHA 원격 CI | 전체 성공 | SHA `799687e0897f1f627ea5b1808c7653252805ed2f`: 기본 CI [52893716253](https://github.com/bangcepslabs/HomePilot/actions/runs/52893716253), Docker 통합·보안 [52893716372](https://github.com/bangcepslabs/HomePilot/actions/runs/52893716372) 전체 성공. pytest 240/1 OS-only skip, Playwright 43/3 conditional skip, offline 2 passed. Gitleaks checkout, runtime/dev pip-audit, runtime/Collector Trivy gate, CycloneDX SBOM 및 disposable Docker AuthZ/integration 성공. Full Soak은 수동 조건으로 skip. 전체 Git 이력 Gitleaks는 별도 미검증. |
| 전체 Goal | 미완료 | AI Runner OS 격리, Docker daemon 권한 경계 및 운영 Executor, 장기 Full Soak, 기타 제품 완성 항목이 남음. |

### 2026-12-31 합성 Demo graphics fallback

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| Pixi 그래픽 초기화 실패 시 합성 Demo 서비스 목록 제공 | 통과 | desktop/mobile Playwright 2개에서 그래픽 context 및 WebGPU 차단을 재현하고 12개 fixture, 선택 상태, mobile 가로 넘침을 확인했다. 캡처 `artifacts/verification/product/office-rendering/graphics-fallback-desktop.png`, `graphics-fallback-mobile.png`. fallback UI 경로 검증이며 운영 API·GPU 성능 증거가 아니다. |

### 2026-12-31 Docker Gateway mTLS/AuthZ wiring (latest Linux CI passed)

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| Compose Gateway daemon transport | 구현, 로컬 검증 | opt-in profile에서 Docker Socket 및 socket GID를 제거했다. HTTPS origin, CA, client cert/key를 읽기 전용 ignored local directory에서 불러오며 invalid/incomplete TLS는 fail-closed 한다. Compose 전체 profile config 통과. |
| daemon AuthZ readiness | 격리 daemon CI 통과 | Gateway mTLS Collector identity로 read allowlist 조회 후 bodyless container-create가 AuthZ 403인지 검사한다. plugin 미설치/미적용/allow 시 ready false. container create body/image는 보내지 않는다. Docker integration/security run [52910792633](https://github.com/bangcepslabs/HomePilot/actions/runs/52910792633)에서 성공했으며 정제된 JSON evidence를 보존했다. |
| Gateway mTLS projection | 최신 workflow 통과 | disposable-daemon job에서 실제 Gateway subprocess mTLS list/inspect projection, 민감정보 제거, bearer token 거부 및 write method 거부를 확인했다. 최종 SHA `351d4f3be64d58289ce644597f7a2529bbbb16fd` 기본 CI [52911558510](https://github.com/bangcepslabs/HomePilot/actions/runs/52911558510), Docker 통합·보안 [52911558446](https://github.com/bangcepslabs/HomePilot/actions/runs/52911558446), Linux Deployment Checks [52911558448](https://github.com/bangcepslabs/HomePilot/actions/runs/52911558448) workflow가 모두 전체 성공했다. |
| Local regression | 통과 | Backend 248 passed/4 Linux-only skips, Ruff 전체, compileall 전체, Compose 모든 profile config. Windows에는 Docker AuthZ disposable daemon이 없어 실제 mTLS transport는 미측정. |
| 운영 상태 | 비활성·미검증 | Ubuntu daemon TLS endpoint/AuthZ 설정, gRPC/Upgrade 경계, admin identity 전권 및 Gateway compromise 잔여 위험은 남아 있다. |

최종 SHA의 Full Soak은 수동 job으로 skip되었고 이번에 실행하지 않았다. 전체 Git 이력 Gitleaks, Ubuntu 운영 daemon 설정 및 AuthZ, 물리 GPU 성능은 미검증이다. 이 결과는 Docker 관측 Gateway 보안 경계의 격리 통합 검증이지 운영 활성화 승인이 아니다.

### 2026-12-31 가상 사무실 경로 이동 속도 일관성

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| ambient IDLE 경로 구간별 이동 시간 | 개선, 로컬 검증 통과 | 경유점 개수 비례 대신 전체 경로 거리 비례로 시간을 배분하고 경로 시작·종료에만 easing을 적용했다. 총 100px 경로의 10px/90px 구간 테스트는 중간 프레임이 긴 구간 안쪽에 있음을 검사한다. 전체 Vitest 39, typecheck, ESLint, production build 및 회의실 방문·상태 복귀 desktop/mobile E2E 4개 통과. 합성 `/demo/office` 이동이며 실제 API 기반 이동·전체 collision·GPU 성능 검증은 아니다. |
| 전체 Goal | 미완료 | 임의 배치 collision, 독립 방·업무 기반 이동, AI Runner OS 격리, 운영 Docker daemon 권한 경계와 나머지 제품 기능 및 최종 통합 검증이 남아 있다. |

### 2026-12-31 사무실 왕복 경로 easing 일관성

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 회의실 복귀 경로 속도 | 개선, 로컬 검증 통과 | total route distance 기준 easing을 한 번 적용해 waypoint별 감속/재가속을 제거했다. 10px/90px 불균등 경로 midpoint 회귀, 전체 Vitest 40개, typecheck, ESLint, production build 및 합성 Demo의 복귀 desktop/mobile E2E 2개가 통과했다. 실제 API multi-service 전환이나 모든 움직이는 캐릭터 간 충돌은 입증하지 않는다. |
| 전체 Goal | 미완료 | 임의 배치 및 교차 이동 충돌, 업무 의미 방 이동, AI Runner/운영 Docker 권한 경계 및 Phase 9/최종 운영 검증이 남아 있다. |

### 2026-12-31 IDLE 방문 경로와 API 확인 복귀 경로 충돌 검사

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| independently-phased IDLE 방문과 API-confirmed desk return 충돌 | 5서비스 고정 장면의 재현 및 scheduler 보완 통과 | returner 1/visitor 0의 800ms 동시 위치 겹침을 먼저 재현. `scheduleOfficeReturn`가 각 ambient route의 elapsed phase와 경로를 샘플링하고, 복귀 대기 중 source position도 검사하도록 확장. Unit test는 5서비스 unscheduled overlap을 재현하고 5/10/30 서비스별 독립 phase의 모든 IDLE ambient 경로와 복귀 대기/이동 전 구간을 표본 검사한다. Desktop/mobile 합성 Demo E2E 4개, 전체 Vitest 41개, typecheck, ESLint, build 통과. 모든 복귀자 조합, 모든 IDLE phase 조합, 임의 배치와 실제 FastAPI multi-service transition은 미검증이다. |
| 전체 Goal | 미완료 | 이동 검증은 일부 고정 경로에 한정된다. AI Runner/운영 Docker 권한 경계, Phase 9 남은 기능과 최종 검증도 남아 있다. |

### 2026-12-31 IDLE ambient 공통 슬롯 합류 보완
| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 독립 IDLE 진입 시각의 회의 경로 겹침 | 재현 및 수정, 로컬 검증 통과 | 인스턴스 단일 epoch로 방문 슬롯을 정렬하고 새 IDLE 서비스는 다음 전역 슬롯에 합류한다. 대기 위치와 ambient route를 복귀 예약과 검사한다. 5/10/30 모델 표본, Vitest 42, typecheck, ESLint, build 및 Demo desktop/mobile 회의·복귀 E2E 4개 통과. 실제 API multi-service 동시 전이, 모든 임의 배치와 실제 GPU 성능은 미검증이다. |
| 전체 Goal | 미완료 | 가상 사무실의 전체 동적 collision, 업무 의미 방 이동, AI Runner 격리, Docker 운영 권한 경계, Phase 9 기능 및 통합/장기 검증이 남아 있다. |

### 2026-12-31 캐릭터별 모션 재활성화 재합류
| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 모션을 켠 IDLE 캐릭터의 동선 재합류 | 로컬 브라우저 검증 통과 | 비활성화 중 desk에 고정하고 재활성화 시 다음 공통 ambient 슬롯에만 합류한다. 5-service 합성 Demo에서 desktop/mobile 각 9초 표본, 걷기·회의·라운지 인원 합계 1 이하, Playwright 2개와 Vitest 42개·typecheck·ESLint·build 통과. 실제 API multi-service 상태 전이와 장기/GPU 성능은 미검증이다. |
| 전체 Goal | 미완료 | 실제 동적 상태 전이·임의 배치 충돌, AI Runner·Docker 운영 권한 경계, Phase 9/통합 검증이 남아 있다. |
### 2027-01-01 브라우저 ambient 계측 원자성
| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 걷기/회의/라운지 동시 인원 표본 | CI 실패 원인 수정, 최신 CI 재검증 대기 | 서로 다른 Playwright DOM read 호출 간 ticker 갱신으로 혼합된 프레임이 만들어진 것을 확인했다. 단일 page.evaluate로 같은 frame dataset을 읽도록 수정; desktop/mobile 2개, Vitest 42, typecheck, ESLint 통과. 이전 실패 workflow run `52928832394`는 실패 상태로 보존하며 최신 SHA CI 결과를 기다린다. |

### 2027-01-01 캐릭터 설정 저장값 정규화

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 캐릭터 이름·역할·외형·표시 설정 복원 | 구현 보완 및 로컬 검증 통과 | 누락/비유한 팔레트는 자동 배정(-1), 유한 숫자는 기존 범위 0–29로 제한한다. 이름과 역할도 같은 정규화 경로로 안전하게 복원한다. 전용 단위 2개, Vitest 44개, TypeScript, ESLint, production build 및 30번째 외형 저장/reload Chromium desktop E2E가 통과했다. 이는 localStorage 데이터 정합성만 검증한다. 이번 source SHA의 CI는 아직 실행 전이다. |
| 전체 Goal 완료 상태 | 미완료 | 전 캐릭터 동적 충돌·업무 기반 방 이동, 하드웨어 GPU/30FPS, 운영 Executor·Docker 권한 경계, Phase 9 장기 검증 및 운영 환경 확인이 남아 있다. |

### 2027-01-01 ambient 재합류 E2E 원격 계측 보완

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 90표본 ambient overlap 검증 | 원격 timeout 근본 원인 수정 및 전체 CI 통과 | SHA `55140e4` 기본 CI의 desktop에서 90회 CDP 왕복이 60초를 초과했다. browser-context interval에서 같은 90개 frame을 수집하도록 수정해 로컬 desktop/mobile 11.0/10.7초, 후속 SHA `1ea680a`의 기본 CI [53097877829](https://github.com/bangcepslabs/HomePilot/actions/runs/53097877829) 및 Docker·보안 [53097877809](https://github.com/bangcepslabs/HomePilot/actions/runs/53097877809) 전체 성공. 표본·동시성 기준은 유지했다. Full Soak은 skip. |

### 2027-01-01 예약 백업 최신성 UI

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 최근 백업 실행 경과 표시 | 구현 및 로컬 검증 통과 | 기존 `/api/v1/automation/backup`의 `age_seconds`를 환경 설정 화면에 표시하고 누락값은 확인 불가로 보인다. desktop/mobile E2E, Vitest 44, typecheck, ESLint, production build 통과. Ubuntu timer·실제 저장소·복원은 미검증이며 이 UI 변경 SHA의 원격 CI는 대기 중이다. |

### 2027-01-01 백업 복원 확인 시각
| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 격리 복원 검증 시각 UI | 구현 및 로컬 검증 통과 | 예약 백업 카드가 기존 `restore_verification.finished_at_utc`를 표시한다. desktop/mobile Preferences E2E 2개, Vitest 44개, typecheck, ESLint 및 production build 통과. 실제 Ubuntu timer/백업 저장소/복원은 미검증이며 코드 변경 SHA의 원격 기본 CI는 확인 대기 중. |
| 전체 Goal | 미완료 | AI Runner OS 격리, 운영 Docker 권한 경계 및 Executor, 공간 이동·동적 충돌, 하드웨어 GPU/30FPS, Phase 9 운영 검증 및 Full Soak이 남아 있다. |

### 2027-01-01 정기 운영 보고서 상태
| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 보고서 자동화 실행 상태 API/UI | 구현, 로컬 및 원격 검증 통과 | scheduler가 상태를 별도 최소 projection으로 원자 기록한다. 관리자 전용 API는 경로·본문·digest·오류 원문을 공개하지 않고 freshness/손상 상태를 구분한다. API 계약 25개, fake-Docker script test, Bash syntax, Compose config, frontend Vitest 44·typecheck·ESLint·build·desktop/mobile E2E 통과. SHA `479e778acb6fa0b1dc85bfab0b337f1cba9b91bf`에서 기본 CI [53101054090](https://github.com/bangcepslabs/HomePilot/actions/runs/53101054090), Linux deployment [53101054094](https://github.com/bangcepslabs/HomePilot/actions/runs/53101054094), Docker/security [53101054060](https://github.com/bangcepslabs/HomePilot/actions/runs/53101054060) 전체 성공. Full Soak은 수동 조건으로 skip. Ubuntu systemd 운영 적용은 미검증. |
| 전체 Goal | 미완료 | AI Runner/Executor 운영 경계, 사무실 이동·동적 충돌, 하드웨어 GPU/30FPS, Ubuntu 장기 자동화 검증과 Full Soak이 남아 있다. |

### 2027-01-01 격리 Backend 기반 사무실 다중 상태 흐름

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 실제 FastAPI/SQLite 다중 서비스 상태 반영 | 부분 완료, 로컬 Chromium 통과 | 격리 loopback fixture 두 개를 실제 수집기와 SQLite에 등록했다. 주 서비스는 IDLE → WORKING → SUCCESS로 전이하고 동료 서비스는 각 표본에서 IDLE을 유지했다. 두 서비스 화면을 번갈아 선택해 작업 중/휴식 중 표기도 확인했다. |
| 실제 API 기반 서비스 추가와 사무실 자동 배치 | 검증 통과 | 세 번째 fixture 서비스를 실제 API로 추가한 뒤 사무실 요약 3개 등록 서비스 및 3개 외형, desktop/mobile 폭을 확인했다. 최초 통과, 재실행, 동료 UI 검증 JSON/PNG는 `artifacts/verification/phase8/integration/office-multistate-20270101-final/`, `...-final-rerun/`, `...-ui-rerun/`에 있다. |
| 전체 Goal 완료 상태 | 미완료 | 실제 운영 작업 상태 adapter, 전체 캐릭터의 동시 이동과 임의 배치 충돌, AI Runner OS 격리, 운영 Docker 권한 경계/Executor, GPU 30FPS 및 Phase 9 장기 검증이 남아 있다. |

### 2027-01-01 실제 API 다중 서비스 E2E 및 원격 CI

- SHA `3684f65be26fc028d3e59c35b740bf7bf5600156`의 기본 CI [53130934656](https://github.com/bangcepslabs/HomePilot/actions/runs/53130934656), Docker 통합·보안 [53130934589](https://github.com/bangcepslabs/HomePilot/actions/runs/53130934589), Linux 배포 사전 검증 [53130934720](https://github.com/bangcepslabs/HomePilot/actions/runs/53130934720)이 모두 전체 성공했다.
- 기본 CI: Backend pytest 253 passed/1 skipped, compileall, Ruff, runtime/dev pip-audit, Compose profiles, runtime build/Trivy, frontend npm audit/typecheck/ESLint/Vitest 49개/build, Playwright 49 passed/3 conditional skip, offline E2E 2 passed. 로컬 Linux workflow 실 API/SQLite 사무실 시나리오는 1 passed/1 irrelevant skip로 완료됐다.
- Docker 통합·보안: Gitleaks checkout에서 1 commit/약 4.06 MB, leak 0; runtime/dev pip-audit 무취약점; runtime 및 Collector Trivy workflow 성공(High/Critical 0); 두 CycloneDX 이미지 SBOM 생성; daemon AuthZ와 collector 중단·복구·재생성 검증 성공. Full Soak은 수동 workflow라 skip했다.
- Linux 배포 사전 검증에서는 실제 API가 세 서비스 상태 `SUCCESS`, `WORKING`, `UNKNOWN`을 projection하고 desktop/mobile의 접근성 목록이 표시하는 것을 검증했다. 캡처/정제 JSON은 run `53130934720` artifact에 있다. 장애/복구 전이가 아니라 상태 동시 표시와 서비스 추가 흐름 검증이다.
- 전체 Git 이력 Gitleaks, Trivy DB revision, 실제 GPU/30FPS, 전체 캐릭터 동적 충돌, Ubuntu 운영 환경 및 Full Soak은 여전히 미완료다.


### 2027-01-01 복구 workflow 시각화 증거
| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 가상 사무실 복구 상태 분리 표시 | 구현 및 fixture 검증 통과 | API character recovery_status를 독립 매핑해 대기/실행/성공/실패/차단/UNKNOWN/SIMULATED cue와 접근성 목록에 표시. Vitest 47개, typecheck, ESLint, build, 데스크톱·모바일 fixture E2E 2개 통과. 캡처는 artifacts/verification/product/recovery-visual-states/. 실제 운영 복구·실제 API E2E 증거는 아님. |
| 전체 Goal 완료 | 미완료 | 실제 권한 경계, OS 격리, 운영 환경 검증, 30FPS 하드웨어 성능, 장기 운영 및 Full Soak 등 잔여 항목 유지. |

### 2027-01-01 저장 배치 편집 후 경로 재계산
| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 저장 layout 변경에 따른 IDLE 장식 경로 갱신 | 구현 및 fixture E2E 검증 완료 | resolved layout signature가 변경되면 현재 journey/state를 보존하고 workstation 기반 장식 경로만 다시 만든다. IDLE visitor는 새 desk로 돌아간 뒤 다음 ambient trip을 시작한다. desktop/mobile Playwright에서 배치 저장 후 replan count 및 IDLE 상태를 확인했고, 5→8 서비스 IDLE→WORKING 회귀 전이도 재검증했다. 전체 가상 사무실 desktop/mobile Playwright 18개 중 17개 통과, 기존 모바일 pinch zoom 조건부 skip 1개다. 실제 FastAPI 다중 상태 및 동적 전체 캐릭터 충돌은 별도 미완료다. |
| 전체 Goal | 미완료 | AI Runner OS 격리, 운영 Docker 권한 경계/Executor, 실제 GPU 30FPS, 전체 상태 기반 동적 이동·충돌, Phase 9 운영 환경 검증 및 최종 통합 검증이 남아 있다. |

### 최신 layout 경로 수정 CI 증거

- 코드 SHA 3e48ea08290cb650a1083bc9d8fcf0d036e8b972: 기본 CI [53117776931](https://github.com/bangcepslabs/HomePilot/actions/runs/53117776931)와 Docker 통합·보안 [53117776932](https://github.com/bangcepslabs/HomePilot/actions/runs/53117776932) 전체 성공. Backend pytest 253 passed/1 skip, frontend Playwright 49 passed/3 conditional skip, offline Playwright 2 passed. Gitleaks checkout 8.30.1은 1 commit/4.02 MB를 스캔해 no leaks; runtime/dev pip-audit, runtime·Collector Trivy, CycloneDX SBOM, Docker integration/AuthZ job 성공. Full Soak은 수동 workflow라 skip.

### 2027-01-01 bounded renderer E2E 최신 검증

- SHA 7829342835e31940918a27481d62bb176e7b7c0 기본 CI [53122043248](https://github.com/bangcepslabs/HomePilot/actions/runs/53122043248)와 Docker 통합·보안 [53122043300](https://github.com/bangcepslabs/HomePilot/actions/runs/53122043300) 전체 성공. Renderer sample은 5/10/30의 8×1초 관측을 유지하고 test budget을 180초로 제한했다. Hosted Playwright 49 passed/3 conditional skip, offline 2 passed. Docker workflow 보안/이미지 검사 및 CycloneDX SBOM 성공. Full Soak은 skip.

### 2027-01-01 ?? ?? ??? ?? ? ?? ??

| ?? | ?? | ?? / ?? |
|---|---|---|
| ??? return start? ?? ?? | ??, ?? ?? ?? | ?? ??? ???? ?? fallback ?? ??? ????. ?? ?? ? ??? ???? ?? ?? ??? ????. ???/UI ??, ?? ?? ??? ?? ??, ?? API ?? ??? ???. |
| ?? | ?? | model 40, Vitest 49, typecheck, ESLint, build ? ?? ?????????? transition desktop/mobile E2E 2? ??. ?? SHA? GitHub CI? ???. |
| ?? Goal | ??? | ?? ??/?? ?? ??, AI/Executor ?? ??, ?? ?? ??, GPU?30FPS ? Full Soak? ?? ??. |

### 2027-01-01 Virtual Office browser video evidence

| ?? | ?? | ?? / ?? |
|---|---|---|
| ?? ???? ????? ?? ? ?? ?? | ?? ??, ?? Demo | `artifacts/verification/product/office-animation-video/virtual-office-mixed-demo.webm` 15?, PNG ?? ??. Chrome Chromium `/demo/office`; ??? DEMO/API ??? ??? ???. ?? API ???GPU??? ???? ???? ???. |
| ?? Goal | ??? | ?? ?? ??? ?? API ?? ?? ??/?? ??? ?? ??? ???? ???. ?? ??, GPU/30FPS, ?? ?? ? ?? ?? ??? ?? ?? ??. |

### 2027-01-01 실제 API freshness로 STALE 표시

| 항목 | 상태 | 증거 / 한계 |
|---|---|---|
| FastAPI/SQLite 실제 freshness 만료 및 가상 사무실 STALE projection | 격리 브라우저 E2E 통과 | DATA_STALE, host STALE, character activity UNKNOWN, 미관측 서비스 UNKNOWN, 회복 event 없음을 확인. JSON 및 desktop/mobile PNG는 artifacts/verification/phase8/integration/에 보존. 운영 adapter 및 장기 observation은 미검증.


### TEST-only Recovery Executor transport

| Item | Status | Evidence / limit |
|---|---|---|
| Separate TEST process, independent allowlists and durable replay connection | Linux CI passed at `fea003911407c30947a3cf33d9eeeaa3eb625be6` | Docker integration/security run [53146808129](https://github.com/bangcepslabs/HomePilot/actions/runs/53146808129) and base CI [53146808131](https://github.com/bangcepslabs/HomePilot/actions/runs/53146808131) passed. Linux test verified fixed restart over fake mTLS, rejection of unlisted service and stale fingerprint before daemon request, and replay rejection after process restart. Windows still skips mTLS setup because OpenSSL is unavailable. OS sandbox, daemon authorization boundary and operational enablement remain incomplete. |

### 보완 검증: 서비스 추가 시 기존 캐릭터 배치 안정성

기존 서비스 ID 순서를 브라우저 설정에 유지하고 새 ID를 끝에 추가한다. 좌석 계산은 열 수 설정과 사용자가 저장한 좌표를 계속 반영한다. Desktop/mobile E2E에서 서비스 API 목록 재정렬과 앞쪽 삽입 후 기존 순서/좌석 보존 및 신규 서비스 자동 배치를 확인했다. 실제 backend 등록 API를 거친 브라우저 추가 흐름과 전체 임의 배치 collision은 미검증이다.

### 렌더러 픽셀 예산 실험

Windows Chromium SwiftShader에서 30서비스를 1,000,000px와 850,000px 예산으로 각각 8×1초 표본 비교했다. renderer resolution은 0.8010→0.7385였고 frame mean은 desktop 34.0288→33.9950ms, mobile 34.5313→34.4450ms로 유의미한 개선이 없었다. 브라우저 전체 process CPU 표본 평균은 낮아졌으나 단일 환경 측정이다. 화질 저하 대비 frame-time 이득이 없어 기존 예산을 유지한다. JSON/PNG는 `artifacts/verification/experiments/office-render-pixel-850k/`에 있다.

### 2027-01-02 가상 사무실 경로 보간 최적화

회의실 이동 및 복구 후 책상 복귀 중 같은 경로의 구간 기하를 캐시한다. 사용 시 좌표를 확인해 제자리 좌표 편집을 감지하고 갱신한다. 매 프레임 `slice/map/reduce`와 반복 `Math.hypot` 계산을 제거했다. 회귀 테스트에서 제자리 경로 편집 후 새 좌표가 반영됨을 확인했다.

| 서비스 수 | Desktop 평균 frame ms 이전 → 이후 | Mobile 평균 frame ms 이전 → 이후 | Desktop 브라우저 CPU 이전 → 이후 | Mobile 브라우저 CPU 이전 → 이후 |
|---:|---:|---:|---:|---:|
| 5 | 34.16 → 34.09 | 34.12 → 34.16 | 428.7% → 424.6% | 420.6% → 419.0% |
| 10 | 34.04 → 34.03 | 34.03 → 34.43 | 513.4% → 514.0% | 533.8% → 514.1% |
| 30 | 35.31 → 34.01 | 35.62 → 34.53 | 902.9% → 602.7% | 903.8% → 607.4% |

증거는 `artifacts/verification/experiments/route-geometry-cache/rendering-desktop.json`, `rendering-mobile.json` 및 각 5/10/30 스크린샷이다. Windows Chromium SwiftShader 측정이며 실제 GPU가 아니다. 가상 사무실 E2E는 desktop/mobile 17개 통과, 기존 조건부 pinch-zoom 항목 1개 skip이었다. Vitest 51개, typecheck, ESLint, production build도 통과했다. `/demo/office` fixture 테스트 중 선택적 backend 요청 거부 로그가 있었으며 실제 API 통합 증거가 아니다. 30서비스 평균 frame time은 33.3ms보다 길어 안정적인 30FPS 목표는 미달성이다. 실제 GPU, 호스트 RSS/RAM 및 저사양 장치는 미검증이다. 전체 제품 Goal 완료로 판정하지 않는다.

### 2027-01-02 Worker monitor 자기 감시

SQLite Worker 상태 이력에 worker-health-monitor task와 loop heartbeat를 포함한다. monitoring loop가 멈추면 API의 Worker 상태는 task completion으로 `FAILED`가 되며, heartbeat가 stale하면 기존 90초 기준으로 `STALE`을 보인다. 설정 화면에서는 `Worker 상태 감시`로 표시한다. heartbeat 단위 테스트 2개, compileall, frontend typecheck/ESLint가 통과했다. Windows 환경에 SQLAlchemy/Ruff가 없어 worker monitor DB test와 Ruff는 미실행이며 최신 GitHub CI로 확인한다. Ubuntu/systemd 장기 구동과 실 운영 Worker health는 미검증이다.

### 2027-01-02 Worker 상태 감시 표시명 회귀 보완

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| Linux/보안 검증 (70b5b00) | 성공 | Deployment Linux Checks [53157755541](https://github.com/bangcepslabs/HomePilot/actions/runs/53157755541), Docker 통합·보안 [53157755596](https://github.com/bangcepslabs/HomePilot/actions/runs/53157755596) 전체 성공. Gitleaks checkout, pip-audit, runtime/Collector Trivy, SBOM 및 Docker/AuthZ가 통과. Full Soak은 manual-only skip. |
| 기본 CI (70b5b00) | frontend E2E 실패 원인 수정 | backend pytest/Ruff/compileall/audit/Compose/Trivy 성공. Playwright가 Worker 상태 표시의 기존 한국어 label `서비스 상태 수집기` 대신 오래된 `Service monitor`를 찾아 desktop/mobile 2건 실패했다. 표현을 바꾸거나 검증을 제거하지 않고 locator/timeline 접근성 이름을 현재 표시 계약에 맞췄다. 수정 locator targeted desktop/mobile 2개 통과. 수정 SHA의 전체 CI는 push 후 확인 필요. |
| 전체 Goal | 미완료 | 물리 GPU/30FPS, 임의 캐릭터 충돌 및 방 이동, 운영 AI/Executor와 Docker 권한 경계, Ubuntu 운영 확인, Phase 9 장기 검증 및 Full Soak이 남아 있다. |

### 2027-01-02 레이아웃 재계획 복귀 예약 충돌 방지

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 동시에 재계획되는 복귀 경로 예약 | 구현 및 로컬 검증 | 교차 경로를 포함한 batch scheduler 모델 테스트: 43개 통과. 겹치는 두 복귀 경로 중 후행 경로가 대기하며 분리 경로는 병렬 유지됨을 10ms 간격 위치 표본으로 확인. |
| 사무실 레이아웃 재배치 회귀 | 통과 | 기존 fixture Playwright desktop/mobile 2개 통과. 변경 레이아웃 저장과 캔버스 재계획을 확인했으며, 실제 backend 연동 검증은 아님. |
| 프론트엔드 회귀 | 통과 | Vitest 52개, typecheck, ESLint, production build 통과. |
| 임의 배치 및 전체 상황 충돌 | 미완료 | 임의 수동 배치, 장애/복구 상태 전환과 다수 캐릭터 이동의 결합은 검증하지 않았다. 실패 시 이동을 보류하는 fail-safe가 있으나 회의실/휴게실 이동 및 30서비스 30FPS도 남아 있다. |
| 전체 Goal | 미완료 | 제품 기능과 운영 검증 잔여 항목은 계속 유지한다. |

### 2027-01-02 Worker 표시명 수정 최신 SHA 검증

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 코드 SHA `071ebc791e8e62efb908deaa5f9f8fdbe423b8a5` 전체 CI | 성공 | 기본 CI [53159190942](https://github.com/bangcepslabs/HomePilot/actions/runs/53159190942)와 Docker 통합·보안 [53159190886](https://github.com/bangcepslabs/HomePilot/actions/runs/53159190886)가 전체 성공. Playwright, offline E2E, Backend, frontend, audit, Compose, Trivy, Gitleaks checkout, CycloneDX SBOM, Docker integration/AuthZ 성공. Full Soak은 수동 조건으로 skip, Linux deployment workflow는 미실행. |
| 검증 범위 한계 | 미완료 | Gitleaks 전체 이력, Trivy DB revision, 운영 Ubuntu/Docker 권한, 실제 AI/Executor, 물리 GPU/30FPS 및 90분 Full Soak은 미검증이다. |
| 전체 Goal | 미완료 | 기능 작업과 환경 검증 잔여 항목은 계속 유지한다. |

### 2027-01-02 복귀 경로 재계획 및 정적 그래픽 캐시 측정

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| SHA `2f0d4a5` 전체 CI | 성공 | 기본 CI [53163282743](https://github.com/bangcepslabs/HomePilot/actions/runs/53163282743)와 Docker 통합·보안 [53163282709](https://github.com/bangcepslabs/HomePilot/actions/runs/53163282709) 전체 성공. Backend, frontend 전체 Playwright, audit, Compose, Trivy, Gitleaks checkout, CycloneDX SBOM, Docker/AuthZ 검증 포함. Full Soak은 수동 workflow 조건으로 실행하지 않았다. |
| 정적 책상 그래픽 texture cache | 실험 후 미적용 | 30서비스 SwiftShader 평균 frame ms desktop 34.01→34.13, mobile 34.43→34.20; 평균 sample p95 desktop 33.41→41.71, mobile 41.76→43.75; 전체 Chromium process CPU desktop 602.3→676.9%, mobile 602.3→680.7%. 5/10에서도 유의미한 frame 개선 없음. cache 코드는 되돌렸고 before/after JSON·PNG를 `artifacts/verification/experiments/office-static-cache/`에 보존했다. |
| 성능 해석 | 제한적 증거 | 두 profile 모두 Windows Chromium SwiftShader이고 동일 harness에서 측정했다. 물리 GPU나 저사양 실기기 결과가 아니며, p95 악화로 이 cache 방식은 기각했다. 30FPS 제품 목표는 계속 미달성이다. |

### 2027-01-02 IDLE 대기 애니메이션 보완

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 정지 IDLE 호흡 모션 | 구현 및 로컬 검증 | 5.2초 저진폭 호흡과 캐릭터별 위상 분산. 걷기 상태에서는 비활성이고 reduced-motion 및 개별 모션 끄기 흐름을 따른다. 상태 모델은 변경하지 않았다. |
| 프론트엔드 회귀 | 통과 | Vitest 53개, typecheck, ESLint, production build 성공. 사무실 Playwright 18개 중 17개 성공, 조건부 pinch-zoom 1개 skip. |
| 성능/장치 검증 | 미완료 | 신규 frame-time 비교, 실제 GPU, 저사양 장치 측정은 하지 않았다. 30서비스 30FPS는 여전히 달성되지 않았다. |
| 전체 Goal | 미완료 | 운영 권한 경계, 실제 GPU/목표 성능 및 장기 안정성 등 미완료 항목을 유지한다. |

### 2027-01-02 업데이트 migration 검사 격리 및 최신 SHA 검증

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 임시 DB 사본 권한 | 구현 및 Linux 검증 완료 | host world-writable 임시 경로와 `0777`/`0666`을 제거했다. 후보 이미지의 비루트 UID만 접근하는 전용 Docker volume, `0600` DB, `--network none`, `--read-only`를 적용했다. isolated lifecycle에서 검증 volume 정리를 확인했다. |
| 코드 SHA `03c6db44e223a3d1df1f76f5778bb550d75e0b4d` 기본 CI | 전체 성공 | [run 53170358765](https://github.com/bangcepslabs/HomePilot/actions/runs/53170358765): backend pytest, Ruff, compileall, runtime/dev pip-audit, Compose, runtime Trivy와 frontend 전체 검사가 성공했다. |
| Linux 배포 검증 | 전체 성공 | [run 53170358752](https://github.com/bangcepslabs/HomePilot/actions/runs/53170358752): ShellCheck, deployment scripts, Compose profiles, egress 차단, isolated deployment lifecycle 및 browser integration이 성공했다. |
| Docker 통합·보안 | 전체 성공 | [run 53170358760](https://github.com/bangcepslabs/HomePilot/actions/runs/53170358760): Gitleaks checkout, pip-audit, runtime/Collector Trivy, SBOM, daemon integration/AuthZ. Full Soak은 수동 workflow라 skip됐다. |
| 남은 검증 | 미완료 | 전체 Git 이력 Gitleaks, Trivy DB revision, Ubuntu 운영 및 전체 제품 Goal의 잔여 기능/장기 검증은 미완료다. |
### 2027-01-02 실제 UI 서비스 등록 통합 검증

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 서비스 등록 UI → SQLite registry → 가상 사무실 자동 배치 | 완료 | [Deployment Linux Checks 53173970745](https://github.com/bangcepslabs/HomePilot/actions/runs/53173970745), SHA `6509ca99c1421522fa42ffe7e22c4d2be4e8da26`: office browser scenario 1 passed, 1 conditional skip. 실제 등록 modal, API 201, 3번째 서비스 투영, 기존 order 유지, 새로고침 복원을 확인했다. 테스트 전용 loopback fixture/SQLite만 사용했다. 등록 화면은 서비스 목록이며 office canvas 자체의 등록 폼은 제공하지 않는다. |
### 2027-01-02 상태 이벤트 문구 현지화

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 선택 서비스 최근 이벤트 표시 | 보완 구현, 로컬 검증 | 주요 상태 이벤트를 한국어로 표시하고 모르는 유형은 원문으로 유지한다. Vitest 54개, typecheck, ESLint, production build 통과. 상태 말풍선 작업 이력 요약과 이번 변경 SHA의 Linux CI는 아직 검증되지 않았다. |

### 2027-01-02 실제 상태 변화 시 캐릭터 책상 복귀

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| non-IDLE/복구 관측 시 충돌 회피 복귀 | 구현, 로컬 검증 | 상태가 바뀌어도 관측값을 유지하면서 현재 위치에서 책상으로 복귀하도록 기존 route planner/scheduler에 연결했다. IDLE+복구상태에서 장식 이동이 복귀를 가로채지 않도록 보완했다. 전체 Vitest 56개, typecheck, ESLint, production build 통과. 이 코드 변경의 실제 브라우저/Linux CI는 아직 미실행이다. |

### 2027-01-02 복구 상태와 장식 이동 분리

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| IDLE + 복구 상태 중 ambient room 이동 차단 | 구현, 실제 API browser 검증 보완 중 | PENDING/RUNNING/SUCCEEDED/FAILED/BLOCKED/UNKNOWN/SIMULATED projection에서 장식 방문을 제한한다. 모델 회귀와 typecheck/ESLint/Vitest 56/build 통과. 첫 Linux browser run은 manual fixture가 task state를 제공하지 않아 `UNKNOWN`으로 남으면서 IDLE 전제 확인에 실패했다. TEST harness가 실제 health observation과 명시 fixture task state를 결합하도록 보완했고 재검증 결과는 미확인이다. |


### 2027-01-02 예약 백업 파일 및 디렉터리 지속성

- SQLite 온라인 백업과 integrity check 뒤 파일을 fsync하고, 최종 파일명 생성 및 임시 파일명 제거 시 부모 디렉터리를 fsync하도록 보완했다. 동시 실행 lock, 기존 파일 덮어쓰기 거부, WAL-safe 온라인 백업은 유지한다.
- 격리 예약 백업 테스트는 정상 백업, 실패 상태, 동시 실행 차단, 0600 권한 및 임시 파일 정리를 확인했다. 이 결과는 프로세스/파일시스템 호출 경로의 검증이며 실제 Ubuntu 저장장치의 전원 장애 복원성 증거는 아니다.


### 2027-01-02 예약 백업 임시 파일 안전성 보완

- 백업 임시 파일을 destination과 같은 디렉터리의 원자적인 mktemp 파일로 생성해 처음부터 0600을 적용한다. 임시 파일은 심볼릭 링크가 아니고 작업 후 남지 않는 것을 격리 테스트에서 확인했다. 운영 환경 파일시스템 검증은 별도 미완료다.


### 2027-01-02 예약 백업 수정 SHA 통합 CI

- 코드 SHA 8d356ae3827852e23ada2dcd68c381acd6ba22c1에서 기본 CI [53186049323](https://github.com/bangcepslabs/HomePilot/actions/runs/53186049323), Docker 통합·보안 [53186049259](https://github.com/bangcepslabs/HomePilot/actions/runs/53186049259), Linux Deployment Checks [53186049230](https://github.com/bangcepslabs/HomePilot/actions/runs/53186049230)가 모두 전체 성공했다.
- 예약 백업 lifecycle, ShellCheck, Docker AuthZ/integration, security scans와 SBOM이 통과했다. 실제 Ubuntu 저장장치, systemd 활성화와 전원 장애 복원은 미검증이다.


### 2027-01-02 TEST Executor Allowlist TOCTOU 방지

- Allowlist를 한 번 연 파일 descriptor 기준으로 regular-file/device/inode 일치 및 permission을 검증하고 JSON을 읽도록 보완했다. 검사 직후 파일이 교체되는 공격을 재현하는 부정 테스트에서 차단을 확인했다.
- 관련 Windows pytest 28개 통과, OpenSSL test 1개는 환경 부재로 skip. Ruff와 recovery-worker 테스트는 로컬 의존성 부재로 미실행이며 Linux CI 결과를 별도 기록한다. TEST 경계의 코드 보완이며 운영 Executor 허가/운영 daemon 권한 경계 완료를 뜻하지 않는다.


### 2027-01-02 TLS 파일 경계 검증

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 코드 SHA cce4f1d 기본 CI | 전체 성공 | [run 53190052277](https://github.com/bangcepslabs/HomePilot/actions/runs/53190052277), backend/frontend E2E 포함 |
| 코드 SHA cce4f1d Linux 배포 검증 | 전체 성공 | [run 53190052292](https://github.com/bangcepslabs/HomePilot/actions/runs/53190052292), egress, 격리 lifecycle, 실제 API browser integration |
| 코드 SHA cce4f1d Docker/보안 | 전체 성공 | [run 53190052300](https://github.com/bangcepslabs/HomePilot/actions/runs/53190052300), Gitleaks checkout, pip-audit, Docker integration/AuthZ, Trivy gate, SBOM. Full Soak은 수동 실행 정책으로 skip |
| 전체 Git 이력 Gitleaks / Trivy DB revision / 운영 권한 | 미완료 | checkout scan은 1 commit / 약 4.22 MB, leak 0건. Trivy DB revision 로그 미확인. 운영 daemon/Executor는 미활성·미검증 |

### 2027-01-02 책상 출발 경로 swept collision

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 책상에서 첫 경로 waypoint까지 이동 중 고정 가구·이웃 책상 충돌 | 구현 및 단위 검증 통과 | 출구 waypoint만 검사하던 기존 동작의 중간 선분 장애물 충돌을 실패 테스트로 재현했다. 4 px swept samples에서 clearance를 확인하고 동쪽 출구를 거부해 서쪽 안전 출구를 선택한다. 전체 사용자 배치 polygon, 다수 캐릭터 동시 이동과 실서비스 상태 전이의 충돌 검증은 미완료다. |
| 코드 SHA 499df25 Linux 회귀 | 전체 성공 | [기본 CI 53192329345](https://github.com/bangcepslabs/HomePilot/actions/runs/53192329345) 및 [Docker 통합·보안 53192329471](https://github.com/bangcepslabs/HomePilot/actions/runs/53192329471). Frontend E2E와 Docker/security workflow가 성공했다. |


### 2027-01-02 경로 구간 충돌 회귀 보완

| 항목 | 상태 | 근거와 한계 |
|---|---|---|
| 가상 사무실 경로 waypoint 및 끝점 연결부 충돌 | 부분 개선 | 좁은 고정 가구를 가로지르는 waypoint 사이 선분과 경로 끝점 연결부를 재현 테스트로 확인하고 4 px 간격으로 충돌 검사한다. Frontend Vitest 60개, typecheck, ESLint, build 통과. 사용자 저장 배치 전수, 배경 이미지 실제 polygon, 이동 캐릭터 간 충돌은 미검증이며 Goal은 미완료다. |


### 2027-01-02 책상 복귀 구간 충돌 보완

| 항목 | 상태 | 근거와 한계 |
|---|---|---|
| 책상 복귀 마지막 구간 | 부분 개선 | 복귀 route 뒤에 무검사로 붙던 exit→home 선분의 좁은 가구 충돌을 재현하고 4 px swept 검사로 막았다. Frontend Vitest 60개, typecheck, ESLint, build 통과. 임의 사용자 배치 전수 및 이동 캐릭터 상호 충돌은 미검증이다. |

### 2027-01-02 성능 실험 판정

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 캐릭터 그림자 공유 텍스처 | 실험 후 미채택 | 동일 renderer 절차의 30서비스 측정: desktop 34.03→34.05ms, mobile 34.53→34.48ms. 유의미한 일관 개선이 없어 기존 Graphics 구현을 유지했다. JSON 및 캡처는 `artifacts/verification/experiments/office-shadow-sprite/`에 보존. SwiftShader 결과이며 물리 GPU 및 목표 30FPS 증거가 아니다. |
### 2027-01-02 30개 서비스 재배치 시 캐릭터 간격

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 5열에서 6열로 재배치되는 기본 30서비스 장면의 동시 복귀 경로 간격 | 구현 및 표적 검증 통과 | 실제 runtime obstacle envelope를 60px로 맞췄다. Frontend Vitest 61개, desktop/mobile 저장 배치 재계획 Playwright 2개 통과. 임의 사용자 배치 전수, polygon 전체, 모든 실시간 동시 이동은 여전히 미검증이며 전체 Goal은 미완료다. |

### 2027-01-02 30서비스 충돌 수정 커밋의 전체 CI

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| SHA `fe1c03c56e170323450e34992ea9456e4eceb985` 기본 CI | 전체 성공 | [run 53199105665](https://github.com/bangcepslabs/HomePilot/actions/runs/53199105665): backend/frontend 회귀 전체, offline E2E 포함 |
| 같은 SHA Docker 통합·보안 | 전체 성공 | [run 53199105671](https://github.com/bangcepslabs/HomePilot/actions/runs/53199105671): daemon integration/AuthZ, Gitleaks checkout, pip-audit, Trivy runtime/Collector, CycloneDX SBOM. Full Soak은 manual-only로 skip |
| 남은 범위 | 미완료 | 전체 Git 이력 Gitleaks, Trivy DB revision, 임의 layout/polygon 전수, GPU 목표 성능, 운영 Ubuntu/권한 경계 및 장기 Full Soak 미완료 |

### 2027-01-02 라운지 캐릭터 캡션 위치

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 라운지에 멈춘 캐릭터 이름·서비스 상태 위치 | 구현 및 로컬 단위 검증 | 캔버스 캡션 anchor 판정에 `inLoungeRoom`을 추가했다. Frontend Vitest 62개, typecheck, ESLint, build 통과. 별도의 브라우저 시각 assertion은 아직 없다. 업무 의미에 따른 실제 방 이동 및 전체 공간 충돌은 미완료다. |

### 2027-01-02 라운지 캡션 browser regression 증거

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 라운지 방문 중 실제 Pixi 이름·상태 텍스트 위치 | 데스크톱·모바일 E2E 통과 | 합성 5서비스 데모에서 라운지 방문을 기다리고 실제 Pixi Text 좌표 정렬 진단이 양수인지 확인. 각 43.5초, 2개 통과. PNG: `artifacts/verification/autonomous/office-movement/lounge-caption-desktop.png`, `lounge-caption-mobile.png`. 실제 API/운영 서비스 검증은 아니다. |
| 개발 계측 및 프론트엔드 회귀 | 로컬 통과 | Vitest 62개, typecheck, ESLint, production build 통과. 개발 전용 계측은 production build에 포함하지 않는다. |

### AI Runner 프로세스 자원 상한 보완

| 항목 | 상태 | 증거 / 제한 |
|---|---|---|
| Bubblewrap 자식 프로세스 상한 | 격리 Linux runner 통과 | 코드 SHA `5a22916874ec7f204b19e4cd5ba1fd593a276b8b`, Linux Deployment Checks [53203140162](https://github.com/bangcepslabs/HomePilot/actions/runs/53203140162)에서 `RLIMIT_NPROC=32`를 포함한 커널 제한 probe 성공. 이 결과는 격리된 runner의 OS sandbox 증거이며 운영 AI 호출 또는 Ubuntu 운영 활성화 증거는 아니다. |


### 2027-01-02 Executor 실행 직전 재검증

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| Worker claim 커밋 후 Executor dispatch 직전 대상·의존 관계·승인·정책 재검증 | 구현 및 집중 검증 완료 | claim 후 대상 URL 또는 의존 관계를 바꾸는 회귀 테스트에서 transport 호출 0건, Action/Attempt 차단 및 감사 결과를 확인했다. 현재 실행 Attempt는 cooldown/횟수 계산에서 제외한다. Worker suite 25 passed, 1 Windows OpenSSL 조건부 skip; 관련 recovery suite 36 passed, 1 skip; 전체 backend pytest 258 passed, 4 platform-dependent skips. DB 검사와 네트워크 호출 사이의 원자성은 보장하지 않으며 운영 권한 경계는 검증되지 않았다. |

| 예약 운영 보고서 실행 이력 보존과 UI | 로컬 구현·검증 완료 | 최근 실행 30건의 상태/UTC 시각/파일 크기 보존, API 허용 필드 projection, Preferences 최근 5건 표시. 보고서 내용·경로 미노출. script/API/frontend 테스트와 desktop/mobile E2E 통과. 운영 scheduler 및 Linux CI 검증은 미완료. |

### 2027-01-02 가상 사무실 WebGL 런타임 장애 대체 화면

- Pixi canvas가 초기화된 뒤 `webglcontextlost` 이벤트를 받으면 ticker를 멈추고 기존 접근 가능한 서비스 목록 대체 화면으로 전환하도록 연결했다. component unmount 때 context-loss listener도 제거한다.
- 데스크톱과 모바일 Chromium에서 실제 office 페이지를 연 뒤 canvas context-loss 이벤트를 발생시켜 사무실 canvas가 빠지고 서비스 목록 대체 화면이 나타나는 것을 확인했다. 이 검증은 fixture API 및 브라우저 이벤트 시뮬레이션이며 GPU 드라이버 장애나 실제 장치 context 복원 능력을 입증하지 않는다.
- 변경 전 Playwright 검사는 fallback 부재로 실패했고, 수정 후 두 viewport에서 통과했다. Frontend TypeScript typecheck, ESLint, Vitest 62개 및 production build도 통과했다.
- 전체 제품 Goal은 미완료다. 실제 GPU, 장기 성능, 운영 서비스 데이터 및 Linux/CI의 이번 변경 SHA 검증은 아직 확인하지 않았다.

### 2027-01-02 전체 Git 이력 보안 검사 상태

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 전체 이력 Gitleaks | 실행했으나 job 실패 | SHA `b7d1338339e15e1e9c7c09a0730db88a43a34ec3`, [run 53221751768](https://github.com/bangcepslabs/HomePilot/actions/runs/53221751768). Gitleaks 8.30.1은 과거 4건을 보고했다. redacted report의 문맥 검토는 공개 Python 이미지 GPG metadata 2건 및 과거 문서/fixture 규칙 탐지 2건으로 분류했으며, 실제 credential 증거는 확인되지 않았다. 탐지 예외나 이력 수정은 하지 않았고 job을 성공으로 표현하지 않는다. |
| 같은 SHA Docker / 공급망 검사 | 관련 job 성공 | Docker integration, disposable daemon AuthZ, image-security (runtime/Collector Trivy 및 CycloneDX SBOM), runtime/dev pip-audit 성공. 전체 workflow는 Gitleaks 실패로 실패이며 Full Soak은 manual-only skip. |
| 전체 Goal | 미완료 | 전체 이력 Gitleaks job 성공, 실제 운영 권한 경계, 실제 GPU 성능, Trivy DB revision 및 90분 Full Soak은 남아 있다. |
### 2027-01-02 격리 Full Soak 실행 경로

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| Full Soak 실행 경로 | 구현, 최신 commit CI 결과 및 90분 run 대기 | `workflow_dispatch`가 main에 workflow 없음으로 404를 반환했다. WSL은 Docker Desktop의 34-container 공유 daemon에 연결되어 로컬 실행을 피했다. 승인 feature branch의 owner-only `[run-full-soak]` push guard를 추가했다. Public repository의 standard Ubuntu runner compute는 GitHub 공식 문서상 무료. 실제 90분 결과는 아직 없음. |
### 2027-01-02 Full Soak 최초 실행 실패와 수정

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| Full Soak 최초 실행 | 실패, 측정 시작 전 | run [53223729503](https://github.com/bangcepslabs/HomePilot/actions/runs/53223729503), SHA `a8c615313ceb49c00918f1affaec66285894b7ea`. Collector를 시작했지만 요구되는 별도 Gateway 프로세스가 없어 readiness timeout; 90분 단계 및 성능 수치는 미측정. Artifact가 전체 `artifacts/` 업로드로 54,963,426 bytes가 된 것도 확인. |
| startup 및 artifact 결함 수정 | 로컬 구현, Linux 재검증 필요 | Soak script가 Gateway readiness 후 Collector를 시작하고 startup 실패는 stage/type 결과를 기록하도록 변경했다. upload 경로는 run JSON/Markdown만 지정. 다음 격리 runner 실행이 통과하기 전에는 Full Soak 완료로 보지 않는다. |
| 최신 Soak 수정 회귀 | 로컬 통과 / Linux 재실행 대기 | Full backend pytest 259 passed/4 환경 조건 skip, Ruff 및 compileall 통과. Gateway 프로세스 생성과 5/10/30 전체 측정은 수정 commit의 GitHub-hosted Linux workflow에서 확인해야 한다. |

### 2027-01-02 실제 NVIDIA GPU 렌더링 및 장면 가독성

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| Windows hardware renderer | 실제 GPU 경로 확인 | NVIDIA GeForce RTX 2060, Chromium ANGLE/D3D11 renderer. SwiftShader baseline과 별도 증거를 저장했다. |
| 5/10/30 renderer samples | desktop/mobile 단기 측정 완료 | Chromium ticker FPS: desktop 28.75/30/30, mobile DPR 3 30/30/30. 각 장면 8 × 1초. frame mean은 desktop 34.11/33.94/34.06ms, mobile 34.00/33.94/34.10ms. 이 결과만으로 장기 30 FPS를 보증하지 않는다. |
| GPU CPU 및 JS heap | 제한된 측정 | Chromium GPU process CPU 약 6.1–6.7% of one logical core. JS heap sample을 저장했으며 OS process RSS와 물리 GPU memory는 측정하지 않았다. |
| 이름 및 상태 text contrast | 구현 및 renderer E2E 통과 | 테마별 Pixi text outline, 작은 shadow, 12/10px 굵은 글자. typecheck, ESLint, Vitest 62, build 및 hardware renderer 5/10/30 E2E desktop/mobile 통과. |
| PNG/JSON 증거 | 저장 | `artifacts/verification/experiments/office-hardware-gpu-20270102/`. DEMO/MOCK fixture이며 운영 데이터가 아니다. |
| 캐릭터 이동 영상 | 저장 및 프레임 검토 | `artifacts/verification/experiments/office-hardware-gpu-20270102/office-characters-15s-desktop.webm`, 17.8초 / 1440×1000 / 25 FPS / 무음. fixture 기반 회의실 방문과 책상 복귀 화면이다. |

### 2027-01-02 GPU/가독성 커밋 원격 검증

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 기본 CI | 전체 성공 | SHA `f58a421010fb8276fda139904d6c2eb383414a3a`, [run 53226756225](https://github.com/bangcepslabs/HomePilot/actions/runs/53226756225). Backend와 전체 frontend E2E 포함. |
| Docker/보안 workflow | Gitleaks 때문에 전체 실패 | [run 53226756255](https://github.com/bangcepslabs/HomePilot/actions/runs/53226756255). Docker integration, disposable daemon AuthZ, image Trivy, CycloneDX SBOM, pip-audit는 성공. Gitleaks 전체 history에서 과거 동일 4건 탐지; 새 탐지 없음. 검사 예외는 추가하지 않았다. |
| Full Soak | 진행 중 | backend/Gateway 수정 SHA `5cb9d680b0556febdc2e2e19e815fdb33fb3dcf8`, [run 53224971380](https://github.com/bangcepslabs/HomePilot/actions/runs/53224971380). 이 결과는 frontend GPU 커밋의 soak으로 간주하지 않는다. |
| 원격 SHA | 일치 | `feature/phase-8-deployment` local/remote SHA `f58a421010fb8276fda139904d6c2eb383414a3a`. |


### Docker Collector 부분 snapshot 보완 현황 (2027-01-02)

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 부분 projection 실패 | 로컬 수정 및 단위 검증 완료 | projection 중 하나라도 실패하면 snapshot 전체를 거부한다. `tests/test_docker_collector.py`에서 불완전 결과 미게시를 검증했다. |
| bounded concurrency | 로컬 수정 및 단위 검증 완료 | worker 수를 6으로 제한해 Gateway 8개 요청 slot 중 일부를 남긴다. 실제 30개 부하는 Linux 격리 runner 결과 대기 중이다. |
| 수집 진단값 | 로컬 수정 및 API 계약 테스트 완료 | 전체 count와 refresh duration만 전달한다. 원본 inspect 및 민감 필드는 전달하지 않는다. |
| Docker 통합 | 미완료 | 이전 run [53246262631](https://github.com/bangcepslabs/HomePilot/actions/runs/53246262631)은 30개 중 28개를 `OBSERVED`로 반환해 실패했다. 현재 보완 commit의 결과는 아직 없다. |
| Full Soak | 미완료 | [53236035124](https://github.com/bangcepslabs/HomePilot/actions/runs/53236035124)는 91분 22초 후 실패했고 30개 구간에서 38회 STALE을 기록했다. DB/WAL 및 재시작 보존 종합은 끝나지 않았다. |
| 원격 기본 CI | 이전 SHA 실행 중 | [53246262476](https://github.com/bangcepslabs/HomePilot/actions/runs/53246262476) 대상은 `6e43ea4`; 현재 로컬 수정 SHA를 검증하지 않는다. |

| Docker scale/freshness 최신 결과 | 실제 30개 격리 테스트 통과 | SHA `3793a2a6e2b823d7414c04297314765b071af68d`, [run 53247359177](https://github.com/bangcepslabs/HomePilot/actions/runs/53247359177). 30개 관측 24회, 누락 0, stale 0, refresh 약 10.06–10.07초. workflow는 이후 제거 중 일시적인 list/inspect 경쟁을 테스트 helper가 재시도하지 않아 실패했다. |
| 제거/재생성 전이 | helper 수정 후 재검증 대기 | 운영 Collector의 fail-closed 동작은 유지하며 통합 테스트의 `docker_projection_incomplete` 일시 상태만 retry한다. |

### 2027-01-02 Collector 통합 검증 업데이트

| 항목 | 상태 | 근거 / 제한 |
|---|---|---|
| 최신 기본 CI | 전체 성공 | SHA `e4f87592e5a8fc764f4fcfa1ee7426ec243a6719`, [run 53248175259](https://github.com/bangcepslabs/HomePilot/actions/runs/53248175259). |
| Docker 통합 및 Authorization | job 성공 | [run 53248175270](https://github.com/bangcepslabs/HomePilot/actions/runs/53248175270), 격리 Linux daemon에서 projection, stop/start, collector/gateway 중단 복구, 삭제·재생성 식별자를 검증했다. |
| 5/10/30 컨테이너 성능 | 단기 검증 통과 | API 평균/p95/최대 ms: 5개 6.021/7.621/7.621, 10개 6.458/7.495/9.601, 30개 6.659/7.473/11.621. 전체 90분 Soak 결과가 아니다. |
| 30개 신선도 | 120초 통과 | 24 sample, stale 0, 누락 0, 최대 age 10.067초. Artifact `artifacts/verification/phase8/docker-integration-run-53248175270/docker-integration.json`. |
| Trivy 및 CycloneDX | image-security job 성공 | High/Critical gate 통과; runtime 및 Collector SBOM `artifacts/verification/security/run-53248175270-image/runtime.cdx.json`, `collector.cdx.json`. Trivy DB revision은 로그에서 확인되지 않았다. |
| Gitleaks | 전체 workflow 실패 | redacted report 4개 generic-api-key finding: 과거 test/report와 Phase 2 Trivy evidence commit. 원문 값은 보고서에 복사하지 않았고, 예외 추가 및 history rewrite는 하지 않았다. 실제 credential 여부는 확인 전까지 unresolved로 둔다. |
| Full Soak | 미완료 | 이 SHA에서 workflow가 skip됐다. 앞 90분 run의 실패는 그대로 미완료 증거다. |
| Collector 응답 스키마 검증 | 로컬 회귀 검증 완료 | 배열 응답과 비유한 duration(NaN)을 API에서 `UNAVAILABLE/NOT_CONFIGURED`로 fail-closed 처리한다. 영향 범위 테스트 13 passed; full CI 미실행. |
| 최신 collector/API fail-closed 통합 SHA | 부분 완료 | `6648acc5615011d7c36385a020547f55ab84dc7f`: 기본 CI [53249940782](https://github.com/bangcepslabs/HomePilot/actions/runs/53249940782)와 Linux checks [53249940793](https://github.com/bangcepslabs/HomePilot/actions/runs/53249940793) 전체 성공. Docker integration, AuthZ, image-security 성공; Gitleaks의 4개 historical finding으로 전체 workflow는 실패. |
| Docker 30개 실측 freshness | 통과 | run [53249940798](https://github.com/bangcepslabs/HomePilot/actions/runs/53249940798), 120.163초 / 24 sample / stale 0 / miss 0 / 최대 age 10.049초. 90분 Soak으로 간주하지 않는다. |
| Gitleaks 4개 과거 탐지 분류 | public/test metadata로 확인 | 테스트 `target_key` 식별자 2건, 공식 Python 이미지의 공개 `GPG_KEY` fingerprint 2건. 이전 Phase 4/6 조사와 일치하며 allowlist나 history rewrite 없이 전체 workflow의 실패 상태를 보존한다. |
| 전체 Goal / Full Soak | 미완료 | 90분 soak과 전체 Goal의 남은 제품·운영 검증을 유지한다.
| Collector count/duration/input consistency | 로컬 회귀 검증 완료 | `container_count == len(items)`, item object shape, duration finite/overflow 검증. 표적 pytest 13 passed; 원격 검증은 다음 push에서 실행. |
| Docker Collector → API projection | 응답 field allowlist 보강 | API는 UI에 필요한 제한된 scalar field만 전달하고 임의의 nested inspect/environment payload는 제거한다. 잘못된 허용 field type 및 metric은 fail-closed. targeted pytest 13 passed; 최신 Linux CI 결과 대기 중. | Collector/Gateway 운영 권한 경계와 daemon compromise 위험은 미해결이며 운영 기능은 비활성. |
| Docker 재생성 식별 Linux 검증 | 통과 | SHA `fb0af19b76d72e196fcac1b1c239b72189b4a8a9` Docker integration run [53253381640](https://github.com/bangcepslabs/HomePilot/actions/runs/53253381640)에서 제거 후 재생성 및 논리 ID 유지 성공. 30개 120.157초 freshness: 24 samples, stale 0, 누락 0, 최대 age 10.025초. |
| 최신 workflow 요약 | 부분 통과 | 기본 CI [53253381676](https://github.com/bangcepslabs/HomePilot/actions/runs/53253381676) 전체 성공. Docker daemon integration, AuthZ, Trivy 및 SBOM job 성공하지만 workflow 전체는 Gitleaks 과거 4건으로 실패. Full Soak skip. Linux deployment 이전 SHA [53252355160](https://github.com/bangcepslabs/HomePilot/actions/runs/53252355160) 성공; 이번 스크립트 진단 변경에는 deployment workflow 미실행. |
# 2027-01-02 Worker heartbeat 주기 보정

| 항목 | 상태 | 근거 / 남은 확인 |
|---|---|---|
| 저빈도 worker heartbeat 신선도 | 로컬 구현 및 회귀 검증 완료 | 긴 idle wait에서 30초마다 heartbeat를 갱신하고 90초 stale 기준을 유지한다. heartbeat/API/worker monitor 관련 30개 테스트, 전체 backend pytest 266 passed/4 platform-dependent skipped, Ruff, compileall 통과. 최신 Linux CI 확인 필요. |
| Docker 제거·재생성 통합 | 원인 분석 및 검사 경로 수정, Linux 재검증 대기 | run [53254718580](https://github.com/bangcepslabs/HomePilot/actions/runs/53254718580)에서 30개 refresh가 약 10.08초인 상태에서 매 poll마다 daemon 전체 projection을 다시 계산해 30초 wait가 timeout됐다. 이제 실제 HomePilot API cached projection을 poll하고 최종 daemon container ID와 비교한다. 수정 SHA의 격리 Linux 통합 결과 전까지 미완료다. |
| 전체 Goal | 미완료 | Docker Gateway 운영 권한 경계, 실제 운영 adapter/Ubuntu 검증, 사무실 업무 기반 이동과 완전한 충돌 처리, hardware 30 FPS, 장시간 Full Soak 및 운영 검증이 남아 있다. |

### 운영 자동화 큐 가시성 (2027-01-02)

| 기능 | 상태 | 근거 / 남은 한계 |
|---|---|---|
| 복구·알림·AI 대기열 관리자 요약 | 로컬 구현 및 영향 범위 검증 완료 | 관리자 전용 aggregate API와 설정 화면 추가. 큐별 대기 수와 가장 오래된 요청의 나이를 표시하며 ID, 대상, payload는 노출하지 않는다. 전체 backend pytest 267 passed, 4 skipped. Linux/운영 장기 구동과 실제 외부 연동은 미검증이다. |
| 대기열 기능 회귀 검증 | 로컬 전체 회귀 통과 | 전체 pytest 267 passed/4 Linux 전용 skip, Ruff/compileall, frontend typecheck·ESLint·Vitest 62 passed·production build 통과. 이번 SHA의 원격 CI는 미실행이며 앞선 Docker integration/security workflow 실패와 Gitleaks 이력 finding은 해결 전이다. |
| 알림 retry terminal 상태 집계 | 수정 및 전체 backend 회귀 통과 | Worker와 동일한 `MAX_DELIVERY_ATTEMPTS` 정책을 적용해 영구 종료 FAILED delivery를 pending count에서 제외한다. 회귀 테스트에서 재시도 가능 FAILED 포함, terminal FAILED 제외를 확인했다. 전체 pytest 267 passed/4 Linux·OpenSSL 조건 skip, Ruff/compileall 통과. |
| 저장 layout 혼합 충돌 회귀 | 테스트 보강 완료 | 36개 결정론적 조합에서 1/5/10/30 services, 3/4/5 columns, decoration on/off에 대한 위치 범위, 캐릭터 간 clearance, 가구/식물 obstacle 회피를 검증했다. model 53, 전체 Vitest 63, typecheck, ESLint, production build 통과. polygon 전수 및 실시간 이동 간 충돌은 미검증이다. |

### 2027-01-02 사무실 편집 중 현재 캐릭터 위치 검사

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 편집 중 캐릭터 위치 보존 및 정지 위치 충돌 | 구현 및 로컬 회귀 검증 | 편집 진입 시 현재 렌더 위치를 보존하고 drag·키 입력은 다른 캐릭터의 현재 sprite 위치를 검사한다. 회의실 위치 blocker는 model test로, 두 WORKING fixture 캐릭터 중 하나를 다른 캐릭터 현재 좌석으로 drag하는 차단은 desktop/mobile Playwright 2개로 확인했다. 전체 Vitest 64, typecheck, ESLint, production build 통과; 브라우저 E2E는 fixture 기반이다. |
| 이동 중 캐릭터 경로 충돌 | tick 단위 회피 보강 및 fixture 브라우저 검증 | ambient 방문·상태 전이 복귀가 매 frame 다른 캐릭터의 현재 위치와 24px 간격 경로 표본을 검사한다. endpoint는 안전해도 중간에 blocker를 통과하는 모델 회귀를 확인했다. 두 IDLE 캐릭터가 7초 offset으로 인접 meeting seats에 각각 도착하는 desktop/mobile E2E 및 관련 이동·편집·5/10/30 장면 12개 통과. 저장 layout용 128×108 clearance는 유지하고 이동 중 sprite clearance는 56px다. pixel mask와 전역 동시 경로 최적화는 미검증이다. |
| 전체 Goal | 미완료 | 임의 pixel polygon, 동시에 움직이는 캐릭터 충돌, 업무 기반 방 이동, 새 SHA의 원격 Linux/Docker workflow 및 Full Soak은 남아 있다. |
| 실제 GPU 화면 제목 가독성 | 수정 및 수동 브라우저 확인 | 제어실·회의실·서버실 label에 대비 높은 배지를 적용했다. 30개 서비스 화면은 `artifacts/verification/experiments/office-room-labels-20270102/30-services-day-desktop-final.png`. label 밀집도는 남아 있고 이번 CSS/Canvas 변경의 Playwright 자동 회귀는 미실행이다. |
| 최신 기본 CI | 성공 | SHA `92e8e53675b34c41b954f4a4a7061100f4e2f2cc`, [run 53266530257](https://github.com/bangcepslabs/HomePilot/actions/runs/53266530257) 전체 성공. |
| 최신 Docker 통합·보안 workflow | 실패 | [run 53266530272](https://github.com/bangcepslabs/HomePilot/actions/runs/53266530272). 30-container 수집 구간에서 freshness가 `STALE`이 됐고, Trivy DB `NextUpdate` 만료 및 Gitleaks 전체 이력 8개 탐지로 workflow 전체 실패했다. stale 기준, severity gate와 Gitleaks 검사는 완화하지 않았다. Docker AuthZ 개별 job은 성공했으며 Full Soak은 skip이다. |
| 운영실 자원 freshness 원인 | 미확인 | 30개 대상에서 API cache가 stale로 판정된 것은 확인했으나 기존 실패 Artifact에 freshness age/refresh duration 표본이 없어 refresh 지연 원인은 확정할 수 없다. 다음 실행부터 실패 직전 정제 표본을 보존하도록 harness를 보강했으며 runner 검증은 대기 중이다. |
| Docker freshness instrumented 재검증 | 격리 Linux 통합 성공 | SHA `e779d6081d26c86e113e20251396e792f31a2085`, [run 53267851527](https://github.com/bangcepslabs/HomePilot/actions/runs/53267851527): 5/10/30 API p95 6.784/6.710/5.958ms, 30개 freshness 120.163초·24 samples·stale 0·miss 0·max age 10.041초·refresh 약 10.06초. Collector/Gateway 중단 복구와 stop/start/delete/recreate 검증 성공. 간헐적인 >15초 공백 가능성 및 운영 daemon 권한은 여전히 미검증. |
| 30개 장면 서비스명·상태 가독성 | 부분 보완, 시각 완성 미완료 | 어두운 반투명 배지를 이름과 상태에 적용하고 이동 캐릭터와 배경 위치를 동기화했다. Desktop 1440×1000 및 mobile 390×844 실제 Chromium screenshot: `artifacts/verification/experiments/office-room-labels-20270102/30-services-label-badges-desktop.png`, `30-services-label-badges-mobile.png`. 가로 overflow 없음. 모바일 30개 라벨 읽기 및 desktop 모니터 주변 밀집도는 미해결이다. |
| SHA `80d3f744` 기본 CI | 전체 성공 | [run 53270158743](https://github.com/bangcepslabs/HomePilot/actions/runs/53270158743), backend와 frontend 전체 job 성공. |
| SHA `80d3f744` Docker 통합·보안 | 실패, 안전 기준 유지 | [run 53270158868](https://github.com/bangcepslabs/HomePilot/actions/runs/53270158868). Docker integration은 30개 freshness window에서 1 stale sample(최대 age 19.678초)로 실패. AuthZ 성공. Gitleaks 전체 이력 8건 및 Trivy stale DB freshness도 실패 원인. Full Soak skip. 과거 2개 run의 30개 freshness는 성공했지만 성공 기준은 완화하지 않는다. |
| Collector refresh 실패 진단 | backend 및 Linux 통합 완료 | 실패 총계, 연속 실패 수와 제한 오류 분류를 Collector snapshot/API에 연결했다. 원 예외 메시지는 전달하지 않는다. 전체 pytest 269 passed/4 Windows platform skip, Ruff/compileall 및 [Linux integration run 53273205608](https://github.com/bangcepslabs/HomePilot/actions/runs/53273205608) 통과. |
| Collector 실패 진단 Linux 통합 결과 | 완료, 제한 있는 격리 검증 | [run 53273205608](https://github.com/bangcepslabs/HomePilot/actions/runs/53273205608), artifact `artifacts/verification/phase8/docker-integration-run-53273205608/docker-integration.json`: 단절 중 `TRANSPORT_ERROR`, total 5/consecutive 4, 복구 후 diagnostics reset. 30-container freshness 120.158초, 24 samples, stale/miss 0, max age 10.036초. 운영 daemon 권한 경계는 검증하지 않았다. |
| Collector 오류 진단 UI | 로컬 구현 및 fixture E2E 완료 | Docker 발견 화면에 refresh failure counters 및 제한 분류를 표시한다. Desktop/mobile Playwright 2개, typecheck, ESLint, Vitest 65개, build 통과. Remote CI는 최신 frontend UI 수정 SHA 기준 대기. |
### 예약 백업 이력 상한 회귀 검증 (2027-01-02)

| 항목 | 상태 | 근거 / 남은 검증 |
|---|---|---|
| 종료 이력 30건 상한 | 로컬 격리 lifecycle 통과, Linux 검증 연결 | 30개 terminal row를 준비한 뒤 새 백업 실행을 추가해 private/public history가 최신 30개로 한정되고 공개 필드 allowlist를 유지함을 `bash tests/scheduled_backup_lock.sh`로 확인했다. `bash -n` 통과. Linux deployment workflow의 push/PR path filter에 해당 스크립트를 넣었다. 로컬 ShellCheck/actionlint는 설치되지 않아 새 SHA의 workflow가 최종 확인한다. |
| 전체 Goal | 미완료 | 기존 Collector 진단 CI는 진행 중이다. 전체 이력 Gitleaks와 Trivy DB freshness, 전체 목표 기능 및 90분 Full Soak 등은 여전히 미완료다. |

### 2027-01-02 Collector restart 및 예약 백업 상태 CLI

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| 기본 CI | 전체 성공 | SHA `a817950de0234cbe277b7dbc2ac5df50405eba6c`, [run 53276072762](https://github.com/bangcepslabs/HomePilot/actions/runs/53276072762). Backend/frontend 검증 전체 job 완료. |
| 격리 Docker 통합 | 통합 job 성공 | [run 53276072753](https://github.com/bangcepslabs/HomePilot/actions/runs/53276072753), 5/10/30개 API p95 6.894/6.983/7.171ms, 30개 120.17초 freshness에서 24 samples, stale/miss 0, max age 10.045s. Collector 재시작 후 process, readiness, API source를 모두 확인했다. Metrics 숫자의 원 daemon 값과 동등성은 측정하지 않았다. |
| Docker security workflow 전체 | 실패 | Full-history Gitleaks 기존 finding 8건 및 Trivy DB freshness stale. Scan JSON High/Critical 0 표시는 있으나 DB freshness를 통과하지 않았으므로 최신 보안 성공이 아니다. CycloneDX runtime/Collector SBOM은 생성됐다. |
| 예약 백업 상태 모니터링 CLI | Linux lifecycle 및 로컬 회귀 검증 | 36시간 지난 성공과 2시간 지난 RUNNING을 `STALE`/exit 1로 표시하며 API threshold와 일치한다. Linux deployment run `53277323243` isolated lifecycle, ShellCheck 및 retention 검증이 통과했다. 후속 local 문구 명확화는 `bash tests/scheduled_backup_lock.sh`로 통과했으며 그 문자열 수정 뒤의 Linux run은 아직 없다. |
| Full Soak / 전체 Goal | 미완료 | Full Soak은 skip됐다. 운영 권한 경계, 제품 잔여 기능 및 장기 검증도 완료되지 않았다. |

### 2027-01-02 최신 예약 백업 CLI workflow 상태

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| SHA `4ef589b5a846b21ad058f4187e07cae31299e1bb` 기본 CI | 전체 성공 | [run 53278493959](https://github.com/bangcepslabs/HomePilot/actions/runs/53278493959). Backend pytest, Ruff, compileall, runtime/dev pip-audit, Compose, runtime image scan, frontend audit/typecheck/ESLint/Vitest/build/Playwright/offline E2E 전체 job이 성공했다. |
| 같은 SHA Linux deployment checks | 전체 성공 | [run 53278493876](https://github.com/bangcepslabs/HomePilot/actions/runs/53278493876). Linux ShellCheck 및 배포·격리 lifecycle 검증이 성공했다. |
| 같은 SHA Docker integration/security | workflow 실패, 개별 Docker 통합/AuthZ 성공 | [run 53278493895](https://github.com/bangcepslabs/HomePilot/actions/runs/53278493895). Docker 통합과 disposable AuthZ daemon job은 성공했다. 전체 이력 Gitleaks의 기존 8개 탐지와 Trivy DB freshness 실패로 전체 workflow는 실패했고 Full Soak은 skip됐다. 검사 예외는 추가하지 않았다. |
| 전체 Goal | 미완료 | 운영 Docker 권한 경계, Ubuntu/실제 외부 연동, 사무실 공간 상호작용 및 전체 충돌 검증, 안정적 30FPS와 최신 구성 Full Soak이 남아 있다. |

### Trivy DB stale 대응 시도 (2027-01-02)

| 항목 | 상태 | 근거 / 한계 |
|---|---|---|
| Trivy vulnerability DB source | 검증 실패, freshness 미해결 | SHA `05686a16e95348d0300c551125caa2776856f894`, Docker workflow [run 53280803993](https://github.com/bangcepslabs/HomePilot/actions/runs/53280803993)에서 공식 지원 Aqua 공개 ECR mirror를 사용했지만, GHCR에서 받은 것과 같은 DB SHA-256 및 stale `UpdatedAt`/`NextUpdate`를 확인했다. Metadata gate가 실패했으며 High/Critical 0 표시는 최신 DB 검증 성공이 아니다. severity/exit criteria는 변경하지 않았다. |
| SHA `05686a1` 기본 CI | 전체 성공 | [run 53280803994](https://github.com/bangcepslabs/HomePilot/actions/runs/53280803994). Backend 및 frontend 전체 테스트와 audit/build/E2E job이 성공했다. |
| SHA `05686a1` Docker 통합·보안 | 전체 실패, 통합 검증 성공 | [run 53280803993](https://github.com/bangcepslabs/HomePilot/actions/runs/53280803993): Docker integration 및 disposable AuthZ job 성공, Gitleaks full-history 기존 8개 탐지와 stale Trivy DB gate 실패, SBOM 생성, Full Soak skip. 최신 fresh-DB 보안 통과로 보지 않는다. |

### 2027-01-02 Collector 재시작 복구 실패 증거 및 후속 계측

| 항목 | 상태 | 근거 / 남은 검증 |
|---|---|---|
| 5/10/30 Docker 단기 관측 및 freshness | freshness 통과 | Docker integration run [53274926483](https://github.com/bangcepslabs/HomePilot/actions/runs/53274926483), SHA `8a49b7a250698e74f68f9006e2a6221c7604f2b1`: 5/10/30 API p95 6.487/5.318/8.135ms, 30개 window 120.158초·24 samples·stale/miss 0·max age 10.058초. |
| Collector stop/restart 복구 | 실패, 원인 미확정 | freshness 이후 Collector restart 대기에서 30초 timeout. 그 시점의 process/readiness/projection 증거가 없어 단순 환경 문제로 분류하지 않는다. 다음 verifier 변경은 실패 시 이 제한된 상태를 수집하며 timeout이나 통과 조건을 완화하지 않는다. |
| Gitleaks 전체 이력 | workflow 실패, 기존 finding 8건 | redacted run artifact는 6개 Python image 공개 GPG metadata 사본과 2개 기존 test/report 식별자 문맥을 가리킨다. 새로운 실제 credential을 입증하는 finding은 현재 확보 증거에서 확인되지 않았지만 job은 실패로 유지한다. |
| Trivy / SBOM | scan 0건 표시, freshness 실패 / SBOM 생성 | raw runtime 및 Collector JSON은 각각 High 0/Critical 0을 표시했으나 DB UpdatedAt 2026-12-31, NextUpdate 2027-01-01, 검사 시각 2027-01-02로 stale다. 두 CycloneDX SBOM은 각각 979 components로 생성됐다. |
| 후속 verifier 계측 | 로컬 변경, 최신 Linux 검증 대기 | Collector restart timeout 때 process alive/exit, `/ready`, sanitized projection 및 API state를 저장한다. 관련 Python script Ruff/compileall 통과. |

### 2027-01-02 intermittent Docker freshness failure 계측 보강

| 항목 | 상태 | 근거 / 남은 검증 |
|---|---|---|
| 최신 30-container freshness run | 실제 검증 실패 | [run 53282005458](https://github.com/bangcepslabs/HomePilot/actions/runs/53282005458), SHA `7d62af2ebfd13944a331b5da8cb7da8e323895c4`: 21번째 표본이 age 19.778초로 `STALE`, 후보 30, API 5.698ms, refresh duration 약 10.07초. Gate는 완화하지 않았다. |
| 실패 원인 진단 계측 | 로컬 harness 수정 및 표적 테스트 통과, Linux runner 미검증 | 다음 run부터 표본마다 bounded refresh failure totals, consecutive count, fixed error category를 저장한다. 13개 Collector pytest, Ruff, compileall 통과. 원 예외/daemon 응답은 저장하지 않는다. |
| SHA `7d62af2` 기본 CI | 부분 성공, workflow 미완료 당시 확인 | Backend job 성공. Frontend E2E 진행 중이었다. 최종 workflow conclusion 확인 필요. |
| SHA `7d62af2` Docker integration/security | 전체 실패 | Docker freshness assertion, Gitleaks full-history 기존 8 finding, stale Trivy DB freshness. Disposable AuthZ job 성공; Full Soak skip. 최신 DB 기준 High/Critical 0으로 처리하지 않는다. |
| 전체 Goal | 미완료 | Collector 간헐적 freshness failure 원인, Gitleaks full-history, Trivy DB freshness, 제품 잔여 항목 및 최종 Full Soak이 남아 있다. |

### 2027-01-02 Docker freshness 재검증 및 frontend dependency audit 수정

| 항목 | 상태 | 근거 / 남은 검증 |
|---|---|---|
| SHA `207b6b9` 기본 CI | 전체 성공 | [run 53282989789](https://github.com/bangcepslabs/HomePilot/actions/runs/53282989789): Backend 272 passed/1 Linux-only skip, frontend Vitest 65, Playwright 61 passed/3 conditional skip, offline 2 passed, typecheck/ESLint/build/audit 통과. npm audit threshold HIGH 통과 당시 moderate 2건이 발견되어 별도 후속 lockfile fix가 필요하다. |
| SHA `207b6b9` Docker integration | 통합 및 AuthZ job 성공, workflow 전체 실패 | [run 53282989791](https://github.com/bangcepslabs/HomePilot/actions/runs/53282989791): freshness 120.150초, 24 samples, stale/miss 0, max age 10.059초; 5/10/30 p95 6.543/6.654/8.452ms; refresh failure counters 0. Gateway/Collector 복구와 상태 전이 통과. Full workflow는 Gitleaks 8 findings 및 stale Trivy DB로 실패, Full Soak skip. |
| intermittent `STALE` 근본 원인 | 미확정 | 앞선 SHA에서 19.778초 age가 관측됐고 이번 계측 run에서는 재현되지 않았다. 최신 표본은 실패 카운터 0이지만 과거 표본에는 이 진단이 없어 원인을 소급할 수 없다. 성공 기준/worker concurrency를 바꾸지 않는다. |
| frontend moderate transitive advisories | 로컬 lockfile 보완, 같은 SHA CI 대기 | ESLint 하위 `minimatch` 11.0.20→11.0.33 및 `@isaacs/nonrecursive-glob-match` 1.1.9→1.1.15. `npm ci`, `npm audit` 0 vulnerabilities, typecheck, ESLint, Vitest 65, build 성공. 상위 dependency major 변경 없음. |
| 전체 Goal | 미완료 | lockfile fix 원격 CI, full-history Gitleaks, fresh Trivy DB, 제품 잔여 항목 및 최종 Full Soak이 남아 있다. |


### 2027-01-02 프론트엔드 의존성 보안 수정 SHA 결과

| 항목 | 상태 | 근거 / 남은 검증 |
|---|---|---|
| SHA `d21a24985c02dd4a13ca941f4a98f0d515a58f0f` 기본 CI | 전체 성공 | [run 53284367605](https://github.com/bangcepslabs/HomePilot/actions/runs/53284367605): Backend 272 passed/1 skip, Ruff, compileall, runtime/dev pip-audit, Compose, runtime image scan; frontend npm audit 0 vulnerabilities, typecheck, ESLint, Vitest 65, production build, Playwright 61 passed/3 conditional skip, offline E2E 2 passed. |
| 같은 SHA Docker integration/security | 통합/AuthZ 성공, workflow 전체 실패 | [run 53284367638](https://github.com/bangcepslabs/HomePilot/actions/runs/53284367638): 30개 freshness 120.157초·24 samples·stale 0·max age 10.062초·refresh failure 0. 5/10/30 API p95 21.009/6.682/6.995ms. Gitleaks 기존 8 findings와 Trivy stale DB gate로 전체 실패, SBOM 생성, Full Soak skip. |
| 전체 Goal | 미완료 | Docker intermittent freshness 원인, Gitleaks full-history 및 fresh Trivy DB, 제품 완료 매트릭스 잔여 항목, 최종 Linux 검증과 90분 Full Soak이 남아 있다. |


| Docker refresh attempt 진단 | 구현·로컬 회귀 검증 완료, Linux 실제 연동 재검증 필요 | Collector와 API에 진행 상태 및 현재/직전 시도 duration을 추가하고 CI freshness sample로 보존한다. 과거 intermittent STALE 원인은 아직 미확인이다. |

| 현재 Docker daemon 통합 및 freshness | Linux 격리 통합 통과, 운영 미검증 | 최신 run `53286682761`에서 Docker integration job 통과. 30서비스 freshness 120.168초/24표본, stale·누락 0, max age 10.052초, refresh 실패 0, duration 약 10.06–10.07초. Gitleaks full-history 및 stale Trivy DB 때문에 workflow 전체는 실패했고 Full Soak은 skip. |
| 사무실 30서비스 이동 충돌 hot path | 무할당 검사 적용, SwiftShader 비교 측정 | renderer CPU 평균 8.05%→6.51%, frame mean 34.03ms 전후 동일. 5/10/30 benchmark와 desktop screenshot은 `artifacts/verification/experiments/office-allocation-optimizer-20270102/`; 실제 GPU 비교는 별도이며 미완료. |
| 최신 Linux 배포 사전 검증 | 통과 | run `53286682781` 전체 성공. Isolated deployment lifecycle, demo egress 제한, deployment scripts 및 실제 FastAPI browser integration job 통과. 운영 서버 배포는 수행하지 않음. |

### 2027-01-02 캐릭터 atlas 픽셀 스타일 통일

| 항목 | 결과 | 증거 / 한계 |
|---|---|---|
| 24종 custom 캐릭터 sprite | 로컬 구현·브라우저 검증 | 신규 idle/working A·B/walking A·B 6×4 transparent atlas를 기본 24종에 연결. working B는 같은 키보드 자세에서 손 위치만 달라지는 프레임으로 보정했다. 기존 6종은 유지. desktop/mobile 30서비스 screenshot: `artifacts/verification/experiments/office-pixel-atlas-20270102/30-services-desktop.png`, `30-services-mobile.png`. |
| 프론트엔드 회귀 | 통과 | TypeScript, ESLint, Vitest 66, production build 및 desktop/mobile Playwright 8 passed. 신규 atlas 전체 약 5.9 MB이며 초기 페이지 bundle이 아닌 lazy-loaded OfficeCanvas 자산이다. |
| 동일 조건 SwiftShader 성능 | 경계 통과, 개선 입증 불충분 | desktop FPS 5/10/30=30/30/30, 30개 renderer CPU 평균 7.36%; mobile FPS 30/30/30. 기존 baseline은 일부 시나리오에서 28.8 FPS. GPU 실사용·저사양 기기 성능은 미측정이고 이 표본으로 안정 30FPS를 확정하지 않는다. |
| 원격 검증 SHA `9b96ea9a1fcf3ac4de991748337cd86c64ec7d20` | 기본 CI 성공, Docker workflow 실패 | 기본 CI [53288327485](https://github.com/bangcepslabs/HomePilot/actions/runs/53288327485) 성공. Docker [53288327502](https://github.com/bangcepslabs/HomePilot/actions/runs/53288327502): integration/AuthZ 성공, Gitleaks 및 Trivy DB freshness 실패, Full Soak skip. |
| 전체 Goal | 미완료 | 애니메이션 다양성, 동시 이동·실제 배치 전수, 실제 GPU 및 운영 권한 경계, 최신 Trivy DB, 전체 이력 Gitleaks, 90분 Full Soak은 남아 있다. |
