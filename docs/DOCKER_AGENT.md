# Docker Collector 보안 및 운영

## 선택한 구조

Host Agent는 Docker socket 접근 권한이 호스트에서 강력한 권한을 만들며 sudoers/그룹 권한 구성이 필요합니다. 기존 daemon authorization plugin은 method/path 권한을 나눌 수 있지만 daemon 설정과 재시작이 필요해 운영 환경에 적용하지 않습니다. 일반 socket proxy는 GET 안에도 로그, 파일 archive, process 정보처럼 민감한 엔드포인트가 있으므로 카테고리 단위 허용만으로는 충분하지 않습니다.

이번 브랜치는 opt-in 전용 Docker Collector를 추가합니다. HomePilot API 컨테이너에는 socket이 연결되지 않습니다. Collector만 socket을 열고 컨테이너 목록, inspect, 단발성 stats를 조회합니다. 원본 inspect, `Config.Env`, 임의 label, mount 경로, command, health log는 네트워크 응답에 포함하지 않습니다. Compose project/service label만 제한된 문자 집합으로 투영합니다. 후보는 조회 결과일 뿐 관리자 동의 없이 서비스로 등록하지 않습니다. Compose project/service가 있으면 이 조합으로 안정적인 logical service ID를 계산합니다.

Collector는 기본 Compose 실행에서 비활성입니다. Linux에서 `--profile docker-collector`를 명시하고 collector URL/socket 경로를 별도 설정해야 합니다. 이 설정은 운영 서비스를 관측할 수 있으므로 검토 전에는 켜지 않습니다. Collector는 Docker socket 권한을 가지며 daemon 보안 경계 자체를 없애지는 않습니다. 소켓의 `:ro`는 Docker API의 읽기 전용 권한을 뜻하지 않습니다. 따라서 API 컨테이너와 분리했어도 Collector 프로세스/이미지 침해는 daemon 전체 권한으로 이어질 수 있습니다. daemon authorization plugin 또는 별도 권한 경계가 제공되지 않는 기존 호스트에서 이를 완전한 최소 권한으로 간주하지 않습니다.

## 투영 계약

Collector API는 내부망의 `GET /v1/containers`와 자체 `/health`만 제공합니다. Projection 요청에는 최소 32자 bearer token이 필요하며 API는 고정 Compose hostname에만 접속합니다. POST, PUT, DELETE는 405이고 다른 GET은 404입니다. Docker daemon에 전달되는 경로는 코드 안의 고정 경로뿐이며 사용자 입력은 container ID 정규식 검증과 URL 인코딩을 거칩니다. 수집 실패 시 503/`UNAVAILABLE`/`NOT_CONFIGURED`를 유지합니다. 후보 조회 API는 관리자 인증이 필요하고 등록은 별도 동작입니다.

## 검증 경계

Collector는 non-root UID 10001, socket GID supplementary group, 모든 capability 제거, read-only rootfs와 no-new-privileges로 설정합니다. socket group ID가 다른 시스템에서는 해당 호스트의 socket GID로 설정해야 합니다. 단위 부정 테스트는 인증 없는 요청, 제어 메서드, secret Env, 임의 label 및 경로 제거를 확인합니다. 실제 daemon 연동은 개발 Docker Desktop에 다른 운영 프로젝트의 컨테이너가 있어 실행하지 않습니다. 검증하려면 운영 프로젝트가 없는 격리 Linux VM/daemon에서만 opt-in Compose를 실행하고 허용 경로/차단 경로를 확인해야 합니다.
