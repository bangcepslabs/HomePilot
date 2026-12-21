# 보안 설계

## 기본 경계와 인증

- 기본 바인딩은 `127.0.0.1`. LAN, reverse proxy, 외부 공개는 위협 검토와 별도 승인 후 고려합니다.
- 초기 관제는 읽기 전용이며 비특권 사용자, 최소 capability, no-new-privileges, 자원 제한과 읽기 전용 root filesystem을 검토합니다.
- 초기 관리자 암호를 내장하지 않습니다. 최초 설정은 로컬 CLI로 하고 비밀번호는 Argon2id 같은 강한 단방향 해시로 저장합니다.
- 세션은 HttpOnly, SameSite, 만료·폐기·회전, CSRF 방어를 적용합니다. HTTPS에서는 Secure cookie를 사용합니다. 요청별 권한을 서버에서 검사합니다.
- WebSocket handshake에서 세션과 Origin을 확인하고 미인증 연결은 거부합니다. URL query에 자격증명을 넣지 않고 세션 폐기 시 연결을 끊습니다.
- 로그인 실패는 계정별 SQLite 잠금 횟수와 잠금 기간으로 제한합니다. 현재는 단일 관리자/단일 프로세스 운영을 전제로 합니다. JSON 크기, polling, 연결 수, 보존량에도 상한을 둡니다.

## 네트워크와 SSRF

- health check는 관리자 설정과 대상 allowlist만 사용하고 임의 URL을 받지 않습니다.
- loopback, link-local, metadata, multicast 및 승인되지 않은 사설 주소를 차단합니다. DNS 해석 후 IPv4/IPv6 실제 주소를 검증하고 redirect는 금지하거나 각 hop을 재검증합니다.
- 짧은 connect/read timeout, 응답 크기 제한, 허용된 GET method, TLS 인증서 검증을 적용합니다. 외부 연결은 필요한 목적지로 egress를 제한합니다.
- 외부 공개와 Docker daemon TCP 수신을 켜지 않습니다.

Phase 2 HTTP Health Check 대상은 관리자 인증 API를 통해서만 등록하고 `HOMEPILOT_HEALTH_ALLOWED_TARGETS`의 정확한 host:port 항목과 일치해야 합니다. 허용 항목 기본값은 빈 목록입니다. HTTP/HTTPS 이외 scheme, 사용자정보, query, fragment, metadata 이름/주소는 거부합니다. 각 검사에서 DNS를 해석하고 결과 IP에 직접 연결해 DNS rebinding으로 다른 주소에 연결되지 않게 합니다. 명시적으로 허용된 private/loopback 주소는 사설망 관제 용도로 사용할 수 있습니다. HTTPS 인증서 검증을 유지하고 redirect는 따라가지 않습니다. 응답 본문은 최대 4097바이트만 읽어 폐기하며 DB나 로그에 저장하지 않습니다. 연결 동시성, timeout, 조회 대상 수, 검사 interval은 상한이 있습니다.

## Docker API 접근

Docker 소켓은 `:ro` 마운트만으로 안전해지지 않습니다. 소켓 사용 권한은 데몬 API와 호스트에 대한 강한 권한을 부여할 수 있습니다. 앱 컨테이너에 raw socket을 직접 연결하지 않습니다. Phase 2 구현은 실제 socket/proxy/agent에 연결하지 않고, API에서 Docker 결과를 `UNAVAILABLE`/`NOT_CONFIGURED`로 표현합니다.

대안 비교는 [Docker 관제 설계](DOCKER_MONITORING.md)에 기록합니다. 제한 API Proxy는 endpoint allowlist 외에도 `inspect`의 Env/config 및 labels 제거가 필요하며, path/method 필터만으로 민감 응답을 막지 못합니다. 별도 collector는 socket 접근 권한을 강하게 보유하므로 프로세스 격리, 이미지 검사, 응답 필드 allowlist, API 경계 검증이 필요합니다. Host Agent도 Docker socket을 사용하는 순간 해당 호스트의 강한 권한을 갖습니다. 이 저장소에서는 안전한 배포 경계를 확인하지 못했으므로 실제 접속을 의도적으로 보류합니다.

## 비밀, 로그, 감사와 미래 제어

- `.env`, 인증서, 토큰, DB와 로그를 Git에서 제외합니다. 예시 파일은 빈 값과 설명만 둡니다. 비밀은 보호된 환경변수 또는 Compose secrets로 주입합니다.
- 쿠키, 토큰, API key, Authorization 및 민감 URL query를 로그에서 마스킹합니다.
- 로그인 성공/실패, 설정 변경, 향후 제어 요청의 주체·시각·결과를 감사 기록에 남기되 비밀과 payload는 기록하지 않습니다. 보존과 무결성 정책을 정의합니다.
- 향후 서비스 제어는 승인, 재인증, 대상/명령 allowlist, 감사 로그, 실패·취소 절차를 마련하기 전까지 구현하지 않습니다.
- SQLite/로그 권한, 암호화 백업, 보존 기간, 복구 절차는 배포 전에 정합니다.

Phase 1에는 관리자 초기 계정 생성과 암호 재설정을 위한 로컬 CLI가 있습니다. 암호는 Argon2id로 해시하고, 무작위 세션 token은 해시만 DB에 저장합니다. 로그아웃은 현재 세션을 폐기하며 암호 변경은 해당 관리자의 기존 세션을 폐기합니다. 브라우저 login/logout 요청은 same-origin `Origin`을 확인하고 쿠키는 HttpOnly/SameSite=Strict, 만료 시간을 설정합니다. 개발 Compose의 Secure 미설정은 HTTP localhost 전용 예외입니다. Production 설정은 Secure cookie를 강제합니다.

관리자 자격증명은 개발 환경/운영 환경 모두 Git이나 Compose environment에 전달하지 않습니다. CLI의 대화형 암호 입력을 사용합니다. 현재 로그인 잠금은 계정별 실패 카운터로, IP별 전역 한도/감사 로그는 아직 구현되지 않았습니다. 외부 공개 전에는 HTTPS reverse proxy, 프록시 신뢰 범위, IP 기반 속도 제한 및 감사 보존을 추가 검토해야 합니다.

## 외부 장애

알림은 비동기 실행, timeout, 재시도 제한, backoff와 중복 억제를 사용합니다. 외부 장애가 로컬 수집·저장·화면을 막지 않아야 합니다.



## 개발 Compose 네트워크

HomePilot은 자체 프로젝트 전용 bridge 네트워크를 사용하며 호스트 게시 주소는 `127.0.0.1:8093`으로 제한합니다. 현재 개발 PC에서 8093은 BlogPilot이 사용하고 있으므로 테스트 프로젝트에는 별도 localhost 포트를 사용합니다. Docker Desktop과 Docker Engine 29.5.3 조합에서 `internal: true` 네트워크에만 연결한 서비스의 포트 게시가 실제로 열리지 않는 동작을 확인해 이 설정을 사용하지 않습니다. 이 bridge는 기본적으로 outbound 연결을 차단하지 않습니다. Phase 2 HTTP 검사기는 명시된 host:port allowlist 외에는 연결하지 않으며 metadata 주소를 거부하고 DNS 결과 IP에 고정해 연결합니다. 실제 운영 egress 통제는 별도 firewall/네트워크 정책으로 강화해야 합니다.
# Phase 2-1 Docker boundary

HomePilot API has no Docker socket mount. The optional isolated collector uses an internal bearer token and runs non-root with all capabilities dropped. It is still a trusted high-privilege component: socket read-only mount flags do not make Docker API calls read-only. It has a fixed GET route set and projection allowlist, but a collector compromise can reach the full daemon API. Do not enable on a host containing operational containers until an isolated daemon or daemon-side authorization boundary is approved. Unsupported/unreachable collector responses remain UNAVAILABLE/NOT_CONFIGURED. Discovery is advisory and requires an explicit user registration step.
