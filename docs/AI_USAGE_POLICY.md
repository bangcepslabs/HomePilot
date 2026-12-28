# AI 사용량 정책

- 기본 Provider는 외부 호출이 없는 `RULE`이다.
- 생성형 Provider와 자동 AI 분석은 기본 비활성화다.
- 일일 외부 Provider 호출 기본 한도는 HomePilot 인스턴스당 3회다.
- 동시 실행은 1개, 동일 대상 cooldown은 60분, CLI timeout은 최대 120초다.
- timeout 또는 결과 유실처럼 실행을 시작한 호출도 SQLite 사용량 기록에 남긴다.
- `RATE_LIMITED`, 인증 필요, 실패 및 불확실 결과를 무한 재시도하지 않는다.
- Rule Provider 실행은 외부 호출 한도에 포함하지 않는다.
- 일일 한도는 `Asia/Seoul`의 날짜 경계로 계산하고 DB timestamp는 UTC로 저장한다.
- UI는 HomePilot 자체 호출 횟수만 표시한다. token 사용량이나 실제 과금액으로 환산하지 않는다.
- BlogPilot을 포함한 다른 서비스의 계정 전체 한도는 집계하지 않는다.
- Mock Provider는 테스트 환경에서만 허용한다.
- Codex CLI Provider는 기본 비활성화이며 production에서 거부한다. 전용 CODEX_HOME, 실행기 격리와 운영 승인이 마련되기 전 실제 CLI 호출을 하지 않는다.

사용량 제한 결과는 해당 작업 상태와 오류 코드에 보존한다. 재시작 후에도 usage row는 SQLite에 남는다. 시작 전 차단된 호출은 usage로 계산하지 않고, Provider 실행이 시작된 뒤 결과가 불확실한 호출은 계산한다.
