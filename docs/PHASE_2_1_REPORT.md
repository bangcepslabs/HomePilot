# Phase 2-1 구현 및 검증 보고서

작성일: 2026-12-21 (Asia/Seoul)

## 1. Phase 2 전달 상태

- 승인 커밋 `38a76de9dabde930364abce6a812101c18c792da`를 `feature/phase-2-service-monitoring`에 push했고 로컬/원격 SHA가 일치했습니다.
- GitHub Actions [run 50700581884](https://github.com/bangcepslabs/HomePilot/actions/runs/50700581884)는 성공했습니다.
- Phase 2-1 브랜치는 성공 커밋에서 분기했습니다.

## 2. Docker Collector

별도 opt-in 프로세스, 내부 전용 네트워크, HomePilot API와의 socket 분리를 구현했습니다. Collector는 non-root와 bearer-token 인증을 사용하며 고정된 Docker GET 경로 목록에서 컨테이너 목록을 가져오고 inspect/stats를 투영합니다. Env, raw inspect, 임의 label, 경로, command, health log는 응답에서 제거됩니다. 제어 메서드는 제공하지 않습니다. 기본 상태는 collector 미설정이며 `UNAVAILABLE` / `NOT_CONFIGURED`입니다. 후보 조회는 사용자 동의 없는 등록을 하지 않습니다. Compose project/service가 제공되면 logical ID가 이 조합에 기반합니다.

Docker socket 접근은 여전히 daemon 전체 권한에 가까운 민감 권한입니다. `read_only` mount는 API 권한 제한이 아닙니다. 개발 Docker daemon에 운영 프로젝트 컨테이너가 있어 실 daemon 연동 테스트를 실행하지 않았습니다. 격리 Linux daemon에서 보안 경계 및 runtime 결과를 검증하기 전에는 실 collector를 운영에 활성화할 수 없습니다.

## 3. 서비스 계약 확인

- BlogPilot source: `/health`는 생존 확인만 제공. Generation job detail은 개별 job 조회이며 worker 상태/발행 이력 집계 API가 아닙니다. Admin Tistory status는 필요한 상태를 일부 제공하지만 세션 인증이 필요합니다. worker route 계약은 token을 별도 요구합니다. 어떤 운영 endpoint도 호출하지 않았습니다.
- PublicHub source: 공개 `/api/v1/health`는 DB 상태 확인. collection run API는 admin 전용입니다. 공개된 마지막 수집 성공/실패 계약은 확인되지 않았습니다.
- Immich 공식 API: `/api/server/ping`은 health 확인용입니다. 공식 Jobs and Workers 문서는 관리자 Jobs UI를 설명하지만 안정적인 외부 job status 계약은 확인하지 못했습니다.
- 실제 adapter 호출이나 서비스 변경은 없었습니다.

## 4. 보관 정책 및 SQLite

원본 7일, 정상 Health Check 이력 7일, 이벤트 365일 설정 기본값과 500행 batch cleanup을 적용했습니다. 최신 service observation은 보존합니다. 관리자용 `GET /api/v1/retention/preview`는 raw/health/event 예상 삭제 행 수만 계산하고 삭제하지 않습니다. 5분/시간/일 aggregate tables, rollups 및 normal/incident 구분 정책은 미완료입니다. SQLite WAL/busy-timeout 설정은 유지했고, before/after 장기 측정은 수행하지 않았습니다. DB와 WAL 분리 크기 및 논리 증가량 비교는 미완료입니다. 상세 [SQLITE_MAINTENANCE.md](SQLITE_MAINTENANCE.md).

## 5. 검증 결과

| 항목 | 결과 |
| --- | --- |
| Pytest (Docker) | 35 passed |
| Ruff (Docker) | All checks passed |
| Compose config | `docker compose config --quiet` 실행, 성공 |
| Runtime/test image build | 성공. runtime image ID `sha256:3687a2d2fd907adf20623be77c605d0ce498b22d3c3da09695ec4ad0c9c9c54c`; Trivy image metadata size 102,672,896 bytes |
| Collector sanitization/method negative tests | pytest 부정 테스트 통과. 운영 daemon 연동은 미검증 |
| pip-audit runtime/dev | 두 lock 모두 No known vulnerabilities found |
| Gitleaks | v8.30.0; staged file 복사본 directory 스캔에서 no leaks found |
| Trivy OS/library | v0.77.0, DB v2 updated 2026-12-20T19:07:01Z, downloaded 2026-12-21T00:54:21Z; scan completed 2026-12-21T00:54:23Z. Final runtime image: OS/library vulnerabilities 0 |
| SBOM | Syft v1.58.0 CycloneDX 1.7 JSON, final image 기준 |
| Container smoke | HomePilot 전용 Compose project에서 `/health`=ok, `/ready`=ready, image healthcheck healthy. App container stopped after check; dedicated `homepilot-phase2-1_data` volume preserved |
| API/restart/data persistence | pytest API/SQLite checks passed; separate container restart persistence test not run |
| soak (5/10/30 services, 15/15/60m) | 미실행 |
| collector disconnect/recovery, service fail/recovery | 미실행 |
| 기존 서비스 비변경 | 확인: 운영 서비스 대상 요청/명령 실행 안 함 |

장기 테스트는 운영 서비스와 분리된 Docker daemon 및 테스트 전용 인증정보 입력 경로가 필요합니다. 서비스 5개/10개 각각 15분, 30개 60분 soak, API latency/resource/file growth sampling은 미실행입니다. Phase 2 테스트 인증정보를 재사용하지 않았습니다. Runtime image는 `docker image inspect` 기준 34,866,159 bytes(약 33.2 MiB), Trivy manifest metadata 기준 102,672,896 bytes입니다. 두 값은 서로 다른 Docker size 집계이며 이전 Phase 이미지와 비교 테스트를 하지 않았습니다.

## 6. 임시 인증정보

다음 Phase 2 테스트 흔적은 자동 정리 시 정책 차단을 받아 제거하지 않았습니다. 우회 삭제를 시도하지 않았으며 재사용하지 않습니다.

- `data/.phase2-soak-password.tmp`
- 볼륨 `homepilot-phase2-soak-final_data` 내 `/data/.phase2-test-credential`

수동 정리와 해당 테스트 계정 인증정보 폐기 여부 확인이 필요합니다. 실제 비밀번호는 이 보고서에 포함하지 않았습니다.

## 7. Phase 2-1 판정

현재 변경은 opt-in Collector projection, batched retention cleanup, delete preview, 보안/계약 문서입니다. Aggregate 요구사항과 실 daemon/soak 검증이 미완료여서 Phase 2-1 완료 또는 Phase 3 진입 가능으로 판정하지 않습니다. 검증을 마친 변경은 이 브랜치에 로컬 커밋했으며 push는 승인받지 않아 진행하지 않았습니다. Phase 3는 시작하지 않습니다.

Gitleaks scan용 staged source 사본(`artifacts/verification/gitleaks-staged/`)은 도구의 자동 삭제 검토가 차단되어 로컬에 남아 있습니다. 이 경로는 `.gitignore` 처리되어 커밋에 들어가지 않습니다. 자동 승인 정책을 우회하지 않았습니다.
