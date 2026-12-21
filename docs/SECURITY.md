# Docker 및 Collector 보안 상태

HomePilot API는 Docker socket을 마운트하지 않는다. Docker Collector는 별도 `docker-collector` Compose profile로 opt-in이며 기본 실행에서 비활성이다. collector endpoint에는 최소 32자 bearer token, exact-path allowlist, 고정된 Docker GET 요청, 응답 projection, 제한된 동시 요청 및 timeout을 적용한다.

이 보호는 daemon 권한을 제한하지 않는다. Collector가 Docker socket을 가진 동안 프로세스 침해는 daemon 권한으로 이어질 수 있다. 운영 활성화는 금지한다. socket proxy도 proxy 침해 때 같은 socket 권한 위험이 있다. daemon Authorization Plugin은 경로/메서드 강제를 daemon에 둘 수 있지만 설치와 Docker 재시작이 필요하므로 승인 없이 Ubuntu 서버에서 적용하지 않는다.

실제 Docker 연동은 격리 GitHub-hosted runner에서만 검증한다. 운영 서버와 운영 credentials는 Actions에 연결하지 않는다. Collector/authorization plugin의 권한 경계와 Ubuntu 실서버 호환은 미검증이며 Phase 3 진입 조건을 충족하지 않는다.
# Phase 3 웹 UI 보안

- 브라우저 API 요청은 기존 관리자 HttpOnly/SameSite 세션 쿠키와 same-origin API를 사용합니다. 인증 token 또는 비밀번호는 `localStorage`/`sessionStorage`에 보관하지 않습니다.
- POST login/logout과 registry mutation은 기존 backend Origin 검증에 맡깁니다. 클라이언트에서 Origin 헤더를 임의 위조하지 않습니다.
- API 경로는 기존 `require_admin` 인증을 유지합니다. 화면 숨김만으로 권한을 부여하지 않습니다.
- frontend build stage는 정적 asset만 Python runtime에 복사합니다. Node/npm 도구는 runtime image에 없습니다.
- FastAPI SPA fallback은 `/api/`, health/readiness 및 API docs 경로와 분리하며 static directory 밖으로 나가는 경로를 거부합니다.
- Production 응답은 same-origin을 기본으로 하는 CSP, `nosniff`, frame 차단, 제한된 permissions policy를 반환합니다. Inline style이 현재 React UI에서 필요한 범위로 허용되어 있으며 inline script, object 및 외부 connect는 허용하지 않습니다. Vite source map은 배포하지 않습니다.
- 개발 포트는 127.0.0.1:5173, backend port는 127.0.0.1:8094입니다. 외부 바인딩 및 TLS 종료 변경은 하지 않습니다.
- 서비스 등록 target URL은 backend 허용 host/port 설정을 통과해야 합니다. UI를 SSRF 제어의 대체로 간주하지 않습니다.
- Docker Collector는 기본 비활성화입니다. 실제 Docker daemon 권한 경계는 Phase 8 전까지 운영 적용 보류입니다.
