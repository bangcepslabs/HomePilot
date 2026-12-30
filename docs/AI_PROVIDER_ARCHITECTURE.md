# AI Provider 아키텍처

## 기본 동작

HomePilot은 AI Provider 없이도 호스트 및 서비스 관제와 Phase 7-A 통계 분석을 계속 수행한다. 기본 선택은 `RULE`이며 외부 연결이나 자격 증명을 요구하지 않는다. `RULE` 결과는 생성형 AI 결과로 표시하지 않는다.

`MOCK`은 테스트 환경에서만 사용할 수 있다. 정상, 지연, timeout, 잘못된 응답, 인증 필요, 사용량 제한 및 금지 조치 추천을 재현한다. 개발·운영 환경에서는 Provider 설정 API가 Mock 선택을 거부한다.

`CODEX_CLI`는 선택 기능이며 기본 비활성화다. Linux에서 bubblewrap OS sandbox를 사용할 수 없으면 provider 선택이 실패한다. Runner는 호스트 `CODEX_HOME`이나 인증 파일을 마운트하지 않고 network namespace를 분리하므로 외부 AI 서비스에 연결하지 않는다. 따라서 이 sandbox는 로컬 실행 경계 검증용이며, 외부 provider 연결과 credential 전달은 구현·검증 대상에 포함하지 않는다. production은 계속 provider를 거부한다.

## 작업 흐름

관리자 API는 입력을 제한된 JSON으로 구성해 SQLite 작업 queue에 저장한다. 단일 background worker가 DB 상태 전이로 작업을 claim하고 Provider 결과를 검증한 뒤 결과 또는 제한된 오류 코드만 저장한다. 외부 분석은 API 요청 스레드에서 실행하지 않는다. 중복 fingerprint와 대상 cooldown으로 중복 요청을 줄인다. 프로세스 시작 때 과거 `RUNNING` 작업을 `UNKNOWN_OUTCOME`으로 바꾸며 자동 재실행하지 않는다.

동일 프로세스의 동시 Provider 작업 상한은 기본 1이다. SQLite transaction과 조건부 상태 갱신으로 같은 작업의 이중 claim을 막는다. 다중 프로세스 배포의 전역 lease와 교차 호스트 동시성은 아직 보장하지 않으며 운영 확장 전 별도 검증이 필요하다.

## 분석 결과

응답은 버전이 있는 JSON 계약으로 검증한다. `evidence_refs`는 실제 입력에 포함된 관측 또는 Incident ID만 허용한다. 가능한 원인과 관측 사실을 분리하고, Rule Provider는 원인을 확정하지 않는다. 모든 출력은 제한 길이의 텍스트로 반환하며 브라우저는 HTML로 삽입하지 않는다. 명령처럼 보이는 권장 조치는 거부한다.

## 현재 한계

일간·주간 보고서 예약 기본값은 꺼져 있다. 관리자가 예약을 켜면 해당 지역 시간대의 현재 일간/주간 기간에 대해서만 대기 작업을 만들며, 누락된 과거 기간을 한꺼번에 따라잡지 않는다. 예약과 수동 보고서는 같은 분석 작업 및 보관 모델을 사용한다.

BlogPilot 소스나 운영 DB는 읽지 않았다. 별도 코드 의존성이나 인증정보 공유도 만들지 않았다. Phase 8에서 CLI 실행기 운영 격리, 네트워크 경계 및 전용 인증 방식 검토가 남아 있다.

## Phase 7-C ?? ?? ??

?? ??? ?? ??? ?? ?? `ai_worker_leases`? DB ?? claim gate? ????. ????? lock? ?? ??????? ?? ?? ???? ?? ?? ???? ?? ??? ???? ???. lease ?????? ???? ??? Worker? fail-closed??, Provider ?? ??? ???? RUNNING ??? ?? ????? ???. Provider? exactly-once ??? ???? ???.
