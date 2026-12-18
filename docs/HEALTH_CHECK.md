# HTTP Health Check

## 정책

기본값은 30초 주기, 3초 timeout, 연속 실패 3회 시 OFFLINE/UNHEALTHY, 연속 성공 2회 시 HEALTHY입니다. 서비스 단위 설정 범위는 interval 5~3600초, timeout 1~10초, 각 임계치 1~20회입니다. 전체 동시 검사는 기본 10, 최대 50입니다. 서비스가 100개를 넘으면 등록을 거부합니다(최대 설정 1000).

HTTP/HTTPS GET만 수행하고 리다이렉트를 따라가지 않습니다. TLS 인증서 검증은 표준 검증을 유지합니다. 2xx는 성공, 3xx는 `redirect_disabled`, 4xx/5xx는 `http_error`입니다. 연결 오류, DNS, timeout, TLS 오류와 HTTP 오류는 error type으로 구분합니다. 네트워크 외 오류에는 내부 메시지나 응답 내용 대신 예외 유형만 저장합니다.

응답 본문은 최대 4097바이트만 읽고 폐기합니다. 본문/header/요청 URL query는 로그나 이력에 기록하지 않습니다. URL의 userinfo/query/fragment 및 metadata 주소/이름은 거부합니다. private IP 접근은 일괄 차단하지 않지만 관리자 등록의 정확한 hostname/IP와 port가 환경 allowlist에 있어야 합니다. DNS 결과는 매 검사에 resolve한 뒤 그 IP로 직접 연결해 DNS 재바인딩을 방지하고, TLS SNI/Host는 등록 hostname을 사용합니다. Redirect는 목적지를 따라가지 않으므로 redirect SSRF 경로도 없습니다.

기본 allowlist는 빈 배열이며 운영 대상은 명시적으로 설정해야 합니다. 예: `HOMEPILOT_HEALTH_ALLOWED_TARGETS=["127.0.0.1:18081","example.internal:443"]`. JSON 배열은 값이며 실제 서비스 주소가 아닙니다. 사용자가 등록하는 URL에는 credentials/query를 넣지 않습니다.

## 관측 결과와 장애 복구

검사 결과, HTTP code, 응답시간, 연속 성공/실패, 마지막 성공/실패 시각, 오류 유형을 저장합니다. 장애 threshold 전에는 성공 상태를 DEGRADED로 낮추며, Unknown에서 첫 실패는 DEGRADED로 표시합니다. 연속 실패 threshold 도달 시 네트워크 도달 불가를 OFFLINE, 연결은 되지만 검사 실패를 UNHEALTHY로 구분합니다. 복구 threshold 전까지 실패 상태를 유지합니다. 수집이 제한 시간 이상 중단되면 STALE 이벤트를 한 번 생성하며, 다음 관측에서 복구 이벤트를 만듭니다.

레지스트리 변경은 인증 API에서만 가능합니다. 허용 포트 정책은 host:port 조합이며 사설망, loopback, link-local은 관리자 허용 목록에서 명시한 경우에만 허용합니다. metadata IP는 허용 목록 여부와 관계없이 차단합니다.

## 개발 테스트

테스트는 임의 localhost 포트에 묶인 격리 `HTTPServer`만 사용하며 기존 BlogPilot/PublicHub에 health request를 보내지 않습니다. Production용 allowlist는 기본 빈 값입니다.
