# GitHub Actions Docker 통합 검증

일반 CI는 pytest/Ruff/pip-audit/Compose와 runtime image 취약점 검사를 수행한다. 별도 `docker-integration.yml`은 격리된 GitHub-hosted Ubuntu runner에서 test marker container만 시작하고 실제 Docker daemon → Collector projection → 관리자 인증 HomePilot API projection을 확인한다.

통합 검증 대상에는 실행/Health 상태, CPU/RAM 및 네트워크·Block I/O 필드, restart count, 민감 label/environment 제거, 인증 누락, container stop/start, Collector 중단/복구와 재생성 후 논리 서비스 ID가 포함된다. CPU/네트워크/block metric 값은 kernel 또는 Docker에서 지원하지 않으면 null일 수 있어 필드 존재와 projection 계약을 검증한다.

테스트 인증 비밀번호와 token은 runner 프로세스 메모리에서 생성하며 artifact에 기록하지 않는다. 원본 inspect 응답은 artifact에 저장하지 않는다. artifact에는 테스트 target projection의 허용 필드와 결과 요약만 기록한다. CI는 운영 Docker daemon, 운영 services 또는 운영 credentials에 접근하지 않는다.

Collector 자체는 socket을 보유한다. CI 격리는 ephemeral runner의 테스트 blast radius만 줄이며 운영 권한 경계 개선을 입증하지 않는다. CI 권한 부정 테스트는 control verbs를 Collector 표면에서 거부하는지 검사하지만 Docker daemon Authorization Plugin 동작은 검증하지 않는다.

CycloneDX SBOM은 runtime image와 Collector tag에 대해 각각 생성한다. 두 tag는 같은 Dockerfile runtime target이므로 내용상 동일할 수 있으며, 별도 Collector image가 구성된 것으로 해석하면 안 된다.

신규 Docker Compose CI profile 설정 검사는 구조만 확인한다. 이 로컬 Windows 세션에서는 기존 운영 containers가 있는 daemon을 대상으로 live Collector 실행을 하지 않았다. 실제 결과는 GitHub-hosted runner workflow 기록에만 반영한다.
