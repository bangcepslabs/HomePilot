# SQLite 유지 관리

현재 연결은 `busy_timeout=30000`, foreign keys, WAL을 사용합니다. 조회 인덱스는 host/time, service/time, event/time 경로에 있습니다. 만료 삭제는 500행 batch로 처리합니다. 아직 집계 테이블/rollup 작업은 구현되지 않았습니다.

DB main file과 `-wal` 파일을 따로 관측합니다. WAL checkpoint는 reader가 오래 열려 있지 않은 시간에만 passive/truncate 결과를 확인하고, 무조건적 전체 VACUUM을 예약하지 않습니다. `freelist_count`, `page_count`, 파일 크기, 쓰기 지연을 함께 기록해 페이지 재사용을 판단합니다. 대형 VACUUM은 충분한 디스크 공간과 API 조회 영향 평가 뒤 수동으로만 고려합니다.

Phase 2-1에는 기존 SQLite schema와 migration을 변경하지 않았습니다. 따라서 기존 DB 호환성은 보존했으며 새 retention aggregate migration은 후속 작업입니다.
