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
| 예약 백업 마지막 실행 결과 | `/opt/HomePilot/deploy/scripts/automation-status.sh` |
| 정제된 진단 | `/opt/HomePilot/deploy/scripts/diagnose.sh` |
| DB 백업 | `/opt/HomePilot/deploy/scripts/backup.sh` |
| 별도 DB 파일로 복원 | `/opt/HomePilot/deploy/scripts/restore.sh BACKUP.db` |
| 이전 이미지 선택 | `/opt/HomePilot/deploy/scripts/rollback.sh` |

비대화형 실행에는 마지막 인자로 `--yes`가 필요한 작업이 있으며, 데이터 경로와 대상 digest를 먼저 검토해야 합니다. 스크립트의 확인 옵션은 조직의 sudo 및 배포 승인 절차를 대체하지 않습니다.

## 재부팅 및 장애

Compose restart policy는 `unless-stopped`입니다. Docker daemon의 기존 부팅 활성화 상태는 이 작업에서 변경하지 않습니다. 로그는 Docker json-file에서 10 MiB × 3개로 제한됩니다. readiness 실패 시 반복 재시작이나 데이터 삭제를 자동 실행하지 말고, 정제된 진단 정보와 애플리케이션 로그를 검토합니다. 로그를 공유하기 전 민감정보를 다시 확인합니다.

## 미확인 운영 조건

Ubuntu 26.04.1에서의 실제 Docker 지원, 자원 여유, 파일시스템, 포트, TLS proxy, 부팅 동작, registry 접근, 백업 외부 보관 및 복원 시간은 집 서버에서 별도로 확인해야 합니다. 서비스별 HTTP 대상 allowlist가 비어 있으면 관측 대상 URL을 임의 허용하지 않습니다. 모바일 원격 접근은 승인된 TLS/VPN 경계 설계 이후에만 다룹니다.

예약 백업 결과는 `status.sh`의 마지막 항목 또는 `automation-status.sh`에서 확인합니다. 성공 시각, 백업 basename, 바이트 크기와 SHA-256만 표시하며 절대 경로나 DB 내용은 표시하지 않습니다. 실패 또는 잠금 충돌이면 상태 명령이 0이 아닌 종료 코드로 알려 주므로 자동화 모니터링에서 성공으로 오인하지 않습니다. 상태 파일은 `/opt/HomePilot/backups/.last-scheduled-run.json`에 mode 0600으로 원자 교체됩니다.

인증된 HomePilot 환경설정 화면은 별도 상태 전용 파일을 통해 예약 백업 상태와 최근 실행 이력을 표시합니다. Compose는 `/opt/HomePilot/automation-status`만 read-only로 연결합니다. 백업 DB 및 private 기록 파일은 app 컨테이너에 연결하지 않습니다. 하루 이상 갱신이 끊긴 성공 기록은 `STALE` 상태로 표시합니다. 이 표시는 백업 timer가 실제 Ubuntu에서 활성화되었음을 뜻하지 않습니다.


## Phase 8-B 통합 상태 확인

설정 화면과 `/api/v1/system/status`는 설정됨과 보안 검증됨을 구분합니다. Host Agent는 `NOT_CONFIGURED`, `CONNECTED`, `STALE` 상태를 표시합니다. 오래된 관측은 현재 정상으로 취급하지 않습니다. Docker Collector가 설정되었더라도 daemon 권한 경계가 승인되지 않으면 운영 연결을 켜지 않습니다. Executor는 `DISABLED_AUTHORIZATION_REQUIRED` 기본값을 유지하고 AI provider와 외부 알림도 운영 기본 비활성 상태입니다.

Agent는 성공 후 설정 주기로 재전송하고 통신 실패에는 상한이 있는 backoff를 적용합니다. 중복 sequence는 중복 관측으로 처리하고 오래되거나 범위 밖의 값은 거부합니다. 이 동작은 격리 테스트에서 확인했으며 실제 Ubuntu/systemd 재시작, 장기 로그 회전, token 교체와 운영 연결은 미검증입니다.

## Secret 취급

운영 인증정보는 관리자, Host Agent, Collector, Executor, AI와 알림 역할별로 별도 발급하고 서로 재사용하지 않습니다. 진단 출력과 애플리케이션 로그에는 secret 값이나 token 경로의 파일 내용을 출력하지 않습니다. 운영 백업은 DB 내용이 포함될 수 있으므로 접근을 제한하고 별도 보관 정책을 정해야 합니다. Compose secret은 파일 전달 기능이며 at-rest 암호화를 보장하지 않습니다. credential 생성, 소유자와 mode, 교체, 폐기 및 백업 제외 정책은 운영 전 확인 항목입니다.

## 일일 운영 보고서 템플릿

`homepilot-report.timer`는 매일 UTC 05:00 무렵 실행되는 systemd 템플릿입니다. 보고 프로세스는 app 컨테이너 안에서 SQLite를 읽기 전용으로 조회해 최근 24시간의 호스트 집계, 서비스 상태 수, incident 수, worker 상태, 예약 백업 상태와 DB/WAL 크기를 출력합니다. 이름, URL, incident 본문, 백업 이름·digest 및 인증정보는 보고서에 포함하지 않습니다. 작업 겹침은 `flock`으로 건너뛰며 실패는 systemd 서비스의 non-zero 결과로 남습니다. 시작·성공·실패는 보고서 본문과 분리된 `/opt/HomePilot/automation-status/report.json`에 최소 상태로 원자 기록되며, 앱 컨테이너는 이 상태 디렉터리를 읽기 전용으로 접근합니다. Preferences 화면과 관리자 API는 상태, 시각 및 크기만 보여 줍니다.

호스트 스크립트는 검증된 JSON만 `/opt/HomePilot/reports/`에 mode 0600으로 원자 저장하고 90일이 지난 `homepilot-<UTC timestamp>.json` 파일만 정리합니다. `latest.json`은 최근 성공 보고서의 복사본입니다. 보고 생성은 HomePilot Compose app에만 `exec`하며 Docker control API, 외부 네트워크 또는 다른 Compose project를 호출하지 않습니다.

`deploy.sh`와 `update.sh`는 전용 보고서 디렉터리를 준비합니다. systemd unit 설치와 timer 활성화는 운영 환경 변경이므로 이 저장소 작업에서는 수행하지 않습니다. 운영자가 별도 검토 후 활성화할 때 사용할 명령은 다음과 같습니다.

보고 service는 Compose CLI를 통해 app 컨테이너에서 조회 명령만 실행하지만, 현재 systemd unit은 root와 Docker socket을 사용합니다. Docker socket의 권한을 제한하는 구성은 아니며 service나 script가 침해되면 Docker daemon 권한 위험이 남습니다. 운영 보안 승인을 통과한 구조로 간주하지 않습니다.

```bash
sudo install -m 0644 /opt/HomePilot/deploy/systemd/homepilot-report.service /etc/systemd/system/
sudo install -m 0644 /opt/HomePilot/deploy/systemd/homepilot-report.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemd-analyze verify /etc/systemd/system/homepilot-report.service /etc/systemd/system/homepilot-report.timer
sudo systemctl start homepilot-report.service
sudo systemctl status homepilot-report.service
sudo systemctl enable --now homepilot-report.timer
systemctl list-timers homepilot-report.timer
```

## Phase 8-C secret 파일

외부 알림을 선택적으로 준비할 때 `deploy/compose.notifications.yaml`을 추가하고 저장소 밖의 권한 제한 디렉터리를 read-only mount합니다. `HOMEPILOT_TELEGRAM_BOT_TOKEN_FILE`, `HOMEPILOT_TELEGRAM_CHAT_ID_FILE`, `HOMEPILOT_NTFY_TOKEN_FILE`은 해당 mount 안의 파일을 가리킵니다. 파일은 정규 일반 파일이어야 하며 Linux에서는 group/other 권한이 없어야 합니다. 값은 API 응답이나 로그에 출력하지 않습니다. 실제 발송 활성화 및 운영 자격 증명 준비는 이번 단계에서 수행하지 않았습니다.


## ?? ?? timer (?? ? ?? ??)

?? ??? ???? ????? ????. ?? Ubuntu?? HomePilot? ??? ? ???? unit ?? ??? ???? ???? ???. systemd ???? Docker daemon ???? `compose exec`? ????? root? ????, ? ??? Docker daemon ?? ??? ??? ?????. unit? systemd sandbox? ????? ?? ??? ????? Docker ?? ??? API allowlist? ???? ????. ?? ??? ??? ??? ?? ?? ?? ?? ???? ???.

```bash
sudo install -m 0644 /opt/HomePilot/deploy/systemd/homepilot-backup.service /etc/systemd/system/
sudo install -m 0644 /opt/HomePilot/deploy/systemd/homepilot-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemd-analyze verify /etc/systemd/system/homepilot-backup.service /etc/systemd/system/homepilot-backup.timer
sudo systemctl start homepilot-backup.service
sudo systemctl status homepilot-backup.service
sudo systemctl enable --now homepilot-backup.timer
systemctl list-timers homepilot-backup.timer
```

?? ??? ??? ??? ?? ??? ???? ??? ? timer? ??????. ?? ?? ??? `sudo /opt/HomePilot/deploy/scripts/backup-retention.sh --dry-run`?? ?????. ?? ??? `/etc/systemd/system/homepilot-backup.service.d/retention.conf`? `Environment=HOMEPILOT_BACKUP_RETENTION_DAYS=30` ???? ???, `daemon-reload` ? ?????. ?? ??? `journalctl -u homepilot-backup.service`?? ?????.


## ???? ?? ??

?? ?? digest? ??? ?? ?? digest? registry?? ?? ???? ?????. ??? pull, Compose ??, DB migration, ???? ???? ?? ????. ??? ???? `.env.production`? `HOMEPILOT_IMAGE`? ?????.

```bash
sudo /opt/HomePilot/deploy/scripts/update-candidate.sh ghcr.io/OWNER/homepilot@sha256:REVIEWED_DIGEST
```

registry manifest? ??? ? ??? ??? ?????. ? ??? digest? ?? ??? ?, migration ??? ???? update ???? ???? ????. ?? update ??? `update.sh`? ?? ?? ? disposable migration ?? ? ?????.


## SQLite/WAL ?? ??

```bash
sudo /opt/HomePilot/deploy/scripts/database-maintenance.sh --status
sudo /opt/HomePilot/deploy/scripts/database-maintenance.sh --checkpoint-passive
```

? ??? ??? ??, ? ??? non-blocking PASSIVE checkpoint? ?????. TRUNCATE checkpoint? VACUUM? ???? ????. PASSIVE ??? busy/WAL/checkpointed frame ?? ????, DB? WAL byte ??? ??? ?????. ?? checkpoint/vacuum ??? ?? ?? ???? writer latency? ??? ? ?????.

## 격리 복원 및 마이그레이션 검증

`restore-verify.sh`는 백업 디렉터리의 최신 형식 적합 파일을 별도 임시 사본으로 만들고, digest 고정 HomePilot 이미지에서 SQLite 무결성 확인과 Alembic head 적용 및 사후 무결성 확인을 수행합니다. 검증 컨테이너는 네트워크가 없고 읽기 전용 root filesystem, capability 제거, 임시 디렉터리 소유 UID/GID, 자원 제한을 사용합니다. GitHub runner에서는 비루트로 동작하며, systemd service는 Docker daemon 접근 때문에 root로 실행되고 컨테이너 capability는 모두 제거됩니다. 운영 DB 볼륨과 앱 컨테이너에는 복원 사본을 연결하지 않습니다. 임시 디렉터리는 해당 실행이 생성한 고유 경로만 종료 시 제거합니다.

결과는 `/opt/HomePilot/automation-status/restore-verification.json`에 최소 상태·UTC 시각·백업 크기·허용된 오류 코드만 원자 저장합니다. API는 이 파일을 관리자 전용 백업 상태 응답의 별도 `restore_verification` projection으로 읽습니다. 오래된 성공은 14일 후 `STALE`로 표시합니다. 파일명, 경로, digest, DB 내용 및 컨테이너 오류 본문은 projection에 포함하지 않습니다.

`deploy/systemd/homepilot-restore-verify.service` 및 `.timer`는 주간 실행 템플릿입니다. 이 저장소 작업은 Ubuntu에 unit을 복사하거나 timer를 활성화하지 않습니다. Service가 Docker daemon에 요청하는 권한은 daemon 수준에서 제한되지 않으므로 격리 컨테이너 옵션을 권한 경계 완료로 간주하지 않습니다. 운영 적용은 Docker Authorization Plugin 또는 동등한 daemon 수준 경계 검증 전까지 보류합니다.
