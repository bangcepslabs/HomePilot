# 백업 및 복원

## SQLite 백업

앱이 실행 중인 SQLite DB는 WAL 모드일 수 있습니다. DB 본 파일만 `cp`하는 방식은 일관된 백업으로 취급하지 않습니다. `backup.sh`는 실행 중인 API 컨테이너에서 Python `sqlite3.Connection.backup()` 온라인 백업 API를 호출하고, 결과의 `PRAGMA integrity_check`를 확인한 뒤 새 파일로 게시합니다. 목적 파일이 이미 있으면 덮어쓰지 않습니다. 백업 디렉터리와 파일은 현재 사용자만 읽을 수 있도록 제한합니다.

```bash
sudo /opt/HomePilot/deploy/scripts/backup.sh
sudo /opt/HomePilot/deploy/scripts/backup.sh /secure/backup/homepilot.db
```

백업은 컨테이너의 `/data` 볼륨이 놓인 것과 같은 디스크에 저장됩니다. 디스크/호스트 장애에 대비한 암호화 외부 복사와 보존 주기는 운영자가 별도로 정해야 합니다. 비밀번호나 token을 백업 명령행에 넣지 않습니다.

## 복원 안전성

`restore.sh`는 입력 DB를 읽기 전용으로 무결성 검사하고, 새 이름의 파일로 SQLite backup API를 이용해 복원합니다. 현재 운영 DB를 자동 교체하거나 기존 파일을 삭제하지 않습니다. 새 파일에서 앱을 전환하는 절차는 운영 데이터 변경이므로 현재 스크립트가 자동화하지 않으며, 백업과 운영자 승인 뒤 별도 계획이 필요합니다.

복원한 DB는 기존 HomePilot 데이터 볼륨 내부 `restored-UTC시각.db`로 만들어집니다. 운영 DB와 충분한 여유 공간을 확보해야 합니다. 테스트 시에는 격리된 임시 설치 경로와 전용 Compose project/volume만 사용하고 증거를 보존합니다.

Executor의 replay store는 HomePilot DB와 별도 경로에 두어야 합니다. 이 SQLite 파일을 백업/복원하면 과거 요청 ID와 실행 상태가 함께 보존되어야 합니다. replay 기록을 과거 시점으로 되돌리면 이미 실행한 작업을 다시 허용할 위험이 있으므로 운영 복원은 Executor 차단 상태에서 먼저 안전 점검을 수행해야 합니다. 현재 Executor는 실제 실행 transport가 없어 운영 활성화 대상이 아닙니다.

## 예약 백업 결과 감시

`scheduled-backup.sh`는 실행 시작, 완료, 실패 및 동시 실행 잠금 거부를 `.last-scheduled-run.json`에 기록합니다. 이 파일은 전용 백업 디렉터리에 mode 0600으로 원자 교체되며, 상태·UTC 시각·백업 파일명만 저장합니다. 성공한 백업에는 파일 크기와 SHA-256을 기록합니다. 오류 원문, 환경변수, 절대 경로와 DB 내용은 기록하지 않습니다.

`status.sh`는 앱 readiness 다음에 `automation-status.sh`를 호출합니다. 예약 작업이 실패했거나 다른 예약 작업과 겹쳐 거부되면 스크립트가 실패 종료하여 모니터링에서 이를 감지할 수 있습니다. 수동 `backup.sh` 실행은 예약 실행 상태로 기록하지 않습니다. 마지막 결과 파일과 별도로 마지막 30건의 종료 이벤트를 제한된 JSONL 이력으로 보존하며, `/opt/HomePilot/deploy/scripts/automation-status.sh --history`에서 확인합니다.

앱 컨테이너에는 `/opt/HomePilot/automation-status` 디렉터리를 `/automation-status`로 read-only mount합니다. 예약 백업은 이 경로에 `summary.json`을 mode 0644로 원자 교체합니다. 공개 projection에는 상태, UTC 시작/완료 시각, 백업 크기와 최대 30건의 상태 이력만 포함합니다. 파일명, SHA-256, 절대 경로, 종료 상세와 DB 내용은 포함하지 않습니다. 앱은 관리자가 인증된 `GET /api/v1/automation/backup`에서만 이 projection을 읽고, 36시간보다 오래된 마지막 성공은 `STALE`로 표시합니다. 파일이 없거나 잘못되면 `NO_RECORDED_RUN` 또는 `STATUS_INVALID`로 표시하며 성공으로 간주하지 않습니다. 백업 DB 디렉터리는 앱 컨테이너에 mount하지 않습니다.

예약 백업 상태 UI는 최신 실행과 공개 이력 최대 5건을 표시합니다. systemd timer 설치와 활성화, 외부 복사 및 격리 복원 자동화는 운영자 확인 전까지 자동 수행하지 않습니다.


## ?? ??? ??

`deploy/systemd/homepilot-backup.timer`? ?? 03:30(KST? ??? ??? systemd ??? ??)? ???? ?? ? missed run? ?????. 30? ??? ??? ???. ???? `scheduled-backup.sh`? ??? SQLite online backup ? `integrity_check`? ??? ??? ?? ??? ?????. ?? ??? 30??? `HOMEPILOT_BACKUP_RETENTION_DAYS`? ?????.

?? ?? `backup-retention.sh`? ????? dry-run??, ?? ?? ?? `backups`?? `homepilot-YYYYMMDDTHHMMSSZ.db` ??? ?? ??? ???? ???. ??? ??, ?? ??, ?? ??? ??? ???? ????. systemd ?? ????? `--apply`? ?????. ?? ??? ?? ??/????? ??? ???? ???????? ??? ??? ? ???? ???.

상태 projection의 `RUNNING`이 두 시간 넘게 끝나지 않으면 `STALE`로 표시합니다. 마지막 성공이 36시간을 넘긴 경우도 `STALE`입니다. 실패 및 잠금 거부는 이 상태들로 덮어쓰지 않습니다.
## 격리 복원 및 마이그레이션 검증

`restore-verify.sh`는 백업 디렉터리의 최신 형식 적합 파일을 별도 임시 사본으로 만들고, digest 고정 HomePilot 이미지에서 SQLite 무결성 확인과 Alembic head 적용 및 사후 무결성 확인을 수행합니다. 검증 컨테이너는 네트워크가 없고 읽기 전용 root filesystem, capability 제거, 임시 디렉터리 소유 UID/GID, 자원 제한을 사용합니다. GitHub runner에서는 비루트로 동작하며, systemd service는 Docker daemon 접근 때문에 root로 실행되고 컨테이너 capability는 모두 제거됩니다. 운영 DB 볼륨과 앱 컨테이너에는 복원 사본을 연결하지 않습니다. 임시 디렉터리는 해당 실행이 생성한 고유 경로만 종료 시 제거합니다.

결과는 `/opt/HomePilot/automation-status/restore-verification.json`에 최소 상태·UTC 시각·백업 크기·허용된 오류 코드만 원자 저장합니다. API는 이 파일을 관리자 전용 백업 상태 응답의 별도 `restore_verification` projection으로 읽습니다. 오래된 성공은 14일 후 `STALE`로 표시합니다. 파일명, 경로, digest, DB 내용 및 컨테이너 오류 본문은 projection에 포함하지 않습니다.

`deploy/systemd/homepilot-restore-verify.service` 및 `.timer`는 주간 실행 템플릿입니다. 이 저장소 작업은 Ubuntu에 unit을 복사하거나 timer를 활성화하지 않습니다. Service가 Docker daemon에 요청하는 권한은 daemon 수준에서 제한되지 않으므로 격리 컨테이너 옵션을 권한 경계 완료로 간주하지 않습니다. 운영 적용은 Docker Authorization Plugin 또는 동등한 daemon 수준 경계 검증 전까지 보류합니다.
