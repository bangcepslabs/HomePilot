# 배포 계획

Ubuntu CLI에서 HomePilot 전용 Docker Compose 프로젝트로 실행하는 것이 목표입니다. API와 정적 화면은 같은 origin 제공을 우선 검토하고 loopback에만 바인딩합니다. 후보 포트는 `8093`이며 운영 Ubuntu에서 실제 수신 포트와 컨테이너 게시를 확인한 뒤 확정합니다. Windows용 개발 구성은 운영 파일과 분리합니다.

기존 Compose 프로젝트, 컨테이너, 네트워크, 볼륨을 수정하거나 재사용하지 않습니다. HomePilot 전용 리소스만 정의합니다. 앱 컨테이너에 Docker 소켓을 직접 마운트하지 않습니다. 비특권 UID, 최소 capability, no-new-privileges, 읽기 전용 root filesystem, 자원 제한, health check를 적용 가능한 범위에서 사용합니다.

DB/로그/비밀은 이미지 밖의 권한 제한 경로에 보관하고 백업·복구와 보존 정책을 정의합니다. 이미지 버전/digest 고정, 업데이트 전 검토 및 롤백 절차를 마련합니다.

## 포트 충돌

8092는 Windows Docker의 다른 프로젝트가 `127.0.0.1`에서 이미 게시 중이어서 제외합니다. 대안 `8093`은 2026-12-17에 Windows에서 `Get-NetTCPConnection -LocalPort 8093 -State Listen` 결과가 없고 `docker ps`의 게시 포트에도 나타나지 않아 미사용으로 확인했습니다. 기존 컨테이너는 변경하지 않았습니다. Ubuntu에서 `ss`와 `docker ps`로 재확인하기 전까지 운영 포트로 확정하지 않습니다.

재부팅 자동 실행은 Docker 서비스 시작과 Compose 재시작 정책으로 설계하고 실제 Ubuntu에서 시험해야 합니다. Ubuntu 버전, CPU/메모리, Docker rootless 여부, 포트/네트워크, 저장 공간, 백업 대상, 관리자 초기 설정 방법은 미확인입니다.
