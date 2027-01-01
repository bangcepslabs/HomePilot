# Ubuntu 배포

Phase 8-A에서 작성한 배포 자동화 초안입니다. Ubuntu 운영 서버에는 아직 배포하거나 접속하지 않았습니다. 설치 전 대상 서버에서 `preflight.sh`를 실행해 OS·아키텍처·Docker Compose v2·가용 자원·8094 포트·설치 경로·기존 HomePilot project와 전용 리소스를 다시 확인해야 합니다.

## 구성

- 전용 Compose project는 `homepilot`입니다. 서비스 이름을 강제하지 않고 `homepilot_private` 네트워크와 `homepilot-production-data` 볼륨만 사용합니다.
- API는 `127.0.0.1:8094`에만 게시합니다. TLS reverse proxy를 별도 준비하기 전에는 원격 브라우저 접속이나 외부 공개를 하지 않습니다.
- 기본 수집 모드는 `CONTAINER`입니다. 이는 HomePilot 컨테이너가 볼 수 있는 범위이지 Ubuntu host 전체 메트릭이 아닙니다. Ubuntu host agent/collector는 Phase 8-B에서 권한 경계를 검토한 뒤 별도로 다룹니다.
- API 컨테이너에 Docker socket을 연결하지 않으며 Collector 서비스도 운영 Compose에 없습니다.
- 이미지 참조는 `name@sha256:<64자리 digest>`로 고정해야 합니다. 현재 저장소에는 이미지 게시 workflow가 없으므로, 배포용 이미지 주소와 digest가 준비되기 전에는 배포할 수 없습니다.
- DB는 `/data/homepilot.db`의 전용 영구 볼륨에 유지합니다. CPU 1개, RAM 768 MiB 제한은 초기 보수값이며 실제 서버 자원 확인 뒤 조정해야 합니다.

## 설치 준비

1. 검증한 HomePilot release tree를 서버에 가져옵니다. 첫 `deploy.sh` 실행은 운영 파일과 안전한 `.env.production` 템플릿을 `/opt/HomePilot`에 배치한 뒤 image digest 입력을 기다리며 종료합니다.
2. `HOMEPILOT_IMAGE`는 immutable digest로 입력합니다. registry 로그인은 서버에서 관리자 계정의 안전한 수동 절차로 수행하며 credential을 환경 파일이나 명령 이력에 넣지 않습니다.
3. `/opt/HomePilot/deploy/scripts/preflight.sh`를 실행합니다. 이 스크립트는 읽기 전용으로 검사하고 환경 파일, 컨테이너, 네트워크, 볼륨을 수정하지 않습니다.
4. 검토 후 `deploy.sh`를 실행합니다. 첫 시작 뒤 관리자가 대화형 bootstrap-admin CLI로 첫 관리자 암호를 입력합니다. 암호를 인자로 전달하거나 저장소에 기록하지 않습니다.
5. readiness, Secure cookie가 동작하는 TLS 연결, 재부팅 후 재시작 정책을 운영자가 확인합니다.

```bash
sudo ./deploy/scripts/deploy.sh
# 관리자 편집기로 /opt/HomePilot/.env.production의 HOMEPILOT_IMAGE에 검증한 digest를 입력
sudo /opt/HomePilot/deploy/scripts/preflight.sh
sudo /opt/HomePilot/deploy/scripts/deploy.sh
sudo /opt/HomePilot/deploy/scripts/status.sh
```

위 명령은 절차 예시이며 이 단계에서 실행하지 않았습니다. `deploy.sh`는 소스 저장소의 deploy 파일만 설치 경로로 복사하고 기존 환경 파일과 data 디렉터리는 덮어쓰지 않습니다. 첫 실행에서 template을 만든 경우 digest 입력 후 다시 실행해야 합니다.

## 업데이트

관리자가 `.env.production`의 image digest를 검토해 변경한 뒤 `update.sh`를 실행합니다. 스크립트는 현재 서비스에서 SQLite online backup API로 백업을 만들고 검증한 다음 이미지를 pull합니다. 새 이미지의 Alembic migration은 임시 데이터 복사본에 적용해 성공 여부를 확인합니다. 실제 서비스 볼륨에 migration은 앱 시작 과정에서 적용됩니다. 실패하면 기존 서비스는 업데이트되지 않고 백업이 남습니다. readiness는 `status.sh`로 확인합니다.

`preflight.sh`는 공유 Docker 리소스를 정리하거나 생성하지 않습니다. 기존 이름의 volume/network가 다른 Compose project 소유이면 중단해야 합니다.


## Phase 8-B HTTPS 및 내부 접근 준비

기본 Compose는 API를 `127.0.0.1:8094`에만 게시합니다. 기존 Nginx/Caddy 설정을 자동 수정하지 않습니다. Proxy를 둘 때는 관리자가 기존 80/443 리스너와 충돌을 먼저 확인하고 HomePilot 전용 virtual host를 별도로 검토해야 합니다. 예시는 실제 인증서나 운영 주소가 아닌 placeholder입니다.

```nginx
server {
    listen 443 ssl;
    server_name homepilot.example.invalid;
    ssl_certificate /etc/ssl/homepilot/fullchain.pem;
    ssl_certificate_key /etc/ssl/homepilot/private.key;
    location / {
        proxy_pass http://127.0.0.1:8094;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Host $host;
    }
}
```

Proxy가 HomePilot과 같은 호스트에서 연결하면 backend의 peer IP는 일반적으로 loopback으로 보입니다. 실제 주소는 운영 사전 점검에서 확인한 뒤 `HOMEPILOT_TRUSTED_PROXY_IPS`에 정확한 IP만 등록합니다. CIDR 범위와 임의 forwarded header 신뢰는 허용하지 않습니다. Proxy는 client가 보낸 forwarded 헤더를 덮어써야 합니다. `HOMEPILOT_ALLOWED_HOSTS`에는 실제 승인한 Host만 넣습니다. 예시는 자동 적용하지 않습니다.

SSH tunnel 예: `ssh -L 8094:127.0.0.1:8094 <approved-host>`를 관리자 PC에서 실행하고 브라우저에서 `http://127.0.0.1:8094`로 접근합니다. VPN은 기존 VPN 정책과 ACL에 따라 호스트 loopback forwarding을 승인한 경우에만 사용합니다. Docker 포트, 방화벽이나 기존 proxy를 이 단계에서 변경하지 않았습니다.

HSTS는 기본 꺼짐이며 운영 TLS 경로와 브라우저 호환성을 확인한 뒤에만 명시적으로 켭니다. `includeSubDomains` 및 `preload`는 설정하지 않습니다. TLS 종료, 인증서 발급과 외부 포트 개방은 수행하지 않았습니다.

## Phase 8-B Host Agent와 비밀 값

Host Agent Compose overlay는 기본 구성에 포함되지 않습니다. 새 Agent 전용 토큰 파일, Agent ID와 host ID를 별도로 준비한 뒤 명시적으로 overlay를 검토해야 합니다. Compose secret은 컨테이너에 파일로 전달되는 방식이며 저장 매체에서 자동 암호화된다고 가정하지 않습니다. 호스트 파일 소유자/권한, 백업 포함 여부와 교체 절차를 운영 환경에서 확인해야 합니다. 실제 secret은 저장소에 넣지 않습니다.

## 선택형 알림 secret overlay

기본 운영 Compose는 외부 알림을 활성화하지 않습니다. 명시적으로 준비된 secret directory가 있을 때만 `compose.notifications.yaml`을 추가할 수 있습니다. 실제 token은 환경 파일이나 Git에 저장하지 말고 파일 permission과 backup 정책을 운영 환경에서 검증합니다.


## ???? ?? migration ?? ?? ??

`update.sh`? ?? SQLite online backup?? ?? ??? ?? ?, ?? ???? migration ???? ??? ? UUID ?? ?? Docker volume? ????. ??? ??? ?? ????? ??? ???. ?? ????? ???? ?? read-only root filesystem ? ??? ??? UID? ????, DB ??? `0600`??? ???? UID ???? ??? ?? migration? ????. ?? ? ??? volume label? ??? ?? ??? ?? ?? volume? ????. ??? ???? ????? ??? ????? ???? ?? label/name? ???? ???? ???? ??. ? ??? ?? ???? ?? ?? ???? ????, Linux isolated lifecycle workflow? ?? ??? ???? ??? ?? ??? ?? ???.
