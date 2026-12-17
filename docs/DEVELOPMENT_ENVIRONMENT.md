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

## Phase 1 선택 및 개발 범위

- Python 런타임: `3.13.18` (Docker Official Image `python:3.13.18-alpine3.25`, multi-platform index digest `sha256:8451adc2cf05f2fb0c76ef80e3a9f9b6866b1d20137f6d39e9dc955c41cb7f56`). Python 3.13.18은 2026-10-25 공개된 보안 릴리스이며, Python 3.13 지원 종료 예정은 2029-10입니다. Alpine 3.25.1은 공식 지원 중이며 2028-11-01까지 지원 일정입니다. [Python release](https://www.python.org/downloads/release/python-31318/), [Python 지원 일정](https://devguide.python.org/versions/), [Alpine release branches](https://www.alpinelinux.org/releases/).
- Backend 의존성: `requirements.txt`는 직접 의존성, `requirements.lock`은 런타임 전체 해석 버전, `requirements-dev.lock`은 개발 도구까지 잠급니다. 빌드는 lock 파일을 설치합니다.
- Dockerfile은 비루트 UID 10001로 실행합니다. 운영 이미지는 `runtime`, 테스트 이미지는 별도 `test` target입니다.
- Compose는 `homepilot-phase1` 전용 이름 공간, HomePilot 전용 bridge network, 전용 named volume, loopback host port를 사용합니다. `container_name`을 강제하거나 다른 프로젝트 네트워크/볼륨/socket을 공유하지 않습니다.
- Docker 내부의 bind는 컨테이너 전용 bridge network에서만 사용하기 위해 `0.0.0.0:8000`입니다. Windows host publish는 `127.0.0.1:8093`으로 제한합니다. 직접 실행하는 로컬 프로세스의 기본 bind는 `127.0.0.1`입니다.
- 기본 Compose collector mode는 `CONTAINER`입니다. 이 값은 Docker Desktop Linux 컨테이너/cgroup과 네트워크 namespace만 나타냅니다. Windows 물리 호스트 수치는 아닙니다.

Native Windows 개발은 `.venv` Python 3.11 환경에서 테스트할 수 있으며, 컨테이너 런타임은 고정된 Python 3.13.18 Alpine 3.25.1 이미지입니다. Alpine/musl 환경에서도 전체 테스트와 psutil·SQLite 네이티브 동작을 확인했습니다. Ubuntu 서버 미검증 항목은 배포 전 필수 확인입니다.
