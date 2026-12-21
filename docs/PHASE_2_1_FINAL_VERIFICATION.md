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

## 종료 검증 후속 결과 (2026-12-21)

### 승인 커밋 CI

- 승인 커밋 `5e9b509d94d99ec73f1439a298ad6d5301e671a6`를 `feature/phase-2-1-docker-integration`에 push했고, 확인 시 로컬/원격 SHA가 일치했다. `main` 및 이전 Phase 브랜치는 변경하지 않았다.
- 기본 CI [run 50728792618](https://github.com/bangcepslabs/HomePilot/actions/runs/50728792618)은 같은 SHA에서 성공했다. pytest, Ruff, runtime/dev pip-audit, Compose 설정, runtime 이미지 빌드 및 runtime Trivy 단계가 성공했다.
- Docker integration/security [run 50728792641](https://github.com/bangcepslabs/HomePilot/actions/runs/50728792641)은 Gitleaks 단계에서 실패했다. pytest, Ruff 및 runtime/dev pip-audit는 성공했지만 그 뒤의 live Docker 통합, Trivy 두 이미지, SBOM 단계는 실행되지 않았다.
- Gitleaks의 두 탐지는 추적된 Trivy 증거 JSON에 포함된 공식 Python 이미지의 공개 `GPG_KEY` 빌드 fingerprint 메타데이터였다. Docker Library Python upstream Dockerfile template은 Python 3.13 이미지에서 이 값을 Python release signature 검증용 환경변수로 사용함을 보여 준다 ([공식 Docker Library Python template](https://github.com/docker-library/python/blob/master/Dockerfile-linux.template)). 이 값은 공개 서명 검증 key fingerprint이며 서비스 인증정보가 아니다.
- 이전 경로 `artifacts/verification/homepilot-phase2-trivy.json`와 `artifacts/verification/phase2-1-runtime-trivy.json`는 Git SHA `5e9b509`에서 원본 그대로 확인할 수 있다. 현재 경로는 각각 `homepilot-phase2-trivy.gitleaks-sanitized.json`, `phase2-1-runtime-trivy.gitleaks-sanitized.json`으로 이름을 바꾸어 구분했다. 두 공개 fingerprint 문자열만 placeholder로 바꾸었다. 원본/치환본의 JSON을 비교해 이 필드를 정규화했을 때 전체 JSON이 동일함을 확인했으며 이미지 식별 정보와 vulnerability 결과는 바뀌지 않았다. 이 두 입력 파일에서 각각 두 문자열을 치환했다. 검사 예외를 추가하지 않았다.

### 격리 통합 및 soak 실행 경로

- `docker-integration` workflow는 Gitleaks 산출물을 redacted JSON 형식으로 저장하도록 보완했다. 이 workflow가 smoke/격리 Docker 검증의 선행 job이다.
- 현재 workflow가 default branch에 없어 `workflow_dispatch` 수동 실행은 제공되지 않는다. GitHub 문서는 UI의 Run workflow 버튼을 위해 workflow가 default branch에 있어야 한다고 명시한다. main 병합으로 우회하지 않는다.
- 90분 full soak은 새 SHA의 commit message에 `[SOAK-FULL-ONCE]` 표시가 있는 push에서만 한 번 실행되며 `docker-integration` 성공을 `needs`로 요구하고 최대 120분으로 제한한다. 따라서 smoke가 실패하면 full soak은 시작되지 않는다. 해당 workflow 변경 SHA는 별도 push 승인 전이므로 아직 실행되지 않았다.
- full soak 구성 시간은 15+15+60=90분이다. `ubuntu-24.04` 기본 Linux x64의 문서상 요율은 분당 USD 0.006으로, soak job 120분 timeout의 최대 compute 요금은 USD 0.72이다. [GitHub runner 요율](https://docs.github.com/en/billing/reference/actions-runner-pricing). 저장소 계정의 남은 무료 사용량/실제 청구 가능 여부는 현재 GitHub CLI 인증 scope로 billing API 조회가 거부되어 확인하지 못했다. Artifact는 14일 보관하고, 추가 비용 여부는 포함 사용량에 따라 달라질 수 있다. 현재 승인된 커밋에서 smoke를 성공시킨 뒤 단 1회 full 실행을 대기한다.

### 최종 상태

완료: 승인 커밋 push와 SHA 일치, 기본 CI 성공, Gitleaks 오탐의 공식 출처 확인, Trivy JSON 원본/치환본 비교, 단발성 soak 조건 구성.

미완료: 후속 수정의 push 및 해당 SHA의 전체 GitHub Actions, 격리 daemon 실측 통합 테스트, runtime/collector Trivy와 SBOM, 승인된 full soak, 성능 및 SQLite 실측, 집계/보관 전체 회귀 증거. 이 보고 갱신 시점에는 이 결과를 성공으로 표시하지 않는다.

운영 적용 보류: Docker Collector는 계속 기본 비활성화하며 API에는 socket이 연결되지 않는다. Collector 침해 시 daemon 권한을 얻을 수 있는 위험은 남는다. daemon 수준 Authorization Plugin의 운영 검토와 설치는 Phase 8로 이관하며, 격리 runner 통합 성공만으로 운영 권한 경계가 승인되었다고 간주하지 않는다. Collector 외부 공개 및 제어 기능은 없다.

임시 인증정보 상태: 이전 수동 정리 안내를 유지한다. `data/.phase2-soak-password.tmp`, volume의 `/data/.phase2-test-credential`, `artifacts/verification/gitleaks-staged/`는 삭제/폐기 증거가 없으므로 미해결이다. 해당 인증정보를 재사용하지 않는다.

Phase 3 진입: 불가. 최신 수정 SHA의 CI 전체 성공, High/Critical 0건, 격리 통합 및 승인된 90분 soak 증거를 확인한 뒤 별도 검토가 필요하다.

로컬 후속 수정 확인 (커밋 `9414e501241ce70c3f990abc304ab3c86f74b266`, push 전): 수정된 tracked snapshot에서 Gitleaks 8.30.1은 `no leaks found`를 반환했다. 전체 workspace 스캔은 기존 ignored 임시 인증정보/검증 scratch 파일 때문에 2건을 탐지했으며, 이 파일들은 읽거나 출력·재사용·삭제하지 않았다. runtime/test 이미지 빌드, test 이미지 내 pytest(41 passed), Ruff 및 runtime/dev pip-audit가 통과했다. Python 3.11 환경에서 직접 실행한 pytest/Ruff/pip-audit 결과는 의존성이 설치되지 않아 유효 검증이 아니며, Docker test 이미지의 Python 3.13 검증 결과를 사용한다. compileall 및 모든 Compose profile 구성 확인도 통과했다. 기존 서비스에 연결하지 않는 이미지 build만 실행했으며 container daemon 통합은 Windows에서 실행하지 않았다. Trivy와 SBOM은 CI가 아직 실행하지 않았다.

### SHA 88f450a CI 확인

- `88f450a9f87bb72fb3999e1bc59dab5147d5d570`을 push한 후 로컬 및 원격 branch SHA가 일치했다.
- 기본 CI [run 50740987473](https://github.com/bangcepslabs/HomePilot/actions/runs/50740987473)은 성공했다. pytest, Ruff, runtime/dev pip-audit, Compose 검사, runtime 빌드 및 Trivy High/Critical 정책 단계가 모두 성공했다.
- Docker integration/security [run 50740987637](https://github.com/bangcepslabs/HomePilot/actions/runs/50740987637)은 Gitleaks 통과 후 격리 runner의 Docker 통합 검사에서 실패했다. 실패 지점은 test 컨테이너가 Docker Health `HEALTHY`가 되기 전 첫 projection을 취득한 뒤 즉시 `HEALTHY`를 assert한 부분이었다. Docker Engine의 `starting` 상태에서 실행된 race로 판단한다. Trivy runtime/Collector 두 단계와 이 run의 SBOM 생성 단계는 실행되지 않았다.
- Gitleaks 결과 artifact `docker-integration-evidence/gitleaks-redacted.json`은 빈 finding 목록이었다. 해당 run에는 기존 저장소의 `verification/` 및 `sbom/` 파일도 artifact로 포함되었으나, Docker workflow의 Trivy/SBOM 생성 단계는 위 실패로 skip되었으므로 이 파일들을 새 SHA의 검사 결과로 간주하지 않는다.
- `full-soak-once` job은 `needs: docker-integration` 조건 때문에 skip되었다. Full soak은 시작하지 않았고, 이번 run의 runner 시간은 통상 표준 Linux 분당 USD 0.006 기준 job별 분 단위 올림(각 job 약 2분) 시 compute 약 USD 0.024 이내다. 실제 청구와 포함 사용량은 계정 billing 조회 불가로 확정하지 못한다. Full soak의 120분 상한은 compute USD 0.72이며, 추가 artifact 비용을 포함한 USD 1 이내라는 사용자는 승인했지만 smoke 성공 전제는 아직 충족되지 않았다.
- 다음 로컬 수정은 테스트를 준비 상태가 될 때까지 기다리게 하고 실패 evidence JSON도 항상 저장하도록 한다. 이 수정은 아직 push되지 않았다. 최신 run의 redacted Gitleaks JSON은 run 50740987637의 `docker-integration-evidence` Artifact에 보존되어 있다.

Phase 3 진입은 계속 불가하다. 격리 Docker integration과 그에 따른 Trivy/SBOM 및 승인된 full soak 결과를 확인해야 한다.

### SHA 5c5935c CI 확인

- 승인 SHA `5c5935c9bbaafb2374b076997d7a28ed5ce6d995`를 push한 후 원격 SHA와 일치했다. 기본 CI [run 50742596436](https://github.com/bangcepslabs/HomePilot/actions/runs/50742596436)은 성공했다. pytest, Ruff, runtime/dev pip-audit, Compose, runtime 빌드, runtime Trivy 단계가 통과했다.
- Docker integration/security [run 50742596456](https://github.com/bangcepslabs/HomePilot/actions/runs/50742596456)에서도 pip-audit, Gitleaks, Compose 및 runtime/Collector 이미지 빌드가 통과했다. Health 대기 로직은 실제 Docker daemon에서 `RUNNING` 및 `HEALTHY` projection을 얻었다. 기본 대기 timeout은 `wait_for`의 30초다.
- 이 run은 민감정보 검사 assertion의 `json.dumps(projection)`가 Docker projection의 `datetime` 필드를 처리하지 못해 `TypeError`로 실패했다. Docker 통합 artifact `docker-integration-evidence`에는 `result: failed`와 제한된 `running_health_projection` (`RUNNING`, `HEALTHY`)가 저장됐다. Full container/API/restart/failure recovery assertions는 완료되지 않았다.
- 이 때문에 같은 workflow의 Trivy runtime/Collector 단계와 CycloneDX SBOM 생성은 skip되었다. Full soak job도 `needs: docker-integration`으로 skip되어 시작되지 않았다. 5개/10개/30개 구성, 90분 측정 및 데이터 보존 결과는 없다.
- workflow의 현행 Health 대기 timeout은 30초, 전체 Docker integration job timeout은 30분, full soak timeout은 120분이다. 단발 trigger marker는 이 SHA에 한 번 포함되어 있었지만 job은 skip 상태였으며 반복 실행은 없었다.
- 각 표준 Linux runner job은 실제 약 1분 14초와 1분 8초 실행했다. GitHub의 분 단위 올림과 USD 0.006/min 요율을 적용하면 포함 사용량을 초과하는 경우 두 job compute 합계는 최대 약 USD 0.024다. Full soak은 실행되지 않아 비용은 USD 0이다. 포함 사용량 및 실 청구액은 계정 billing 권한으로 확인되지 않았다.
- 다음 로컬 수정은 projection 민감정보 assertion의 JSON 직렬화에 `default=str`를 적용한다. 민감정보 문자열 검사 기준은 그대로 유지한다. 이 수정은 아직 push되지 않았으며 다음 workflow에서 실패를 JSON의 `result: failed`로 저장하는 기존 동작도 유지된다.

### SHA 4f4b1fc CI 확인

- 기본 CI [run 50746456308](https://github.com/bangcepslabs/HomePilot/actions/runs/50746456308)은 성공했고 runtime Trivy까지 통과했다. Docker integration/security [run 50746456355](https://github.com/bangcepslabs/HomePilot/actions/runs/50746456355)은 pip-audit, Gitleaks, Compose 및 runtime/Collector build를 통과했다.
- Health wait는 30초 timeout 전에 실제 Docker daemon에서 `RUNNING`/`HEALTHY`를 반환했다. 제한된 failure Artifact도 같은 결과를 기록했다.
- 다음 실패는 테스트가 collector와 API의 독립된 두 수집 시점에서 나온 동적 stats까지 전체 dict 일치로 비교한 데서 발생했다. CPU/메모리/네트워크 카운터는 수집 시점에 따라 달라질 수 있어 전체 동등성 assertion을 유지할 수 없다. 이는 민감정보 projection이나 stable identity 값이 다른 실패가 아니었다. CI는 assertion line만 반환했고 원본 응답을 출력하지 않았다.
- 수정은 API와 collector의 전체 field schema 및 안정 식별/상태 필드의 정확한 일치를 유지하고, 동적 메트릭은 숫자/nullable 및 비음수 조건을 확인하도록 한다. 민감정보 문자열 검사는 그대로 남는다. 새 테스트 오류 수정 커밋은 아직 push하지 않았다. runtime/Collector Trivy, SBOM, Full Soak은 이 run에서 skip되었다.

### SHA d9d4684 CI 확인

- 기본 CI [run 50747058397](https://github.com/bangcepslabs/HomePilot/actions/runs/50747058397)은 성공했고 pytest, Ruff, runtime/dev pip-audit, Compose 및 runtime Trivy를 통과했다. Docker workflow [run 50747058446](https://github.com/bangcepslabs/HomePilot/actions/runs/50747058446)은 Gitleaks, pip-audit, Compose 및 runtime/Collector build까지 통과했다.
- Docker Collector 실제 daemon/API 테스트는 `RUNNING`/`HEALTHY`, metric schema, stable projection 비교 및 민감정보 제거까지 통과했다. restart 단계에서 수동 Docker `restart` 후 `RestartCount >= 1`을 기대한 것이 실패했다. Docker `RestartCount`는 restart policy가 수행한 자동 재시작 횟수이므로 수동 restart를 카운트하지 않는 daemon 동작과 테스트 가정이 달랐다.
- Full Soak은 dependency 때문에 skip되었고, 해당 run의 Trivy 두 이미지와 SBOM도 integration 실패로 skip되었다. 5/10/30개 테스트 및 soak 데이터는 아직 없다.
- 다음 test-only 수정은 `on-failure` restart policy가 있는 표식 컨테이너에 kill을 보내 실제 daemon 정책 재시작을 유도하고, collector의 count를 Docker inspect의 count와 대조한다. Collector 기능이나 기존 서비스에는 변경을 가하지 않는다.

### SHA 62c0332 CI 확인 및 최종 smoke 보정

- 기본 CI [run 50747707016](https://github.com/bangcepslabs/HomePilot/actions/runs/50747707016)은 성공했다. Docker workflow [run 50747707483](https://github.com/bangcepslabs/HomePilot/actions/runs/50747707483)은 Gitleaks와 runtime/dev pip-audit를 통과했으나 restart 검증 대기 timeout으로 실패했다. 제한된 failure JSON에 `result: failed`가 남았고 원인은 CI log에 `TimeoutError`로 기록됐다. Trivy/SBOM과 Full Soak은 skip됐다.
- on-failure policy에서 restart count 증가를 기다리는 검증은 Docker daemon/정책 동작상 30초 안에 만족하지 않았다. 마지막 허용 test-only 수정은 container를 수동 restart한 뒤 새 `StartedAt`과 RUNNING을 기다리고, collector restart count를 실제 Docker inspect count와 정확히 대조한다. count 값 자체는 daemon이 보고한 값(수동 restart는 0일 수 있음)으로 검증한다.
- stable projection 및 metric format 검증, 민감정보 projection 검사는 유지한다. 새 CI 결과 전까지 integration/Trivy/SBOM/Full Soak은 미완료다.

### SHA 3df1fab 최종 허용 후속 검증

- 기본 CI [run 50748332040](https://github.com/bangcepslabs/HomePilot/actions/runs/50748332040)은 성공했다. Docker integration/security [run 50748332209](https://github.com/bangcepslabs/HomePilot/actions/runs/50748332209)은 pytest, Ruff, runtime/dev pip-audit, Gitleaks, Compose 및 runtime/Collector build를 통과했다.
- smoke는 Health 준비, collector/API stable projection 일치, 동적 metric 형식/범위, 민감정보 제거, 재시작 후 새 StartedAt 및 Docker inspect와 Collector restart count 일치까지 통과했다. 이후 stopped container가 Collector 목록에서 사라지는 조건에서 30초 timeout이 발생했다 (`scripts/ci_docker_integration.py` line 257). 제한된 failure JSON과 run log에 `TimeoutError`가 남았다.
- 이 run의 Trivy runtime/Collector와 CycloneDX SBOM은 통합 실패로 skip되었고 Full Soak도 dependency 조건으로 skip되었다. 90분 soak은 실행되지 않았다. 따라서 성능, 수집 누락/중복, DB/WAL 및 재시작 후 영속 데이터 결과는 확보되지 않았다.
- SHA 3df1fab은 현재 local/remote 일치 상태다. 기본 CI의 실행 시간은 약 1분 24초, Docker workflow는 약 2분 12초였다. 표준 Linux 분당 USD 0.006 및 job별 분 올림으로 이 run의 compute 예상액은 약 USD 0.030이다. Full Soak 비용은 발생하지 않았다. 누적 초과 사용량 청구는 계정 billing 정보 제한으로 확인할 수 없다.
- 사용자가 승인한 최대 3개 후속 검증 수정 커밋을 모두 사용했다. stopped-container 조건을 추가 수정하기 전까지 Phase 2-1을 완료로 판정할 수 없다. 이 최종 실행 결과를 반영한 보고서 문구는 현재 로컬에서만 갱신되어 있고, 새 push/commit은 이 승인 범위에 포함되지 않는다.

Phase 3 진입 불가. Docker 통합의 stop/recovery 이후 경로, Trivy 두 이미지, CycloneDX SBOM 및 Full Soak 결과가 미완료다.

### SHA 8c47eb4 최종 검증 결과 (2026-12-21)

- 대상 검증 SHA는 `8c47eb4ba5556f21942d5c4a4526d4f28ad7fe2d`이며 로컬 branch와 `origin/feature/phase-2-1-docker-integration`이 일치한다. main 및 이전 Phase branch는 변경하지 않았다.
- 기본 CI [run 50752189387](https://github.com/bangcepslabs/HomePilot/actions/runs/50752189387)은 성공했다. pytest, Ruff, runtime/dev pip-audit, 기본/test Compose 구성, runtime image build 및 runtime Trivy 정책 단계가 성공했다.
- Docker/security [run 50752189458](https://github.com/bangcepslabs/HomePilot/actions/runs/50752189458)의 `docker-integration`, `security-audit`, `image-security`는 모두 성공했다. Gitleaks 8.30.1은 `no leaks found`; runtime 및 dev pip-audit는 각각 `No known vulnerabilities found`를 반환했다. Runtime/Collector Trivy v0.77.0 OS 및 library High/Critical 단계가 성공했고 CycloneDX SBOM 두 파일 생성 및 Artifact 업로드가 성공했다. 검사 예외는 추가하지 않았다.
- 이 Trivy 실행 로그에서 Alpine 3.25.1과 OS 패키지 29개 탐지는 확인된다. Actions 로그에는 Trivy vulnerability DB revision 및 명시적 High/Critical 건수 요약이 보존되지 않아 revision/수치는 별도 증거로 확정할 수 없다. 정책 단계의 성공은 확인했으나 이를 DB 버전 또는 상세 건수 측정으로 확대 해석하지 않는다.
- 격리 Docker 통합 테스트는 이 SHA에서 성공했다. 이전 `50748332209` 실패의 수정인 `all=1` stopped 컨테이너 투영과 `STOPPED`/`NOT_RUNNING`, 재시작 및 삭제 처리, Collector 연결 복구, 민감정보 투영 제거가 테스트 경로에 포함되어 있다. 운영 daemon의 권한 경계 검증으로 해석하지 않는다.

#### 승인된 Full Soak 1회 실행

- 같은 push에서 시작된 [Full Soak job](https://github.com/bangcepslabs/HomePilot/actions/runs/50752189458/job/156612062920)은 승인된 단 1회이며 약 29초 만에 실패했다. 5개/10개/30개 구간 중 어느 구간도 측정하지 못했고, 실제 측정 시간은 90분 미만이다. 재실행하지 않는다.
- 실패 위치는 `scripts/soak_test.py:209`의 `len(items) == target_count` 단언이다. 바로 앞 HomePilot `/api/v1/docker/containers` 요청은 8,044 ms 후 HTTP 200을 반환했다. API route의 Collector 호출 제한은 8초이며 시간 초과/Collector 불가 상태는 HTTP 200의 `source=UNAVAILABLE`, 빈 `items` projection으로 매핑된다. 따라서 이 실패는 Docker 후보 개수 기대가 틀렸다고 입증한 것이 아니라, Collector projection이 API 제한 시간 안에 반환되지 않은 실행 실패다. 로그에 API 응답 본문이나 `source` 값은 남지 않아 timeout 원인은 강하게 시사되지만 직접 관측 증거는 없다.
- 이 경로에서 Collector는 Docker 목록의 각 실행 컨테이너에 대해 inspect와 stats를 순차 호출한다. Soak 실패는 해당 수집 경로의 초기 응답 지연/가용성 문제로 기록한다. 단순 timeout 증가나 assertion 완화는 하지 않았고, 병렬화 등 변경도 이번 종료 작업에서 수행하지 않았다.
- 스크립트는 최종 JSON/Markdown 기록에 도달하기 전에 예외가 발생해 `homepilot-full-soak-evidence` Artifact가 생성되지 않았다. 따라서 CPU/RAM/API percentiles, 저장 행 예상/실측, 누락/중복, Collector 오류 누계, DB/WAL 크기, checkpoint 및 restart persistence는 이번 run에서 확보되지 않았다. 90분 성능 결과로 대체하거나 추정하지 않는다.
- 5개/10개/30개 구성의 계획 시간은 각각 15/15/60분(합계 90분)이며, 첫 API 관측에서 실패해 계획된 phase 측정값은 수집되지 않았다. Soak 전체 CPU/RAM/API/DB 증가량은 미측정이다. Docker integration 자체에서는 라이프사이클 및 projection 검증을 통과했지만 Full Soak의 장기 데이터 보존 검증은 미완료다.

#### 실행 비용 및 종료 판단

- run `50752189387` 기본 CI와 run `50752189458`의 병렬 세 job 및 실패한 Soak job은 표준 Linux runner 기준 job별 실행 분 올림으로 합계 약 8 runner-minutes, 요율 USD 0.006/min 적용 시 이번 실행 예상 compute 비용은 약 USD 0.048이다. 실제 결제/무료 포함량은 저장소 billing 권한으로 확인하지 못했다.
- 앞선 검증 회차의 기존 보고서 추정치 약 USD 0.20에 이번 예상치를 더한 누적 계획 추정은 약 USD 0.248이다. 계정 청구액이나 사용량을 조회한 실측치가 아니다. 이번 Soak은 약 29초 후 중단되어 90분 실행 비용은 발생하지 않았다.
- 최종 검증 보고서 반영을 위한 문서 전용 커밋은 본 작업 허용 최대 3회 중 세 번째다. 새 기능 또는 Collector 구현 변경은 없다. 최신 기능/보안 증거는 SHA `8c47eb4`에 대한 위 Actions run에서 온다.

완료: 기본 CI, Docker 통합, Gitleaks, runtime/dev pip-audit, runtime/Collector Trivy 정책 단계 및 CycloneDX SBOM 생성. 원격/로컬 SHA 동기화.

미완료: Full Soak 90분, CPU/RAM/API 및 SQLite/WAL 장기 실측, Full Soak 재시작 뒤 DB 보존 증거, Trivy DB revision 및 상세 취약점 건수의 별도 기록. Soak 실패를 검증 성공으로 표시하지 않는다.

운영 적용 보류: 운영 Collector 기본 비활성화를 유지한다. HomePilot API에는 Docker Socket을 제공하지 않으며, 격리 Collector 자체 침해 시 daemon 권한 위험은 잔존한다. daemon 수준 권한 경계는 Phase 8 이관 항목이다. 기존 임시 인증정보의 수동 정리 여부는 확인되지 않았고 재사용하지 않았다.

Phase 3 개발 준비: **미완료**. 기본 CI, 최신 보안 검사, API 응답 계약 및 격리 Docker 상태 전이 검증은 확인했지만, API 응답 지연으로 Full Soak 초기 단계가 실패했고 승인된 90분 검증의 증거가 없다. 이번 실패는 실제 테스트 실패로 남긴다. Phase 3는 별도 사용자 승인 전 시작하지 않는다.

## 재개 작업 (기준 3df1fab, 2026-12-21)

### run 50748332209 근본 원인

- 실패 로그는 `scripts/ci_docker_integration.py`의 stop 뒤 collector 목록에서 컨테이너가 없어지기를 기다리는 `wait_for`에서 timeout됐다. 실패 Artifact의 앞선 checks에는 Health가 `HEALTHY`, execution이 `RUNNING`, API projection 및 restart-count 비교 성공이 남아 있다. 따라서 실제 오류는 stop 이후 상태 의미를 잘못 기대한 것이다.
- Collector는 매 요청마다 Docker Engine `/containers/json?all=0&limit=200`을 직접 호출했다. `all=0`은 실행 중 컨테이너만 조회하므로 stop된 기존 컨테이너가 projection에서 사라진다. 구현에 collector cache 또는 refresh 주기는 없다. API route도 이 응답을 그대로 반환하며 cache하지 않는다.
- API contract는 `items`를 현재 컨테이너 discovery 후보로 설명할 뿐 stopped record 여부는 명시하지 않았다. 실행 상태 parser에는 `STOPPED`가 정의되어 있고, 일반적인 관제 화면 목적상 중지된 기존 컨테이너도 `STOPPED`로 보여 주는 것이 데이터 모델과 일치한다. 삭제된 컨테이너는 목록에서 없어야 한다.

### 수정 방향 및 검증 단계

- Docker 목록을 `all=1`로 조회하고, stopped 컨테이너는 inspect의 `STOPPED` 상태를 유지한다. 중지 상태에서 runtime stats endpoint를 호출하지 않고 metric은 null, `metrics_state=NOT_RUNNING`으로 명시한다. 삭제 후에는 후보 목록/API에서 사라지는지 별도로 확인한다. collector/API cache 동작은 없다.
- workflow를 dependency/Gitleaks, 이미지 Trivy/SBOM, live Docker 통합의 독립 job으로 나눈다. 하나가 실패해도 다른 job의 결과 artifact는 확보되지만 job 자체는 실패로 남는다. Full Soak은 세 job 모두 성공해야 실행된다.
- 이 수정 후 smoke, 보안 scans, SBOM 및 Full Soak은 새 commit push 후 검증할 항목이며, 이 문서 갱신 시점에는 실제 결과가 없다.

### SHA 4d66f29 실제 격리 결과

- Docker 통합 [run 50751607244](https://github.com/bangcepslabs/HomePilot/actions/runs/50751607244)의 `docker-integration` job은 성공했다. Docker daemon의 `all=1` 목록에서 중지된 컨테이너가 `STOPPED`/`NOT_RUNNING`으로 유지되고 runtime metric이 null임, 재시작 후 `RUNNING`/Health, 삭제 후 미발견, collector 중단/복구, stable API projection 및 민감정보 제거를 확인했다. 이는 GitHub-hosted 폐기 가능한 Docker daemon에서의 검증이며 운영 daemon 보안 승인은 아니다.
- 같은 run의 `security-audit` job은 Gitleaks와 runtime/dev pip-audit 통과. `image-security`의 runtime 및 Collector Trivy OS/library High/Critical 검사는 모두 통과했다. CycloneDX 생성만 실패했고 원인은 Syft 1.58이 `docker-daemon:` source syntax를 지원하지 않아 image source를 해석하지 못한 것이다. 해당 job 실패는 유지되었고 Full Soak은 필수 `needs` 중 image-security 실패로 skip되었다.
- 후속 수정은 image를 `docker save`로 tar에 저장하고 Syft의 `docker-archive:` source로 SBOM을 출력한다. 이 수정과 SBOM 결과는 아직 미검증이다.

### 추가 검증 결과 정정

후속 로컬 검사 완료: pytest 41 passed, Ruff 0.17.7 통과, Python compileall 통과, `docker compose config --quiet` 및 모든 profile config 통과, runtime image build 통과, `git diff --check` 통과. 이를 앞의 “실행 여부는 최종 확인 후 반영” 기록보다 우선한다.

후속 변경 기준 GitHub Actions, live Docker integration smoke, Gitleaks, runtime/dev pip-audit, Trivy runtime/Collector, CycloneDX 생성은 아직 실행하지 않았다. CI 환경에서 실행될 workflow와 script를 작성했지만 remote push 전 상태다. 90분 full soak은 미실행이며 별도 승인 필요.

## Collector 지연 원인 분석 및 단기 검증 (기준 `91a7f4e`, 2026-12-21)

### 근본 원인

- run [50752189458](https://github.com/bangcepslabs/HomePilot/actions/runs/50752189458)의 Soak API 요청은 8,044ms 뒤 HTTP 200으로 끝났다. API route는 Collector HTTP 호출을 `urlopen(..., timeout=8)`로 실행하고, `URLError`가 나면 HTTP 200에 `source=UNAVAILABLE`, `quality=NOT_CONFIGURED`, 빈 후보를 반환한다. 로그에는 응답 본문이 없어서 실제 `source`는 직접 확인할 수 없지만 8초 제한과 지연이 거의 일치한다.
- Collector 시작은 `Popen` 직후였고 해당 Soak 스크립트는 API/Collector readiness를 기다리지 않았다. Collector의 `/health`는 HTTP server process만 확인하며 Docker daemon 접근이나 첫 관측을 확인하지 않는다. 별도의 `/ready` 경로와 관측 캐시는 없었다.
- 당시 API 요청은 Collector의 `/v1/containers`에서 `get_projection()`을 동기 호출했다. 이 함수는 Docker 목록을 조회하고 컨테이너별 inspect, 실행 컨테이너의 stats를 한 요청 안에서 차례로 불렀다. 캐시, 백그라운드 수집, 수집 동시성 제한은 없었다. 첫 daemon metrics 수집의 독립 시간은 workflow가 따로 측정하지 않아 8,044ms 전체에서 분리할 수 없다.
- 결론: 확인된 구조상 API 요청이 cold Docker projection 수집 완료를 기다렸고 8초 budget에 도달한 것이 직접적인 실패 경로다. 최초 daemon stats 각각의 정확한 소요는 보존 로그만으로 재구성할 수 없다.

### 필요한 변경

- Collector snapshot을 별도 백그라운드 thread가 5초 주기로 갱신한다. 컨테이너별 Docker inspect/stats는 최대 4 worker로 제한한다. HTTP API는 snapshot만 반환하여 Docker daemon call과 분리한다.
- 첫 성공 관측 전 Collector `/ready`는 503/UNKNOWN, 목록 응답은 UNAVAILABLE/UNKNOWN/빈 후보를 반환한다. 성공 snapshot은 `observed_at`을 포함하고 15초보다 오래되면 STALE을 표시한다. Compose Collector healthcheck는 process health 대신 `/ready`를 확인한다.
- API route는 Collector의 source/quality/observed time을 보존한다. 기존 8초 요청 timeout은 늘리지 않았다. 컨테이너 등록/제어, 운영 연결 및 기본 활성화 변경은 없다.
- 격리 Docker workflow에 readiness 완료 시간, 첫 API latency, 5/10/30개 후보 단계와 각 단계의 평균/p95/최대 latency, 후보 누락/중복 확인을 추가했다. 실패 Artifact에는 상태 코드, 응답시간, source/quality, 후보 개수, 응답 byte 수 및 오류 유형만 넣고 응답 원문/inspect/인증 값을 저장하지 않는다.

### 로컬 검증 (원격 Docker 통합 실행 전)

- 전체 pytest: 46 passed.
- Ruff: 1차 실행에서 import order와 한 줄 길이 오류 3건을 발견해 정렬/줄바꿈을 고쳤다. 이후 전체 Ruff 재검사가 통과했다.
- Python compileall: 성공.
- `tests/test_docker_collector.py`: 8 passed.
- runtime 및 dev `pip-audit`: 모두 `No known vulnerabilities found`.
- `docker compose --profile '*' config --quiet`: 성공. 이 확인은 기존 Windows Docker daemon을 사용하지 않았다.
- Docker 실제 5/10/30 단기 단계, 평균/p95/최대 API latency, Collector stop/recovery 및 이미지 Trivy/SBOM은 GitHub-hosted isolated runner 실행 전이라 미확인이다. Full Soak은 재실행하지 않는다.

### Phase 3 및 운영 구분 (단기 CI 대기)

- 프론트엔드 개발: Collector가 비활성인 API contract와 MOCK/host metrics, service/event/aggregate API를 대상으로 작업할 수 있다. 최종 실제 Docker API 상태전이 연동까지 검증되었다고 보지는 않는다.
- 실제 Docker 관제 운영: 불가/미승인. Collector는 기본 비활성이고 운영 Docker Authorization Plugin 권한경계 검증이 Phase 8 이관 항목이다.
- 전체 운영 배포: 미승인. Ubuntu 실제 호스트 수집 범위, 운영 collector 보안 경계, Full Soak 장기 성능과 복구는 운영 전 별도 검증해야 한다.
- 최신 Trivy에서 앞서 확인한 표시는 OS Alpine 3.25.1, 29 OS packages/image였다. HIGH/CRITICAL gate는 통과했지만 OS/library별 결과 분리 및 Trivy DB revision은 workflow 로그/Artifact에 없어 확인할 수 없다. 후속 CI에서도 확인되지 않으면 미확인으로 유지한다.

### 격리 runner 단기 검증 결과 (코드 SHA `8f616a60a47fadb70bbbc126238928bff2797e4d`)

- 기본 CI [run 50757643505](https://github.com/bangcepslabs/HomePilot/actions/runs/50757643505)와 Docker 통합/보안 [run 50757643424](https://github.com/bangcepslabs/HomePilot/actions/runs/50757643424)은 모두 성공했다. pytest, Ruff, runtime/dev pip-audit, Compose, runtime image build, Gitleaks, runtime/Collector Trivy 정책 단계 및 CycloneDX SBOM 생성이 성공했고 별도 검사 예외는 없다.
- Collector가 첫 Docker snapshot을 완료하고 `/ready`가 200이 되기까지 2,044.349ms였다. 첫 HomePilot API 후보 요청은 25.785ms였다. API 제한은 기존 8초를 유지했다.
- [격리 Docker Artifact](https://github.com/bangcepslabs/HomePilot/actions/runs/50757643424)에서 실제 API 응답 latency는 다음과 같다. 5개: 평균 7.656ms / p95 8.370ms / 최대 9.789ms, 10개: 평균 8.659ms / p95 13.290ms / 최대 16.009ms, 30개: 평균 8.357ms / p95 9.076ms / 최대 15.644ms. 단계별 관측 후보 누락 0, logical ID 중복 0이다. 마지막 30개 응답은 HTTP 200, `DOCKER_COLLECTOR`/`OBSERVED`, 23,410 bytes였다.
- Collector는 격리 Docker daemon에서 RUNNING/HEALTHY 및 메트릭 필드 schema를 반환했다. STOPPED 상태 보존, 복구, Collector 연결 중단/복구, 삭제 후 후보 제거, 재생성 뒤 논리 식별자 보존도 통과했다. 이 short test는 CPU/RAM 사용률 또는 90분 동안의 데이터 누락을 측정하지 않았다.
- Failure Artifact는 응답 상태, latency, source/quality, 후보 개수, byte 수 및 예외 유형만 기록한다. 원본 Docker inspect, 인증 값, 임의 label/environment 값과 전체 응답 본문은 기록하지 않는다. 이 실행 결과는 `passed`이며 응답 본문은 Artifact에 저장되지 않았다.
- 최신 Trivy v0.77.0은 두 이미지에서 Alpine 3.25.1 및 OS package 29개를 탐지했고 OS+library의 HIGH/CRITICAL 검사 단계가 성공했다. 이에 따라 검사 조건상 각 이미지에서 HIGH/CRITICAL finding은 0건이다. 로그에는 OS와 library별 분리 건수 및 vulnerability DB revision이 없어 해당 값은 미확인이다. CycloneDX runtime/Collector SBOM 생성과 업로드는 성공했다.
- 이 commit에서 실행된 workflow의 job별 분 올림 합계는 8 runner-minutes, 표준 Linux 요율 USD 0.006/min 적용 예상 compute 비용은 약 USD 0.048이다. 실제 청구액과 포함 사용량은 확인하지 못했다.

### Phase 3 준비도 최종 구분

- **A. 프론트엔드 개발: 가능.** Collector 기본 비활성화 상태에서도 기존 host metrics, service status, event, aggregation API 계약으로 UI 개발을 진행할 수 있다. MOCK과 실측 출처는 구분해야 하며 Collector/API response quality `UNKNOWN`/`STALE`도 화면에 나타내야 한다. 이는 Phase 3 착수 승인 자체를 뜻하지 않는다.
- **B. Docker 관제 운영: 불가/보류.** 짧은 격리 runner의 read-only projection만 검증했다. 운영 Collector는 기본 비활성화 상태를 유지하고 daemon 권한 경계는 Phase 8로 이관한다.
- **C. 전체 운영 배포: 미준비.** Ubuntu 실서버 호스트 수집과 운영 환경 확인이 미완료이며 Full Soak 90분 실행은 여전히 실패/미완료다. 새 cache/parallel 변경이 전체 장시간 workload에서 충분히 버텼다고 표시하지 않는다.

Full Soak은 이 작업에서 재실행하지 않았다. 운영 배포 전 Ubuntu 호스트에서 read-only 수집 범위 확인, Docker Authorization Plugin 또는 동등 daemon 권한 경계 검토/승인, 별도 승인된 90분 soak 및 SQLite/WAL/재시작 증거 수집이 필수다. Phase 3는 사용자가 별도로 승인하기 전 시작하지 않는다.
