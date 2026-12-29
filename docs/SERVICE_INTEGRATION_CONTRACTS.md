# 외부 서비스 연동 계약

이 문서는 현재 저장소 코드와 확인 가능한 공개 API 계약을 기준으로 HomePilot이 읽는 필드를 정리합니다. 운영 서버 호출은 수행하지 않았습니다. 서비스의 실제 작업 상태가 계약에 없으면 작업 상태는 `UNKNOWN`입니다.

## 공통 Adapter

`ServiceAdapter.observe()`가 기존 서비스 등록 및 관측 파이프라인에 연결됩니다. Adapter 결과는 `ServiceObservation`에 저장되고 서비스 API와 상세 화면에 표시됩니다. `source`, Adapter 버전, 연결 상태, DB 상태, 지원 기능, 관측 품질을 구분합니다. 공통 JSON 요청기는 등록된 host:port allowlist, DNS 주소 고정, metadata IP 차단, redirect 거부, 요청 timeout, 16 KiB 응답 한도와 object JSON schema 검사를 적용합니다. 인증 헤더는 기본 제공하지 않습니다.

## BlogPilot

- 확인한 계약: `GET /api/v1/monitoring/status`. 기존 BlogPilot 코드와 Phase 9-5 공개 monitoring 응답 정의를 읽기 전용으로 확인했습니다.
- 사용 필드: `service`, `database`, `version`, `uptime_seconds`, `events` 배열의 개수만 저장합니다.
- `operations`의 Worker/Publisher online 상태는 개별 생성 또는 발행 작업을 뜻하지 않으므로 HomePilot 작업 상태로 옮기지 않습니다. 작업 상태와 마지막 작업 성공/실패 시각은 `UNKNOWN`/미제공입니다.
- 본문, 원문 기사, 이벤트 상세, 환경변수, 계정정보는 저장하거나 반환하지 않습니다.

## PublicHub

- 확인한 계약: `GET /api/v1/health`, 공개 응답은 `status: UP`이고 DB `SELECT 1` 검사를 포함합니다. `DOWN` 응답은 HTTP 503일 수 있습니다.
- Health와 DB 연결 상태만 반영합니다. PublicHub에는 공개 수집 작업 상태 API가 확인되지 않았습니다.
- 관리자 시스템 endpoint는 민감한 운영 정보를 포함할 수 있어 사용하지 않습니다. 공공데이터 API를 호출하지 않습니다.

## Immich

- 현재 공식 Server API 코드에서 `GET /api/server/ping`과 `GET /api/server/version`은 public으로 선언되어 있습니다. ping은 `{res: "pong"}`을 반환합니다. 버전은 공개 버전 DTO에서 안전하게 읽습니다.
- 저장소 API는 `ServerStorage` 권한을 요구하고 통계 endpoint는 별도 권한이 필요하므로 기본 Adapter에서 요청하지 않습니다. 최소 권한 API key를 실제 검증하지 않았으므로 API key를 요구하지 않는 공개 endpoint 두 개만 사용합니다.
- 작업 상태, 미디어 수·이름·위치, 사용자/얼굴 정보는 수집하지 않습니다.
- 공개 근거: [Immich ServerController](https://github.com/immich-app/immich/blob/main/server/src/controllers/server.controller.ts), [Immich ServerService](https://github.com/immich-app/immich/blob/main/server/src/services/server.service.ts).

## 한계와 운영 조건

각 Adapter는 서비스별 호출 빈도를 기존 service registry의 `check_interval_seconds`로 제한합니다. 공통 monitor loop의 동시성 제한과 장애 backoff를 재사용합니다. 이번 로컬 fixture 검증은 실서비스 호환성이나 운영 네트워크 allowlist 승인을 뜻하지 않습니다. 인증이 필요한 서비스 endpoint는 `AUTH_REQUIRED` 또는 `UNKNOWN`으로 보고하며, credential 전달/저장은 범위에 포함하지 않습니다.
