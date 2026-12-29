# HomePilot

HomePilot은 개인 홈서버에서 운영하는 서비스의 상태와 호스트 지표를 모아 보여주는 관리 플랫폼이다. 서비스 상태, 작업 진행, 이벤트와 복구 정보를 한곳에서 확인하고 가상 사무실 화면에서 서비스별 상태를 살펴볼 수 있다.

현재 프로젝트에는 FastAPI 백엔드, React/TypeScript 웹 화면, SQLite 저장소와 Docker Compose 개발/배포 구성이 있다. Docker 관제와 복구 실행은 권한 경계가 검증되기 전까지 운영에서 기본 비활성화한다. 실제 Ubuntu 운영 서버 배포 여부는 Phase 8 운영 검증 결과를 따른다.

## 개발 화면

가상 사무실과 화면 설정은 인증된 앱의 가상 사무실 페이지에서 확인할 수 있다. 격리된 합성 데이터 데모는 `http://127.0.0.1:8095/demo/office`에서 제공한다.

```powershell
docker compose -f deploy/compose.demo.yaml --env-file .env.demo.example config --quiet
docker compose -f deploy/compose.demo.yaml --env-file .env.demo.example up --build -d
```

데모는 자체 Compose project와 DB volume을 사용한다. 시나리오 데이터는 브라우저에서 생성되며 실제 API나 서비스를 관측하지 않는다. 상세 경계와 중지 방법은 [데모 모드](docs/DEMO_MODE.md)를 확인한다.

## 개발 실행

Frontend를 실행하려면 Node.js 24.19 계열과 lockfile에 고정된 의존성을 사용한다.

```powershell
cd frontend
npm ci
npm run dev
```

Backend 및 Docker 개발/테스트 방법은 [개발 문서](docs/DEVELOPMENT_ENVIRONMENT.md), API는 [API 참고](docs/API_REFERENCE.md)를 확인한다. 로컬 환경의 실제 값은 `.env`에 두며 Git에 추가하지 않는다.

## 설계 및 운영 문서

- [아키텍처](docs/ARCHITECTURE.md)
- [보안](docs/SECURITY.md)
- [배포 계획](docs/DEPLOYMENT_PLAN.md)
- [Phase 8 배포 결과](docs/PHASE_8_REPORT.md)
- [Phase 8 UI 보완 결과](docs/PHASE_8_UI_REPORT.md)
- [가상 사무실](docs/VIRTUAL_OFFICE.md)
- [사용자 화면 설정](docs/USER_SETTINGS.md)
- [PWA 및 캐시 경계](docs/PWA.md)
- [제품 범위 점검](docs/HOMEPILOT_PRODUCT_AUDIT.md)

## 안전 원칙

- 운영 서비스 설정, 데이터, 네트워크와 볼륨을 변경하지 않는다.
- Docker socket을 HomePilot API 컨테이너에 직접 연결하지 않는다.
- 실제 서비스 상태를 확인할 수 없을 때 정상으로 추정하지 않는다.
- 외부 공개, 운영 배포, Docker 제어, 자동 복구 및 실제 알림은 별도 승인과 운영 검증이 필요하다.
- 비밀번호, token, 실제 호스트 주소와 운영 민감정보를 Git에 저장하지 않는다.
