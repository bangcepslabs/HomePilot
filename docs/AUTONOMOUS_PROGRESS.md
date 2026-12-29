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
