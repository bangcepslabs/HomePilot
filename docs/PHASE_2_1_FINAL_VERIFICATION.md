# Phase 2-1 최종 검증 기록

작성일: 2026-12-21 (Asia/Seoul)
기준 브랜치: `feature/phase-2-1-docker-integration`
기준 push 커밋: `9f5d03fa894f1a5de2bcb164be5b1010f5ea33c4`

## 요약

기준 커밋은 원격 브랜치에 push되어 로컬/원격 SHA가 일치했다. 해당 시점 GitHub Actions는 브랜치 필터에서 Phase 2-1 브랜치를 제외해 실행되지 않았다. 이 후속 변경에서 push 및 PR 대상 브랜치 필터를 추가했다. 변경 커밋의 CI 실행은 별도 push 승인 전이므로 아직 확인할 수 없다.

5분, 1시간, 일별 호스트 메트릭 집계와 집계 이력 API, 집계 보관 설정 및 집계 정리 작업을 추가했다. 집계는 같은 호스트/해상도/UTC bucket 키로 upsert되어 반복 실행 시 중복을 만들지 않는다. 게이지는 유효 샘플 수로 가중 평균하고 min/max 및 품질·누락 수를 보존한다. 누적 네트워크 카운터 감소는 reset으로 표시하고 음수 delta를 만들지 않는다. 원본 정리가 집계 시도 뒤에 수행되며 원본 보관 기간은 기존 설정을 유지한다.

## 실제 실행한 검사

- `docker compose config --quiet`: 통과
- `docker compose --profile docker-collector config --quiet`: 통과
- Docker 테스트 이미지 빌드: 통과
- pytest: 38 passed (2026-12-21)
- Ruff 0.17.7: `backend tests alembic` 검사 통과
- `git diff --check`: 통과

위 결과는 현 로컬 변경 상태에서 실행했다. Gitleaks, pip-audit, Trivy, SBOM은 이번 변경 커밋 기준으로 재실행하지 않았다. 앞서 기록된 이미지 보안 결과는 이 변경을 포함하지 않으므로 이번 버전의 보안 승인으로 간주하지 않는다.

## Docker Collector와 보안 경계

Collector는 별도 Compose profile, 내부 전용 네트워크, 비루트 UID, 읽기 전용 rootfs, capability 제거, 자원 제한, 32자 이상 bearer token을 요구한다. 응답 projection은 이름/상태/Health/Compose 식별자와 메트릭으로 제한하고 임의 label, 환경변수, mount, command 및 원본 inspect를 반환하지 않는다. 인증 없는 요청 및 제어 method는 거부한다. 관련 부정 테스트는 pytest에 포함된다.

그러나 현재 Compose Collector가 Docker socket을 직접 받는다. Collector 코드가 고정된 GET만 사용한다는 사실은 프로세스 침해 시 Docker API 권한까지 제한하지 못한다. Docker socket 읽기 전용 mount는 권한 경계가 아니다. 이 환경에는 기존 운영 컨테이너와 분리된 daemon이 없어 실제 Collector 연결/차단/복구 시험도 하지 않았다. 따라서 안전한 제한 API proxy 또는 최소 권한 Host Agent로 경계를 보강하고 격리 daemon에서 검사하기 전에는 Collector profile을 운영에 활성화하지 않는다. 실제 Docker 연동은 미완료다.

## 미실행 또는 미검증

- 격리 Docker daemon에서 Collector 수집, 권한 우회 부정 시험, 연결 중단/복구
- 5개 서비스 15분, 10개 서비스 15분, 30개 서비스 60분 soak
- 서비스 장애/복구, 프로세스 재시작 후 수집 복구와 데이터 보존 실측
- CPU/RAM/API 평균·p95·p99, 수집 누락, DB/WAL 증가량 실측
- 만료 집계 batch 삭제 실DB 전후 측정과 SQLite checkpoint/page/freelist 측정
- BlogPilot, PublicHub, Immich 실제 API 계약 검증
- Ubuntu 실제 호스트/운영 서버 검증
- 이번 코드 기준 Gitleaks, pip-audit, Trivy 및 SBOM 갱신
- 변경 커밋 GitHub Actions 결과

Phase 3 진입 가능 상태가 아니다.

## 임시 테스트 인증정보 수동 정리

읽기 전용 확인에서 다음 파일이 존재했고 크기는 32 byte였다. 내용은 읽거나 출력하지 않았다.

- `G:\Bang\HomePilot\data\.phase2-soak-password.tmp`
- Docker volume `homepilot-phase2-soak-final_data`의 `/data/.phase2-test-credential` (Compose project label `homepilot-phase2-soak-final` 확인, 파일 존재와 크기만 확인)
- Gitleaks 복사 scratch: `artifacts/verification/gitleaks-staged/` (삭제 금지 결과로 남아 있음)

아래 명령은 사용자 수동 실행용이며 이번 작업에서는 삭제하지 않았다. 실행 전에 첫 명령으로 파일 경로/크기와 볼륨 소유 label을 다시 확인하고, 테스트 계정의 비밀번호/세션을 폐기한다. 두 번째 volume 명령은 해당 파일 하나만 삭제하고 볼륨 자체는 삭제하지 않는다. Gitleaks scratch는 해당 폴더가 검증용 복사본임을 확인한 뒤 파일 단위로 정리한다.

```powershell
Get-Item -LiteralPath 'G:\Bang\HomePilot\data\.phase2-soak-password.tmp' | Select-Object FullName,Length
Remove-Item -LiteralPath 'G:\Bang\HomePilot\data\.phase2-soak-password.tmp'
docker volume inspect homepilot-phase2-soak-final_data --format '{{json .Labels}}'
docker run --rm --mount type=volume,source=homepilot-phase2-soak-final_data,target=/data alpine:3.21 sh -c 'rm -f /data/.phase2-test-credential'
```

검증 scratch 정리는 소유/내용 확인 후에만 수행한다. `docker volume rm` 및 전체 정리 명령은 사용하지 않는다. 이후 테스트는 인증정보를 파일에 기록하지 않는 stdin/프로세스 메모리 방식으로 실행해야 한다.

## CI 및 Git

CI workflow는 `feature/phase-2-1-docker-integration` push 및 PR 이벤트를 감시하도록 수정했다. 현재 workflow 결과는 새 변경 commit push 전이라 아직 없다. 변경은 로컬에만 있으며 추가 push는 별도 승인이 필요하다. `main`, Phase 0, Phase 1, Phase 2 브랜치에는 병합하지 않았다.

## 후속 검토 (2026-12-21)

- 승인된 `fb5873f6e2d3b58e6fa1b0d5cbe2eb55c29436c0`는 push 완료. 로컬/원격 SHA 일치 확인.
- 해당 커밋 CI run [50713043512](https://github.com/bangcepslabs/HomePilot/actions/runs/50713043512)는 `success`로 끝났다. 이 결과는 후속 로컬 변경을 포함하지 않는다.
- 기존 collector socket 구조를 대체해 운영 가능하다고 주장하지 않았다. API는 socket을 받지 않으며, collector는 Compose `docker-collector` profile에서만 opt-in이다. collector 침해 시 daemon 권한이 남으므로 운영 활성화 조건은 충족하지 않는다. daemon Authorization Plugin이 더 강한 선택이지만 설치/daemon 재시작이 필요해 이번 범위에서 실제 설치하지 않았다.
- 늦게 도착한 원본 데이터가 기존 aggregate bucket에 반영되지 않던 문제를 고쳤다. 최근 보관 범위 bucket을 재계산하고 값이 달라진 경우에만 upsert하며, idempotence·늦은 데이터·만료 aggregate 정리 테스트를 추가했다.
- Collector HTTP 응답의 UTC datetime JSON 직렬화, exact path 거부, 동시 연결/요청 timeout 처리를 보완했다. `test` 환경에서만 loopback collector endpoint를 허용해 격리 CI 테스트를 가능하게 했다.
- GitHub-hosted runner Docker daemon 통합 workflow 및 90분 manual soak workflow를 추가했다. 이 checkout에서는 실제 통합 workflow, Gitleaks, pip-audit, Trivy, SBOM workflow를 실행하지 않았다. Windows Docker Desktop의 기존 서비스 때문에 로컬 live Docker test를 실행하지 않았다.
- 마지막 로컬 pytest 실행: 41 passed. Ruff 0.17.7 및 Compose all-profile 구성 검사도 통과했다. runtime image build 및 Python compileall 실행 여부는 최종 확인 후 아래에 반영한다.
- 90분 full soak는 실행하지 않았다. 별도 사용자 승인 대상이다.
- 임시 인증 파일, 기존 테스트 volume credential 및 Gitleaks scratch는 정리하지 않았다. 기존 수동 정리 절차를 유지한다.

현재 구현은 CI/격리 daemon에서 검증 증거를 확보하고 운영 권한 경계를 해결하기 전까지 Phase 2-1 최종 완료 또는 Phase 3 진입 가능으로 판정하지 않는다.

### 추가 검증 결과 정정

후속 로컬 검사 완료: pytest 41 passed, Ruff 0.17.7 통과, Python compileall 통과, `docker compose config --quiet` 및 모든 profile config 통과, runtime image build 통과, `git diff --check` 통과. 이를 앞의 “실행 여부는 최종 확인 후 반영” 기록보다 우선한다.

후속 변경 기준 GitHub Actions, live Docker integration smoke, Gitleaks, runtime/dev pip-audit, Trivy runtime/Collector, CycloneDX 생성은 아직 실행하지 않았다. CI 환경에서 실행될 workflow와 script를 작성했지만 remote push 전 상태다. 90분 full soak은 미실행이며 별도 승인 필요.
