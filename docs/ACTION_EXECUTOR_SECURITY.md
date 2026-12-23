# Action Executor 보안 경계

HomePilot API 컨테이너에 Docker Socket을 마운트하지 않습니다. 기존 Docker Collector는 읽기 전용 projection을 제공하며 recovery action을 받지 않습니다. Phase 6에는 운영 executor가 없습니다.

현재 Mock executor는 `TEST` 환경 전용으로 고정되어 있고 START/STOP/RESTART 요청에도 외부 명령을 실행하지 않습니다. 결과는 `SIMULATED`이며 서비스 상태나 컨테이너를 바꾸지 않습니다. production/development 설정은 executor를 비활성화하지 않으면 시작 설정 검증에서 거부합니다.

승인 경로는 Same-Origin 검사, 관리자 세션, 짧은 최근 재인증, 정책 버전 및 target snapshot 확인, 만료, 단일 사용 fingerprint, idempotency key, 단일 활성 요청/서비스 제한, 감사 로그를 적용합니다. 실행 결과가 불명확한 작업을 자동 재시도하지 않습니다.

운영 제어를 도입하려면 Phase 8에서 daemon 수준 권한 제한, 기본 거부 allowlist, 메서드·정규화 경로 제한, 민감정보 제거, 인증, timeout/size 제한, 침해 시 daemon 권한 위험을 검증하고 별도로 승인해야 합니다. 단순히 Docker Socket을 별도 컨테이너에 옮기는 것은 권한 경계가 아닙니다.
