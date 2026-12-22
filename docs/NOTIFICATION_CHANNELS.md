# 알림 채널

## 내부 알림

HomePilot 내부 채널이 기본 활성 상태다. 장애 발생, severity 상승, cooldown 후 재알림, 복구를 알림 목록에 저장하며 미확인 수, 개별 읽음, 모두 읽음을 제공한다. 장애 사건 확인은 읽음 표시나 실제 복구와 구분된다.

## Telegram Bot

채널은 API/UI에서 만들 수 있지만 기본 비활성이다. 실제 발송은 별도 설정 `HOMEPILOT_EXTERNAL_NOTIFICATIONS_ENABLED=true`와 `HOMEPILOT_TELEGRAM_BOT_TOKEN`, `HOMEPILOT_TELEGRAM_CHAT_ID`가 함께 있어야 한다. 기본 gate는 false다. token/chat ID를 DB config, API 응답, 로그, Git에 넣지 않는다. 이번 Phase에서는 실제 운영 Bot을 연결하거나 메시지를 보내지 않는다. transport unit test는 mock HTTP 응답을 사용한다.

고정된 `api.telegram.org` HTTPS endpoint만 호출한다. Redirect는 따라가지 않고 요청 timeout은 5초다. 인증서 검증을 끄지 않으며 응답 본문은 기록하지 않는다.

## ntfy

채널은 Topic/서버 주소가 있어야 하며 기본 비활성이다. 설정을 저장하려면 서버 hostname이 `HOMEPILOT_NOTIFICATION_ALLOWED_HOSTS` 또는 `HOMEPILOT_NOTIFICATION_ALLOWED_PRIVATE_HOSTS`에 정확히 포함되어야 한다. 공개 host allowlist는 DNS 결과가 공인 주소일 때만 사용한다. 사설망 allowlist는 관리자가 별도로 승인한 hostname만 허용하며, loopback/link-local/metadata 주소는 두 경우 모두 차단한다.

전송 URL은 HTTPS 443만 허용하고 userinfo, query, fragment를 거부한다. DNS 결과를 요청 직전에 검사하고 검증된 주소에 TLS SNI/인증서 hostname 검증을 유지한 채 고정 접속하여 DNS rebinding을 줄인다. Redirect를 따라가지 않으며 Topic은 API 응답에서 반환하지 않는다. optional token은 `HOMEPILOT_NTFY_TOKEN` 환경변수에 둔다. 이번 Phase는 실제 ntfy 서버에 접속하지 않는다.

## 전송 및 실패

SQLite outbox에서 제한된 묶음으로 처리한다. timeout/error는 최대 5회 재시도하고 exponential backoff를 적용한다. HTTP 429는 `Retry-After`를 따르며 최대 3600초로 제한한다. channel/global rate limit 및 규칙 cooldown이 별도로 작동한다. `FAILED` 이력에는 status/error type만 보존하고 request body, Authorization header, token을 넣지 않는다.

정확히 한 번 전달은 원격 채널이 idempotency key를 지원하지 않고 요청-응답 경계에서 프로세스가 중단될 수 있어 보장되지 않는다. SENDING 행은 재시작 시 PENDING으로 복구되므로 극히 드물게 중복 알림 가능성이 있다.
