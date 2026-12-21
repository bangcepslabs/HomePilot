# 데이터 보관 정책 검증

원본 호스트 메트릭은 기본 7일, 5분 집계 30일, 1시간 집계 365일, 일별 집계 1095일 보관한다. Health 이력은 7일, 이벤트는 365일이다. 설정으로 변경 가능하며 cleanup은 batch 처리하고 반복 호출에 안전해야 한다.

집계는 UTC bucket을 사용한다. 게이지 평균은 유효 표본 수로 가중하고 min/max·표본 수·누락 수를 보존한다. 네트워크 누적 counter 감소는 reset으로 표시하며 음수 차이를 더하지 않는다. 호스트/해상도/bucket composite key upsert는 같은 입력의 재실행에서 중복을 만들지 않는다.

자동화 테스트는 weighted average/min/max, counter reset, 표본과 결측, idempotent rollup, aggregate API 인증/해상도를 확인한다. 지연 도착 원본이 이미 생성된 bucket에 도달했을 때 재계산되는지, aggregate retention batch 삭제와 cleanup 이후 DB 재시작 유지 여부는 독립 검증을 더해야 한다. 현 구현은 기존 aggregate bucket을 건너뛰므로 **늦게 도착한 데이터는 기존 aggregate에 반영되지 않는다.** 이 데이터 경계는 향후 수정과 테스트가 필요하다. 원본은 집계 함수가 호출된 뒤 정리되지만 완전 집계 여부를 증명하는 transaction marker는 아직 없다. 실제 장기 soak과 만료 삭제 실측은 수행하지 않았다.

합성 테스트 결과와 실시간 보관 실측 결과를 혼합하지 않는다. 5/10/30 서비스 90분 soak은 수동 workflow `full` 모드의 승인 후 결과로만 보고한다.
