# Phase 8-C 결과

## 구현 결과

- BlogPilot, PublicHub, Immich용 read-only Adapter를 기존 서비스 observation 흐름에 추가했습니다. Adapter version, connection/database 상태, 서비스 버전, 지원 기능과 이벤트 개수만 저장/표시합니다. 실제 작업 상태를 제공하지 않는 계약은 `UNKNOWN`으로 유지합니다.
- JSON 요청기는 등록된 host:port allowlist, DNS pinning, metadata 주소 차단, redirect 거부, timeout, 응답 상한 및 JSON object 검증을 적용합니다.
- 운영 알림 토큰 파일 주입 설정을 추가했습니다. 알림은 기본 비활성이고 기존 outbox/채널 구현을 유지합니다.
- Executor 전용 별도 SQLite replay store와 별도 운영 allowlist 파일 parser를 추가했습니다. replay claim은 `BEGIN IMMEDIATE` 원자 삽입이며 DB 오류 시 실행 검증은 실패합니다. 실행 상태를 `UNKNOWN_OUTCOME`으로 보존할 수 있습니다.
- 서비스 상세에 Adapter 연결/DB 상태, 확인된 capability와 알 수 없는 작업 상태를 표시합니다.

## 운영 권한 상태

- Docker Collector는 socket을 가진 프로세스가 침해되면 daemon 전체 권한 위험이 남습니다. 현재 projection/method 검사는 권한 경계를 충족하지 않습니다. 운영 Collector 기본 비활성화가 유지되며 Docker Authorization Plugin 기반 daemon 정책 및 격리 Linux 부정 테스트는 Phase 8-D 이전 미완료입니다.
- 실제 운영 Executor transport/listener/daemon authorization은 구현하지 않았습니다. durable replay 및 allowlist primitive만 구현했습니다. 운영 Executor와 자동 복구는 비활성화 상태이고 실제 서비스 제어는 0건입니다. 이를 Executor 구현 완료로 표시하지 않습니다.
- Codex CLI는 기존 제한 subprocess adapter를 재사용합니다. 설치된 CLI 0.147.0의 `codex exec --help`에서 `--ephemeral`, `--sandbox`, `--output-schema`, `--output-last-message`, `--ignore-user-config`를 확인했습니다. 실제 AI 호출은 없었고 OS 수준 runner 격리는 미구현이므로 production 사용은 비활성입니다.
- Telegram/ntfy는 secret file을 지원하지만 실제 외부 호출은 하지 않았습니다. 외부 알림 기본값은 비활성입니다.

## 검증

| 검사 | 결과 |
| --- | --- |
| 전체 Backend pytest | 170 passed |
| Adapter/Docker/replay 집중 테스트 | 31 passed |
| Ruff / compileall / Alembic | 통과, 단일 head `b271f0e9c82a` |
| Frontend typecheck / ESLint / Vitest / build | 통과, Vitest 9 passed |
| npm audit | 취약점 0건 |
| runtime/dev pip-audit | 두 lockfile 모두 알려진 취약점 없음 |
| 개발 Compose 및 production/notification overlay config | 통과 (구성 parse만, daemon 실행 안 함) |
| 운영 shell scripts Bash syntax | WSL Bash 5.3.9에서 통과 |
| git diff --check | 통과 |
| Gitleaks / Trivy / ShellCheck | 로컬 실행 파일 없음, 미검증 |
| Linux workflow | 준비만 완료, 실행 안 함 |
| GitHub Actions | 실행하지 않음 (Phase 8-D 전) |
| 실제 서비스/API, Docker daemon, AI, 외부 알림 | 0회 호출 |

## 미완료 및 후속 검증

실제 Docker 권한 경계, 운영 Executor transport와 daemon-side authorization, 독립 AI runner OS 격리, Linux에서 deploy/backup/replay 복원 및 daemon 통합 검증이 미완료입니다. 5/10/30개 합성 서비스 응답 성능과 Worker/CPU/RSS/DB-WAL 측정도 이번에는 수행하지 않았습니다. 외부 API fixture 검증은 운영 endpoint 응답 검증을 대체하지 않습니다. 운영 배포, 실제 서비스 연결 및 기능 활성화는 수행하지 않았습니다. 이 상태에서 Phase 8-C 전체 완료로 표시하지 않습니다.
