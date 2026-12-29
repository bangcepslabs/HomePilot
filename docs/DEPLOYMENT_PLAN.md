# 배포 계획

Ubuntu CLI에서 HomePilot 전용 Docker Compose 프로젝트로 실행하는 것이 목표입니다. API와 정적 화면은 같은 origin 제공을 우선 검토하고 loopback에만 바인딩합니다. 개발 및 예정 운영 포트는 `8094`로 맞췄습니다. Ubuntu에서는 실제 수신 포트와 컨테이너 게시를 Phase 8-E 배포 전 다시 확인합니다. Windows용 개발 구성과 Ubuntu 운영 Compose는 분리합니다.

기존 Compose 프로젝트, 컨테이너, 네트워크, 볼륨을 수정하거나 재사용하지 않습니다. 개발 project `homepilot-phase3`과 운영 project `homepilot`은 분리합니다. 앱 컨테이너에 Docker 소켓이나 호스트 파일시스템을 마운트하지 않습니다. UID 10001, capability 전체 제거, no-new-privileges, 읽기 전용 root filesystem, `/tmp` 전용 tmpfs, CPU/메모리 제한, health check, 10MB×3 로그 회전을 적용합니다.

DB/로그/비밀은 이미지 밖의 권한 제한 경로에 보관하고 백업·복구와 보존 정책을 정의합니다. 이미지 버전/digest 고정, 업데이트 전 검토 및 롤백 절차를 마련합니다.

## 포트 충돌

8092는 Windows Docker의 다른 프로젝트가 `127.0.0.1`에서 이미 게시 중이어서 제외했습니다. 8093은 BlogPilot이 사용해 HomePilot은 `127.0.0.1:8094`를 후보로 삼습니다. 과거 Windows 확인 결과만으로 현재 점유 상태를 단정하지 않습니다. Ubuntu 8094는 `preflight.sh`와 `ss`/Docker 확인으로 배포 직전 재검사합니다. Compose project는 `homepilot`, named volume은 `homepilot-production-data`를 기본으로 하며 기존 resource label이 다른 project를 가리키면 중단합니다.

재부팅 자동 실행은 Docker 서비스 시작과 Compose 재시작 정책으로 설계하고 실제 Ubuntu에서 시험해야 합니다. Ubuntu 버전, CPU/메모리, Docker rootless 여부, 포트/네트워크, 저장 공간, 백업 대상, 관리자 초기 설정 방법은 미확인입니다.

개발 프로필은 HTTP와 insecure cookie를 localhost에 한해 사용합니다. 완결 운영 구성은 `deploy/compose.yaml`이며 `HOMEPILOT_ENVIRONMENT=production`, Secure cookie와 loopback bind를 강제합니다. TLS를 처리하는 local reverse proxy가 준비되기 전에는 원격 접속하지 않습니다. Ubuntu 실서버에서는 설정·네트워크·볼륨·포트 확인, first boot, 재부팅, DB 영속성, proxy/TLS, 백업/복구를 배포 전 필수 검증합니다.
