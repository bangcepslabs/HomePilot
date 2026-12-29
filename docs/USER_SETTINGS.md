# 사용자 설정

## 저장 위치와 항목

현재 설정은 같은 브라우저 origin의 localStorage에 저장되며 API나 SQLite로 전송되지 않습니다.

| 설정 | 키 | 동작 |
| --- | --- | --- |
| 라이트/다크 테마 | `homepilot-theme` | 즉시 화면 색상을 전환 |
| 자동 갱신 | `homepilot-refresh` | 지원 화면 조회 간격 선택 |
| 차트 기간 | `homepilot-chart-range` | 호스트 차트의 조회 범위 |
| 시간대 | `homepilot-timezone` | UTC 시각 표시 변환 |
| 대시보드 위젯 | `homepilot-dashboard-widgets` | 4개 카드 표시 및 순서 |
| 대시보드 조밀도 | `homepilot-dashboard-density` | compact/comfortable 간격 |

환경설정 화면에서 위젯을 감추면 해당 위젯의 주기 조회도 중지합니다. 기본 배치 복원은 네 위젯을 기본 순서로 다시 저장합니다.

## 미구현 설정

서버 계정 간 동기화, 서비스별 캐릭터 이름·외형, 캐릭터/책상 위치, 장면 프리셋, animation quality 설정은 아직 없습니다. 브라우저 localStorage 값은 서버 인증정보나 운영 데이터를 저장하는 용도로 사용하지 않습니다.
