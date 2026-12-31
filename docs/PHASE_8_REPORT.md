# Phase 8 종합 보고

## 단계와 범위

Phase 8은 회사 개발 환경에서 배포 준비와 제품 구현을 진행하고, 실제 Ubuntu 환경에 대한 검증은 별도 승인 단계로 남긴다.

| 하위 단계 | 범위 | 상태 |
| --- | --- | --- |
| 8-A | 배포 Compose, 환경 템플릿, preflight/deploy/update/backup/restore/rollback/status/diagnose 스크립트 | 로컬 구현 및 일부 격리 검증 완료. GitHub-hosted Linux lifecycle 검증 대기 |
| 8-B | Host Agent, 보안 설정, Docker/Executor 권한 경계 | 코드와 통합 테스트가 있으나 Ubuntu/systemd/HTTPS 및 daemon 권한 운영 검증 미완료 |
| 8-C | 외부 서비스 adapter, secret-file 처리, durable replay 기반 | 개발/격리 검증 범위. 실제 외부 계정 및 서비스 연동 미검증 |
| 8-UI | 제품 화면, 가상 사무실, 사용자 설정과 독립 데모 | 로컬 검증 결과는 [Phase 8 UI 보고서](PHASE_8_UI_REPORT.md) 참조 |
| 8-Integration Demo | 실제 FastAPI/격리 SQLite와 브라우저 recovery 흐름 | 공통 Windows/Linux harness와 GitHub Linux job 구현. 새 workflow 실행 증거 대기 |
| 8-D | Linux 배포 사전 검증 및 90분 장기 검증 | 시작 전 또는 결과 미확인 상태. 완료로 표시하지 않음 |
| 8-E~8-G | Ubuntu 배포, 운영 서비스 연결, 운영 안정성 | 수행하지 않음. 별도 승인 필요 |

## 운영 준비 코드의 안전 경계

- 운영 Compose는 HomePilot 전용 리소스를 사용하고 기본 host binding을 loopback에 둔다.
- 관리자 초기 비밀은 bootstrap 절차를 사용한다. 예제 환경 파일에는 실제 비밀이나 운영 주소가 없다.
- 운영 기본값은 외부 AI, 알림, Docker Collector, Executor와 자동 복구를 비활성화한다.
- API 컨테이너에는 Docker socket을 연결하지 않는다. Host Agent 및 Executor의 운영 권한은 daemon/systemd 운영 검증 전까지 승인된 경계로 간주하지 않는다.
- SQLite backup은 실행 중 DB의 WAL 일관성을 고려하는 전용 절차를 사용한다. restore는 기존 운영 DB를 자동 덮어쓰지 않는다.
- 업데이트/rollback은 격리 lifecycle 검증이 필요하며 schema 호환성은 임의로 보장하지 않는다.

## 검증 상태 요약

Phase 8-A/B/C 상세는 각 하위 보고서를 참조한다. 지금까지 확인된 범위에는 backend/frontend 테스트, Ruff, compileall, 로컬 Compose parse, 그리고 격리된 UI demo가 포함된다. Windows 호스트 환경에서 실제 Ubuntu 운영 검증은 하지 않았다.

Phase 8 UI 작업에서 backend 170개 테스트와 frontend Vitest 10개가 통과했다. 기존 Playwright 실행은 24개 통과와 계정이 없어 실행할 수 없던 실제 서비스 통합 2개 건너뜀이다. UI bundle/렌더링과 시연 증거의 세부사항은 `docs/PHASE_8_UI_REPORT.md`에 있다.

Phase 8 통합 데모는 기존 recovery browser harness를 재사용해 manual, automatic, circuit 시나리오에서 실제 FastAPI/SQLite, loopback health/recovery fixture와 TEST executor를 사용한다. 임시 관리자 secret은 실행 중 생성하며 결과 파일에 포함하지 않는다. API/frontend port와 evidence 경로는 workflow 환경 변수로 설정할 수 있다. Linux job 결과는 아직 확보하지 않았다. [통합 데모 안내](INTEGRATION_DEMO.md)를 참조한다.

최초 Linux workflow에서 manual 브라우저 E2E가 실제 API 흐름으로 통과했지만, 다음 시나리오가 곧바로 같은 TCP port를 재사용해 `Address already in use`로 실패했다. 시나리오별 loopback port를 분리했다. ShellCheck는 `deployment_lifecycle.sh`의 `BASH_SOURCE` 배열 인덱싱과 source 탐색 경로를 지적해 검사 기준을 낮추지 않고 수정했다. 수정 commit의 재실행 결과 전까지 이 workflow는 미통과 상태다.

최초 격리 배포 lifecycle은 120초 동안 ready가 되지 않았다. 후속 artifact에서 Pydantic Settings가 운영 템플릿의 CSV `HOMEPILOT_ALLOWED_HOSTS` 및 빈 `HOMEPILOT_TRUSTED_PROXY_IPS`를 JSON으로 decode하다 실패한 것을 확인했다. 템플릿 두 값을 JSON array로 바꿨고 설정 로딩을 격리 Python 컨테이너에서 확인했다. 같은 run은 변경 전 값이므로 수정된 설정의 Linux startup 검증은 새 SHA의 workflow에서 확인해야 한다. timeout 증가는 적용하지 않았다.

Linux integration workflow에서 API server port를 바꿨지만 Vite proxy target은 8094로 고정되어 로그인 연결을 거부했다. Vite proxy가 `HOMEPILOT_API_PROXY_TARGET`을 사용하도록 바꾸고 test harness가 해당 변수를 전달하게 했다. run별 evidence 디렉터리도 나누어 이전 artifact가 섞이지 않도록 했다.

로컬 Gitleaks/Trivy binary가 없어 Phase 8 UI 변경 기준 전체 이력 검사, 이미지별 High/Critical 결과 및 SBOM 갱신은 확인하지 못했다. 기존 커밋의 검사 결과를 이번 변경의 새 검사 결과로 대신하지 않는다. GitHub Actions 새 결과를 확인하지 않았으므로 CI 통과를 주장하지 않는다.

## 남은 운영 검증

- 승인된 Linux runner에서 ShellCheck, 전체 Compose profile, 배포 lifecycle 및 보안 검사 수행
- Ubuntu 26.04.1 실제 버전/architecture/자원/8094 포트와 기존 운영 서비스 리소스 read-only preflight
- TLS reverse proxy, 관리자 인증, systemd Host Agent, 파일 권한 및 재부팅 후 상태 확인
- Docker Collector의 daemon 권한 경계와 실제 Docker Authorization Plugin/제한 proxy 검증
- 백업 복원, 업데이트/rollback, migration 호환성, 재시작 안정성 검증
- 실제 운영 서비스 Adapter/알림/AI는 각각 별도 승인 후 안전한 단계로 연동
- 실제 GPU, 모바일 PWA 실기기, 30개 이상 및 장시간 렌더링 자원 측정

운영 서버 접속, 배포, 공개 설정, 운영 daemon 제어는 이 작업에서 하지 않았다.

## 2026-12-29 Linux runner 검증 갱신

검증 대상 `feature/phase-8-deployment` 커밋: `fc418e86683cc6d34ba38062f2fcbabf344552c9` (로컬/원격 SHA 일치).

| Workflow | 결과 | 실행 |
| --- | --- | --- |
| 기본 CI | 성공 | [52538688189](https://github.com/bangcepslabs/HomePilot/actions/runs/52538688189) |
| Docker 통합 및 보안 | 성공 | [52538688217](https://github.com/bangcepslabs/HomePilot/actions/runs/52538688217) |
| Linux 배포 검증 | 성공 | [52538688435](https://github.com/bangcepslabs/HomePilot/actions/runs/52538688435) |

### 확보한 증거

- backend pytest/Ruff와 Docker Compose 전체 profile 검증 성공.
- runtime 및 Collector 이미지 빌드, Trivy OS/library 검사, CycloneDX SBOM 생성 성공. Trivy는 `HIGH,CRITICAL` severity와 `exit-code=1`로 수행했으며 두 검사 job이 성공했다.
- runtime/dev pip-audit 및 Gitleaks 8.30.1 workflow 검사 성공. Gitleaks 결과는 CI checkout 범위이며 전체 Git 이력 검사를 의미하지 않는다.
- 격리 Docker daemon 검사에서 컨테이너/Health/CPU/메모리/네트워크/Block I/O/restart projection, 상태 전이, 복구, 민감정보 projection과 차단 테스트가 성공했다. 5/10/30개 단기 관측의 API 평균은 각각 5.855/6.129/6.337ms, p95는 6.557/6.542/6.950ms였으며 이는 장시간 soak 결과가 아니다.
- 격리 Linux deployment lifecycle에서 preflight, deploy, readiness, SQLite online backup과 integrity 확인, 별도 파일 restore, disposable copy migration 확인, update, image rollback, status 및 diagnose가 통과했다. 테스트 전용 Compose project/volume만 workflow가 정리했다.
- 실제 FastAPI/SQLite를 연결한 브라우저 manual/automatic/circuit 시나리오가 성공했고 민감정보 없는 JSON/PNG 증거를 workflow artifact로 보존했다.

### 검증 오류와 수정 원인

초기 Linux 실행에서 조건식 ShellCheck 정보 항목, browser scenario port 재사용, Vite proxy target 고정, Pydantic 환경변수 array 형식, restore bind mount의 UID/0600 접근 문제, preflight의 설정 포트 판별 순서가 확인되어 각각 수정했다. 최종 workflow에서 ShellCheck와 통합 lifecycle이 성공했다. 테스트 기준이나 보안 조건은 낮추지 않았다.

### 남은 검증

- 90분 Full Soak은 실행하지 않았다. `workflow_dispatch` 전용 job은 일반 push에서 skip되며, 이 결과를 장시간 안정성 증거로 취급하지 않는다.
- Ubuntu 26.04.1 실서버 사양 및 기존 서비스 충돌은 실제 서버 접속 없이 미검증으로 남는다.
- HTTPS/reverse proxy, systemd Host Agent, Docker daemon 권한 경계, 운영 Executor, 실제 외부 서비스 및 알림/AI 연결, 운영 환경 장기 안정성은 미검증이다.
- Phase 8-A의 회사 PC/Linux runner 배포 준비 및 격리 lifecycle 검증은 완료됐으나 Phase 8 전체 또는 운영 배포 완료로 간주하지 않는다. Phase 8-B 이후 작업은 별도 승인 범위에 따른다.

## 2026-12-30 전체 Goal 연속 작업

### 데모 egress 설정

`deploy/compose.demo.yaml`의 전용 `demo-bridge`에 `internal: true`를 설정했다. Linux deployment workflow는 Compose JSON에서 internal network, `127.0.0.1` publish IP, 외부 알림 비활성, Codex 비활성 및 Executor 비활성을 확인한다. 로컬 Compose 구성 검사는 통과했다. 당시 실행 중이던 `homepilot-ui-demo-app-1` 및 network는 재생성하지 않았다. 그 network는 읽기 전용 inspect에서 `Internal=false`였으므로 새 설정은 향후 격리 Compose 실행 때 적용된다. 현재 컨테이너의 egress 제한은 미적용 상태다.

### 가상 사무실 캐릭터와 렌더링

- 새 로컬 atlas `frontend/src/assets/office-characters-v1.png`에는 6개 외형, 대기·작업·주의 3개 포즈가 있다. 실제 service character state에 맞춰 포즈를 바꾸고 외형 설정을 atlas identity에 연결했다. 비활성 서비스는 기존 정책대로 빈자리로 남는다.
- 방 배경과 각 책상 정적 그래픽은 texture cache를 사용한다. React/TypeScript lint/typecheck/Vitest/build 모두 통과했고 browser smoke에서 30개 MOCK 서비스의 canvas readiness 및 console/page error 0건을 확인했다.
- 측정 조건: headless Chromium SwiftShader, viewport 1440×1000, DPR 1, ticker cap 30, scenario별 2초 warm-up과 8초 샘플. 결과: 5개 frame mean 34.02ms, 10개 34.03ms, 30개 35.03ms. 10개 ticker FPS 평균은 28.75이며 5/30개 ticker 숫자는 반올림 상태를 포함한다. software renderer 결과만 확인했으며 실제 GPU, 브라우저 프로세스 CPU/RAM, JS heap은 미측정이다. 과거 20 FPS 기록은 동일한 측정 프로토콜이 아니므로 전후 개선율로 주장하지 않는다.
- 화면 증거는 로컬 ignored 경로 `artifacts/verification/autonomous/office-v2/`에 저장했다. 30개 상태 화면과 모바일 폭에서 가로 overflow는 발견하지 않았고 긴 세로 화면은 유지된다. atlas는 OfficeCanvas lazy chunk 경로에만 연결된다.
- 최신 local build: entry JS 373.66 kB (gzip 114.06 kB), OfficeCanvas JS 318.37 kB (gzip 100.35 kB), atlas PNG 1,270.91 kB. 이미지 크기와 기존 Phase 3 대비 증가량은 계산 기준이 달라 직접 비교하지 않았다.

이 변경 커밋의 workflow 결과는 push 후 확인한다. Full Soak, Trivy/Gitleaks 전체 이력 검사는 실행하지 않았다.

### CI 첫 실행에서 확인된 테스트 결함

커밋 `604e7632bce22b92aaafc53159ae7a402861a54d`의 Linux run `52649340115`에서 demo Compose image build 및 container health 대기는 성공했고, Compose isolation assertion도 통과했다. 다만 runner host에서 `127.0.0.1:8095`를 호출하는 egress-test harness 단계가 실패했다. 이 결과는 외부 egress 허용 여부를 증명하지 않는다. 테스트는 container 내부 `/ready` 확인과 public IP TCP connect 차단 확인으로 수정했으며, publish IP는 Compose config assertion으로 검사한다. 수정본의 workflow 전체 결과를 별도 확인한다.

## 2026-12-30 Egress 및 제품 시각 보완

- Linux run `52649746744`의 `demo-network-egress` job은 isolated demo container readiness와 외부 TCP 차단을 확인했다 (`connect_ex=101`). 기존 Windows `homepilot-ui-demo` project는 건드리지 않았다.
- 같은 tested SHA `0df74dfcb018a9e943558ccdfe6d97f6c0dafe6c`의 기본 CI, Docker 통합/보안, Linux workflow가 모두 성공했다. Full Soak은 skip 상태다. 이 검증은 다음 시각 asset 추가 전 SHA 기준이다.
- v2 화면은 캐릭터 6종 atlas에 낮/밤 원본 사무실 panorama를 추가한다. 화면 PNG는 로컬 ignored `artifacts/verification/autonomous/office-v2/`에 저장한다.
- scene raster asset 합계는 약 5.2 MB이다. 초기 entry에는 분리되어 있으나 virtual office route에서 다운로드 비용이 크다. JS cache 변경만으로 GPU·브라우저 총 자원 향상을 입증한 것은 아니다.


## Phase 9 ??? ?? ?? (2026-12-30)

SQLite online backup? ????? ?? systemd timer ???? dry-run ?? ?? ?? ???? ????. Unit? ?? ??? ???? ?? Ubuntu?? systemd, Docker ?? ? ?? ??? ???? ???. ? ??? Linux workflow ?? ??? commit? CI?? ????.

- ???? ?? ??? ?? `update-candidate.sh`? ????. Registry manifest read? ?? ??/??? ???? ???. digest ?? ? ?? ?? ???? ????.


## 2026-12-30 ?? ?? ? ??? ??

- ?? ??? scene image ?? commit `d68412d86352e60990f74a363f425d3c180281df`?? ?? CI `52651311327`, Docker integration/security `52651311310`, Linux deployment `52651311265`? ?? ????. Linux egress ??? ?? demo network?? ?? TCP ?? ??? ????.
- Phase 9 ?? ?? commit `5b5012296b5b19c68453663144c0f10a8598ad0d`? ? Linux run `52651956410`? ? shell ??? Git mode `100644`?? `Permission denied`? ????. `daccc35b2575fa4cd56f4117ba2f6385ee34327f`?? ?? ? shell script? executable mode? `100755`? ???? Linux deployment `52652410387` ? ?? CI `52652410428`? ????. ?? SHA? Docker integration/security `52652410401`? ?? ????.
- ???? ?? helper? ???? ??? ?? ?? SHA `24df09fd2954ad2862278461b1d65e6ce935d857`?? ?? CI `52652694062`, Docker integration/security `52652693998`, Linux deployment `52652694160`? ?? ????. Linux deployment job?? ShellCheck, ?? ?? ?? ???, immutable update-candidate no-change ??, egress, lifecycle ? ?? API browser demo? ????.
- ?? SHA? workflow checkout ?? Gitleaks, runtime/dev pip-audit, runtime/Collector Trivy OS ? library scan, CycloneDX SBOM ??, Docker daemon ?? ???? ????. Trivy DB revision? ???? ?? ???? ???. Gitleaks? checkout ?? ???? ?? Git ?? ??? ???.
- push event??? `full-soak-once`? skip??. Phase 2-1 90? soak?? ? ??? soak? ??? ??? ?? ???.
- ?? ?? timer? template? ???? ?? Ubuntu? ????? ????? ???. systemd/Docker ??, ??? ? timer, ?? ?? ?? ?????? Ubuntu ?? ? ?? ???? ???. root service? Docker daemon ??? ?? ???? ???? ???.
- ?? ??? ????. ?? ?? Docker ?? ??, Executor transport ? OS AI sandbox, Ubuntu ?? ??, ?? ??? ?? ??/?? ????, browser CPU/RAM/heap ? ?? GPU ??? ???.

- `database-maintenance.sh`? ?? ?? DB/WAL/page/free-list ??? PASSIVE-only checkpoint? ????. ?? TRUNCATE/VACUUM? ??. Linux runner ??? ?? ? ??? ????.


## 2026-12-30 Phase 9 ?? ?? ?? ??

- ?? SHA `25d549b8e6089106836f04b24cb77bb5f11a7be8`?? ?? CI `52654213095`, Linux deployment `52654213097`, Docker integration/security `52654213196`? ?? ????.
- ?? CI? backend pytest/Ruff/compileall ? pip-audit, frontend typecheck/ESLint/Vitest/Playwright/npm audit/build? runtime ??? ??? ??? ????. Docker workflow? Gitleaks checkout scan, runtime/dev pip-audit, runtime/Collector Trivy OS/library scan, CycloneDX SBOM ? daemon ??? ????. Trivy DB revision? ?? ?? ??? ??? ???? ???.
- Linux job?? backup retention, update-candidate ? DB maintenance ??? ????. systemd timer template? static source?? ????? ?? Ubuntu systemd unit ???timer activation? ???? ???.
- `full-soak-once`? push-triggered workflow?? skip??. ??? ??/?? ?? ?? ??? ?? ??? ???.
- ?? local HEAD? `origin/feature/phase-8-deployment`? push ?? ????, ?? ??? clean??.
- ??: Ubuntu ?? ??, ?? ???/credentials ??, Docker daemon ?? ??, Executor transport/OS AI sandbox, ?? ??? ?????? ??, ? GPU ? browser CPU/RAM/heap ??, ?? Git ?? Gitleaks, Trivy DB revision, 90? Full Soak.
## 2026-12-30 AI Runner OS sandbox 증거 보완

- 최종 코드 SHA `256f875bd67edeab0c91d110b23d1735deb012da`에서 기본 CI `52727650491`, Linux deployment `52727650508`, Docker 통합·보안 `52727650526`가 각각 전체 성공했다.
- Linux deployment job은 bubblewrap의 explicit user namespace 및 nested user namespace 차단을 확인하고 host 파일 읽기·쓰기, host loopback 접근, runtime filesystem readonly, private `/tmp`, capability 0을 probe했다. Windows 로컬에서는 이 Linux-only 테스트 1개가 skip되고 나머지 2개가 통과했다.
- Docker/security run에서 checkout Gitleaks, runtime/dev pip-audit, runtime·Collector Trivy, CycloneDX SBOM 및 격리 daemon 통합이 완료됐다. Full Soak은 실행하지 않았다. Trivy DB revision 및 전체 Git 이력 Gitleaks는 미확인이다.
- 실제 Codex provider, 운영 credentials, production container sandbox는 호출·활성화하지 않았다. 이 결과는 Linux CI runner에서의 OS sandbox 경계 확인이며 운영 활성화 승인이 아니다.

## 격리 복원 및 마이그레이션 검증

`restore-verify.sh`는 백업 디렉터리의 최신 형식 적합 파일을 별도 임시 사본으로 만들고, digest 고정 HomePilot 이미지에서 SQLite 무결성 확인과 Alembic head 적용 및 사후 무결성 확인을 수행합니다. 검증 컨테이너는 네트워크가 없고 읽기 전용 root filesystem, capability 제거, 임시 디렉터리 소유 UID/GID, 자원 제한을 사용합니다. GitHub runner에서는 비루트로 동작하며, systemd service는 Docker daemon 접근 때문에 root로 실행되고 컨테이너 capability는 모두 제거됩니다. 운영 DB 볼륨과 앱 컨테이너에는 복원 사본을 연결하지 않습니다. 임시 디렉터리는 해당 실행이 생성한 고유 경로만 종료 시 제거합니다.

결과는 `/opt/HomePilot/automation-status/restore-verification.json`에 최소 상태·UTC 시각·백업 크기·허용된 오류 코드만 원자 저장합니다. API는 이 파일을 관리자 전용 백업 상태 응답의 별도 `restore_verification` projection으로 읽습니다. 오래된 성공은 14일 후 `STALE`로 표시합니다. 파일명, 경로, digest, DB 내용 및 컨테이너 오류 본문은 projection에 포함하지 않습니다.

`deploy/systemd/homepilot-restore-verify.service` 및 `.timer`는 주간 실행 템플릿입니다. 이 저장소 작업은 Ubuntu에 unit을 복사하거나 timer를 활성화하지 않습니다. Service가 Docker daemon에 요청하는 권한은 daemon 수준에서 제한되지 않으므로 격리 컨테이너 옵션을 권한 경계 완료로 간주하지 않습니다. 운영 적용은 Docker Authorization Plugin 또는 동등한 daemon 수준 경계 검증 전까지 보류합니다.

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
## 2026-12-30 후속 검증 기록

- 복원 검증 lifecycle: Linux Deployment Checks `52745686234` (SHA `34aa6315346ec73f69e1d83c7261291d596c60dc`) 전체 성공. 격리 DB integrity/migration 검증이 통과했고 Ubuntu timer 설치/활성화는 하지 않았다.
- 같은 SHA의 기본 CI `52745685699`, Docker integration/security `52745686109` 전체 성공. Docker 통합 negative/recovery 검사, checkout Gitleaks, pip-audit runtime/dev, runtime 및 Collector Trivy, CycloneDX SBOM을 포함한다. push workflow의 Full Soak job은 skip 상태로 남았다.
- Worker 이력 UI는 최근 24시간 표본을 30분 단위로 시각화하고 미수집 구간을 빈 칸으로 나타낸다. frontend Vitest 16, typecheck, ESLint, production build 및 fixture 기반 데스크톱/모바일 Preferences E2E 2개가 통과했다.
- 실제 Ubuntu 파일 권한·systemd timer·장기 보존 및 운영 안정성은 미검증이다. Docker daemon-wide 권한 제한도 해결하지 않았다. 전체 Goal은 계속 진행한다.

## 2026-12-30 최신 후속 commit 상태

SHA `c8bf0b97b3f4dba0d6b1041962907adbf32c089a`의 기본 CI [52747183104](https://github.com/bangcepslabs/HomePilot/actions/runs/52747183104), Docker 통합·보안 [52747183182](https://github.com/bangcepslabs/HomePilot/actions/runs/52747183182), Linux Deployment Checks [52747183180](https://github.com/bangcepslabs/HomePilot/actions/runs/52747183180)이 모두 workflow 전체 성공이다. Linux run은 demo egress, 격리 restore lifecycle 및 실제 API Integration Demo를 포함한다. Docker workflow는 Gitleaks checkout, pip-audit runtime/dev, runtime/Collector Trivy, CycloneDX SBOM 및 격리 daemon 통합 검증을 포함한다. Push-triggered Full Soak은 skip됐으며 장기 soak 증거는 아니다.

## 2026-12-30 후속 구현: TEST Executor 연결 제한

`executor_transport.py`의 loopback HTTP server는 동시에 처리하는 미완료 client 연결을 8개로 제한하고 request socket read timeout을 5초로 둔다. 이 제한은 HTTP 인증/JSON 파싱 단계의 연결 자원만 제한하며, guard 내부 action concurrency 1개 및 durable replay 확인을 대체하지 않는다. 실제 socket 테스트는 8개 partial header 연결 뒤의 overflow 연결 종료와 짧게 설정한 read timeout에 따른 partial header 종료를 검증했다. 62개 recovery/Executor 관련 기존 테스트와 17개 transport suite 테스트가 통과했다. 운영 Executor 활성화, Docker service 제어 및 callback 실행 timeout 보장은 포함하지 않는다.

HMAC signature는 `ExecutorRequestGuard`에서 lowercase 64자 hex로 검증한 뒤 constant-time compare를 수행한다. 잘못된 비 ASCII 64자 서명은 일반 policy rejection으로 응답하고 handler 예외로 전파되지 않는 wire test가 통과했다.

## AI Runner 자식 프로세스 자원 상한

Linux bubblewrap 안에서 `prlimit`이 CLI와 모든 자식 프로세스에 address space 2 GiB, CPU 180초, file size 32 MiB, open files 64, core dump 0을 설정한다. 이 제한은 기존 120초 wall-clock timeout과 출력 byte cap에 추가된다. 필요한 OS 도구를 찾지 못하면 AI provider 실행은 fail-closed다. 격리 Linux runner의 probe가 자식 프로세스 내부 `getrlimit` 값을 확인한다. 실제 AI CLI/provider 및 credentials는 실행하지 않으며 운영 설정도 활성화하지 않는다.

검증 결과: 전체 Windows backend pytest 223 passed/1 Linux-only skipped, Ruff 및 compileall 통과. 코드 SHA `7b819cd2fe423fac5a0dd3c76c253974293da38c`에서 [CI 52832199734](https://github.com/bangcepslabs/HomePilot/actions/runs/52832199734), [Linux Deployment Checks 52832199624](https://github.com/bangcepslabs/HomePilot/actions/runs/52832199624), [Docker integration/security 52832199733](https://github.com/bangcepslabs/HomePilot/actions/runs/52832199733)가 모두 성공했다. Linux deployment의 실제 resource-limit probe와 Docker job의 Gitleaks checkout, runtime/dev pip-audit, runtime·Collector Trivy, CycloneDX SBOM 및 격리 daemon 검증도 통과했다. push-triggered Full Soak은 skip되었고 수행하지 않았다.

## Docker Gateway mTLS/AuthZ 경로 연결 (Linux 검증 대기)

Compose의 opt-in `docker-collector` profile은 이제 Gateway container에 Docker Socket을 mount하지 않는다. Gateway는 HTTPS origin, hostname-verified CA와 Collector certificate/key를 사용하며 TLS material directory는 read-only로 전달한다. TLS 설정 누락·불완전, 잘못된 endpoint, symlink 또는 permissive private-key mode는 거부한다. Unix socket mode는 `GITHUB_ACTIONS=true`인 격리 runner integration 과정에서만 명시적으로 허용한다.

Gateway readiness는 allowlisted GET list가 성공하는 것 외에도 Collector TLS identity의 bodyless container-create request를 daemon authorization plugin이 403으로 거부하는지 검사한다. 이 요청은 Docker image/body를 포함하지 않아 container 생성이나 기존 상태 변경을 일으키지 않는다. 이 probe가 실패하면 readiness는 false다.

Disposable AuthZ daemon workflow에 실제 HomePilot Gateway mTLS subprocess를 추가해 list/inspect DTO projection, 환경변수와 비 Compose label 제거, 잘못된 Gateway token과 쓰기 method 거부를 검증하도록 바꿨다. 코드 수정 후 새 Linux run은 아직 시작 전이므로 실daemon 경로 성공으로 기록하지 않는다. 이번 Windows 전체 Backend 248 passed/4 Linux-only skips, Ruff, compileall, 전체 Compose profile 검사는 통과했다. 기존 expired-session test의 SQLAlchemy rowcount warning 1개가 관찰됐다.

이 변경은 운영 권한 승인이 아니다. daemon AuthZ plugin의 native gRPC/Upgrade 한계, admin TLS identity의 daemon 전권, Gateway 침해 위험과 Ubuntu endpoint·certificate 배포는 남아 있다. Docker Collector profile은 계속 기본 비활성화한다.
