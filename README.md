# HomePilot

HomePilot은 Ubuntu 홈서버와 그 위에서 운영하는 Docker 및 개인 서비스를 한 화면에서 살펴보기 위한 홈랩 통합 관제 시스템입니다. 서버 메트릭, 컨테이너 상태, 서비스별 상태를 읽기 전용으로 모으고, 현재 상황을 일반 대시보드와 향후 2D 가상 사무실 화면에 함께 표현하는 것이 목표입니다. 캐릭터의 행동은 실제 서비스 및 작업 상태를 반영해야 합니다.

## 현재 단계

Phase 8-A는 Ubuntu CLI 배포를 준비합니다. 운영 Compose와 스크립트, SQLite 백업 및 보수적 롤백 절차를 준비 중이며 실제 Ubuntu 운영 배포는 하지 않았습니다. Docker Collector, 운영 Executor, 자동 복구, Codex CLI 및 외부 알림은 꺼진 상태로 유지합니다.

## 운영 원칙

- 초기 관제는 읽기 전용이며, 기존 서비스의 설정·데이터·네트워크·볼륨을 변경하지 않습니다.
- 기본 기능은 유료 AI API 또는 외부 서비스에 의존하지 않습니다.
- 서비스 상태를 확인하지 못하면 정상으로 취급하지 않습니다.
- Windows는 개발 환경, Ubuntu CLI는 최종 운영 환경입니다.
- 접근은 localhost에 한정하고 외부 공개는 별도 보안 검토 이후에만 고려합니다.
- 설정 기반 서비스 등록, 모바일 대응, 재부팅 후 재시작을 목표로 합니다.

## Ubuntu 운영 배포 준비

Phase 8-A에서는 Ubuntu용 전용 Compose와 운영 스크립트를 준비했습니다. 실제 서버 배포는 수행하지 않았으며, immutable runtime image digest 및 TLS reverse proxy가 준비되기 전에는 운영 기동하지 않습니다. 자세한 설치, 업데이트, backup/restore 및 rollback 절차는 [배포](docs/DEPLOYMENT.md), [운영](docs/OPERATIONS.md), [백업/복원](docs/BACKUP_RESTORE.md), [롤백](docs/ROLLBACK.md)를 참고하세요. [Phase 8 보고서](docs/PHASE_8_REPORT.md)는 실제 검증 상태를 구분해 기록합니다.

## 문서

- [프로젝트 개요](docs/PROJECT_OVERVIEW.md)
- [요구사항](docs/REQUIREMENTS.md)
- [아키텍처](docs/ARCHITECTURE.md)
- [로드맵](docs/ROADMAP.md)
- [보안 설계](docs/SECURITY.md)
- [개발 환경 조사](docs/DEVELOPMENT_ENVIRONMENT.md)
- [배포 계획](docs/DEPLOYMENT_PLAN.md)
- [서비스 연동](docs/SERVICE_INTEGRATION.md)
- [Phase 0 보고서](docs/PHASE_0_REPORT.md)
- [API 참조](docs/API_REFERENCE.md)
- [호스트 모니터링](docs/HOST_MONITORING.md)
- [데이터베이스](docs/DATABASE.md)
- [Phase 1 보고서](docs/PHASE_1_REPORT.md)
- [서비스 레지스트리](docs/SERVICE_REGISTRY.md)
- [Docker 관제](docs/DOCKER_MONITORING.md)
- [HTTP Health Check](docs/HEALTH_CHECK.md)
- [서비스 Adapter](docs/SERVICE_ADAPTERS.md)
- [캐릭터 상태 모델](docs/CHARACTER_STATE_MODEL.md)
- [이벤트 엔진](docs/EVENT_ENGINE.md)
- [Phase 2 보고서](docs/PHASE_2_REPORT.md)
- [개발자 지침](AGENTS.md)
- [프런트엔드 구조](docs/FRONTEND_ARCHITECTURE.md)
- [UI 디자인 시스템](docs/UI_DESIGN_SYSTEM.md)
- [Phase 8 UI 제품 완성도 보고서](docs/PHASE_8_UI_REPORT.md)
- [가상 사무실](docs/VIRTUAL_OFFICE.md)
- [캐릭터 및 시각 자산](docs/CHARACTER_ASSETS.md)
- [사용자 설정](docs/USER_SETTINGS.md)
- [Demo 모드](docs/DEMO_MODE.md)
- [PWA 구성](docs/PWA.md)
- [대시보드 사용 안내](docs/DASHBOARD_GUIDE.md)
- [프런트엔드 검증](docs/FRONTEND_TESTING.md)
- [Phase 3 보고서](docs/PHASE_3_REPORT.md)

## 후보 기술

Backend는 Python 3.13.18, FastAPI/Pydantic, SQLAlchemy/Alembic, psutil, SQLite를 사용합니다. Python 패키지는 잠금 파일로 고정하고 Docker 런타임은 Python 3.13.18 Alpine 3.25.1 공식 이미지 digest에 고정했습니다. Frontend는 Node 24.19.0 빌드 단계에서 정적 파일을 만들며 Node 런타임은 배포 이미지에 포함하지 않습니다. React/TypeScript와 Vite 버전 및 선택 근거는 [프런트엔드 아키텍처](docs/FRONTEND_ARCHITECTURE.md)를 참고하세요.

## 로컬 실행

Windows + Docker 개발 환경에서는 저장소 루트에서 실행합니다.

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose run --rm app python -m homepilot.cli bootstrap-admin --username admin
```

관리자 암호는 프롬프트로 입력하며 저장소에 기록되지 않습니다. Compose는 `127.0.0.1:8094`에 바인딩합니다. Vite 개발 화면은 `http://127.0.0.1:5173`에서 열고 API를 8094로 proxy합니다. 8093은 기존 BlogPilot 용도로 유지합니다. 개발 Compose의 collector는 Docker Desktop의 Linux 컨테이너 범위만 측정하며 Windows 호스트 메트릭이 아닙니다. [개발 실행과 Ubuntu 확인 절차](docs/DEVELOPMENT_ENVIRONMENT.md), [API 사용 예](docs/API_REFERENCE.md)를 참고하세요.

로컬 개발은 루트 `compose.yaml`을 사용합니다. 운영 준비 구성은 별도 `deploy/compose.yaml`이며 루트 개발 Compose overlay가 아닙니다. 실제 Ubuntu 포트, host agent 연동, TLS reverse proxy 및 재부팅 동작은 아직 검증되지 않았습니다.
## Phase 4: 가상 사무실

등록된 서비스의 실제 API 상태를 2D 가상 사무실과 접근 가능한 HTML 목록으로 확인할 수 있습니다. PixiJS 화면은 `/office` 경로에서만 지연 로딩됩니다. Health와 작업 상태를 별도로 표시하며, 오래된 관측을 작업 중으로 표현하지 않습니다. Docker Collector는 계속 기본 비활성 상태입니다.

- [가상 사무실 아키텍처](docs/VIRTUAL_OFFICE_ARCHITECTURE.md)
- [캐릭터 상태 매핑](docs/CHARACTER_STATE_MAPPING.md)
- [에셋 및 라이선스](docs/ASSET_LICENSES.md)
- [Phase 4 보고서](docs/PHASE_4_REPORT.md)

## Phase 8 UI 보완

대시보드 위젯 설정, 집중 보기, 가상 사무실 장면 및 정적 자산만 캐시하는 PWA 기반을 추가했습니다. 설정은 브라우저 localStorage에 저장됩니다. 독립 Demo Compose/DB와 사용자별 캐릭터·배치 편집은 아직 제공하지 않습니다. 상세 결과와 미완료 검증은 [Phase 8 UI 보고서](docs/PHASE_8_UI_REPORT.md), [Demo 상태](docs/DEMO_MODE.md), [PWA 정책](docs/PWA.md)를 참고하세요.

## Phase 6: 복구 요청 및 감사

복구 관리 화면과 안전 정책, 관리자 재인증, Dry Run, 요청/승인 기록, 유지보수 알림 억제를 제공합니다. 기본 실행 모드는 DRY_RUN이며 executor와 자동 복구는 꺼져 있습니다. 이번 단계의 Mock 실행기는 TEST 환경에서만 동작하고 실제 서비스나 Docker를 변경하지 않습니다.

- [복구 아키텍처](docs/RECOVERY_ARCHITECTURE.md)
- [복구 정책](docs/RECOVERY_POLICIES.md)
- [실행기 보안 경계](docs/ACTION_EXECUTOR_SECURITY.md)
- [유지보수 구간](docs/MAINTENANCE_MODE.md)
- [감사 로그](docs/AUDIT_LOG.md)
- [Phase 6 보고서](docs/PHASE_6_REPORT.md)
## 통계 분석

관리자 로그인 후 **통계 분석** 화면에서 관측 기반 이상 징후, 자원 추세와 장애/복구 통계를 볼 수 있습니다. 이 기능은 AI가 아니며 읽기 전용 분석만 수행합니다. 설정과 알고리즘은 [이상 징후 탐지 문서](docs/ANOMALY_DETECTION.md), [분석 구조](docs/ANALYSIS_ARCHITECTURE.md), [API 참조](docs/API_REFERENCE.md)를 확인하세요.

## Phase 7-B AI ??

?? Provider? ?? AI ??? ?? Rule Provider?. ??? ???? ?? ??? ???? ??/?? ???? ??? ? ??. Mock? TEST ???? Codex CLI? ?? ?????. AI ??? ?? ?? ????? ???? ?? ?? ??? ????. ?? ??? docs/AI_PROVIDER_ARCHITECTURE.md ? docs/AI_EXECUTION_SECURITY.md? ????.

### AI ?? ??

Phase 7? ?? ??, AI job/report ? Provider ??? ? ??? ???? ??? ? ??? ?????. ?? ??? Rule Provider?? Codex CLI? ?? ???? ?????. ??? ?? API ???? ???? ???? ?? ?? ? ??? ?????. AI ?? ?? ???? ??? Health? ??? ??? ?????.


## Phase 8-B 보안 경계

운영 기본값은 localhost 접근, 관리자 인증 필수, Host Agent·Docker Collector·Recovery Executor·자동 복구·Codex·외부 알림 비활성화입니다. Host Agent, Docker 접근 권한과 Executor의 실제 Ubuntu 검증은 완료로 표시하지 않습니다. 상세 내용은 `docs/PHASE_8_REPORT.md`, `docs/HOST_AGENT.md`, `docs/DOCKER_AUTHORIZATION.md`를 참고하세요.

Phase 8-C에서 추가한 Adapter, 알림 secret-file 처리, durable replay primitive 및 미완료 운영 권한 경계는 [Phase 8-C 보고서](docs/PHASE_8_C_REPORT.md)에 정리했습니다. 실제 운영 연동은 검증되지 않았습니다.
