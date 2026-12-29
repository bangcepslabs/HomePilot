# 운영 절차

## 안전한 기본값

운영 Compose는 Codex provider를 `RULE`로 고정하고 Codex CLI를 비활성화합니다. Docker Collector URL/token은 비우며 Collector/socket mount는 정의하지 않습니다. Executor는 `DISABLED`, 자동 복구와 외부 알림은 `false`입니다. API는 loopback에만 bind되고 관리자 인증은 필수입니다. TLS reverse proxy 구성은 별도 운영 작업입니다.

## 명령

| 목적 | 명령 |
| --- | --- |
| 사전 검사 | `/opt/HomePilot/deploy/scripts/preflight.sh` |
| 설치/기동 | `/opt/HomePilot/deploy/scripts/deploy.sh` |
| 업데이트 | `/opt/HomePilot/deploy/scripts/update.sh` |
| 상태/readiness | `/opt/HomePilot/deploy/scripts/status.sh` |
| 정제된 진단 | `/opt/HomePilot/deploy/scripts/diagnose.sh` |
| DB 백업 | `/opt/HomePilot/deploy/scripts/backup.sh` |
| 별도 DB 파일로 복원 | `/opt/HomePilot/deploy/scripts/restore.sh BACKUP.db` |
| 이전 이미지 선택 | `/opt/HomePilot/deploy/scripts/rollback.sh` |

비대화형 실행에는 마지막 인자로 `--yes`가 필요한 작업이 있으며, 데이터 경로와 대상 digest를 먼저 검토해야 합니다. 스크립트의 확인 옵션은 조직의 sudo 및 배포 승인 절차를 대체하지 않습니다.

## 재부팅 및 장애

Compose restart policy는 `unless-stopped`입니다. Docker daemon의 기존 부팅 활성화 상태는 이 작업에서 변경하지 않습니다. 로그는 Docker json-file에서 10 MiB × 3개로 제한됩니다. readiness 실패 시 반복 재시작이나 데이터 삭제를 자동 실행하지 말고, 정제된 진단 정보와 애플리케이션 로그를 검토합니다. 로그를 공유하기 전 민감정보를 다시 확인합니다.

## 미확인 운영 조건

Ubuntu 26.04.1에서의 실제 Docker 지원, 자원 여유, 파일시스템, 포트, TLS proxy, 부팅 동작, registry 접근, 백업 외부 보관 및 복원 시간은 집 서버에서 별도로 확인해야 합니다. 서비스별 HTTP 대상 allowlist가 비어 있으면 관측 대상 URL을 임의 허용하지 않습니다. 모바일 원격 접근은 승인된 TLS/VPN 경계 설계 이후에만 다룹니다.
