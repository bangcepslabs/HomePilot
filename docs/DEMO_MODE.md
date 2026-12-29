# Demo 모드 상태

독립 Demo 환경은 아직 구현되지 않았습니다. 현재 테스트에서 사용하는 Mock adapter는 관측을 확인할 수 없으면 `UNKNOWN`을 반환하며 실제 장애, AI 분석, 복구 또는 알림 시나리오를 자동 생성하지 않습니다.

향후 Demo는 별도 Compose project, SQLite DB, 전용 volume, 별도 설정 및 포트에서 실행해야 합니다. 운영 `.env`, 운영 volume/network, 실서비스 주소나 인증정보를 재사용하면 안 됩니다. Demo seed는 출처를 `MOCK`으로 명시하고 실제 API/운영 화면과 구분해야 하며, Codex 호출·외부 알림·Docker 제어·Executor는 계속 꺼져 있어야 합니다.

현재는 이러한 별도 배포 경계와 시나리오 seed가 마련되지 않았으므로 이 문서는 요구사항과 미구현 상태만 기록합니다. 운영 Compose에 Demo 설정을 섞지 않았습니다.
