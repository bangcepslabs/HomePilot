# Docker 및 Collector 보안 상태

HomePilot API와 일반 Collector에는 Docker Socket을 마운트하지 않는다. opt-in `docker-collector` profile의 Gateway도 Socket을 마운트하지 않고 hostname 검증 mTLS로 daemon에 접속한다. Gateway는 독립 bearer token과 고정된 Docker Engine GET 경로 3종만 처리하고, 응답을 Collector 전용 allowlist DTO로 다시 만든다. 임의 labels, environment, mounts, health log text, network 이름 및 원본 inspect JSON은 Gateway 밖으로 전달하지 않는다. TLS endpoint, CA, client certificate 또는 private key 설정이 비어 있으면 Gateway는 시작하지 않는다. readiness는 Collector identity가 bodyless create route에서 daemon AuthZ deny를 받는 것도 검사한다. 따라서 이 profile은 AuthZ enforcement가 확인되지 않으면 healthy 상태가 되지 않는다. runner-local Unix socket 경로는 GitHub Actions 통합 테스트에서만 허용한다.

Gateway는 프로세스 수준 요청 allowlist이며 daemon 권한 경계가 아니다. Collector 침해만으로 Socket에 직접 접근하지 못하도록 분리했지만 Gateway 침해 시 daemon-wide 권한이 남는다. 운영 활성화는 금지한다. Docker read-only bind mount도 daemon 권한을 제한하지 않는다. daemon Authorization Plugin 등 daemon 측 enforcement는 Ubuntu 운영 검증 전까지 미완료다.

실제 Docker 연동은 격리 GitHub-hosted runner에서만 검증한다. 운영 서버와 운영 credentials는 Actions에 연결하지 않는다. Gateway allowlist/응답 projection과 mTLS transport를 disposable Docker daemon AuthZ plugin 앞에서 검증한다. TLS Collector identity의 고정 list/inspect/stats 허용, Gateway DTO 민감정보 제거, 잘못된 Gateway token 및 write method 거부, create 거부, unknown identity 및 encoded path 거부를 확인한다. 관리자 TLS subject는 기본 설정에서 전권 허용되지 않는다. `HOMEPILOT_DOCKER_AUTHZ_ADMIN_SUBJECT`를 명시한 경우 그 identity는 daemon HTTP API 전권을 받으므로 운영 설정에는 두지 않는다. Docker AuthZ는 native gRPC 및 HTTP Upgrade 이후 stream을 제한하지 않으며, Gateway 침해 시 허용된 collector credentials를 통한 daemon 조회 권한이 남는다. Ubuntu 운영 권한 경계와 운영 활성 조건은 미완료다.

## Phase 8-A 운영 배포 기본값

운영용 Compose는 API만 기동하며 Docker socket, Collector, Executor를 포함하지 않는다. 포트 8094는 `127.0.0.1`에만 게시한다. Codex provider는 `RULE`, Codex CLI와 자동 복구는 꺼져 있고, Executor는 `DISABLED`, 외부 알림은 꺼져 있다. Session cookie는 Secure로 설정되어 TLS reverse proxy 없이 원격 운영을 시작하지 않는다. 이미지 참조는 검증 가능한 `sha256` digest를 필수로 한다.

배포 스크립트의 preflight는 Docker daemon·포트·기존 project 리소스·설치 경로를 읽기 전용 조회한다. diagnose는 환경변수 값이나 raw inspect 결과를 출력하지 않는다. SQLite 백업은 실행 중 DB의 SQLite online backup API를 사용한다. 복원은 별도 DB 파일을 만들고 운영 파일을 자동 교체하지 않는다. image rollback도 DB schema 호환성을 자동 보증하지 않으며 DB는 덮어쓰지 않는다. 실제 Ubuntu 및 운영 권한 경계는 아직 검증되지 않았다.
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
# Phase 5 알림 보안 경계

- 규칙/사건/채널/알림 API는 기존 관리자 세션과 CSRF same-origin 검증을 따른다. UI에는 token 조회 필드가 없다.
- Telegram token/chat ID와 ntfy optional token은 환경변수 SecretStr로만 읽는다. DB에는 채널 이름/유형/활성 및 비밀값 없는 설정만 넣는다. ntfy Topic도 API response에서 숨긴다.
- generic webhook URL은 제공하지 않는다. Telegram은 고정 HTTPS API만 사용한다. ntfy는 관리자 exact-host allowlist, TLS 검증, request timeout, redirect 차단, body 제한, DNS resolution 검사 및 검증 IP pinning을 적용한다. 사설망은 별도 allowlist가 있어야 하며 localhost, link-local, metadata 주소는 거부한다.
- 응답 본문, Authorization, token, 원본 HTTP exception은 DB/log에 기록하지 않는다. 실패 이력에는 error type/status만 둔다.
- Outbox 재시도는 최대 5회, per-channel/global 제한과 cooldown을 적용한다. 429 `Retry-After`를 제한 시간 내 반영한다. 원격 exactly-once는 보장하지 않는다.
- 알림 API는 서비스 상태 변경/제어를 제공하지 않는다. 장애 acknowledgement는 incident 상태만 바꾸며 서비스 복구/재시작은 Phase 6 승인 범위다.
- Telegram/ntfy 실제 계정 발송은 이번 Phase에 수행하지 않는다. 외부 채널은 기본 비활성이다.
- 외부 발송은 `HOMEPILOT_EXTERNAL_NOTIFICATIONS_ENABLED` 기본값 false gate로 차단한다. 환경변수 설정만으로 secret이 존재하더라도 gate 승인 없이는 전송하지 않는다.
# Phase 6 복구 안전장치

복구 기본값은 DRY_RUN, DISABLED executor 및 자동 복구 false입니다. 운영환경에서 executor 또는 자동 복구 설정을 켜면 설정 검증이 실패합니다. 민감한 정책/승인 변경은 same-origin, 관리자 세션, 최근 비밀번호 재인증을 요구하고 요청은 정책 버전/대상 snapshot/만료/단일 사용 승인을 검증합니다. 반복 동작은 idempotency와 활성 요청 제약으로 차단합니다.

복구 상태는 운영 Docker 권한 해결을 뜻하지 않습니다. API에 Docker Socket을 연결하지 않았으며 실제 START/STOP/RESTART 실행은 구현되지 않았습니다. 승인 작업은 영속 queue로 이동하며 TEST+MOCK 설정 외에는 Worker가 처리하지 않습니다. claim된 작업이 재시작으로 중단되면 UNKNOWN_OUTCOME으로 두고 자동 재실행하지 않습니다. Worker의 DB claim은 SQLite 단일 DB 동시성 기준이며 다중 프로세스 경쟁, lease 회수, 실제 executor 결과 불명확 상황은 검증되지 않았습니다. 상세 내용은 [ACTION_EXECUTOR_SECURITY.md](ACTION_EXECUTOR_SECURITY.md)를 참고하세요.
## Phase 7-A 통계 분석

분석 API는 기존 관리자 세션 인증을 요구합니다. 분석 결과에는 원시 로그, HTTP 본문, 환경변수나 token을 넣지 않습니다. 분석 실패는 exception 유형만 기록하며, 분석 결과는 알림이나 자동 복구를 실행하지 않습니다. Docker Collector가 미구성 또는 비활성인 경우 Docker 정상값을 만들어내지 않습니다.

## Phase 7-B AI Provider

AI? ?? ????. ??? ???Incident?trend ? ?? ??? ??? ??? subset?? ?? ??, ????, ??? hash, URL/IP, ??? token? ???? ???. Provider ??? schema? evidence ID? ???? command-like ??? ????. ??? ??? ????? Executor/?? API? ???? ???.

Rule Provider? ????. Mock? TEST ????? ???? ? ??. Codex CLI? ?? ?????? production ???? ????. CLI? read-only sandbox?? ?? OS ?? ??? ???? ???. ??? ???? ??, ???? ??? ?? ??? Phase 8?? ????. raw stdout/stderr? ????? API? ???? ???.

## Phase 7 AI ??

AI Provider? ?? Rule?? Codex CLI? ?? ?????. Phase 7 ??? Mock/Rule? ???? ?? AI, ?? Executor ? Docker daemon ??? ???? ???. AI ??? ??? ?? ???? ?? ??? ???? ???. DB ?? lease? ?? ?? claim? ??? ????, Provider? exactly-once ???? ?? CLI sandbox ??? ???? ???.


## Phase 8-B 운영 경계

운영 Compose는 loopback publish, non-root, read-only root filesystem, `/data` 전용 volume, 제한된 `/tmp`, capability 제거, no-new-privileges, CPU/RAM/PID 제한, healthcheck와 restart 정책을 사용합니다. API에는 Docker socket을 연결하지 않습니다.

운영 HTTP 보안에는 정확한 `allowed_hosts`, Origin/CSRF, 기존 관리자 세션과 로그인 제한을 유지합니다. Proxy header 처리는 기본 비활성이고, 신뢰 proxy는 관측된 정확한 peer IP 목록으로 제한합니다. 운영 cookie는 Secure, HttpOnly 및 기존 SameSite 설정을 사용합니다. CSP, X-Content-Type-Options, X-Frame-Options, Referrer-Policy와 Permissions-Policy는 production 응답에 설정합니다. CSP는 self 기반이고 inline style을 허용합니다. 실제 Pixi/WebGL worker와 lazy asset 동작을 production CSP 아래에서 Linux/browser 통합 검증해야 합니다. HSTS는 기본 비활성입니다.

Host Agent는 전용 bearer token 파일과 Agent/host ID, bounded DTO, 64 KiB body limit, 요청 속도/시각 제한 및 sequence 중복 방지를 적용합니다. 관리자 session cookie를 Agent 인증에 사용하지 않습니다. Agent 프로세스가 침해되면 공격자는 해당 호스트 관측값의 진실성을 훼손할 수 있지만 API route는 임의 명령이나 Docker 요청을 받지 않습니다.

Docker Gateway는 별도 프로세스에서 Docker Socket을 보유하고 고정 GET 경로만 중계합니다. 일반 Collector는 Socket을 마운트하지 않습니다. 이 allowlist는 daemon 권한을 줄이지 않으며 Gateway 침해 시 daemon-wide 권한이 남으므로 운영 profile을 비활성으로 유지합니다. 격리 검증용 daemon AuthZ plugin prototype은 별도 문서에 제한과 검사 상태를 기록합니다. 이 plugin의 Collector identity는 고정 HTTP GET만 허용하고, 관리자 identity는 전권이며 gRPC/Upgrade stream은 보호하지 못하므로 운영 경계로 승인되지 않았습니다. Recovery Executor는 TEST loopback HTTP transport를 통해 HMAC, 짧은 만료, 별도 파일 allowlist, target/dependency fingerprint, 승인 reference와 SQLite durable replay claim을 실제 Worker 요청 경로에서 검사합니다. transport listener와 replay 파일은 테스트 전용이며 운영 Compose에는 포함하지 않습니다. TEST fixture 외의 실제 서비스 제어는 구현하지 않았고 운영 제어 호출은 0건입니다.

Compose secret 파일은 권한이 제한된 read-only 파일 전달이며 저장 시 암호화를 의미하지 않습니다. 실제 소유자/mode, 백업 포함 여부, 회전 및 폐기는 Ubuntu 운영 절차에서 검증해야 합니다. 기존 Phase 임시 인증정보를 재사용하지 않았습니다.

### AI CLI OS 자원 제한

선택형 AI CLI는 Linux bubblewrap network/PID/user namespace 안에서만 실행할 수 있습니다. bubblewrap 안의 `prlimit`이 실행 파일과 자식 프로세스에 address space 2 GiB, CPU 180 seconds, file size 32 MiB, open files 64, core dump 0을 적용합니다. `bwrap` 또는 `prlimit`을 사용할 수 없으면 provider를 unavailable로 닫습니다. 이 제한은 외부 provider에 대한 접근을 허용하지 않으며 실제 AI CLI 호출이나 credential 전달 증거가 아닙니다. 운영 Compose에서는 AI provider가 비활성입니다.

## Phase 8-C 보안 상태

알림 자격 증명은 선택형 Compose overlay를 통해 read-only secret directory에서 파일로 읽을 수 있습니다. 기본 Compose는 외부 알림을 계속 비활성화합니다. Docker Collector socket을 가진 프로세스의 daemon-wide 권한과 운영 Executor transport 미구현은 운영 활성화 차단 사항입니다. Codex CLI는 격리 Linux runner에서 bubblewrap 경계와 실행 자원 상한을 검사하되, production container 동작과 운영 provider 사용은 미검증·비활성입니다. 세부사항은 [Phase 8-C 보고서](PHASE_8_C_REPORT.md)를 참조합니다.

## PWA 캐시 경계

Service Worker는 same-origin 정적 `/assets/`와 `/icons/` 경로만 GET 캐시 후보로 받으며 HTML navigation과 `/api/` 응답은 처리하지 않습니다. 로그인 세션, CSRF, 운영 메트릭, 장애/복구 및 AI 결과를 캐시하지 않습니다. 실제 HTTPS proxy와 모바일 실기기 동작은 운영 검증에서 확인해야 합니다. [PWA 정책](PWA.md)에 경로 allowlist와 현재 구현 범위를 기록했습니다.
# 백업 자동화 상태 projection

운영 앱에는 `/opt/HomePilot/automation-status`만 read-only bind mount합니다. 예약 백업 unit은 이 경로에 atomic 공개 projection을 씁니다. 백업 파일과 `/opt/HomePilot/backups` 아래 private 상태·이력은 앱에 mount하지 않습니다. projection에는 상태, UTC 시각, 바이트 크기와 제한된 이력만 허용합니다. 백업 파일명, digest, 절대 경로, 오류 원문과 DB 내용은 제외합니다. API는 symlink, 일반 파일이 아닌 대상, 과도한 입력 크기, 미지원 schema와 잘못된 상태 값을 거부하고 관리자 세션 인증 뒤에서만 제공합니다. 이 기능은 상태 조회이며 원격 백업 제어 또는 timer 활성화 확인을 뜻하지 않습니다.
