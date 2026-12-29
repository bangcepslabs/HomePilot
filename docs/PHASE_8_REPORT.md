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
