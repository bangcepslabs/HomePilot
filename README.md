# HomePilot

HomePilot은 Ubuntu 홈서버와 그 위에서 운영하는 Docker 및 개인 서비스를 한 화면에서 살펴보기 위한 홈랩 통합 관제 시스템입니다. 서버 메트릭, 컨테이너 상태, 서비스별 상태를 읽기 전용으로 모으고, 현재 상황을 일반 대시보드와 향후 2D 가상 사무실 화면에 함께 표현하는 것이 목표입니다. 캐릭터의 행동은 실제 서비스 및 작업 상태를 반영해야 합니다.

## 현재 단계

Phase 0에서는 프로젝트 기반 문서와 설계를 정리합니다. API, 대시보드, 캐릭터 애니메이션과 실제 서버 연동은 아직 구현하지 않았습니다. 운영 정보와 비밀 값은 저장소에 넣지 않습니다.

## 운영 원칙

- 초기 관제는 읽기 전용이며, 기존 서비스의 설정·데이터·네트워크·볼륨을 변경하지 않습니다.
- 기본 기능은 유료 AI API 또는 외부 서비스에 의존하지 않습니다.
- 서비스 상태를 확인하지 못하면 정상으로 취급하지 않습니다.
- Windows는 개발 환경, Ubuntu CLI는 최종 운영 환경입니다.
- 접근은 localhost에 한정하고 외부 공개는 별도 보안 검토 이후에만 고려합니다.
- 설정 기반 서비스 등록, 모바일 대응, 재부팅 후 자동 실행을 목표로 합니다.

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
- [개발자 지침](AGENTS.md)

## 후보 기술

초기 후보는 Python/FastAPI/Pydantic, SQLAlchemy/Alembic, psutil, React/TypeScript/Vite, SQLite, Docker Compose입니다. 세부 선택 근거와 검증 필요 사항은 [아키텍처 문서](docs/ARCHITECTURE.md)를 참고하세요. 버전 및 운영 전제는 Phase 1에서 Ubuntu 대상 확인 후 고정합니다.

## 로컬 실행

아직 실행 가능한 애플리케이션이 없습니다. 개발 환경 요구사항과 Ubuntu 확인 명령은 [개발 환경 조사](docs/DEVELOPMENT_ENVIRONMENT.md), 배포 설계는 [배포 계획](docs/DEPLOYMENT_PLAN.md)에 정리했습니다.
