# 서비스 연동

## 등록과 adapter

각 서비스는 설정 기반 항목으로 등록합니다. 개념 필드는 식별자, 표시 이름, adapter 종류, 활성 여부, 점검 대상 참조, 간격, timeout, 기대 응답, stale 임계값입니다. URL에 자격증명을 넣지 않고 실제 URL/토큰을 문서와 Git에 기록하지 않습니다.

HTTP health adapter는 지정된 GET endpoint만 호출하고 응답 크기와 시간을 제한합니다. Immich, BlogPilot, PublicHub는 공식적으로 지원하는 health endpoint와 인증 방식을 확인한 후 연동합니다. API를 추측하거나 사용자 비밀을 수집하지 않습니다. 각 adapter 장애는 다른 수집기와 대시보드 동작을 막지 않습니다.

새 서비스에는 정상/저하/실패/timeout/미설정 사례를 정의합니다. Mock 데이터는 `source=mock` 등으로 표시하며 실제 관측과 섞지 않습니다.

## HTTP 보안

관리자 설정의 allowlist URL만 허용합니다. DNS 해석 뒤 목적지 주소를 재검증하고 loopback/link-local/metadata 등 SSRF 경로를 차단합니다. Redirect를 금지하거나 매 단계 재검증하고, TLS 인증서 검증, 짧은 timeout, 크기 제한, 제한된 method를 적용합니다. 자격증명은 별도 secret 참조로 주입하고 로그에서 마스킹합니다.

## Docker와 작업 상태

Docker 상태는 앱에서 raw socket을 직접 사용하지 않고 별도 제한 collector에서 필요한 조회 API만 전달합니다. 쓰기·exec·파일 전송 API는 거부합니다. 프록시 설정과 우회 방지를 통합 검증합니다.

작업 상태는 실제 adapter 이벤트 또는 HomePilot 작업의 관측 가능한 lifecycle에서만 생성합니다. 서비스가 healthy라는 사실은 작업 성공을 뜻하지 않습니다. `RUNNING`에서 `SUCCESS`/`FAILED` 전이는 작업 ID와 시각을 보존하며 오래된 진행은 stale/timeout으로 표시합니다. Character State Engine은 서버·서비스 건강과 작업 상태를 별도 축으로 받아 표현 상태를 계산합니다. 애니메이션 구현은 별도 단계입니다.
