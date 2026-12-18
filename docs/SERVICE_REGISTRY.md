# 서비스 레지스트리

## 용도와 등록 정책

레지스트리는 HomePilot이 관측할 서비스와 검사 정책을 SQLite에 저장합니다. 생성/수정은 관리자 인증과 same-origin `Origin`을 요구합니다. 등록·비활성화는 HomePilot 설정만 바꾸며 대상 애플리케이션이나 Docker 리소스에 쓰기 요청을 보내지 않습니다. 자동 발견은 구현되지 않았고, 등록은 명시적인 관리자 POST 요청으로만 수행됩니다.

서비스 ID는 1~64자의 영문/숫자/점/밑줄/하이픈으로 고정됩니다. 중복 ID는 409입니다. 기본 최대 등록 수는 100(설정으로 1~1000), interval은 5~3600초, timeout 1~10초, 실패/복구 임계치는 1~20입니다. 기본 HTTP 주기는 30초, timeout 3초, 장애 3회, 복구 2회입니다.

지원 서비스 유형은 `DOCKER`, `HTTP`, `APPLICATION`, `CUSTOM`입니다. Adapter 유형은 `HTTP`, `DOCKER`, `BLOGPILOT`, `PUBLICHUB`, `IMMICH`, `MOCK`입니다. 앱별 전용 업무 API가 검증되지 않은 경우 상태/작업 필드는 `UNKNOWN`으로 유지합니다. Mock adapter 결과는 `source=MOCK`, `quality=MOCK`으로 분리합니다.

HTTP 유형은 HTTPS/HTTP URL과 정확히 일치하는 허용 host:port가 필요합니다. 허용 대상은 환경 설정 `HOMEPILOT_HEALTH_ALLOWED_TARGETS` JSON 배열로 전달합니다. 기본값 `[]`에서는 대상 URL 등록이 거부됩니다. 비밀정보 URL 사용자명/암호, query, fragment는 허용하지 않습니다.

## API 사용

`GET /api/v1/services?limit=50&offset=0` 목록. `POST /api/v1/services` 생성. `PATCH /api/v1/services/{service_id}` 수정과 비활성화. `GET /api/v1/services/{service_id}` 상세. 모든 경로는 관리자 세션이 필요합니다. 변경 요청은 same-origin Origin 헤더가 없거나 다르면 403입니다. 서비스 제거 API는 제공하지 않으며 비활성화로 보존합니다.

요청 예시(테스트 주소와 포트는 예시이며 운영값이 아닙니다):

```json
{
  "id": "sample-health",
  "name": "Sample Health",
  "service_type": "HTTP",
  "adapter_type": "HTTP",
  "host_id": "local",
  "target_url": "http://127.0.0.1:18081/health",
  "check_interval_seconds": 30,
  "timeout_seconds": 3,
  "failure_threshold": 3,
  "recovery_threshold": 2
}
```

등록 후보를 자동 승인하거나 대상 서비스를 변경하지 않습니다. 다중 host 식별은 서비스 `host_id`를 보유하지만 원격 Agent 인증/등록은 후속 설계입니다.
