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
