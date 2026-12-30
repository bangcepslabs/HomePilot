# AI 실행 보안

## Phase 8-C 확인

로컬 설치 Codex CLI `0.147.0`에서 `codex --help`와 `codex exec --help`만 실행했습니다. 기존 subprocess adapter가 쓰는 `exec`, `--ephemeral`, `--sandbox read-only`, `--ignore-user-config`, `--output-schema`, `--output-last-message` 옵션을 확인했습니다. 이 확인은 모델 호출이나 인증 정보 접근을 포함하지 않았습니다.

기존 adapter는 `shell=False`, 제한 환경변수, 임시 작업 디렉터리, stdin prompt, timeout, 출력 크기 제한 및 JSON schema validation을 사용합니다. CLI 자체 sandbox는 OS 격리로 보지 않습니다. 별도 Linux runner/user namespace 정책과 실제 격리 검증이 없어 production Codex provider는 비활성으로 유지합니다. 이번 단계의 실제 AI 호출은 0회입니다.

## 권한 경계

AI 결과는 읽기 전용 분석과 관리자 점검 권고다. AI에는 ActionRequest, 관리자 승인, Executor, Docker daemon, Circuit Breaker 또는 기존 복구 정책을 변경할 권한이 없다. 실제 복구는 Phase 6의 기존 인증·재인증·승인 절차를 그대로 거쳐야 한다.

## 입력 제한

전체 DB, 원본 로그, 환경변수, 세션, 쿠키, 비밀번호, hash, token, SSH 키, DB 연결 문자열, 내부 URL/IP를 Provider에 넘기지 않는다. 입력은 기간으로 잘라낸 통계 anomaly, trend, Incident 및 제한된 복구 결과 JSON이다. 외부 문자열을 제한 길이 텍스트로 정제하며 URL, IP 및 알려진 credential 형태를 제거한다. JSON은 최대 32 KiB 기본 제한을 가지며 초과하면 일부 항목을 줄이고 `TRUNCATED` 품질을 표시한다.

## Codex CLI

현재 설치된 Codex CLI 도움말에서 `codex exec`, `--ephemeral`, `--sandbox`, `--output-schema`, `--output-last-message`, `--ignore-user-config` 옵션을 확인했다. CLI adapter는 고정된 실행 파일과 인자만 구성하고 `shell=False`, 제한된 임시 작업 폴더, 정제된 환경변수, 읽기 전용 sandbox, 출력 상한과 timeout을 사용한다. timeout이면 프로세스 트리를 종료하고 원문 stderr는 API·DB·로그로 전달하지 않는다.

Codex CLI 자체 sandbox는 OS 수준 격리와 같지 않다. 현재 HomePilot 프로세스와 같은 호스트에서 CLI가 실행되면 운영 파일 접근 및 네트워크 권한을 완전히 경계 짓지 못할 수 있다. 그러므로 운영 Provider는 기본 비활성화이며 활성화·인증 및 격리 검증은 Phase 8 항목이다. 이번 단계에서는 가짜 CLI만 실행했고 실제 인증이나 생성 요청은 하지 않았다.

## 응답 안전

JSON schema와 Pydantic 모델을 모두 적용한다. 과도한 목록·문자열, enum 오류, 잘못된 JSON, 존재하지 않는 evidence ID 및 명령형 추천은 성공 결과로 저장하지 않는다. 검증 실패는 `INVALID_RESPONSE`로 분류하고 정상 분석으로 렌더링하지 않는다. 결과 텍스트는 React의 일반 텍스트 렌더링으로 표시한다.

## Phase 7-C ?? ??

??? API? ?? ??? ????? ??? ? ???, ?? ???? same-origin CSRF ??? ????. ???? ??? disposable SQLite? ?? ??? ???? ????. Codex CLI ?? ????, ?? AI ?? ??, Executor ?? ?? ??? ????. AI ??? ActionRequest?Executor??? ???Health ??? ??? ? ??.

SQLite worker lease? ?? ???? claim? ?????? ?? ?? CLI sandbox? ???? ??, Linux ?? ???? ? ?? ?????? ??? ???? ???.


## Phase 8-B AI 실행기 경계

Phase 7 Codex adapter와 기존 AI job 보안 계약은 위 내용을 유지합니다. AI 실행기는 Docker socket, Recovery Executor, 관리자 세션, 운영 DB, host 전체 파일시스템, SSH key, 다른 서비스 인증정보와 임의 네트워크 접근을 가져서는 안 됩니다.

이번 단계에서는 Runner container/service나 Provider 연결을 만들지 않았습니다. 운영 기본 Provider는 `RULE`이고 Codex CLI는 비활성입니다. 실제 Codex CLI/API 호출은 0건이며 외부 인증과 격리 검증은 Phase 8-C/8-F에서 다룹니다.

## Linux bubblewrap 격리 경로

선택적 Codex CLI provider의 실행 인자를 Linux bubblewrap으로 감싼다. sandbox는 새 user/PID/IPC/UTS/network namespace, 부모 종료 연동, read-only runtime 경로, 임시 쓰기 공간과 요청별 작업 디렉터리를 사용한다. HomePilot 데이터, Docker socket, host `/run`, 운영 파일시스템과 기존 `CODEX_HOME`은 mount하지 않는다. Linux sandbox가 없으면 provider는 `UNAVAILABLE`로 닫힌다.

network namespace는 의도적으로 연결되지 않는다. 이 경로는 외부 AI를 실행하는 용도가 아니며 실제 Codex CLI 요청·계정 사용·외부 통신을 시도하지 않는다. Linux CI는 무해한 Python probe로 sandbox에서 host 임시 파일 읽기와 외부 TCP 연결이 실패하는지 검증한다. CI namespace 정책이 이를 허용하지 않으면 Linux job은 실패로 남기며 격리 성공으로 간주하지 않는다.
