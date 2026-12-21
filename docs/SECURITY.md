# Docker 및 Collector 보안 상태

HomePilot API는 Docker socket을 마운트하지 않는다. Docker Collector는 별도 `docker-collector` Compose profile로 opt-in이며 기본 실행에서 비활성이다. collector endpoint에는 최소 32자 bearer token, exact-path allowlist, 고정된 Docker GET 요청, 응답 projection, 제한된 동시 요청 및 timeout을 적용한다.

이 보호는 daemon 권한을 제한하지 않는다. Collector가 Docker socket을 가진 동안 프로세스 침해는 daemon 권한으로 이어질 수 있다. 운영 활성화는 금지한다. socket proxy도 proxy 침해 때 같은 socket 권한 위험이 있다. daemon Authorization Plugin은 경로/메서드 강제를 daemon에 둘 수 있지만 설치와 Docker 재시작이 필요하므로 승인 없이 Ubuntu 서버에서 적용하지 않는다.

실제 Docker 연동은 격리 GitHub-hosted runner에서만 검증한다. 운영 서버와 운영 credentials는 Actions에 연결하지 않는다. Collector/authorization plugin의 권한 경계와 Ubuntu 실서버 호환은 미검증이며 Phase 3 진입 조건을 충족하지 않는다.
