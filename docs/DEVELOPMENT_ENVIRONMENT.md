# 개발 환경 조사

조사 일시: 2026-12-17. 작업 경로 `G:\Bang\HomePilot`. 기존 서비스를 바꾸지 않는 조회 명령을 사용했습니다. Git fetch는 원격 브랜치 정보 확인 목적의 읽기 작업입니다.

## Windows 개발 PC

| 항목 | 결과 |
| --- | --- |
| OS | Windows CIM 조회가 빈 결과를 반환해 정확한 제품명/빌드 미확인 |
| Git | `git version 2.54.0.windows.1` |
| Remote | `origin https://github.com/bangcepslabs/HomePilot.git` |
| Python | `py --version`: 3.14.6, `python --version`: 3.11.9 |
| Node.js | `v24.19.0` |
| npm | `npm.cmd --version`: 11.17.0. PowerShell의 npm shim은 실행 정책으로 차단됨 |
| Docker | `Docker version 29.5.3, build d1c06ef` |
| Compose | `Docker Compose version v5.1.4` |

`docker ps`에서 `blogpilot-phase82-followup`의 `127.0.0.1:8092->8000/tcp`, `blogpilot_app`의 8091, `mssql-new`의 1434를 확인했습니다. `docker inspect`로 8092 게시를 다시 확인했습니다. `Get-NetTCPConnection`은 빈 결과였지만 Docker 매핑이 확인되어 8092를 충돌로 간주합니다. 기존 컨테이너는 변경하지 않았습니다.

2026-12-17 승인된 포트 재검사에서 `Get-NetTCPConnection -LocalPort 8093 -State Listen`은 빈 결과였고 `docker ps --format 'table {{.Names}}\t{{.Ports}}'`에도 8093 게시가 없었습니다. 따라서 Windows 개발 PC에서는 8093을 미사용 후보로 선택했습니다. 이는 Ubuntu 실서버의 가용성을 검증하지 않습니다.

조사 시작 Git 상태는 깨끗한 `main`, `origin/main`과 같은 `9af07e8`이었습니다.

## Ubuntu 운영 서버

SSH config 별칭이나 서버 연결 환경변수를 찾지 못했습니다. Ubuntu OS, 도구 버전, 실제 포트 및 컨테이너/네트워크/볼륨은 미검증입니다.

서버에서 직접 실행할 읽기 전용 확인 명령:

```sh
cat /etc/os-release
uname -a
git --version
python3 --version
node --version
npm --version
docker --version
docker compose version
docker ps --format 'table {{.Names}}\t{{.Ports}}'
docker network ls
docker volume ls
sudo ss -ltnp
```

알려진 기존 컨테이너를 추가 조사할 때만 `sudo docker inspect <컨테이너명>`을 사용합니다. 출력에는 민감 경로/환경변수/IP가 있을 수 있으므로 공유 전 마스킹합니다.

Windows 개발 환경과 Ubuntu 운영 환경의 패키지/실행 조건을 분리합니다. 실제 Ubuntu LTS의 Python 지원 범위와 자원 부담을 확인한 뒤 버전을 고정합니다.
