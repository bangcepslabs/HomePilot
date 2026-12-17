# 보안 설계

## 기본 경계와 인증

- 기본 바인딩은 `127.0.0.1`. LAN, reverse proxy, 외부 공개는 위협 검토와 별도 승인 후 고려합니다.
- 초기 관제는 읽기 전용이며 비특권 사용자, 최소 capability, no-new-privileges, 자원 제한과 읽기 전용 root filesystem을 검토합니다.
- 초기 관리자 암호를 내장하지 않습니다. 최초 설정은 로컬 CLI로 하고 비밀번호는 Argon2id 같은 강한 단방향 해시로 저장합니다.
- 세션은 HttpOnly, SameSite, 만료·폐기·회전, CSRF 방어를 적용합니다. HTTPS에서는 Secure cookie를 사용합니다. 요청별 권한을 서버에서 검사합니다.
- WebSocket handshake에서 세션과 Origin을 확인하고 미인증 연결은 거부합니다. URL query에 자격증명을 넣지 않고 세션 폐기 시 연결을 끊습니다.
- 로그인/상태 변경 endpoint에 계정 및 IP별 요청 제한과 timeout을 두고 JSON 크기, polling, 연결 수, 보존량을 제한합니다.

## 네트워크와 SSRF

- health check는 관리자 설정과 대상 allowlist만 사용하고 임의 URL을 받지 않습니다.
- loopback, link-local, metadata, multicast 및 승인되지 않은 사설 주소를 차단합니다. DNS 해석 후 IPv4/IPv6 실제 주소를 검증하고 redirect는 금지하거나 각 hop을 재검증합니다.
- 짧은 connect/read timeout, 응답 크기 제한, 허용된 GET method, TLS 인증서 검증을 적용합니다. 외부 연결은 필요한 목적지로 egress를 제한합니다.
- 외부 공개와 Docker daemon TCP 수신을 켜지 않습니다.

## Docker API 접근

Docker 소켓은 `:ro` 마운트만으로 안전해지지 않습니다. 소켓 사용 권한은 데몬 API와 호스트에 대한 강한 권한을 부여할 수 있습니다. 앱 컨테이너에 raw socket을 직접 연결하지 않습니다.

후보 구조는 소켓을 별도 최소 권한 collector/proxy에만 제공하고, HomePilot은 격리된 전용 네트워크에서 컨테이너 목록/상세 조회 등 필요한 GET 경로만 접근하는 방식입니다. create/start/exec/attach/delete, archive, 플러그인·볼륨·네트워크 변경 API는 차단합니다. 이벤트 경로도 필요한 범위만 허용합니다. proxy 자체가 신뢰 경계이며 버전 고정·감사·우회 테스트가 필요하고 완전한 격리를 보장하지 않습니다. 대안은 호스트에서 좁은 요약 정보를 전달하는 비특권 수집기입니다. Docker CLI도 동일 소켓 권한을 사용하므로 안전한 대안이 아닙니다.

## 비밀, 로그, 감사와 미래 제어

- `.env`, 인증서, 토큰, DB와 로그를 Git에서 제외합니다. 예시 파일은 빈 값과 설명만 둡니다. 비밀은 보호된 환경변수 또는 Compose secrets로 주입합니다.
- 쿠키, 토큰, API key, Authorization 및 민감 URL query를 로그에서 마스킹합니다.
- 로그인 성공/실패, 설정 변경, 향후 제어 요청의 주체·시각·결과를 감사 기록에 남기되 비밀과 payload는 기록하지 않습니다. 보존과 무결성 정책을 정의합니다.
- 향후 서비스 제어는 승인, 재인증, 대상/명령 allowlist, 감사 로그, 실패·취소 절차를 마련하기 전까지 구현하지 않습니다.
- SQLite/로그 권한, 암호화 백업, 보존 기간, 복구 절차는 배포 전에 정합니다.

## 외부 장애

알림은 비동기 실행, timeout, 재시도 제한, backoff와 중복 억제를 사용합니다. 외부 장애가 로컬 수집·저장·화면을 막지 않아야 합니다.
