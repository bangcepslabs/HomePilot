# 캐릭터 상태 모델

이번 단계에서는 backend 상태 계산만 수행하며 이미지, PixiJS, 화면, 애니메이션은 없습니다.

입력 축은 실행 상태(`UNKNOWN`, `RUNNING`, `STOPPED`, `RESTARTING`, `PAUSED`), 건강 상태(`UNKNOWN`, `HEALTHY`, `DEGRADED`, `UNHEALTHY`, `OFFLINE`, `STALE`), 작업 상태(`UNKNOWN`, `IDLE`, `RUNNING`, `SUCCESS`, `FAILED`)입니다. 세 값은 하나로 합치지 않고 observation에 각각 저장합니다.

캐릭터 변환 우선순위:

1. 비활성화 또는 서비스 OFFLINE → OFFLINE
2. UNHEALTHY → ERROR
3. DEGRADED → WARNING
4. 관측 없음/STALE/UNKNOWN → UNKNOWN
5. HEALTHY + 작업 RUNNING → WORKING
6. HEALTHY + 최근(5분 이내) 확인된 SUCCESS → SUCCESS
7. HEALTHY + 최근 FAILED → ERROR
8. HEALTHY + 확인된 IDLE → IDLE
9. 작업 상태 미지원/미관측 → UNKNOWN

SUCCESS/FAILED는 완료 시각 5분 뒤 현재 상태 표현에서 만료됩니다. 데이터가 없는 서비스는 정상/휴식으로 표시하지 않습니다. Docker 컨테이너가 RUNNING이라도 HTTP health가 UNKNOWN이면 캐릭터 상태도 UNKNOWN입니다. 충돌 시 위 순서에서 더 높은 장애/불확실 상태가 우선합니다.
